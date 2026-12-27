"""Independent, seekable RGBA layers for work identification and spoken lines."""
from bisect import bisect_right
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from title_styles import _color, _integer, _line, _one_line


def _font(size, font, pixels, ratio):
    if (not isinstance(size, (tuple, list)) or len(size) != 2 or
            any(type(n) is not int or not 1 <= n <= 8192 for n in size)):
        raise ValueError("画幅宽高须为 1–8192 的整数")
    if (not isinstance(font, str) or font.startswith(("//", "\\\\"))
            or not Path(font).is_file()):
        raise ValueError("font 需要本地字体文件")
    pixels = round(min(size)*ratio) if pixels is None else pixels
    return ImageFont.truetype(str(Path(font).resolve(strict=True)),
                              _integer(pixels, 12, min(size), "pixels"))


def _box(size, width, height, bottom):
    w, h = size
    bottom = h-round(.04*min(size)) if bottom is None else bottom
    _integer(bottom, height, h, "bottom")
    if width > w:
        raise ValueError("文字超出画幅，请缩小字号或改排普通字幕")
    return (w-width)//2, bottom-height


class WorkBar:
    """One title block per work. Pass a mono sample window only when available."""

    def __init__(self, size, font, zh, en, accent, *, pixels=None, bottom=None):
        main = _font(size, font, pixels, .044)
        small = main.font_variant(size=round(main.size*.52))
        pad = max(2, round(main.size*.16))
        _one_line(en, "en")
        _one_line(zh, "zh")
        label = _line([(en, "black")], main, 0, size)
        upper, lower = [_line([(s, "white")], small, 1, size) for s in (zh, en)]
        band = max(label.height, upper.height+lower.height+1) + 2*pad
        block = label.width + 2*pad
        right = block + pad
        width = right + max(upper.width, lower.width)
        self.depth = max(4, main.size//2)
        self.left, self.top = _box(size, width, band+pad+self.depth, bottom)
        self.wave_y = self.top + band + pad
        self.size = tuple(size)
        self.strip = Image.new("RGBA", (width, band))
        self.strip.paste(_color(accent), (0, 0, block, band))
        self.strip.alpha_composite(label, (pad, (band-label.height)//2))
        y = (band-upper.height-lower.height-1)//2
        self.strip.alpha_composite(upper, (right, y))
        self.strip.alpha_composite(lower, (right, y+upper.height+1))

    def render(self, samples=None):
        layer = Image.new("RGBA", self.size)
        layer.paste(self.strip, (self.left, self.top))
        if samples is not None:
            a = np.asarray(samples)
            if (a.ndim != 1 or not a.size or a.dtype.kind != "f"
                    or not np.isfinite(a).all()):
                raise ValueError("samples 需要非空、有限的单声道浮点采样")
            # Equal time bins, in chronological order. Silence draws no bars.
            count = min(len(a), self.strip.width//max(3, self.depth//4))
            edges = np.linspace(0, len(a), count+1, dtype=int)
            power = np.add.reduceat(np.square(a, dtype=float), edges[:-1])
            levels = np.minimum(1., np.sqrt(power/np.diff(edges)))
            draw = ImageDraw.Draw(layer)
            for i, level in enumerate(levels):
                dy = round(level*self.depth)
                if dy:
                    x = self.left + int((i+.5)*self.strip.width/count)
                    draw.line((x, self.wave_y, x, self.wave_y+dy-1), "white",
                              width=max(1, self.depth//10))
        return layer


class Typewriter:
    """One onset per character. Keep the full line's box fixed across cuts."""

    def __init__(self, size, font, text, starts, stop, *, bottom=None, pixels=None, cursor=True):
        self.font = ft = _font(size, font, pixels, .052)
        self.text = _one_line(text, "text")
        if (type(stop) is not int or type(cursor) is not bool
                or not isinstance(starts, (tuple, list)) or len(starts) != len(text)
                or any(type(n) is not int or not 0 <= n < stop for n in starts)
                or any(a > b for a, b in zip(starts, starts[1:]))):
            raise ValueError("每字一个非递减的非负起音帧，均须小于退场帧，cursor 须为布尔值")
        self.starts, self.stop, self.cursor = tuple(starts), stop, cursor
        self.size = tuple(size)
        self.pad = pad = max(2, round(ft.size*.18))
        l, t, r, b = ft.getbbox(text, anchor="ls")
        self.width = r-l+2*pad+(ft.size//2 if cursor else 0)
        self.height = b-t+2*pad
        self.left, self.top = _box(size, self.width, self.height, bottom)
        self.origin = self.left+pad-l, self.top+pad-t

    def render(self, frame):
        if type(frame) is not int or frame < 0:
            raise ValueError("frame 须为非负整数")
        layer = Image.new("RGBA", self.size)
        n = bisect_right(self.starts, frame)
        if not n or frame >= self.stop:
            return layer
        draw = ImageDraw.Draw(layer)
        layer.paste("black", (self.left, self.top, self.left+self.width, self.top+self.height))
        prefix = self.text[:n]
        draw.text(self.origin, prefix, fill="white", font=self.font, anchor="ls")
        if self.cursor and n < len(self.text):
            x = self.origin[0]+round(self.font.getlength(prefix))
            y = self.top+self.height-self.pad
            draw.line((x, y, x+self.font.size//2-1, y), fill="white",
                      width=max(1, self.font.size//16))
        return layer
