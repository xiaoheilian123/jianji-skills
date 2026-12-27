"""Fixed-center portrait pullbacks. Sample at absolute output frames."""
from bisect import bisect_right
from dataclasses import dataclass
import math

from PIL import Image

from pullback import Pullback, number, zoom_blur


def _pair(xy):
    x, y = xy
    return number(x, "x", 0, 1), number(y, "y", 0, 1)


@dataclass(frozen=True)
class Trim:
    """All coordinates are fractions of the frame. Crop once, before camera movement."""
    scale: float = 1.
    eye: tuple = (.5, .5)
    target: tuple = (.5, .43)

    def offset(self):
        b = number(self.scale, "scale", 1, 8)
        return tuple(min(b-1, max(0., b*x-y)) for x, y in zip(_pair(self.eye), _pair(self.target)))

    def eye_at(self, zoom):
        return tuple(.5 + (self.scale*x-o-.5)*zoom for x, o in zip(self.eye, self.offset()))


@dataclass(frozen=True)
class Motion:
    """Log speed at the main frame, settling time in seconds, approach cap, extra lead."""
    speed: float = 1.62
    settle: float = .155
    cap: float = 3.08
    lead: float = 0.

    def __post_init__(self):
        number(self.cap, "cap", 0., 12.)
        number(self.speed, "speed", 0., self.cap)
        number(self.settle, "settle", .001, 3.)
        number(self.lead, "lead", 0., 2.)

    def at(self, elapsed, approach):
        # Integrate the clipped linear velocity backwards from rest.
        x = max(0., self.settle-elapsed)
        accel = self.speed/self.settle
        r = min(x, self.cap/accel) if accel else x
        log_z = .5*accel*r*r + (x-r)*self.cap
        v = accel*r
        if elapsed < 0 and self.lead:
            log_z += self.lead*(elapsed/approach)**2
            v -= 2*self.lead*elapsed/approach**2
        return math.exp(log_z), v


def _ease(x):
    x = min(1., max(0., x))
    return x*x*(3.-2.*x)


def _zoom(src, factor, dx, dy):
    w, h = src.size
    return src.transform(src.size, Image.Transform.AFFINE,
                         (1/factor, 0, dx*w/factor, 0, 1/factor, dy*h/factor),
                         Image.Resampling.BILINEAR)


def integrate(src, trim, z, distance):
    """Centered log shutter. Double the number of samples with each warp."""
    span = min(distance, 2*math.log(z))
    power = 0 if span < .001 else max(1, math.ceil(math.log2(1+span*.56*src.width/1.65)))
    lo = z*math.exp(-span/2) if power else z
    left, top = trim.offset()
    im = _zoom(src, trim.scale*lo, left*lo+.5*(lo-1), top*lo+.5*(lo-1))
    for j in range(power):
        u = math.exp(span*(1 << j)/((1 << power)-1))
        im = Image.blend(im, _zoom(im, u, .5*(u-1), .5*(u-1)), .5)
    return im


def lift_highlights(im, strength):
    """Lift and partially desaturate the photo composite before adding text or a cutout."""
    w = number(strength, "strength", 0., 1.)
    if not w:
        return im
    gray = im.convert("L").convert("RGB")
    lut = [round(min(v*(1-.156*w)+add*w, 255-drop*w))
           for add, drop in ((102, 5), (96, 9), (106, 2)) for v in range(256)]
    return Image.blend(im, gray, .67*w).point(lut)


class PortraitPullback:
    """Use [0, *peaks, stop]. Map overrides by zero-based incoming photo index."""
    NORMAL = (.18, .955)
    SHORT = (.315, .827)
    DENSE = (.085, .967)
    LAST = (.135, .89)

    def __init__(self, points, fps, *, trims=None, motions=None, windows=None,
                 shutter=.0208, limit=.068):
        timing = Pullback(points, fps, shutter=shutter, limit=limit)
        self.fps, self.stop = timing.fps, timing.points[-1]
        self.peaks = timing.points[1:-1]
        self.shutter, self.limit = shutter, limit
        n = len(self.peaks)
        self.trims = tuple(trims) if trims is not None else (Trim(),)*n
        if len(self.trims) != n or not all(isinstance(t, Trim) for t in self.trims):
            raise ValueError("每张图需要一个固定裁切")
        for t in self.trims:
            t.offset()
        self.motions = dict(motions or {})
        for k, motion in self.motions.items():
            number(k, "motion index", 0, n-1, True)
            if not isinstance(motion, Motion):
                raise ValueError("请使用 Motion 指定速度")
        self.windows = dict(windows or {})
        for k, (a, b) in self.windows.items():
            number(k, "incoming index", 1, n-1, True)
            if number(a, "start", 0, 1) >= number(b, "end", 0, 1):
                raise ValueError("交叠窗口须先入后出")

    def _layer(self, k, alpha, i):
        peak = self.peaks[k]
        dt = (i-peak)/self.fps
        approach = (peak-(self.peaks[k-1] if k else 0))/self.fps
        z, speed = self.motions.get(k, Motion()).at(dt, approach)
        return k, alpha, z, zoom_blur(speed, self.shutter, self.limit)

    def layers(self, i):
        number(i, "frame", 0, self.stop-1, True)
        j = bisect_right(self.peaks, i)
        if j == 0 or j == len(self.peaks):
            return [self._layer(max(0, j-1), 1., i)]
        t = (i-self.peaks[j-1])/(self.peaks[j]-self.peaks[j-1])
        a, b = self.windows.get(j, self.NORMAL)
        alpha = _ease((t-a)/(b-a))
        if alpha >= 1:
            return [self._layer(j, 1., i)]
        out = [self._layer(j-1, 1., i)]
        if alpha:
            out.append(self._layer(j, alpha, i))
        return out

    def render(self, i, photo, *, light=0.):
        result = None
        for k, alpha, z, d in self.layers(i):
            src = photo(k)
            if src.mode != "RGB" or (result is not None and src.size != result.size):
                raise ValueError("照片须为同尺寸 RGB")
            img = integrate(src, self.trims[k], z, d)
            result = img if result is None else Image.blend(result, img, alpha)
        return lift_highlights(result, light)
