"""Monochrome grain, moving emulsion scratches and low-amplitude lamp flicker."""
import math
from fractions import Fraction

import numpy as np
from PIL import Image

from effects import number


class Film:
    def __init__(self, params, fps):
        extra = params.keys() - {"grain", "scratches", "flicker", "seed"}
        if extra:
            raise ValueError(f"未知胶片参数 {sorted(extra)}")
        self.grain = number(params.get("grain", 0), "grain", 0, 32)
        self.scratches = number(params.get("scratches", 0), "scratches", 0, 12, True)
        self.flicker = number(params.get("flicker", 0), "flicker", 0, .2)
        self.seed = number(params.get("seed", 42), "seed", 0, 2**32-1, True)
        self.fps = number(float(fps) if isinstance(fps, Fraction) else fps, "fps", 1, 240)

    def _exposure(self, sec):
        # Separate streams keep the brightness curve stable when toggling scratches.
        p = 6 * sec
        tick = math.floor(p)
        a, b = (np.random.default_rng([self.seed, 1, i]).uniform(-1, 1)
                for i in (tick, tick+1))
        u = p - tick
        return self.flicker * (a + (b-a)*u*u*(3-2*u))

    def _lines(self, w, h, sec):
        line = np.zeros(w, np.float32)
        radius = max(1., min(w, h)/1000)
        for i in range(self.scratches):
            # Each line drifts for one half-second, then reappears elsewhere.
            p = 2 * sec + i / self.scratches
            tick = math.floor(p)
            phase = p - tick
            rng = np.random.default_rng([self.seed, 2, i, tick])
            x = rng.uniform(.025, .975)*(w-1) + math.sin(phase*math.tau)*radius
            strength = rng.uniform(16, 38) * (1 if rng.random() > .3 else -1)
            left, right = max(0, math.floor(x-radius)), min(w, math.ceil(x+radius)+1)
            weight = np.maximum(0, 1 - np.abs(np.arange(left, right) - x)/radius)
            line[left:right] += strength * weight * (.65 + .35*math.sin(phase*math.pi))
        return line

    def apply(self, image, amount, t):
        if not amount or not (self.grain or self.scratches or self.flicker):
            return image
        # A half-frame start must advance once per frame, even at n + 0.5.
        frame = math.floor(t * self.fps + 1e-9)
        sec = frame / self.fps
        gain = 1 + amount*self._exposure(sec) if self.flicker else 1
        w, h = image.size
        lines = self._lines(w, h, sec) if self.scratches else 0
        noise = np.random.default_rng([self.seed, 0, frame])
        out = np.array(image)
        # Limit temporary float planes to a strip, leaving alpha and hidden RGB intact.
        for top in range(0, h, 96):
            tile = out[top:top+96]
            delta = lines
            if self.grain:
                delta = noise.standard_normal(tile.shape[:2], dtype=np.float32)
                delta *= self.grain
                delta += lines
            rgb = tile[..., :3]
            lit = rgb.astype(np.float32)
            lit *= gain
            lit += np.expand_dims(amount*delta, -1)
            np.clip(lit, 0, 255, out=lit)
            np.copyto(rgb, np.rint(lit).astype(np.uint8), where=tile[..., 3:] > 0)
        return Image.fromarray(out)
