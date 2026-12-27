"""A rising photo, animated pointer and four-sided elastic expansion."""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from distortion import _sample
from effects import number
from scene_wipes import _Wipe


def _ease(t, start, end):
    x = min(1., max(0., (t-start)/(end-start)))
    return x*x*(3-2*x)


def _pointer(image, x, y, height, opacity):
    """White desktop pointer. The anchored tip stays put during the press."""
    h = max(4, round(height))
    k = 4*h/30
    icon = Image.new("RGBA", (4*h, 5*h))
    path = [(round((a+5)*k), round((b+4)*k))
            for a, b in ((0, 0), (0, 23), (6, 17.5), (11, 28.5), (15.5, 26.5),
                         (10.8, 16), (19, 16), (0, 0))]
    draw = ImageDraw.Draw(icon)
    draw.polygon([(u, v+round(2*k)) for u, v in path], fill=(0, 0, 0, 140))
    icon = icon.filter(ImageFilter.GaussianBlur(1.6*k))
    draw = ImageDraw.Draw(icon)
    draw.line(path, fill="#181629", width=round(3.4*k), joint="curve")
    draw.polygon(path, fill="white")
    icon = icon.resize((h, round(h*1.25)), Image.Resampling.LANCZOS)
    icon.putalpha(icon.getchannel("A").point(lambda v: v*opacity))
    image.alpha_composite(icon, (round(x-5*h/30), round(y-4*h/30)))


def _card(source, size, radius, pinch, rise):
    """Apply the same inverse mapping to the photograph and its rounded edge."""
    w, h = size
    bottom = source.height
    box = (0, bottom*(1-rise), source.width, bottom)
    thumb = source.resize(size, Image.Resampling.LANCZOS, box=box).convert("RGBA")
    pixels = np.asarray(thumb) if pinch else None
    x = (np.arange(w, dtype=np.float32)+.5)*2/w-1
    for top in range(0, h, 64):
        bottom = min(top+64, h)
        y = (np.arange(top, bottom, dtype=np.float32)[:, None]+.5)*2/h-1
        # Each edge bends most at its midpoint and stays fixed at its ends.
        u, v = x, y
        if pinch:
            u = x / (1-pinch*(1-y*y))
            v = y / (1-pinch*(1-x*x))
        dx = (np.abs(u)-1)*(w/2) + radius
        dy = (np.abs(v)-1)*(h/2) + radius
        distance = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) - radius
        distance += np.minimum(np.maximum(dx, dy), 0)
        edge = np.clip(.5-distance, 0, 1)
        if pinch:
            strip = _sample(pixels, (u+1)*(w/2)-.5, (v+1)*(h/2)-.5)
        else:
            strip = np.array(thumb.crop((0, top, w, bottom)))
        strip[..., 3] = np.rint(strip[..., 3]*edge)
        thumb.paste(Image.fromarray(strip), (0, top))
    return thumb


class ElasticPopup(_Wipe):
    """Local frames 0..frames-1, with the deepest press at 'click'."""

    def __init__(self, size, frames, *, click=None, cursor=True, scale=.45,
                 pinch=.30, dim=.48, glow=.8):
        super().__init__(size, frames, 0)
        if frames < 15 or type(cursor) is not bool:
            raise ValueError("弹性开窗至少 15 帧，cursor 须为布尔值")
        if click is None:
            click = round(self.last*.55)
        self.click = number(click, "click", 8, self.last-6, True)
        self.cursor = cursor
        self.scale = number(scale, "scale", .2, .8)
        self.pinch = number(pinch, "pinch", 0, .4)
        self.dim = number(dim, "dim", 0, 1)
        self.glow = number(glow, "glow", 0, 1)

    def _mix(self, before, after, i):
        w, h = self.size
        lead = i / self.click
        release = max(0, (i-self.click) / (self.last-self.click))
        rise = 1 - max(0, 1-lead/.64)**2
        press = _ease(lead, .83, 1)
        expand = 1 - (1-release)**3.5
        scale = 1 - (1-self.scale*(1-.39*press))*(1-expand)
        bend = self.pinch * _ease(lead, .88, 1.13) * (1-_ease(release, .15, .36))
        burst = self.glow*press*(1-_ease(release, 0, .39))
        width = max(1, round(w*scale))
        height = max(1, round(h*scale*rise))
        x = (w-width)//2
        y = round(h*(.5+.4*(1-rise))-height/2)
        radius = .105*min(width, height)*(1-_ease(release, .39, .97))
        card = _card(after, (width, height), radius, bend, rise)
        shade = 1-self.dim*(.67*rise+.33*press)
        base = before.convert("RGB").point(lambda v: v*shade).convert("RGBA")
        if before.mode == "RGBA":
            base.putalpha(before.getchannel("A"))
        if burst:
            blur = min(w, h)*.048
            pad = math.ceil(3*blur)
            halo = Image.new("L", (width+2*pad, height+2*pad))
            halo.paste(card.getchannel("A"), (pad, pad))
            halo = halo.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: v*burst)
            light = Image.new("RGBA", halo.size, (245, 226, 255))
            light.putalpha(halo)
            base.alpha_composite(light, (x-pad, y-pad))
            bright = card.convert("RGB").point(lambda v: v+(255-v)*burst)
            bright.putalpha(card.getchannel("A"))
            card = bright
        base.alpha_composite(card, (x, y))
        if self.cursor and lead > .29 and release < .22:
            approach = _ease(lead, .29, .80)
            pointer_x = w*(1.02-.52*approach)
            pointer_y = h*(.5-.035*math.sin(math.pi*approach))
            _pointer(base, pointer_x, pointer_y, min(w, h)*.103*(1-.42*press),
                     1-_ease(release, 0, .22))
        return base.convert(before.mode)
