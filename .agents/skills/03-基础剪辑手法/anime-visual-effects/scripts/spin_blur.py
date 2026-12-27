"""One-sided angular motion trails in the current frame, without camera rotation."""
import math

import numpy as np
from PIL import Image

from effects import number


def _arc_sums(radius, phase, keep, rows, sweep, hi):
    """Integrate a plane over a variable arc via periodic angular prefix sums."""
    # Splat into adjacent rings. Normalize by the same sampled coverage below,
    # so an arc past the image edge neither wraps the image nor picks up black.
    cols = math.ceil(math.tau * hi)
    ring = radius.astype(np.intp)
    frac = radius - ring
    bins = ring * cols + (phase * cols).astype(np.intp) % cols
    count = rows * cols
    length = sweep * cols
    whole = length.astype(np.intp)
    tail = length - whole
    pad = int(whole.max()) + 2
    stride = cols + pad
    end = bins[keep] + ring[keep] * pad + pad
    start = end - whole - 1
    mix = frac[keep]

    def integrate(value):
        grid = np.bincount(bins, value * (1 - frac), minlength=count)
        grid += np.bincount(bins + cols, value * frac, minlength=count)
        prefix = np.pad(grid.reshape(rows, cols), ((0, 0), (pad, 0)), mode="wrap")
        np.cumsum(prefix, axis=1, out=prefix)
        p = prefix.ravel()

        def total(offset):
            left = start + offset
            return p[end + offset] - p[left] + tail * (p[left] - p[left - 1])

        return total(0) * (1 - mix) + total(stride) * mix

    return integrate


class SpinBlur:
    def __init__(self, params):
        cfg = dict(params)
        center = cfg.pop("center", [.5, .5])
        if not isinstance(center, list) or len(center) != 2:
            raise ValueError("center 需要两项归一化坐标")
        self.center = tuple(number(x, "center", 0, 1) for x in center)
        self.angle = number(cfg.pop("angle", 32), "angle", -180, 180)
        self.protect = number(cfg.pop("protect", .12), "protect", 0, 1)
        self.feather = number(cfg.pop("feather", .2), "feather", 0, 1)
        self.highlights = number(cfg.pop("highlights", .7), "highlights", 0, 1)
        if not self.angle:
            raise ValueError("angle 不能为零")
        if cfg:
            raise ValueError(f"不支持的参数 {sorted(cfg)}")

    def apply(self, image, amount):
        number(amount, "amount", 0, 1)
        if image.mode != "RGBA":
            raise ValueError("圆周拖影需要 RGBA 图像")
        if not amount:
            return image
        w, h = image.size
        x = np.arange(w, dtype=np.float32) - (w-1) * self.center[0]
        y = np.arange(h, dtype=np.float32) - (h-1) * self.center[1]
        radius = np.hypot(y[:, None], x)
        inner = min(w, h) * self.protect
        outer = int(radius.max()) + 1
        if inner >= outer:
            return image
        source = np.asarray(image)
        result = source.copy()
        power = 1 + 3 * self.highlights
        light = (np.arange(256, dtype=np.float64) / 255) ** power
        opaque = source[..., 3].min() == 255
        # Bound the angular tables, regardless of the frame size or trail length.
        block = min(192, max(8, 800_000 // math.ceil(math.tau * outer)))
        for lo in range(int(inner), outer, block):
            hi = min(lo + block, outer)
            iy, ix = np.nonzero((radius >= lo - 1) & (radius < hi + 1))
            r = radius[iy, ix]
            keep = (r >= lo) & (r < hi) & (r > inner)
            if not keep.any():
                continue
            phase = np.arctan2(y[iy], x[ix]) / math.copysign(math.tau, self.angle)
            phase %= 1
            u = np.minimum(1, (r[keep] - inner) / max(1e-6, self.feather * min(w, h)))
            sweep = u * u * (3 - 2*u) * (abs(self.angle) * amount / 360)
            integrate = _arc_sums(r.astype(np.float64) - (lo - 1), phase, keep,
                                  hi - lo + 3, sweep, hi)
            pixels = source[iy, ix]
            alpha = pixels[:, 3] / 255
            weight = integrate(alpha)
            # Crossfade subpixel arcs to the exact original (including thin lines).
            blend = np.minimum(1, r[keep] * math.tau * sweep)
            original = alpha[keep] * (1 - blend)
            scale = blend / (weight if opaque else integrate(1.))
            coverage = weight * scale + original
            out = np.empty((len(weight), 4), np.uint8)
            out[:, 3] = np.rint(255 * coverage).clip(0, 255)
            for ch in range(3):
                channel = light[pixels[:, ch]]
                energy = integrate(channel * alpha) * scale + channel[keep] * original
                value = np.clip(energy / np.maximum(coverage, 1.e-12), 0, 1)
                out[:, ch] = np.rint(255 * value ** (1 / power))
            result[iy[keep], ix[keep]] = out
        return Image.fromarray(result)
