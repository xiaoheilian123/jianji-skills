"""Cue/word animation on the locked output timeline. SRT timings stay unchanged."""
from functools import lru_cache
import math
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFilter

# -I excludes local modules. Share the same easing functions as picture motion.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-motion-design") / "scripts"))
from motion import _ease, _number, _object


class Glitch:
    """Reveal a group from the left, disturbing only the advancing edge."""

    def __init__(self, spec):
        _object(spec, {"shift", "band", "rgb", "seed"}, "animation.in.glitch")

        def integer(key, default, low, high):
            value = spec.get(key, default)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"glitch.{key} must be an integer in [{low}, {high}]")
            return value

        self.shift = integer("shift", 8, 0, 256)
        self.band = integer("band", 2, 1, 64)
        self.rgb = integer("rgb", 2, 0, 32)
        self.seed = integer("seed", 0, 0, 2**32-1)
        self.pad = self.shift + self.rgb

    def apply(self, sprite, i, progress):
        import numpy as np

        rng = np.random.default_rng((self.seed, i))
        source = np.asarray(sprite)
        result = np.empty_like(source)
        width, height = sprite.size
        x = np.arange(width)
        span = width - 2*self.pad
        ramp = max(1, min(height, span*.5))
        # Disturbance is zero behind the front. The untouched left stays readable.
        front = progress * (span+ramp)
        noise = np.clip(1 + (x-self.pad+.5-front)/ramp, 0, 1)
        split = np.rint(self.rgb*noise).astype(int)
        for row in range(0, height, self.band):
            block = source[row:row+self.band]
            out = result[row:row+self.band]
            shift = rng.integers(-self.shift, self.shift+1)
            column = x - np.rint(shift*noise).astype(int)
            out[:] = block[:, column.clip(0, width-1)]
            if self.rgb:
                out[:, :, 0] = block[:, (column-split).clip(0, width-1), 0]
                out[:, :, 2] = block[:, (column+split).clip(0, width-1), 2]
                # Preserve premultiplied color at both transparent fringes.
                out[:, :, 3] = out.max(axis=2)
            out[rng.random(out.shape[:2]) < noise] = 0
        return Image.frombytes("RGBa", sprite.size, result.tobytes())


class TitleAnimation:
    """Each endpoint is relative to the word's static center and appearance."""

    def __init__(self, spec, fps, frames, xy, style, box, size, *, glyph=None):
        _object(spec, {"in", "out"}, "animation")
        self.frames = frames
        self.xy = xy
        self.style = style
        self.box = box
        self.glyph = glyph
        self.phases = {}
        self.glitch = None
        for side, phase in spec.items():
            allowed = {"duration", "x", "y", "scale", "opacity", "blur", "easing"}
            if side == "in":
                allowed.add("glitch")
            _object(phase, allowed, f"animation.{side}")
            pad = 0
            if "glitch" in phase:
                self.glitch = Glitch(phase["glitch"])
                pad = self.glitch.pad
            n = round(_number(phase.get("duration"), "duration") * fps)
            x = _number(phase.get("x", 0), "x")
            y = _number(phase.get("y", 0), "y")
            scale = _number(phase.get("scale", 1), "scale")
            opacity = _number(phase.get("opacity", 0), "opacity")
            blur = _number(phase.get("blur", 0), "blur")
            if n < 1 or scale <= 0 or not 0 <= opacity <= 1 or not 0 <= blur <= 64:
                raise ValueError(f"Invalid animation.{side} duration, scale, opacity or blur")
            ease = _ease(phase.get("easing", "ease_in_out"))
            self.phases[side] = (n, ease, x, y, scale, opacity, blur)
            # All allowed easing curves have values in [0, 1]. Bounding the two
            # endpoints therefore also bounds the intermediate position and blur.
            l, t, r, b = self._bounds(x, y, scale, blur)
            if (l < pad or t < 0 or r+pad > size[0] or b > size[1]
                    or box[0] < pad or box[2]+pad > size[0]):
                raise ValueError(f"Animated text exceeds canvas: {style['text']}")
        if sum(phase[0] for phase in self.phases.values()) >= frames:
            raise ValueError("Animation must leave at least one fully readable frame")

    def _bounds(self, x, y, scale, blur):
        cx, cy = self.xy
        l, t, r, b = self.box
        return (math.floor(cx + x + (l-cx)*scale - 3*blur),
                math.floor(cy + y + (t-cy)*scale - 3*blur),
                math.ceil(cx + x + (r-cx)*scale + 3*blur),
                math.ceil(cy + y + (b-cy)*scale + 3*blur))

    def state(self, i):
        """Sample frame centers. A static hold uses the original text renderer."""
        for side, (n, ease, x, y, scale, opacity, blur) in self.phases.items():
            if side == "in" and i < n:
                k = 1 - ease((i + 0.5) / n)
            elif side == "out" and i >= self.frames - n:
                k = ease((i + 0.5 - self.frames + n) / n)
            else:
                continue
            state = (x*k, y*k, 1-k + k*scale, 1-k + k*opacity, blur*k)
            if self.glitch and side == "in":
                return (*state, i, 1-k)
            return state
        return None

    @lru_cache(maxsize=8)
    def _glyph(self):
        l, t, r, b = self.box
        tile = Image.new("RGBA", (math.ceil(r) - math.floor(l) + 4, math.ceil(b) - math.floor(t) + 4))
        origin = self.xy[0] - math.floor(l) + 2, self.xy[1] - math.floor(t) + 2
        if self.glyph is None:
            ImageDraw.Draw(tile).text(origin, **self.style)
        else:
            tile.paste(self.glyph, (2, 2))
        return tile.convert("RGBa"), origin

    def draw(self, canvas, state):
        if state is None:
            if self.glyph is None:
                ImageDraw.Draw(canvas).text(self.xy, **self.style)
            else:
                canvas.alpha_composite(self.glyph, self.box[:2])
            return
        x, y, scale, opacity, blur, *glitch = state
        left, top, right, bottom = self._bounds(x, y, scale, blur)
        if right <= left or bottom <= top:
            return
        if glitch:
            left -= self.glitch.pad
            right += self.glitch.pad
        tile, (ox, oy) = self._glyph()
        # Transform and blur premultiplied colors to avoid black halos on alpha edges.
        matrix = (1/scale, 0, ox + (left - self.xy[0] - x)/scale,
                  0, 1/scale, oy + (top - self.xy[1] - y)/scale)
        sprite = tile.transform((right-left, bottom-top), Image.Transform.AFFINE,
                                matrix, Image.Resampling.BICUBIC)
        if glitch:
            sprite = self.glitch.apply(sprite, *glitch)
        if blur:
            sprite = sprite.filter(ImageFilter.GaussianBlur(blur))
        sprite = sprite.convert("RGBA")
        if opacity != 1:
            sprite.putalpha(sprite.getchannel("A").point(lambda a: round(a * opacity)))
        canvas.alpha_composite(sprite, (left, top))
