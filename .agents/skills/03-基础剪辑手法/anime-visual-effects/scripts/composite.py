"""Screen-space masks, layer blending and transitions for RGBA edit frames."""
from bisect import bisect_right
from functools import lru_cache
import math
import re
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter


MODES = frozenset({"normal", "screen", "multiply", "add"})
TRANSITIONS = frozenset({"dissolve", "fade_black", "fade_white", "wipe_left", "wipe_right"})


def _number(value, name, upper=1):
    if type(value) not in (float, int) or not 0 <= value <= upper:
        raise ValueError(f"{name} 需要 0 到 {upper} 之间的数值")
    return float(value)


def _pair(value, name):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{name} 需要两个归一化坐标")
    return tuple(_number(x, name) for x in value)


def _degrees(value, name="扇区角度"):
    if type(value) not in (int, float) or not -sys.float_info.max <= value <= sys.float_info.max:
        raise ValueError(f"{name}需要有限数值")
    return float(value)


def band_at(keys, time):
    """Sample checked band keys in local seconds, preserving signed multi-turn angles."""
    t = _number(time, "mask.time", sys.float_info.max)
    i = bisect_right(keys, t, key=lambda k: k["time"])
    if i == len(keys):
        return keys[-1]["angle"], keys[-1]["width"]
    a, b = keys[i-1], keys[i]
    f = (t - a["time"]) / (b["time"] - a["time"])
    return tuple((1-f)*a[k] + f*b[k] for k in ("angle", "width"))


def _band_keys(keys, duration):
    if not isinstance(keys, list) or not keys:
        raise ValueError("光带需要非空 keyframes 数组")
    checked = []
    for key in keys:
        if not isinstance(key, dict) or key.keys() != {"time", "angle", "width"}:
            raise ValueError("光带关键帧需要 time、angle 和 width")
        t = _number(key["time"], "mask.time", duration + 1e-9)
        if (not checked and t != 0) or (checked and t <= checked[-1]["time"]):
            raise ValueError("光带关键帧时间须从零开始严格递增")
        width = _number(key["width"], "mask.width")
        if not width:
            raise ValueError("光带宽度须大于零")
        checked.append(dict(time=t, angle=_degrees(key["angle"], "光带角度"), width=width))
    return checked


def _edge_color(edge, name, default="#FFFFFF"):
    color = edge.get("color", default)
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        raise ValueError(f"{name}.color 需要 #RRGGBB")
    return color


def _inner_stroke(edge, duration):
    if not isinstance(edge, dict) or edge.keys() - {"width", "color", "opacity", "duration"}:
        raise ValueError("inner_stroke 只支持 width、color、opacity 和 duration")
    width = _number(edge.get("width", .002), "inner_stroke.width")
    opacity = _number(edge.get("opacity", .7), "inner_stroke.opacity")
    fade = _number(edge.get("duration", min(.1, duration)), "inner_stroke.duration", duration + 1e-9)
    if not width or not fade:
        raise ValueError("内描边宽度和时长须大于零")
    return width, _edge_color(edge, "inner_stroke"), opacity, fade


def _outer_stroke(edge):
    if not isinstance(edge, dict) or edge.keys() - {"width", "color", "opacity", "feather"}:
        raise ValueError("outer_stroke 只支持 width、color、opacity 和 feather")
    width = _number(edge.get("width", .002), "outer_stroke.width")
    if not width:
        raise ValueError("外描边宽度须大于零")
    opacity = _number(edge.get("opacity", 1), "outer_stroke.opacity")
    feather = _number(edge.get("feather", 0), "outer_stroke.feather")
    return width, _edge_color(edge, "outer_stroke", "#000000"), opacity, feather


def _band_edge(edge):
    if not isinstance(edge, dict) or edge.keys() - {"width", "glow", "strength", "color"}:
        raise ValueError("光带 edge 只支持 width、glow、strength 和 color")
    color = _edge_color(edge, "edge")
    width = _number(edge.get("width", 2), "edge.width", sys.float_info.max)
    if not width:
        raise ValueError("描边宽度须大于零")
    glow = _number(edge.get("glow", 7), "edge.glow", sys.float_info.max)
    strength = _number(edge.get("strength", .7), "edge.strength")
    return width, glow, strength, color


@lru_cache(maxsize=1)
def _phase(size, center, start, direction, period, radius, offset):
    """Cache one polar grid, not one per shot. Match Motion's pixel-space pivot."""
    import numpy as np
    w, h = size
    x = np.arange(w, dtype=np.float32)[None, :] + .5 - center[0] * w
    y = np.arange(h, dtype=np.float32)[:, None] + .5 - center[1] * h
    phase = np.degrees(np.arctan2(y, x))
    phase -= start % period
    if radius and offset:
        inner = x*x + y*y < (radius * min(size)) ** 2
        np.subtract(phase, offset % period, out=phase, where=inner)
    phase *= direction
    phase %= period
    return phase


def _frame(image, opaque=False):
    if not isinstance(image, Image.Image) or image.mode != "RGBA" or min(image.size) < 1:
        raise ValueError("需要非空 RGBA 画面")
    if opaque and image.getchannel("A").getextrema()[0] != 255:
        raise ValueError("底图与转场画面须先合成为不透明 RGBA")


def _same_size(a, b, opaque):
    _frame(a, True)
    _frame(b, opaque)
    if a.size != b.size:
        raise ValueError("画幅不一致")


class Mask:
    """Multiply a screen-space matte into the incoming alpha after motion."""

    def __init__(self, spec, duration):
        self.duration = _number(duration, "duration", sys.float_info.max)
        if not self.duration:
            raise ValueError("duration 须大于零")
        self.kind = None
        self._cache = None
        self.window = None
        if spec is None:
            return
        if not isinstance(spec, dict):
            raise ValueError("mask 需要对象")
        self.kind = spec.get("type")
        allowed = {"type", "feather", "invert", "window"}
        if "window" in spec:
            window = spec["window"]
            if (not isinstance(window, dict) or window.get("type") not in
                    ("linear", "rectangle", "ellipse", "polygon") or
                    window.keys() - {"type", "center", "size", "direction", "points", "invert", "feather"}):
                raise ValueError("window 只接受一个静态几何窗口")
            self.window = Mask(window, duration)
        self.feather = _number(spec.get("feather", 0), "feather")
        self.invert = spec.get("invert", False)
        if type(self.invert) is not bool:
            raise ValueError("invert 需要布尔值")
        if self.kind == "polygon":
            allowed.add("points")
            points = spec.get("points")
            if not isinstance(points, list) or len(points) < 3:
                raise ValueError("polygon 需要至少三个顶点")
            self.points = [_pair(p, "points") for p in points]
            area = math.fsum(x * v - y * u for (x, y), (u, v)
                             in zip(self.points, self.points[1:] + self.points[:1]))
            if not area:
                raise ValueError("polygon 面积须大于零")
        elif self.kind == "panel":
            allowed.update(("mode", "keyframes", "outer_stroke"))
            self.panel_mode = spec.get("mode", "crop")
            if self.panel_mode not in ("crop", "cover"):
                raise ValueError("panel.mode 需要 crop 或 cover")
            if self.panel_mode == "cover" and (self.invert or self.feather):
                raise ValueError("cover 窗不支持反选或蒙版羽化，可用外框羽化")
            self._panel_keys(spec.get("keyframes"))
        elif self.kind == "quad":
            from quad import Quad
            allowed.add("keyframes")
            self.quad = Quad(spec.get("keyframes"), self.duration)
        elif self.kind == "band":
            allowed.update(("center", "keyframes", "edge"))
            self.pivot = _pair(spec.get("center", [.5, .5]), "center")
            self.keys = _band_keys(spec.get("keyframes"), self.duration)
            self.edge = _band_edge(spec["edge"]) if "edge" in spec else None
        elif self.kind == "sector":
            allowed.update(("center", "sectors", "radius", "offset", "keyframes"))
            self.pivot = _pair(spec.get("center", [.5, .5]), "center")
            self.radius = _number(spec.get("radius", 0), "radius")
            self.offset = _degrees(spec.get("offset", 0))
            count = spec.get("sectors", 1)
            if type(count) is not int or count not in (1, 2):
                raise ValueError("sectors 需要 1 或 2")
            self.period = 360 / count
            self._angles(spec.get("keyframes"))
        elif self.kind in ("rectangle", "ellipse", "linear"):
            allowed.update(("center", "keyframes"))
            self.times = [0.0]
            self.centers = [_pair(spec.get("center", [0.5, 0.5]), "center")]
            if "keyframes" in spec:
                self._keyframes(spec["keyframes"])
            if self.kind == "linear":
                allowed.add("direction")
                self.direction = spec.get("direction", "right")
                if self.direction not in ("left", "right", "up", "down"):
                    raise ValueError("未知的 linear 方向")
            else:
                allowed.add("size")
                self.size = _pair(spec.get("size", [1, 1]), "size")
                if min(self.size) <= 0:
                    raise ValueError("size 的宽高须大于零")
        else:
            raise ValueError("未知的 mask.type")
        self.exclude = []
        self.inner_stroke = None
        self.outer_stroke = None
        if self.kind == "panel" and "outer_stroke" in spec:
            self.outer_stroke = _outer_stroke(spec["outer_stroke"])
        regions = ("rectangle", "ellipse", "polygon")
        if self.kind in regions and "keyframes" not in spec:
            allowed.update(("exclude", "inner_stroke", "outer_stroke"))
            if "exclude" in spec:
                holes = spec["exclude"]
                if not isinstance(holes, list) or not holes:
                    raise ValueError("mask.exclude 需要非空数组")
                for hole in holes:
                    if (not isinstance(hole, dict) or hole.get("type") not in regions or
                            hole.keys() - {"type", "center", "size", "points", "invert"}):
                        raise ValueError("exclude 仅支持静态矩形、椭圆、多边形及其反选")
                    self.exclude.append(Mask(hole, self.duration))
            if "inner_stroke" in spec:
                self.inner_stroke = _inner_stroke(spec["inner_stroke"], self.duration)
            if "outer_stroke" in spec:
                self.outer_stroke = _outer_stroke(spec["outer_stroke"])
        if extra := spec.keys() - allowed:
            raise ValueError(f"不支持的蒙版参数 {extra}")

    def _band(self, image, t):
        """Measure perpendicular distances in pixels without rotating the source."""
        import numpy as np

        w, h = image.size
        angle, width = band_at(self.keys, t)
        theta = math.radians(angle % 360)
        x = np.arange(w, dtype=np.float32)[None, :] + .5 - self.pivot[0] * w
        y = np.arange(h, dtype=np.float32)[:, None] + .5 - self.pivot[1] * h
        distance = y * math.cos(theta) - x * math.sin(theta)
        np.abs(distance, out=distance)
        pixels = width * min(w, h)
        distance -= pixels / 2

        def matte(amount):
            return Image.fromarray(np.rint(255 * amount).astype("uint8"))

        # A one-pixel ramp keeps the two long edges smooth at oblique angles.
        fill = matte(np.clip(.5 - distance, 0, min(1, pixels)))
        if self.feather:
            fill = fill.filter(ImageFilter.GaussianBlur(self.feather * min(w, h)))
        result = image.copy()
        result.putalpha(ImageChops.invert(fill) if self.invert else fill)
        if self.edge:
            stroke, glow, strength, color = self.edge
            np.abs(distance, out=distance)
            # Only distances to the parallel lines matter, even at the frame border.
            line = np.clip(.5 + min(stroke / 2, w + h) - distance, 0, min(1, stroke))
            if glow and strength:
                falloff = distance / min(max(glow, 1e-6), 1e12)
                halo = strength * np.exp(-.5 * falloff * falloff)
                line += (1 - line) * halo
            overlay = Image.new("RGBA", image.size, color)
            overlay.putalpha(matte(line))
            result = Image.alpha_composite(result, overlay)
        # Apply the input alpha once to the union so strokes cannot fill cutouts.
        result.putalpha(ImageChops.multiply(image.getchannel("A"), result.getchannel("A")))
        return result

    def _angles(self, keys):
        if not isinstance(keys, list) or len(keys) < 2:
            raise ValueError("扇区至少需要两个关键帧")
        self.times, angles = [], []
        for key in keys:
            if not isinstance(key, dict) or key.keys() != {"time", "angle"}:
                raise ValueError("扇区关键帧需要 time 和 angle")
            t = _number(key["time"], "mask.time", self.duration + 1e-9)
            if (not self.times and t != 0) or (self.times and t <= self.times[-1]):
                raise ValueError("扇区关键帧时间须从零开始严格递增")
            self.times.append(t)
            angles.append(_degrees(key["angle"]))
        self.start = angles[0]
        self.direction = 1 if angles[-1] > self.start else -1
        self.sweeps = [(a - self.start) * self.direction for a in angles]
        if (not 0 < self.sweeps[-1] <= self.period + 1e-9 or
                any(a > b for a, b in zip(self.sweeps, self.sweeps[1:]))):
            raise ValueError(f"扇区须单向转动，扫角大于零且不超过 {self.period:g} 度")

    def _sweep(self, t):
        i = bisect_right(self.times, t)
        if i == len(self.times):
            return self.sweeps[-1]
        f = (t - self.times[i-1]) / (self.times[i] - self.times[i-1])
        return self.sweeps[i-1] + f * (self.sweeps[i] - self.sweeps[i-1])

    def _keyframes(self, keys):
        if not isinstance(keys, list) or not keys:
            raise ValueError("mask.keyframes 需要非空数组")
        for i, key in enumerate(keys):
            if not isinstance(key, dict) or key.keys() != {"time", "center"}:
                raise ValueError("蒙版关键帧需要 time 和 center")
            t = _number(key["time"], "mask.time", self.duration)
            center = _pair(key["center"], "center")
            if i == 0 and t == 0:
                self.centers[0] = center
            elif t > self.times[-1]:
                self.times.append(t)
                self.centers.append(center)
            else:
                raise ValueError("蒙版关键帧时间须严格递增")

    def _panel_keys(self, keys):
        if not isinstance(keys, list) or not keys:
            raise ValueError("panel 需要非空 keyframes 数组")
        self.times, self.centers = [], []
        for key in keys:
            if not isinstance(key, dict) or key.keys() != {"time", "center", "size"}:
                raise ValueError("panel 关键帧需要 time、center 和 size")
            t = _number(key["time"], "mask.time", self.duration + 1e-9)
            if (not self.times and t != 0) or (self.times and t <= self.times[-1]):
                raise ValueError("panel 关键帧须从零开始严格递增")
            size = _pair(key["size"], "size")
            if min(size) <= 0:
                raise ValueError("panel 宽高须大于零")
            self.times.append(t)
            self.centers.append(_pair(key["center"], "center") + size)

    def _panel(self, image, t):
        """Use the same integer edges for resizing, clipping and the outside rim."""
        x, y, sx, sy = self._center(t)
        w, h = image.size
        # A one-pixel window centered at 1 must retain its last in-frame pixel.
        left = min(w-1, math.floor((x-sx/2)*w+.5))
        top = min(h-1, math.floor((y-sy/2)*h+.5))
        right = max(left+1, math.floor((x+sx/2)*w+.5))
        bottom = max(top+1, math.floor((y+sy/2)*h+.5))
        box = left, top, right, bottom
        if self.panel_mode == "cover" and box != (0, 0, w, h):
            from PIL import ImageOps
            tile = ImageOps.fit(image, (right-left, bottom-top), Image.Resampling.LANCZOS)
            image = Image.new("RGBA", image.size)
            image.paste(tile, (left, top))
        return image, box

    def _center(self, t):
        i = bisect_right(self.times, t)
        if i == len(self.times):
            return self.centers[-1]
        f = (t - self.times[i-1]) / (self.times[i] - self.times[i-1])
        return tuple(a + f * (b-a) for a, b in zip(self.centers[i-1], self.centers[i]))

    def _matte(self, size, position):
        w, h = size
        matte = Image.new("L", size, 0)
        if self.kind == "polygon":
            xy = [(round(x * (w - 1)), round(y * (h - 1))) for x, y in self.points]
            ImageDraw.Draw(matte).polygon(xy, fill=255)
        elif self.kind == "panel":
            matte.paste(255, position)
        elif self.kind == "sector":
            if position >= self.period - 1e-9:
                matte.paste(255, (0, 0, w, h))
            elif position > 0:
                phase = _phase(size, self.pivot, self.start, self.direction,
                               self.period, self.radius, self.offset)
                matte = Image.fromarray(phase < position).convert("L")
        elif self.kind == "linear":
            x, y = round(position[0]*w), round(position[1]*h)
            boxes = {"right": (0, 0, x, h), "left": (x, 0, w, h),
                     "down": (0, 0, w, y), "up": (0, y, w, h)}
            matte.paste(255, boxes[self.direction])
        else:
            x, y = position
            dx, dy = self.size[0]/2, self.size[1]/2
            l, r = round((x-dx)*w), round((x+dx)*w)
            top, bottom = round((y-dy)*h), round((y+dy)*h)
            if self.kind == "rectangle":
                matte.paste(255, (l, top, r, bottom))
            elif r > l and bottom > top:
                ImageDraw.Draw(matte).ellipse((l, top, r-1, bottom-1), fill=255)
        # Each hole is binary. Subtracting them in turn removes their union.
        if self.exclude:
            if self.invert:
                matte = ImageChops.invert(matte)
            for hole in self.exclude:
                center = None if hole.kind == "polygon" else hole.centers[0]
                matte = ImageChops.subtract(matte, hole._matte(size, center))

        # Keep the original feather-then-invert rounding for masks without holes.
        invert_last = self.invert and not self.exclude
        if self.inner_stroke or self.outer_stroke:
            solid = ImageChops.invert(matte) if invert_last else matte
        if self.outer_stroke:
            self._solid = solid
            self._outer_cache = None
        if self.inner_stroke:
            from scipy.ndimage import minimum_filter

            radius = max(1, round(self.inner_stroke[0] * min(size)))
            # Replicate frame borders so touching the canvas creates no outline.
            core = minimum_filter(solid, size=2 * radius + 1, mode="nearest")
            self._rim = ImageChops.subtract(solid, Image.fromarray(core))
        if self.feather:
            matte = matte.filter(ImageFilter.GaussianBlur(self.feather * min(size)))
        return ImageChops.invert(matte) if invert_last else matte

    def _outside(self, source_alpha):
        """Grow only visible alpha. The frame never samples RGB outside the crop."""
        from scipy.ndimage import maximum_filter

        opaque = source_alpha.getextrema()[0] == 255
        if opaque and self._outer_cache is not None:
            return self._outer_cache
        width, color, opacity, feather = self.outer_stroke
        size = source_alpha.size
        radius = max(1, round(width * min(size)))
        visible = self._solid if opaque else ImageChops.multiply(self._solid, source_alpha)
        expanded = Image.fromarray(maximum_filter(visible, size=2 * radius + 1, mode="nearest"))
        if feather:
            expanded = expanded.filter(ImageFilter.GaussianBlur(feather * min(size)))
        rim = ImageChops.subtract(expanded, self._solid)
        frame = Image.new("RGBA", size, color)
        frame.putalpha(rim if opacity == 1 else rim.point(lambda a: round(a * opacity)))
        if opaque:
            self._outer_cache = frame
        return frame

    def apply(self, image, t):
        result = self._apply(image, t)
        return self.window.apply(result, t) if self.window else result

    def _apply(self, image, t):
        _frame(image)
        t = _number(t, "mask.time", self.duration)
        if self.kind is None:
            return image
        if self.kind == "band":
            return self._band(image, t)
        if self.kind == "quad":
            from quad import coverage
            w, h = image.size
            points = [(x*w, y*h) for x,y in self.quad.at(t)]
            matte = coverage(image.size, [(255, points)], self.feather)
            if self.invert:
                matte = ImageChops.invert(matte)
            result = image.copy()
            result.putalpha(ImageChops.multiply(image.getchannel("A"), matte))
            return result
        if self.kind == "panel":
            image, position = self._panel(image, t)
        elif self.kind == "sector":
            position = self._sweep(t)
        else:
            position = None if self.kind == "polygon" else self._center(t)
        key = image.size, position
        if self._cache != key:
            self._alpha = self._matte(*key)
            self._cache = key
        result = image.copy()
        source_alpha = image.getchannel("A")
        alpha = ImageChops.multiply(source_alpha, self._alpha)
        if self.inner_stroke:
            _, color, opacity, fade = self.inner_stroke
            if t < fade and opacity:
                level = round(255 * opacity * (1 - t / fade))
                visible = alpha.point([0] + [level] * 255)
                result.paste(color, (0, 0), ImageChops.darker(self._rim, visible))
        result.putalpha(alpha)
        if self.outer_stroke and self.outer_stroke[2]:
            result = Image.alpha_composite(self._outside(source_alpha), result)
        return result


def blend(base, layer, mode):
    """Blend straight RGB first, then apply the layer's alpha exactly once."""
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError("未知的混合模式")
    _same_size(base, layer, False)
    if mode == "normal":
        return Image.alpha_composite(base, layer)
    op = {"screen": ImageChops.screen, "multiply": ImageChops.multiply, "add": ImageChops.add}
    mixed = op[mode](base, layer)
    mixed.putalpha(255)
    return Image.composite(mixed, base, layer.getchannel("A"))


def transition(a, b, kind, progress):
    """Both clips must be flattened. Wipe direction describes edge motion."""
    if not isinstance(kind, str) or kind not in TRANSITIONS:
        raise ValueError("未知的转场")
    _same_size(a, b, True)
    p = _number(progress, "progress")
    if kind == "dissolve":
        return Image.blend(a, b, p)
    if kind in ("fade_black", "fade_white"):
        mid = Image.new("RGBA", a.size, "black" if kind == "fade_black" else "white")
        return Image.blend(a, mid, p*2) if p < 0.5 else Image.blend(mid, b, p*2-1)
    w, h = a.size
    n = round(w*p)
    box = (w-n, 0, w, h) if kind == "wipe_left" else (0, 0, n, h)
    result = a.copy()
    result.paste(b.crop(box), box)
    return result
