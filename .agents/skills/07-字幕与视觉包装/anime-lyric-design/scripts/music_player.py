"""Transparent record player graphic. Motion and audio stay on separate tracks."""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from title_animation import _number, _object
from title_styles import _line, _one_line


def _record(side):
    """Build the grooves once. The reflections and label turn with the disc."""
    u = (np.arange(side, dtype=np.float32) + .5) * (2/side) - 1
    x, y = u[None, :], u[:, None]
    radius = np.hypot(x, y)
    angle = np.arctan2(y, x) + .85
    shine = np.cos(angle)**10 * (1 + .26*np.cos(angle))
    grooves = np.cos(radius * math.tau * min(58, side/9))
    light = 22 + 108*shine + (6 + 18*shine)*grooves + 22*radius**6
    light[radius > .95] = 15
    rgba = np.empty((side, side, 4), dtype=np.uint8)
    for channel, offset in enumerate((0, 6, 13)):
        rgba[..., channel] = np.clip(light + offset, 0, 255)
    rgba[..., 3] = np.clip((1-radius)*side/2, 0, 1)*255
    disc = Image.fromarray(rgba)
    ink = ImageDraw.Draw(disc)

    def circle(r):
        a = round(side*(1-r)/2)
        return (a, a, side-1-a, side-1-a)

    ink.ellipse(circle(.32), fill="#74C8C6", outline="#C5F2EA", width=max(1, side//100))
    ink.arc(circle(.24), 55, 180, fill="#17434E", width=max(1, side//40))
    ink.ellipse(circle(.055), fill="#102333")
    return disc


def _card(spec, w, h):
    text = _one_line(spec.get("text", "Now playing"), "text")
    if not text.isprintable() or len(text) > 64:
        raise ValueError("播放器标题须为可打印的单行短句，最多 64 个字符")
    pixels = round(.17*h)
    if "font" in spec:
        path = spec["font"]
        if (not isinstance(path, str) or path.startswith(("//", "\\\\")) or
                not Path(path).is_file()):
            raise ValueError("播放器 font 需要本地字体文件")
        font = ImageFont.truetype(str(Path(path).resolve(strict=True)), pixels)
    else:
        if not text.isascii():
            raise ValueError("非英文标题需要指定支持对应字形的本地 font")
        font = ImageFont.load_default(size=pixels)
    title = _line([(text, "#F4FBFF")], font, 0, (round(.47*w), round(.25*h)))
    tone = Image.linear_gradient("L").resize((w, h))
    card = Image.composite(Image.new("RGBA", (w, h), (9, 16, 30, 217)),
                           Image.new("RGBA", (w, h), (25, 43, 63, 217)), tone)
    mask = Image.new("L", card.size)
    edges = (0, 0, w-1, h-1)
    corner = round(.17*h)
    ImageDraw.Draw(mask).rounded_rectangle(edges, corner, fill=217)
    card.putalpha(mask)
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle(edges, corner, outline=(196, 223, 244, 125), width=max(1,h//140))
    card.alpha_composite(title, (round(.38*w), round(.32*h-title.height/2)))
    center, r = round(.68*h), round(.062*h)
    for side in (-1, 1):
        x = round(w*(.59 + .174*side))
        for step in (-1, 1):
            p = x + step*r//2
            draw.polygon([(p-side*r//2, center-r), (p+side*r, center),
                          (p-side*r//2, center+r)], fill="#BED6E5")
    for side in (-1, 1):
        x = round(.59*w) + round(side*.62*r)
        draw.rounded_rectangle((x-r//3, center-r, x+r//3, center+r), r//5, fill="white")
    return card


class MusicPlayer:
    def __init__(self, spec, size):
        _object(spec, {"text", "font", "center", "width", "speed", "angle", "bars"},
                "music_player")
        self.size = size
        w, h = size
        ratio = _number(spec.get("width", .32 if w >= h else .58), "width")
        if not 0 < ratio <= 1 or round(w*ratio) < 96:
            raise ValueError("播放器 width 需在 (0, 1]，卡片宽度至少 96 像素")
        width, height = round(w*ratio), round(round(w*ratio)*.35)
        if "center" in spec:
            center = spec["center"]
            if not isinstance(center, list) or len(center) != 2:
                raise ValueError("center 需要两个归一化坐标")
            x, y = (_number(v, "center") for v in center)
            if not 0 <= x <= 1 or not 0 <= y <= 1:
                raise ValueError("center 坐标须在 0–1 内")
            left, top = round(x*w-width/2), round(y*h-height/2)
        else:
            left = top = round(.04*min(size))
        if min(left, top, w-left-width, h-top-height) < 0:
            raise ValueError("播放器超出画幅，请缩小宽度或调整中心")
        self.position = left, top
        self.dimensions = width, height
        self.angle = _number(spec.get("angle", 0), "angle")
        self.speed = _number(spec.get("speed", 70), "speed")
        self.bars = spec.get("bars", True)
        if type(self.bars) is not bool:
            raise ValueError("bars 须为布尔值")
        self.card = _card(spec, 2*width, 2*height)
        self.inset = round(height*.16)
        self.disc = _record(2*(height-self.inset))

    def render(self, t):
        t = _number(t, "time")
        if t < 0:
            raise ValueError("播放器时间须非负")
        angle = _number(self.angle + self.speed*t, "唱片角度") % 360
        card = self.card.copy()
        disc = self.disc.rotate(-angle, Image.Resampling.BICUBIC)
        card.alpha_composite(disc, (self.inset, self.inset))
        if self.bars:
            draw = ImageDraw.Draw(card)
            w, h = card.size
            for i in range(5):
                x = round(.91*w + (i-2)*.04*h)
                d = round(h*(.052 + .025*math.sin(9*(t % math.tau)+2*i)))
                y = round(.32*h)
                draw.line((x, y-d, x, y+d), fill="#94E9DB", width=max(2, round(.019*h)))
        frame = Image.new("RGBA", self.size)
        frame.paste(card.resize(self.dimensions, Image.Resampling.LANCZOS), self.position)
        return frame
