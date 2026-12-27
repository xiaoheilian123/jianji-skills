"""Render a rotating, tangential line on a transparent storyboard layer."""
import math
from pathlib import Path

from PIL import Image, ImageFont

from title_animation import _number, _object
from title_styles import _color, _integer, _light, _line, _one_line


class RingText:
    def __init__(self, spec, size):
        _object(spec, {"text", "font", "font_size", "center", "radius", "angle",
                       "spacing", "speed", "glow", "strength", "color"}, "ring_text")
        self.size = size
        short = min(size)
        text = _one_line(spec.get("text"), "text")
        if len(text) > 512 or not text.isprintable():
            raise ValueError("环字最多 512 个可打印字符")
        path = spec.get("font")
        if (not isinstance(path, str) or path.startswith(("//", "\\\\")) or
                not Path(path).is_file()):
            raise ValueError("环字 font 需要本地字体文件")
        pixels = _integer(spec.get("font_size", max(1, round(.04*short))), 1, short, "font_size")
        self.speed = _number(spec.get("speed", 35), "speed")
        self.angle = _number(spec.get("angle", 0), "angle")
        self.color = _color(spec.get("color", "#FFFFFF"))
        radius = _number(spec.get("radius", .39), "radius") * short
        glow = _number(spec.get("glow", min(64, pixels*.15)), "glow")
        strength = _number(spec.get("strength", .95), "strength")
        if not 0 < radius < short/2 or not 0 <= glow <= 64 or not 0 <= strength <= 1:
            raise ValueError("环字 radius 须在 (0, 0.5)，glow 在 0–64，strength 在 0–1")
        center = spec.get("center", [.5, .5])
        if not isinstance(center, list) or len(center) != 2:
            raise ValueError("center 需要两个归一化坐标")
        x, y = (round(_number(v, "center")*n) for v, n in zip(center, size))

        # Draw once at 2x. Keep alpha only so rotation cannot introduce dark fringes.
        font = ImageFont.truetype(str(Path(path).resolve(strict=True)), 2*pixels)
        glyphs = {c: _line([(c, "#FFFFFF")], font, 0, (2*short, 2*short)).getchannel("A")
                  for c in set(text) if not c.isspace()}
        half = math.ceil(radius + max(math.hypot(*im.size) for im in glyphs.values())/4 + 1)
        pad = math.ceil(3*glow) if strength else 0
        if min(x, size[0]-x, y, size[1]-y) < half+pad:
            raise ValueError("环字或柔光超出画布，请减小字号、半径或调整圆心")
        widths = [glyphs[c].width/2 if c in glyphs else font.getlength(c)/2 for c in text]
        if "spacing" in spec:
            gap = _number(spec["spacing"], "spacing")
            steps = [(widths[i] + widths[(i+1) % len(text)])/2 + gap for i in range(len(text))]
            if gap < 0 or sum(steps) > math.tau*radius:
                raise ValueError("环字间距须非负，总弧长不能超过一圈")
        else:
            steps = [math.tau*radius/len(text)] * len(text)
            if max(widths) > steps[0]:
                raise ValueError("环字过密，请减小字号、增大半径或减少字数")
        # Keep the same pivot for odd-width glyphs on opposite sides of the
        # circle. Resample on the glyph's own axes before orienting it.
        for c, glyph in glyphs.items():
            side = math.ceil(math.hypot(*glyph.size)/4)*2 + 2
            tile = Image.new("L", (side*2, side*2))
            tile.paste(glyph, (side-glyph.width//2, side-glyph.height//2))
            glyphs[c] = tile.resize((side, side), Image.Resampling.LANCZOS)
        ink = Image.new("RGBA", (2*half, 2*half))
        theta = 0
        for char, step in zip(text, steps):
            if char in glyphs:
                glyph = glyphs[char].rotate(-math.degrees(theta), Image.Resampling.BICUBIC)
                dst = (round(half + radius*math.sin(theta) - glyph.width/2),
                       round(half - radius*math.cos(theta) - glyph.height/2))
                ink.paste("#FFFFFF", (*dst, dst[0]+glyph.width, dst[1]+glyph.height), glyph)
            theta += step/radius
        if pad:
            light, offset = _light(ink, glow, strength, self.color, size)
            light.alpha_composite(ink, (offset, offset))
            ink = light
        self.alpha = ink.getchannel("A")
        self.position = x-half-pad, y-half-pad

    def render(self, t):
        t = _number(t, "time")
        if t < 0:
            raise ValueError("环字时间须非负")
        degrees = _number(self.angle + self.speed*t, "环字角度") % 360
        mask = self.alpha.rotate(-degrees, Image.Resampling.BICUBIC)
        glyph = Image.new("RGBA", mask.size, self.color)
        glyph.putalpha(mask)
        frame = Image.new("RGBA", self.size)
        frame.paste(glyph, self.position)
        return frame
