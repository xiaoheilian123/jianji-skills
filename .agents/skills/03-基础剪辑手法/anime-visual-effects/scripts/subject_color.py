"""Reveal a subject's original colors using a synchronized matte and shot-local frames."""
from PIL import Image

from composite import Mask
from effects import number
from looks import Look
from optics import Optical


class SubjectColor:
    """Apply the moving matte once, after optional subject-only aperture filtering."""

    def __init__(self, frames, *, color_frame, start_frame=0, focus_frame=0,
                 bokeh=None, direction=None, feather=.025):
        self.last = number(frames, "frames", 2, 2**31-1, True) - 1
        self.color = number(color_frame, "color_frame", 1, self.last, True)
        self.start = number(start_frame, "start_frame", 0, self.color-1, True)
        self.focus = number(focus_frame, "focus_frame", 0, self.last, True)
        if bokeh is not None and (not self.focus or not isinstance(bokeh, dict)):
            raise ValueError("bokeh 需要参数对象和正数 focus_frame")
        self.blur = Optical("bokeh", bokeh or {}) if self.focus else None
        self.gray = Look("grade", {"saturation": 0}, None)
        self.sweep = None
        if direction is not None:
            start = [1, 1] if direction in ("left", "up") else [0, 0]
            end = [1-v for v in start]
            self.sweep = Mask(dict(type="linear", direction=direction, feather=feather,
                                   center=start, keyframes=[dict(time=1, center=end)]), 1)

    def render(self, rgb, matte, i):
        number(i, "i", 0, self.last, True)
        if (not isinstance(rgb, Image.Image) or rgb.mode != "RGB" or min(rgb.size) < 1
                or not isinstance(matte, Image.Image) or matte.mode not in ("L", "RGBA")
                or matte.size != rgb.size):
            raise ValueError("人物回色需要 RGB 原彩帧和同尺寸 L 遮罩或 RGBA 人像")
        if i >= max(self.color, self.focus):
            return rgb.copy()
        alpha = matte.getchannel("A") if matte.mode == "RGBA" else matte
        if not alpha.getbbox():
            return rgb.copy()
        person = rgb.convert("RGBA")
        if i < self.focus:
            # Normalize the aperture sample over visible subject pixels only.
            person.putalpha(alpha)
            person = self.blur.apply(person, 1 - i/self.focus)
            person.putalpha(255)
        if i < self.color:
            progress = max(0, i-self.start) / (self.color-self.start)
            if self.sweep is None:
                person = self.gray.apply(person, 1-progress)
            else:
                reveal = self.sweep.apply(person, progress).getchannel("A")
                person = Image.composite(person, self.gray.apply(person, 1), reveal)
        return Image.composite(person.convert("RGB"), rgb, alpha)
