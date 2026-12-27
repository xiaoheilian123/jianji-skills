"""Local output-time motion tracks and integrated source playback curves."""
from bisect import bisect_right
import math

from PIL import Image


def _number(value, name):
    try:
        if type(value) in (float, int) and math.isfinite(value):
            return float(value)
    except OverflowError:
        pass
    raise ValueError(f"{name} 需要有限数值")


def _object(value, allowed, name):
    if not isinstance(value, dict) or value.keys() - allowed:
        raise ValueError(f"{name} 应为对象且只允许字段 {', '.join(sorted(allowed))}")


def _unit_list(values, count, name):
    if not isinstance(values, list) or len(values) != count:
        raise ValueError(f"{name} 需要 {count} 个 0 到 1 之间的数")
    result = [_number(v, name) for v in values]
    if not all(0 <= v <= 1 for v in result):
        raise ValueError(f"{name} 各值须在 0 到 1 之间")
    return result


def _ease(spec):
    presets = {
        "linear": lambda t: t,
        "ease_in": lambda t: t*t,
        "ease_out": lambda t: t*(2-t),
        "ease_in_out": lambda t: t*t*(3-2*t),
    }
    if isinstance(spec, str) and spec in presets:
        return presets[spec]
    x1, y1, x2, y2 = _unit_list(spec, 4, "easing 贝塞尔控制点")

    def cubic(t, a, b):
        return 3*t*(1-t)*((1-t)*a + t*b) + t**3

    def bezier(x):
        if x <= 0 or x >= 1:
            return x
        # Solve the curve's time coordinate before reading its value.
        low, high = 0.0, 1.0
        for _ in range(32):
            mid = (low + high) / 2
            if cubic(mid, x1, x2) < x:
                low = mid
            else:
                high = mid
        return cubic((low + high) / 2, y1, y2)

    return bezier


def _turn(degrees):
    # Keep cardinal angles exact: sin(pi) leaves a faint resampling fringe.
    if degrees % 90 == 0:
        return ((1, 0), (0, 1), (-1, 0), (0, -1))[int(degrees % 360 // 90)]
    radians = math.radians(math.remainder(degrees, 360))
    return math.cos(radians), math.sin(radians)


def focus_progress(i, frames, head=0, tail=0, edge=.12):
    """Return a smooth phase, placing the speed peak inside the clear window."""
    if (any(type(x) is not int for x in (i, frames, head, tail))
            or not 0 <= i < frames or min(head, tail) < 0 or head+tail > frames-2):
        raise ValueError("需要至少两个清晰帧以及有效镜内帧号")
    edge = _number(edge, "edge")
    if not 0 <= edge <= 1:
        raise ValueError("edge 须在 0 到 1 之间")
    # Integration of a cosine bump plus constant drift. Continuous velocity
    # through both focus boundaries, also when a side has no defocus frames.
    x = min(1., max(0., (i-head)/(frames-1-head-tail)))
    return edge*i/(frames-1) + (1-edge)*(x-math.sin(math.tau*x)/math.tau)


def cover_zoom(size, anchor, offset, clockwise):
    """Minimum image scale to cover a fixed viewport after anchored rotation."""
    w, h = (_number(p, "画幅") for p in size)
    if min(w, h) <= 0:
        raise ValueError("宽高须为正")
    ax, ay = _unit_list(list(anchor), 2, "anchor")
    if not 0 < ax < 1 or not 0 < ay < 1:
        raise ValueError("满幅运镜需要画内锚点")
    dx, dy = (_number(p, "偏移") for p in offset)
    c, s = _turn(_number(clockwise, "角度"))
    scale = 1.
    for x in (0, 1):
        for y in (0, 1):
            u = x - ax - dx
            v = y - ay - dy
            rx, ry = u*c + v*s*h/w, v*c - u*s*w/h
            scale = max(scale, rx/(1-ax), -rx/ax, ry/(1-ay), -ry/ay)
    return scale


def measure_motion(before, after):
    """Measure dominant motion between two clear grayscale frames. Unknown is None."""
    import cv2 as cv
    import numpy as np

    if (any(not isinstance(p, np.ndarray) or p.ndim != 2 or p.dtype != np.uint8
            for p in (before, after)) or before.shape != after.shape):
        raise ValueError("需要相同尺寸的单通道 uint8 画面")
    h, w = before.shape
    if min(h, w) < 32:
        return None
    pts = cv.goodFeaturesToTrack(before, 180, .012, max(4, min(w, h)/38))
    if pts is None or len(pts) < 12:
        return None
    nxt, status, err = cv.calcOpticalFlowPyrLK(before, after, pts, None)
    ok = (status[:, 0] != 0) & (err[:, 0] < 22)
    if ok.sum() < 10:
        return None
    a, b = pts[ok, 0], nxt[ok, 0]
    matrix, inliers = cv.estimateAffinePartial2D(a, b, ransacReprojThreshold=max(1.2, w*.0025))
    if matrix is None:
        return None
    support = inliers.sum()/len(pts)
    area = cv.contourArea(cv.convexHull(a[inliers[:, 0] > 0]))/(w*h)
    if support < .5 or area < .08:
        return None
    center = np.array([w/2, h/2])
    shift = (matrix @ [*center, 1] - center) / [w, h]
    c, s = matrix[:, 0]
    return dict(dx=float(shift[0]), dy=float(shift[1]), zoom=math.hypot(c, s),
                clockwise=math.degrees(math.atan2(s, c)), support=float(support))


def _project(image, anchor, offset, scale, angles, perspective):
    """Map a flat layer through X, Y and screen rotations, then project it."""
    w, h = image.size
    ax, ay = anchor[0]*w, anchor[1]*h
    dx, dy = ax + offset[0]*w, ay + offset[1]*h
    u, v = scale
    (cx, sx), (cy, sy), (cz, sz) = map(_turn, angles)
    if not u or not v or abs(cx) < 1e-12 or abs(cy) < 1e-12:
        return Image.new("RGBA", image.size)
    if not all(map(math.isfinite, (u, v, dx, dy))):
        raise ValueError("运动参数超出可用范围")

    # With positive depth facing the viewer, projected coordinates are
    # (X, Y) / (1 - p*Z). Check the entire source plane stays before the eye.
    p = perspective / max(w, h)
    if p and any(1 + p*(sy*u*i - cy*sx*v*j) <= 1e-9
                 for i in (-ax, w-ax) for j in (-ay, h-ay)):
        raise ValueError("翻转图层穿过视点，请调低 perspective 或缩放倍率")

    # Invert the upper 2x2 block of Rz Ry Rx before undoing the perspective
    # divide. The shared denominator is 1 + g*(x-dx) + j*(y-dy).
    m, n = (cz + sy*sx*sz/cx)/cy, (sz - sy*sx*cz/cx)/cy
    r, s = -sz/cx, cz/cx
    g, j = p*(cy*sx*r - sy*m), p*(cy*sx*s - sy*n)
    k = 1 - g*dx - j*dy
    a, b, c = m/u + ax*g, n/u + ax*j, ax*k - (m*dx+n*dy)/u
    d, e, f = r/v + ay*g, s/v + ay*j, ay*k - (r*dx+s*dy)/v

    # Pillow normalizes the denominator at (0, 0). If that corner is on
    # the horizon, use the opposite edge and reflect the result back.
    flip = None
    if abs(k) < 1e-8:
        if abs(g*w) >= abs(j*h):
            c, f, k = c+a*w, f+d*w, k+g*w
            a, d, g = -a, -d, -g
            flip = Image.Transpose.FLIP_LEFT_RIGHT
        else:
            c, f, k = c+b*h, f+e*h, k+j*h
            b, e, j = -b, -e, -j
            flip = Image.Transpose.FLIP_TOP_BOTTOM
    matrix = tuple(value/k for value in (a, b, c, d, e, f, g, j))
    if not all(map(math.isfinite, matrix)):
        raise ValueError("翻转参数超出可用范围")
    result = image.transform(image.size, Image.Transform.PERSPECTIVE, matrix,
                             Image.Resampling.BICUBIC, fillcolor=(0, 0, 0, 0))
    return result.transpose(flip) if flip is not None else result


class Motion:
    """Sparse, per-property keyframes with normalized anchors and offsets."""

    DEFAULTS = dict(scale=1, x=0, y=0, rotation=0, opacity=1,
                    scale_x=1, scale_y=1, rotation_x=0, rotation_y=0)

    def __init__(self, spec, duration):
        _object(spec, {"anchor", "easing", "keyframes", "perspective"}, "motion")
        duration = _number(duration, "duration")
        if duration <= 0:
            raise ValueError("镜头输出时长必须为正")
        self.anchor = _unit_list(spec.get("anchor", [0.5, 0.5]), 2, "anchor")
        self.perspective = _number(spec.get("perspective", 0), "perspective")
        if not 0 <= self.perspective <= 1:
            raise ValueError("perspective 需要 0 到 1 的数")
        self.ease = _ease(spec.get("easing", "linear"))
        self.tracks = {key: [] for key in self.DEFAULTS}
        frames = spec.get("keyframes", [])
        if not isinstance(frames, list) or (not frames and spec):
            raise ValueError("motion 需要非空 keyframes 数组")
        previous = -1
        for frame in frames:
            _object(frame, self.DEFAULTS.keys() | {"time"}, "关键帧")
            time = _number(frame.get("time"), "关键帧 time")
            if time < 0 or time <= previous or time > duration + 1e-9 or len(frame) < 2:
                raise ValueError("关键帧需包含属性，时间须在镜头内严格递增")
            previous = time
            for key in frame.keys() - {"time"}:
                value = _number(frame[key], key)
                if key == "scale" and (value <= 0 or not math.isfinite(1/value)):
                    raise ValueError("scale 必须为可用的正数")
                if key in ("scale_x", "scale_y") and (value < 0 or (value and not math.isfinite(1/value))):
                    raise ValueError(f"{key} 必须为可用的非负数")
                if key == "opacity" and not 0 <= value <= 1:
                    raise ValueError("opacity 需要在 0 到 1 之间")
                self.tracks[key].append((time, value))

    def _value(self, key, t):
        points = self.tracks[key]
        if not points:
            return self.DEFAULTS[key]
        i = bisect_right(points, t, key=lambda p: p[0])
        if not i:
            return points[0][1]
        if i == len(points):
            return points[-1][1]
        a, start = points[i-1]
        b, end = points[i]
        amount = self.ease((t-a)/(b-a))
        return (1-amount)*start + amount*end

    def apply(self, image, t):
        """Return a same-size RGBA image. Positive rotation is clockwise."""
        if image.mode != "RGBA":
            raise ValueError("motion 需要 RGBA 画面")
        t = _number(t, "局部输出秒")
        scale, x, y, rotation, opacity, sx, sy, rx, ry = (self._value(key, t) for key in self.DEFAULTS)
        result = image
        if rx or ry or sx != 1 or sy != 1:
            result = _project(image, self.anchor, (x, y), (scale*sx, scale*sy),
                              (rx, ry, rotation), self.perspective)
        elif scale != 1 or x or y or rotation:
            w, h = image.size
            ax, ay = self.anchor[0]*w, self.anchor[1]*h
            dx, dy = ax + x*w, ay + y*h
            angle = math.radians(rotation)
            # PIL takes an inverse transform from destination to source pixels.
            c, s = math.cos(angle)/scale, math.sin(angle)/scale
            matrix = (c, s, ax - c*dx - s*dy, -s, c, ay + s*dx - c*dy)
            if not all(map(math.isfinite, matrix)):
                raise ValueError("运动参数超出可用范围")
            result = image.transform(image.size, Image.Transform.AFFINE, matrix,
                                     Image.Resampling.BICUBIC, fillcolor=(0, 0, 0, 0))
        if opacity != 1:
            if result is image:
                result = image.copy()
            result.putalpha(result.getchannel("A").point(lambda a: round(a*opacity)))
        return result


class SpeedCurve:
    """Integral of piecewise-linear speed in output seconds; zero runs hold a frame."""

    def __init__(self, spec, source_seconds):
        self.length = _number(source_seconds, "素材时长")
        if self.length <= 0:
            raise ValueError("素材时长必须为正")
        if spec is None:
            spec = [{"time": 0, "speed": 1}, {"time": self.length, "speed": 1}]
        if not isinstance(spec, list) or len(spec) < 2:
            raise ValueError("speed_curve 至少需要两个控制点")
        self.times, self.speeds, self.distances = [], [], []
        consumed = 0.0
        for point in spec:
            _object(point, {"time", "speed"}, "变速点")
            time = _number(point.get("time"), "变速 time")
            speed = _number(point.get("speed"), "speed")
            if speed < 0:
                raise ValueError("speed 不可为负")
            if not self.times:
                if time != 0:
                    raise ValueError("变速曲线须从 0 秒开始")
            else:
                dt = time - self.times[-1]
                if dt <= 0:
                    raise ValueError("变速点时间须严格递增")
                consumed += dt * (self.speeds[-1] + speed) / 2
            self.times.append(time)
            self.speeds.append(speed)
            self.distances.append(consumed)
        if consumed <= 0 or abs(consumed - self.length) > 1e-6:
            raise ValueError(f"变速曲线消耗 {consumed:.9f}s，须等于素材区间 {self.length:.9f}s")
        self.duration = self.times[-1]

    def source_time(self, t):
        """Map local output seconds to a nondecreasing local source offset."""
        t = _number(t, "局部输出秒")
        if t <= 0:
            return 0.0
        if t >= self.duration:
            return self.length
        i = bisect_right(self.times, t) - 1
        dt = t - self.times[i]
        fraction = dt / (self.times[i+1] - self.times[i])
        a, b = self.speeds[i:i+2]
        return min(self.length, self.distances[i] + dt * (a + (b-a)*fraction/2))
