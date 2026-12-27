"""Frame-addressable wipes for two synchronized, full-canvas PIL inputs."""
import numpy as np
from PIL import Image

from effects import number
from light_close import Shutter, Starburst


class _Wipe:
    def __init__(self, size, frames, seed):
        if len(size) != 2 or any(type(v) is not int or v < 2 for v in size):
            raise ValueError("画幅宽高应为至少 2 的整数")
        self.size = tuple(size)
        self.last = number(frames, "frames", 3, 2**31-1, True) - 1
        self.seed = number(seed, "seed", 0, 2**32-1, True)

    def render(self, before, after, i):
        number(i, "i", 0, self.last, True)
        if (before.mode not in ("RGB", "RGBA") or before.mode != after.mode or
                before.size != self.size or after.size != self.size):
            raise ValueError("两镜需要同画幅、同模式的 RGB 或 RGBA 帧")
        if i == 0 or i == self.last:
            return (before if i == 0 else after).copy()
        return self._mix(before, after, i)


class FrostWipe(_Wipe):
    """An irregular diagonal snow front with a granular, fading rim."""

    def __init__(self, size, frames, *, seed=0, roughness=.16, ice=.86):
        super().__init__(size, frames, seed)
        self.ice = number(ice, "ice", 0, 1)
        amount = number(roughness, "roughness", 0, .4)
        w, h = self.size
        rng = np.random.default_rng(seed)
        # Reuse one field for the whole shot so the border never jitters back.
        field = np.zeros((h, w), np.float32)
        for count, gain in ((6, .5), (18, .25), (54, .15), (162, .1)):
            grid = rng.random((min(h, count), min(w, count)), dtype=np.float32)
            noise = Image.fromarray(grid).resize(self.size, Image.Resampling.BICUBIC)
            field += gain * (np.asarray(noise) * 2 - 1)
        field *= amount
        field += np.linspace(0, 1, h, dtype=np.float32)[:, None]
        field += np.linspace(.16, -.16, w, dtype=np.float32)
        field -= field.min()
        self.front = field / max(float(field.max()), 1e-6)
        self.grain = rng.integers(0, 256, (h, w), dtype=np.uint8)

    def _mix(self, before, after, i):
        travel = 1.24 * i / self.last - .02
        alpha = np.empty_like(self.grain)
        frost = np.empty_like(alpha)
        for top in range(0, self.size[1], 96):
            rows = slice(top, top + 96)
            d = travel - self.front[rows]
            alpha[rows] = np.rint(255 * np.clip(d / .012, 0, 1))
            grain = self.grain[rows] / np.float32(255)
            rim = np.clip(1 - d / .22, 0, 1)
            sparkle = np.where(grain > .96, 1., rim * (.3 + .7 * grain))
            frost[rows] = np.rint(self.ice * alpha[rows] * rim * sparkle)
        mode = "RGBa" if before.mode == "RGBA" else "RGB"
        base = Image.composite(after.convert(mode), before.convert(mode), Image.fromarray(alpha))
        white = Image.new(mode, self.size, (222, 239, 255, 255))
        return Image.composite(white, base, Image.fromarray(frost)).convert(before.mode)


class TearWipe(_Wipe):
    """Row displacement and a vertical light band on either side of a cut."""

    def __init__(self, size, frames, *, seed=0, shift=.045, width=.7, flash=1):
        super().__init__(size, frames, seed)
        self.shift = number(shift, "shift", 0, .25)
        self.width = number(width, "width", 0, 1)
        self.flash = number(flash, "flash", 0, 1)

    def _mix(self, before, after, i):
        peak = (self.last + 1) // 2
        strength = i / peak if i < peak else (self.last - i) / (self.last - peak)
        frame = before if i < peak else after
        w, h = self.size
        rng = np.random.default_rng([self.seed, i])
        delta = np.rint(rng.uniform(-1, 1, h) * self.shift * strength * w).astype(np.int32)
        pixels = np.asarray(frame)
        out = np.empty_like(pixels)
        mask = np.zeros((h, w), dtype=np.uint8)
        x = np.arange(w, dtype=np.int32)
        for top in range(0, h, 96):
            y = np.arange(top, min(h, top + 96))[:, None]
            source = x - delta[y]
            out[top:top + len(y)] = pixels[y, np.clip(source, 0, w-1)]
            if self.width and self.flash:
                distance = np.abs((source + .5) / w - .5)
                glow = np.clip((self.width * strength**3 / 2 - distance) / .06 + .5, 0, 1)
                mask[top:top + len(y)] = np.rint(255 * strength * self.flash * glow)
        result = Image.fromarray(out)
        result.paste("white", (0, 0, w, h), Image.fromarray(mask))
        return result


def close_light(size, frames, travel):
    """Return a local-frame renderer of a shrinking white rectangle on black."""
    number(frames, "frames", 3, 2**31-1, True)
    number(travel, "travel", 1, frames-2, True)
    shutters = [Shutter(dict(axis=axis, travel=travel, power=.4), size, 1, frames)
                for axis in ("x", "y")]
    light = Starburst(dict(peak=travel, pairs=0, streak=1.8), size, 1, frames)

    def render(i):
        number(i, "i", 0, frames-1, True)
        image = Image.new("RGBA", size, "white")
        for shutter in shutters:
            image.alpha_composite(shutter.render(i))
        if i >= travel:
            image.alpha_composite(light.render(i))
        return image

    return render
