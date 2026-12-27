"""Independent bilingual colour wipe and twinkling coda. Return the bottom eighth only."""
from functools import lru_cache
from math import cos, pi
from pathlib import Path
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from jianji_config import CONFIG
from skill_paths import skill_dir
sys.path.insert(0, str(skill_dir("anime-visual-effects") / "scripts"))
from light_close import Starburst
from title_styles import _color, _integer, _line, _one_line
from title_animation import _number
from work_caption import _font

FONTS = CONFIG["tools"]["font_dir"]
ZH = str(FONTS / "msyhbd.ttc")
EN = str(FONTS / "timesbi.ttf")
LIGHT = str(FONTS / "msyh.ttc")


def _size(size):
    if not isinstance(size, (tuple, list)) or len(size) != 2:
        raise ValueError("size 需要整帧宽高")
    return tuple(_integer(v, 320, 8192, "画幅") for v in size)


def _fit(size, text, path, px, tracking):
    target = .72*size[0]
    if len(text) > 200:
        raise ValueError("请将超长唱词拆成短句")
    font = _font(size, path, max(12, px), 1)
    width = font.getlength(text) + (len(text)-1)*font.size*tracking
    if width > target:
        font = _font(size, path, int(font.size * target / width), 1)
    return font


@lru_cache(maxsize=12)
def _inks(size, text, path, scale, tracking, white, accent):
    font = _fit(size, text, path, round(size[1]*scale), tracking)
    runs = list(text) if tracking else [text]
    stroke = max(1, round(size[1]/690))
    def ink(fill):
        return _line([(s, fill) for s in runs], font, stroke, size,
                     spacing=tracking*font.size, stroke_fill="#100F17")
    return ink(white), ink(accent)


def sweep(size, zh, en, progress, *, font=ZH, translation_font=EN,
          white="#F5FDFF", accent="#F33951"):
    """Wipe both rows at equal relative progress. Advance independently of picture cuts."""
    size = _size(size)
    p = _number(progress, "progress")
    if not 0 <= p <= 1:
        raise ValueError("progress 必须在 0–1 之间")
    w, height = size
    band = Image.new("RGBA", (w, round(height/8)))
    fg, hi = _color(white), _color(accent)
    upper = _inks(size, _one_line(zh, "zh"), font, .035, .155, fg, hi)
    lower = _inks(size, _one_line(en, "en"), translation_font, .0215, 0, fg, hi)
    gap = max(2, round(height*.009))
    y = (band.height-upper[0].height-lower[0].height-gap)//2
    if y < 0:
        raise ValueError("双语字高超过字带，请缩短文字或调整字体")
    for base, active in (upper, lower):
        x = (w-base.width)//2
        band.paste(base, (x,y))
        cut = round(base.width*p)
        if cut:
            band.paste(active.crop((0, 0, cut, active.height)), (x,y))
        y += base.height+gap
    return band


@lru_cache(maxsize=8)
def _letters(size, text, font, color):
    face = _fit(size, text, font, round(.0325*size[1]), .028)
    lengths = [face.getlength(c) + .028*face.size for c in text]
    x = (size[0]-sum(lengths))/2
    letters = []
    for ch, advance in zip(text, lengths):
        if not ch.isspace():
            ink = _line([(ch, color)], face, 0, size)
            letters.append((ink, round(x+advance/2)))
        x += advance
    return tuple(letters), face.size


def sparkle(size, zh, t, *, font=LIGHT, color="#F5FDFF", period=1.64,
            minimum=.45, stars=True):
    """One local-time line with a travelling highlight and independent starbursts."""
    size = _size(size)
    t, period, floor = (_number(t, "t"), _number(period, "period"),
                        _number(minimum, "minimum"))
    if t < 0 or period < .1 or not 0 <= floor <= 1 or type(stars) is not bool:
        raise ValueError("需要非负秒数、至少 0.1 秒的周期、0–1 亮度和布尔 stars")
    letters, px = _letters(size, _one_line(zh, "zh"), font, _color(color))
    band = Image.new("RGBA", (size[0], round(size[1]/8)))
    y = band.height//2
    phase = (t % period)/period
    hold = max(0., min(1., (.34-t)/.14))
    for i, (ink, x) in enumerate(letters):
        pulse = (.5+.5*cos(2*pi*(phase-i/len(letters))))**3
        level = floor+(1-floor)*max(hold, pulse)
        glyph = ink.copy()
        glyph.putalpha(ink.getchannel("A").point(lambda a: a*level))
        band.alpha_composite(glyph, (x-ink.width//2,y-ink.height//2))
    if stars:
        # Reuse the optical effect on small sprites, outside and above the text.
        def spark(x, cy, k):
            d = 2*round(1.08*px)+1
            strength = .5+.5*cos(2*pi*(phase*2+k))
            star = Starburst(dict(radius=.37, pairs=2, angle=45, streak=0,
                                  strength=.95, halo=.44, decay=1),
                             (d,d), 1, 2).render(.70*(1-strength))
            band.alpha_composite(star, (x-d//2,cy-d//2))
        a, b = letters[0][1], letters[-1][1]
        spark(a-round(1.35*px), y, 0)
        spark(b+round(1.35*px), y, .47)
        if not hold:
            pos = round(a+(b-a)*(.5-.5*cos(2*pi*phase)))
            spark(pos, y-round(.31*px), .18)
    return band
