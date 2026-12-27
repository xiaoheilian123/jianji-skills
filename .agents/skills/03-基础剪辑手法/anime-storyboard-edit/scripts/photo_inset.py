"""Place a complete frame, including its local titles, inside the next scene."""
from pathlib import Path
import sys

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
sys.path[:0] = [str(skill_dir(name) / "scripts") for name in
                ("anime-motion-design", "anime-visual-effects")]
from effects import number
from motion import Motion


class PhotoInset:
    """The incoming scene stays behind the moving, opaque photo."""

    def __init__(self, size, frames, *, center=(.5, .5), scale=.48, angle=-6,
                 tilt=0, border=.024, foot=0, color="#fffdf6", easing="ease_in_out"):
        w, h = self.size = tuple(size)
        for value in self.size:
            number(value, "size", 2, 65536, True)
        self.last = number(frames, "frames", 2, 2**31-1, True) - 1
        x, y = (number(v, "center", 0, 1) for v in center)
        b = round(min(w, h)*number(border, "border", 0, .25))
        # Symmetric working canvas keeps the rotation center on the image.
        f = round(min(w, h)*number(foot, "foot", 0, .5))
        self.pad = b, b+f
        self.color = color
        self.edges = (b, b, b, b+f)
        self.padded = (w+2*b, h+2*(b+f))
        self.box = (b, b+f, b+w, b+f+h)
        self.motion = Motion(dict(easing=easing, perspective=.55, keyframes=[
            dict(time=0, scale=1, x=0, y=0, rotation=0, rotation_y=0),
            dict(time=self.last, scale=number(scale, "scale", .01, 1),
                 x=(x-.5)*w/self.padded[0], y=(y-.5)*h/self.padded[1],
                 rotation=angle, rotation_y=number(tilt, "tilt", -80, 80))
        ]), self.last)

    def render(self, inside, outside, i):
        """Use local frames. Hold the final transform while the layers play on."""
        number(i, "i", 0, 2**31-1, True)
        for im in (inside, outside):
            if im.size != self.size or im.mode != "RGB":
                raise ValueError("内外画面都应为与画幅等大的 RGB 合成帧")
        if i == 0:
            return inside.copy()
        card = ImageOps.expand(inside, self.edges, fill=self.color)
        canvas = Image.new("RGBA", self.padded)
        canvas.paste(card, (0, self.pad[1]-self.pad[0]))
        layer = self.motion.apply(canvas, min(i, self.last)).crop(self.box)
        result = outside.copy()
        result.paste(layer, mask=layer.getchannel("A"))
        return result

    def bind(self, inside, outside, *, at, freeze=True):
        """Bind two frame functions. The result accepts the original clock again."""
        number(at, "at", 0, 2**31-1, True)
        if not callable(inside) or not callable(outside) or type(freeze) is not bool:
            raise ValueError("需要两个取帧函数，freeze 须为布尔值")

        def frame(i):
            number(i, "i", 0, 2**31-1, True)
            if i < at:
                return inside(i)
            return self.render(inside(at if freeze else i), outside(i-at), i-at)

        return frame
