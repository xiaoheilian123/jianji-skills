"""Seekable RGBA artwork for an album, independent of the subtitle clock."""
from bisect import bisect_right
import math
from pathlib import Path
import sys

from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
sys.path.insert(0, str(skill_dir("anime-motion-design") / "scripts"))
sys.path.insert(0, str(skill_dir("anime-visual-effects") / "scripts"))
from motion import Motion, _ease
from effects import Defocus, number
from title_styles import _color, _integer, _line, _one_line
from work_caption import _font


def _canvas(size):
    if not isinstance(size, (list, tuple)) or len(size) != 2:
        raise ValueError("size 需要宽高")
    return tuple(_integer(v, 1, 8192, "画幅") for v in size)


def _ink(text, ft, color, size):
    return _line([(_one_line(text, "text"), _color(color))], ft, 0, size)


def paper(kind, text, font, pixels, *, photo=None, color="#27222C", tail="left"):
    """Return a tight RGBA tile. An RGBA title frame keeps its own layout and color."""
    if kind not in ("photo", "tag", "bubble") or tail not in ("left", "right"):
        raise ValueError("纸片选 photo、tag 或 bubble，气泡尾端选 left 或 right")
    if (kind == "photo") != (photo is not None):
        raise ValueError("只有 photo 需要照片")
    p = _integer(pixels, 12, 1024, "pixels")
    if isinstance(text, Image.Image):
        if text.mode != "RGBA":
            raise ValueError("独立字组须为 RGBA")
        ink = text
    else:
        ink = _ink(text, _font((8192, 8192), font, p, 1), color, (8192, 8192))
    if kind == "photo":
        if not isinstance(photo, Image.Image) or photo.mode not in ("RGB", "RGBA"):
            raise ValueError("照片需要 RGB 或 RGBA")
        if ink.width > photo.width:
            raise ValueError("题字比照片宽，请减小字号或换短句")
        pad = max(2, round(.32*p))
        size = _canvas((photo.width+2*pad, photo.height+ink.height+4*pad))
        tile = Image.new("RGBA", size, "#FFFEFA")
        tile.alpha_composite(photo.convert("RGBA"), (pad, pad))
        xy = ((tile.width-ink.width)//2, photo.height+2*pad)
    elif kind == "tag":
        w, h = _canvas((ink.width+3*p, max(2*p, ink.height+p)))
        tile = Image.new("RGBA", (w, h))
        draw = ImageDraw.Draw(tile)
        draw.polygon([(0, 0), (w-p, 0), (w-1, h//3), (w-1, 2*h//3),
                      (w-p, h-1), (0, h-1)], "#E7BC87")
        x, y = w-p, h//2
        r = max(3, p//3)
        draw.ellipse((x-r, y-r, x+r, y+r), "#F7E6CA", "#927354")
        r //= 2
        draw.ellipse((x-r, y-r, x+r, y+r), (0, 0, 0, 0))
        xy = (p, (h-ink.height)//2)
    else:
        # Union the scallops before outlining so their interior seams stay hidden.
        w, h = _canvas((ink.width+2*p, ink.height+3*p))
        mask = Image.new("L", (w, h))
        draw = ImageDraw.Draw(mask)
        bottom = h-p
        draw.rounded_rectangle((p//3, p//3, w-1-p//3, bottom-p//3), p//2, 255)
        for y in (p*2//3, bottom-p*2//3):
            count = max(2, round((w-2*p)/p))
            for j in range(count+1):
                x = p+round((w-2*p-1)*j/count)
                r = p//2 if j%2 else p*3//5
                draw.ellipse((x-r, y-r, x+r, y+r), 255)
        draw.polygon([(p, bottom-p), (p//3, h-2), (2*p, bottom-p//2)], 255)
        if tail == "right":
            mask = mask.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        tile = Image.new("RGBA", (w, h), "#393443")
        tile.putalpha(mask.filter(ImageFilter.MaxFilter(3)))
        tile.paste("#FFFDF8", (0, 0, w, h), mask)
        xy = (p, p)
    tile.alpha_composite(ink, xy)
    return tile


def bind(size, tile, motion, time):
    """Put all local art through a single Motion, including perspective and opacity."""
    size = _canvas(size)
    if (not isinstance(tile, Image.Image) or tile.mode != "RGBA"
            or tile.width > size[0] or tile.height > size[1] or not isinstance(motion, Motion)):
        raise ValueError("需要能放入画幅的 RGBA 纸片和一组 Motion")
    layer = Image.new("RGBA", size)
    layer.paste(tile, ((size[0]-tile.width)//2, (size[1]-tile.height)//2))
    return motion.apply(layer, time)


class FanLabels:
    """Open left then right banks on explicit frames. Only the labels defocus."""

    def __init__(self, size, font, words, starts, *, pixels=None, travel=6,
                 angle=22, defocus=None, radius=.012):
        self.size = w, h = _canvas(size)
        if (not isinstance(words, (tuple, list)) or len(words) not in (2, 4, 6, 8, 10, 12)
                or not isinstance(starts, (tuple, list)) or len(starts) != len(words)):
            raise ValueError("左右各 1–6 个标签，每个需要一个入帧")
        self.travel = _integer(travel, 1, 2**31-1, "travel")
        self.starts = [_integer(n, 0, 2**31-1, "start") for n in starts]
        self.blur = None
        if defocus is not None:
            if not isinstance(defocus, (tuple, list)) or len(defocus) != 2:
                raise ValueError("defocus 需要清晰末帧和全虚帧")
            self.sharp = _integer(defocus[0], max(starts)+travel-1, 2**31-1, "清晰末帧")
            self.soft = _integer(defocus[1], self.sharp+1, 2**31-1, "全虚帧")
            self.blur = Defocus(dict(radius=radius))
        ft = _font(self.size, font, max(12, round(.044*min(size))) if pixels is None else pixels, 1)
        p = ft.size
        rows = len(words)//2
        self.ease = _ease("ease_out")
        self.tiles = []
        angle = number(angle, "angle", 0, 60)
        for j, text in enumerate(words):
            side, row = divmod(j, rows)
            slope = 2*row/(rows-1)-1 if rows > 1 else 0
            ink = _ink(text, ft, "#242332", self.size)
            tile = Image.new("RGBA", (ink.width+2*p, ink.height+p))
            draw = ImageDraw.Draw(tile)
            draw.rounded_rectangle((0, 0, tile.width-1, tile.height-1), p//3, "#FFFDF8")
            x, y = 3*p//4, tile.height//2
            draw.polygon([(x, y-p//3), (x+p//9, y-p//9), (x+p//3, y),
                          (x+p//9, y+p//9), (x, y+p//3), (x-p//9, y+p//9),
                          (x-p//3, y), (x-p//9, y-p//9)], "#38303E")
            tile.alpha_composite(ink, (3*p//2, p//2))
            turn = slope*angle*(1 if side == 0 else -1)
            tile = tile.rotate(turn, Image.Resampling.BICUBIC, expand=True)
            cx, cy = round(w*(.208 if side == 0 else .792)), round(h*(.5+.29*slope))
            if tile.width > .39*w or tile.height > h*min(.4, .58/max(1, rows-1)):
                raise ValueError("标签过宽或上下重叠，请减小角度、字号或数量")
            self.tiles.append((tile, cx, cy))

    def render(self, frame):
        _integer(frame, 0, 2**31-1, "frame")
        layer = Image.new("RGBA", self.size)
        for (tile, x, y), start in zip(self.tiles, self.starts):
            if frame < start:
                continue
            amount = self.ease(min(1, (frame-start+1)/self.travel))
            if amount < 1:
                tile = tile.resize(tuple(max(1, round(n*amount)) for n in tile.size),
                                   Image.Resampling.LANCZOS)
            layer.alpha_composite(tile, (x-tile.width//2, y-tile.height//2))
        if self.blur and frame > self.sharp:
            return self.blur.apply(layer, min(1, (frame-self.sharp)/(self.soft-self.sharp)))
        return layer


class StickerPath:
    """Move a right-facing sticker by distance along a dashed polyline."""

    def __init__(self, size, points, sprite, *, dash=10, width=2, color="#36313A"):
        self.size = w, h = _canvas(size)
        if (not isinstance(sprite, Image.Image) or sprite.mode != "RGBA"
                or sprite.width > w or sprite.height > h or not sprite.getbbox()):
            raise ValueError("请提供画幅内能看清的 RGBA 贴纸")
        if not isinstance(points, (tuple, list)) or len(points) < 2:
            raise ValueError("路径至少需要两个点")
        self.sprite = sprite
        self.points = []
        self.lengths = [0]
        for point in points:
            if not isinstance(point, (tuple, list)) or len(point) != 2:
                raise ValueError("路径点为一对坐标")
            xy = (number(point[0], "x", 0, 1)*(w-1), number(point[1], "y", 0, 1)*(h-1))
            if self.points:
                distance = math.dist(self.points[-1], xy)
                if not distance:
                    raise ValueError("相邻路径点不能重合")
                self.lengths.append(self.lengths[-1]+distance)
            self.points.append(xy)
        self.route = Image.new("RGBA", self.size)
        step = _integer(dash, 0, max(size), "dash")
        width = _integer(width, 1, min(size), "width")
        if step:
            draw = ImageDraw.Draw(self.route)
            color = _color(color)
            for j, (start, end) in enumerate(zip(self.lengths, self.lengths[1:])):
                # Keep the dash phase even when a vertex splits a dash.
                x = math.floor(start/(2*step))*2*step
                while x < end:
                    if x+step > start:
                        draw.line((self._point(j, max(x, start)), self._point(j, min(x+step, end))),
                                  color, width)
                    x += 2*step

    def _point(self, j, distance):
        a, b = self.points[j:j+2]
        t = (distance-self.lengths[j])/(self.lengths[j+1]-self.lengths[j])
        return tuple(x+(y-x)*t for x, y in zip(a, b))

    def render(self, progress):
        distance = number(progress, "progress", 0, 1)*self.lengths[-1]
        j = min(len(self.points)-2, bisect_right(self.lengths, distance)-1)
        x, y = self._point(j, distance)
        (ax, ay), (bx, by) = self.points[j:j+2]
        degrees = -math.degrees(math.atan2(by-ay, bx-ax))
        tile = self.sprite.rotate(degrees, Image.Resampling.BICUBIC, expand=True)
        layer = self.route.copy()
        # Path coordinates address pixel centers. Center odd sprites on the same pixel.
        layer.alpha_composite(tile, (round(x-(tile.width-1)/2), round(y-(tile.height-1)/2)))
        return layer
