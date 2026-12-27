"""Standalone, frame-addressable album accents for PIL images."""
import math

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from composite import _edge_color
from distortion import Distortion
from effects import number
from scene_wipes import _Wipe


def _canvas(size):
    if (not isinstance(size, (tuple, list)) or len(size) != 2 or
            any(type(n) is not int or n < 2 for n in size)):
        raise ValueError("画幅需要至少 2 像素的整数宽高")
    return tuple(size)


def _pair(values, name):
    if not isinstance(values, (list, tuple)) or len(values) != 2:
        raise ValueError(f"{name} 需要两个坐标")
    return tuple(number(v, name, -3, 3) for v in values)


class _Particles:
    def __init__(self, size, frames, count, seed):
        self.size = _canvas(size)
        self.last = number(frames, "frames", 3, 2**31-1, True) - 1
        self.count = number(count, "count", 1, 50000, True)
        self.rng = np.random.default_rng(number(seed, "seed", 0, 2**32-1, True))

    def progress(self, i):
        return number(i, "i", 0, self.last, True) / self.last

    def lights(self, xy, radius, brightness, color):
        # Subpixel movement matters most on the dimmest, smallest motes.
        core = Image.new("L", tuple(2*n for n in self.size))
        draw = ImageDraw.Draw(core)
        for (x, y), r, a in zip(2*xy, 2*radius, brightness):
            draw.ellipse((x-r, y-r, x+r, y+r), fill=round(255*a))
        core = core.resize(self.size, Image.Resampling.BOX)
        glow = core.filter(ImageFilter.GaussianBlur(max(1, .006*min(self.size))))
        layer = Image.new("RGBA", self.size, color)
        layer.putalpha(ImageChops.add(core, glow))
        return layer


class ShapeDust(_Particles):
    """Disperse a fixed set of light samples. Reverse the frame index to gather."""

    def __init__(self, mask, frames, *, count=1500, color="#FFE1B2", seed=0, spread=.26):
        super().__init__(mask.size, frames, count, seed)
        if mask.mode != "L" or not mask.getbbox():
            raise ValueError("聚散需要非空 L 蒙版")
        self.color = _edge_color(dict(color=color), "粒子")
        # Draw only once; sampling probability follows the matte's coverage.
        cdf = np.cumsum(np.asarray(mask), dtype=np.uint64)
        index = np.searchsorted(cdf, self.rng.random(count)*cdf[-1], side="right")
        y, x = np.divmod(index, self.size[0])
        self.origins = np.column_stack((x, y))
        scale = min(self.size)
        reach = scale*number(spread, "spread", 0, 2)
        self.delta = self.rng.normal(0, reach*.55, (count, 2))
        self.radius = self.rng.uniform(.25, 1, count)*max(.85, scale*.002)
        self.delay = self.rng.uniform(0, .35, count)
        self.light = self.rng.uniform(.45, 1, count)

    def render(self, i):
        t = np.clip((self.progress(i)-self.delay)/(1-self.delay), 0, 1)
        p = t*t*(3-2*t)
        return self.lights(self.origins + p[:, None]*self.delta, self.radius,
                           (1-p)*self.light, self.color)


class Drift(_Particles):
    """Layered motes with continuous depth-dependent drift and twinkle."""

    def __init__(self, size, frames, *, count=90, color="#FFF4CC", seed=0, drift=(.14, -.25)):
        super().__init__(size, frames, count, seed)
        self.color = _edge_color(dict(color=color), "飘粒")
        self.travel = np.array(_pair(drift, "drift"))
        self.xy = self.rng.random((count, 2))
        self.depth = self.rng.uniform(.2, 1, count)
        self.phase = self.rng.uniform(0, math.tau, count)
        self.radius = self.depth**2*max(1, .006*min(size))

    def render(self, i):
        t = self.progress(i)
        phase = self.phase + math.tau*t*self.depth
        pos = self.xy + self.travel*t*self.depth[:, None]
        pos[:, 0] += .023*np.sin(phase)
        # Wrap outside the visible canvas to hide both ends of a trajectory.
        return self.lights((pos % 1 * 1.12 - .06)*self.size, self.radius,
                           self.depth*(.48 + .31*np.cos(phase)), self.color)


class EdgeDrops(_Particles):
    """Extend a stationary cutout outward along the local alpha normals."""

    def __init__(self, person, frames, *, protect=None, count=150, seed=0,
                 reach=.065, radius=.012, cycles=2):
        super().__init__(person.size, frames, count, seed)
        if person.mode != "RGBA":
            raise ValueError("液滴需要 RGBA 前景")
        if protect is not None and (protect.mode != "L" or protect.size != person.size):
            raise ValueError("保护区应为同尺寸 L 蒙版")
        self.person = person.copy()
        self.protect = None if protect is None else protect.copy()
        self.cycles = number(cycles, "cycles", 1, 100, True)
        alpha = person.getchannel("A")
        edge = (np.asarray(alpha) >= 128) & (np.asarray(alpha.filter(ImageFilter.MinFilter(3))) < 128)
        if protect is not None:
            edge &= np.asarray(protect) < 128
        y, x = np.nonzero(edge)
        if not x.size:
            raise ValueError("没有可采样的外露轮廓，请检查透明边和保护区")
        idx = self.rng.integers(0, x.size, count)
        y, x = y[idx], x[idx]
        self.origins = np.column_stack((x, y))
        self.colors = [person.getpixel(tuple(pt))[:3] for pt in self.origins]
        a = np.pad(np.asarray(alpha.filter(ImageFilter.GaussianBlur(1))), 1, mode="edge").astype("f")
        dx = a[y+1, x]-a[y+1, x+2]
        dy = a[y, x+1]-a[y+2, x+1]
        theta = np.arctan2(dy, dx) + self.rng.uniform(-.45, .45, count)
        unit = min(self.size)
        self.length = unit*number(reach, "reach", .001, .4)
        self.velocity = np.column_stack((np.cos(theta), np.sin(theta)))
        self.velocity *= self.rng.uniform(.35, 1, (count, 1))*self.length
        self.radius = self.rng.uniform(.25, 1, count)*unit*number(radius, "radius", .001, .06)
        self.phase = self.rng.random(count)

    def render(self, i):
        t = self.progress(i)
        if i in (0, self.last):
            return self.person.copy()
        layer = Image.new("RGBA", self.size)
        draw = ImageDraw.Draw(layer)
        life = (self.phase + self.cycles*t) % 1
        gain = min(1, t*9, (1-t)*9)
        xy = self.origins + self.velocity*life[:, None]
        xy[:, 1] += self.length*.35*life**2
        for k, ((x, y), age) in enumerate(zip(xy, life)):
            amp = gain*math.sin(math.pi*age)**.7
            r = self.radius[k]*amp
            if r < .35:
                continue
            color = (*self.colors[k], round(255*min(1, 2*amp)))
            # Thin the neck first, then let the bead drift free.
            neck = r*max(0, 1-age/.55)
            if neck > .25:
                ox, oy = self.origins[k]
                length = max(1., math.hypot(x-ox, y-oy))
                dx, dy = (y-oy)*neck/length, (ox-x)*neck/length
                draw.polygon([(ox+2*dx, oy+2*dy), (x+.5*dx, y+.5*dy),
                              (x-.5*dx, y-.5*dy), (ox-2*dx, oy-2*dy)], fill=color)
            draw.ellipse((x-r, y-r, x+r, y+r), fill=color)
        layer = layer.convert("RGBa").filter(ImageFilter.GaussianBlur(.55)).convert("RGBA")
        result = Image.alpha_composite(layer, self.person)
        if self.protect is not None:
            result.paste(self.person, mask=self.protect)
        return result


class CloudWipe(_Wipe):
    """Close a textured aperture, exchange the scene under full cover, reopen."""

    def __init__(self, cloud, frames, *, twist=165, center=(.5, .5)):
        super().__init__(cloud.size, frames, 0)
        if cloud.mode != "RGB":
            raise ValueError("旋云需要满画幅 RGB 云图")
        self.cloud = cloud.convert("RGBA")
        self.center = _pair(center, "center")
        self.warp = Distortion("warp", dict(center=list(self.center), radius=1.1,
                                           twist=twist, stretch=.35), 1)
        self.peak = (self.last+1)//2

    def _mix(self, before, after, i):
        cloud = self.warp.apply(self.cloud, i/self.last, 0)
        if i == self.peak:
            return cloud.convert(before.mode)
        base = before if i < self.peak else after
        open_at = 1-i/self.peak if i < self.peak else (i-self.peak)/(self.last-self.peak)
        w, h = self.size
        cx, cy = self.center[0]*(w-1), self.center[1]*(h-1)
        far = math.hypot(max(cx, w-1-cx), max(cy, h-1-cy))
        x = np.arange(w, dtype="f")-cx
        lum = np.asarray(cloud.convert("L"))
        mask = np.empty_like(lum)
        for top in range(0, h, 96):
            sl = slice(top, min(top+96, h))
            y = np.arange(top, sl.stop, dtype="f")[:, None]-cy
            front = np.hypot(x, y)/far + .21*(lum[sl]/255. - .5)
            amount = np.clip(.5 + (front-(1.48*open_at-.24))/.26, 0, 1)
            mask[sl] = np.rint(255*amount**2*(3-2*amount))
        cloud.putalpha(Image.fromarray(mask))
        return Image.alpha_composite(base.convert("RGBA"), cloud).convert(base.mode)


def rainbow(size, *, center=(.5, 1.15), radius=1., width=.09, opacity=.75):
    """Transparent spectral arc. Center may lie outside the canvas."""
    w, h = _canvas(size)
    cx, cy = (v*(n-1) for v, n in zip(_pair(center, "center"), size))
    r = number(radius, "radius", .01, 5)*min(size)
    span = number(width, "width", .001, 1)*min(size)
    gain = number(opacity, "opacity", 0, 1)
    stops = np.array([[174, 98, 255], [103, 114, 255], [80, 208, 255], [98, 246, 156],
                      [251, 240, 109], [255, 166, 87], [255, 94, 96]])
    x = np.arange(w, dtype="f")-cx
    out = np.zeros((h, w, 4), dtype=np.uint8)
    for top in range(0, h, 96):
        strip = out[top:top+96]
        y = np.arange(top, top+len(strip), dtype="f")[:, None]-cy
        u = (np.hypot(x, y)-r)/span
        hit = np.abs(u) < .7
        band = u[hit]
        for k in range(3):
            strip[..., k][hit] = np.interp(6*band+3, np.arange(7), stops[:, k])
        strip[..., 3][hit] = np.rint(255*gain*np.clip((.7-np.abs(band))/.36, 0, 1))
    return Image.fromarray(out)
