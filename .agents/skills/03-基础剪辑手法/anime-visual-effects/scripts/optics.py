"""Zoom streaks, chromatic magnification and a polygonal aperture for RGBA layers."""
import math

import numpy as np
from PIL import Image

from effects import number


def _zoom(plane, center, scale):
    """Inverse sample about a pixel center. Extend edges only for outward reads."""
    h, w = plane.shape
    x, y = center
    px = py = 0
    if scale > 1:
        px = math.ceil((scale - 1) * w)
        py = math.ceil((scale - 1) * h)
        plane = np.pad(plane, ((py, py), (px, px)), "edge")
    matrix = scale, 0, px + x * (1 - scale), 0, scale, py + y * (1 - scale)
    return np.asarray(Image.fromarray(plane).transform(
        (w, h), Image.Transform.AFFINE, matrix, Image.Resampling.BILINEAR))


def _bytes(values):
    return np.rint(np.clip(values, 0, 255)).astype(np.uint8)


def _streak(source, center, distance, samples):
    # Process one float channel at a time, independent of the number of taps.
    def accumulate(plane):
        result = plane.copy()
        for step in range(1, samples):
            result += _zoom(plane, center, 1 - step * distance / (samples - 1))
        return result

    alpha = source[..., 3].astype(np.float32)
    weight = accumulate(alpha)
    out = np.empty_like(source)
    out[..., 3] = _bytes(weight / samples)
    np.maximum(weight, 1.e-6, out=weight)
    for ch in range(3):
        out[..., ch] = _bytes(accumulate(source[..., ch] * alpha) / weight)
    return out


def _split(source, center, distance):
    # Keep the unshifted silhouette. Missing color coverage falls back to the original.
    out = source.copy()
    alpha = source[..., 3].astype(np.float32)
    for ch, scale in ((0, 1-distance), (2, 1+distance)):
        shifted = _zoom(alpha, center, scale)
        color = source[..., ch]
        value = _zoom(color * alpha, center, scale)
        covered = np.maximum(shifted, alpha)
        value = value + color * (covered - shifted)
        out[..., ch] = np.where(alpha > 0, _bytes(value / np.maximum(covered, 1.e-6)), color)
    return out


def _aperture(radius, blades, rotation):
    """Regular polygon with a one-pixel ramp along each edge."""
    edge = math.ceil(radius)
    x = np.arange(-edge, edge+1, dtype=np.float32)
    mask = np.ones((len(x), len(x)), dtype=np.float32)
    bound = radius * math.cos(math.pi / blades) + .5
    for i in range(blades):
        angle = math.radians(rotation) + (i+.5) * math.tau / blades
        margin = bound - x * math.cos(angle) - x[:, None] * math.sin(angle)
        np.minimum(mask, margin, out=mask)
    np.maximum(mask, 0, out=mask)
    return mask / mask.sum()


def _bokeh(source, kernel, boost):
    """Overlap-save convolution. Discard the entire halo of every circular FFT."""
    from scipy.fft import irfft2, next_fast_len, rfft2

    h, w = source.shape[:2]
    edge = kernel.shape[0] // 2
    shape = tuple(next_fast_len(min(n, 512) + 2*edge) for n in (h, w))
    dy, dx = (n-2*edge for n in shape)
    padded = np.zeros(shape, dtype=np.float32)
    padded[:len(kernel), :len(kernel)] = kernel
    spectrum = rfft2(np.roll(padded, (-edge, -edge), axis=(0, 1)))

    def convolve(plane):
        return irfft2(rfft2(plane) * spectrum, s=shape)[edge:-edge, edge:-edge]

    out = np.empty_like(source)
    for top in range(0, h, dy):
        ys = np.clip(np.arange(shape[0]) + top - edge, 0, h-1)
        for left in range(0, w, dx):
            xs = np.clip(np.arange(shape[1]) + left - edge, 0, w-1)
            block = source[ys[:, None], xs]
            target = out[top:top+dy, left:left+dx]
            visible = np.s_[:target.shape[0], :target.shape[1]]
            alpha = block[..., 3].astype(np.float32) / 255
            target[..., 3] = _bytes(255 * convolve(alpha)[visible])
            # Emphasize highlights in the color integral, never in alpha coverage.
            if boost:
                peak = np.max(block[..., :3], axis=2).astype(np.float32) / 255
                alpha *= 1 + 8 * boost * peak**6
            weight = np.maximum(convolve(alpha)[visible], 1.e-6)
            for ch in range(3):
                values = convolve(block[..., ch] * alpha)[visible]
                target[..., ch] = _bytes(values / weight)
    return out


def focus_yuv(planes, amount, *, radius=.03, blades=7, rotation=0,
              boost=2, glow=.18, veil=0):
    """BT.709 8-bit limited YUV420, prefilter bright energy before area reduction.

    amount drives focus only. veil is the independent screen exposure at this frame.
    """
    import cv2 as cv

    amount = number(amount, "amount", 0, 1)
    radius = number(radius, "radius", 0, .15)
    blades = number(blades, "blades", 3, 12, True)
    rotation = number(rotation, "rotation", -360, 360)
    boost = number(boost, "boost", 0, 8)
    glow = number(glow, "glow", 0, 1)
    veil = number(veil, "veil", 0, 1)
    y, u, v = planes
    if any(not isinstance(p, np.ndarray) or p.ndim != 2 or p.dtype != np.uint8
           for p in planes):
        raise ValueError("需要三个 uint8 的 Y、U、V 平面")
    h, w = y.shape
    if min(h, w) < 8 or h % 2 or w % 2 or u.shape != (h//2, w//2) or u.shape != v.shape:
        raise ValueError("需要偶数宽高的 420 画面")
    r = min(w, h) * radius * amount
    if r > .5:
        step = min(6, max(1, int(r / 6)))
        size = (w//step, h//step)
        kernel = _aperture(r / step, blades, rotation)

        def reduce(p):
            return cv.resize(p, size, interpolation=cv.INTER_AREA)

        def convolve(p):
            return cv.filter2D(p, -1, kernel, borderType=cv.BORDER_REPLICATE)

        # A single lamp smaller than the working grid must still influence the
        # aperture. Integrate weight and weighted light separately before resize.
        x = np.arange(256, dtype=np.float32)
        weights = 1 + 76 * boost * amount * np.clip((x-60)/175, 0, 1)**6
        full_weight = cv.LUT(y, weights)
        field = reduce(full_weight)
        den = np.maximum(convolve(field), 1.)
        base = convolve(reduce(cv.LUT(y, weights*x))) / den
        if glow:
            halo = cv.GaussianBlur(np.maximum(base-reduce(y), 0), (0, 0),
                                   max(.6, r/step*.6))
            base += glow * amount * halo * (235-base) / 219

        def restore(plane, small, hi):
            result = cv.resize(_bytes(np.clip(small, 16, hi)),
                               plane.shape[::-1], interpolation=cv.INTER_LINEAR)
            mix = min(1., (r-.5) / 1.5)
            return result if mix == 1 else cv.addWeighted(result, mix, plane, 1-mix, 0)

        y = restore(y, base, 235)
        # Chroma is sampled at half resolution. Associate chroma with the same
        # highlight mask when reprojecting into the reduced aperture grid.
        uv_weight = cv.resize(full_weight, u.shape[::-1],
                              interpolation=cv.INTER_AREA)
        uv_den = np.maximum(convolve(reduce(uv_weight)), 1.)
        u, v = (restore(c, 128 + convolve(reduce((c.astype(np.float32)-128)*uv_weight))
                        / uv_den, 240) for c in (u, v))
    if veil:
        x = np.arange(256, dtype=np.float32)
        yt = _bytes(np.clip(x+(235-x)*veil, 16, 235))
        ct = _bytes(np.clip(128+(x-128)*(1-veil), 16, 240))
        return cv.LUT(y, yt), cv.LUT(u, ct), cv.LUT(v, ct)
    return y, u, v


class Optical:
    def __init__(self, kind, params):
        self.kind = kind
        cfg = dict(params)
        if kind in ("radial_blur", "radial_split"):
            center = cfg.pop("center", [.5, .5])
            if not isinstance(center, list) or len(center) != 2:
                raise ValueError("center 需要两项归一化坐标")
            self.center = tuple(number(x, "center", 0, 1) for x in center)
            if kind == "radial_blur":
                self.distance = number(cfg.pop("distance", .08), "distance", 0, .5)
                self.samples = number(cfg.pop("samples", 9), "samples", 2, 24, True)
            else:
                self.distance = number(cfg.pop("distance", .012), "distance", -.2, .2)
            if not self.distance:
                raise ValueError("distance 不能为零")
        elif kind == "bokeh":
            self.radius = number(cfg.pop("radius", .025), "radius", 0, .15)
            if not self.radius:
                raise ValueError("radius 须大于零")
            self.blades = number(cfg.pop("blades", 6), "blades", 3, 12, True)
            self.rotation = number(cfg.pop("rotation", 0), "rotation", -360, 360)
            self.boost = number(cfg.pop("boost", 2), "boost", 0, 8)
        else:
            raise ValueError(f"未知光学效果 {kind}")
        if cfg:
            raise ValueError(f"不支持的参数 {sorted(cfg)}")

    def apply(self, image, amount):
        if not amount:
            return image
        source = np.asarray(image)
        if self.kind == "bokeh":
            radius = min(image.size) * self.radius * amount
            if radius <= .5:
                return image
            kernel = _aperture(radius, self.blades, self.rotation)
            result = _bokeh(source, kernel, self.boost)
        else:
            center = tuple(.5 + (n-1)*x for n, x in zip(image.size, self.center))
            distance = self.distance * amount
            if self.kind == "radial_blur":
                result = _streak(source, center, distance, self.samples)
            else:
                result = _split(source, center, distance)
        return Image.fromarray(result)
