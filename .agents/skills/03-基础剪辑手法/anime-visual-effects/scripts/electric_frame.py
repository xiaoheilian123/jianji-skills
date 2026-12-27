"""A time-addressable electric border drawn in card space before motion."""
import math
import random
import sys

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter

from composite import _degrees, _edge_color, _number, _pair


class ElectricFrame:
    def __init__(self, spec, size):
        allowed = {"center", "size", "color", "width", "glow", "strength", "amplitude",
                   "branches", "speed", "seed", "flicker"}
        if not isinstance(spec, dict) or spec.keys()-allowed:
            raise ValueError("electric_frame 只支持 " + "、".join(sorted(allowed)))
        self.size = size
        short = min(size)
        center = _pair(spec.get("center", [.5, .5]), "center")
        extent = _pair(spec.get("size", [.2, .65]), "size")
        w, h = (n*v for n, v in zip(size, extent))
        if min(w, h) < 2 or any(min(c, 1-c)+1e-9 < s/2 for c, s in zip(center, extent)):
            raise ValueError("电光框应落在画幅内，且各边至少 2 像素")
        self.color = _edge_color(spec, "electric_frame", "#9AEEFF")
        self.glow = _number(spec.get("glow", min(64, .012*short)), "glow", 64)
        self.strength = _number(spec.get("strength", .9), "strength")
        if not self.strength:
            self.glow = 0
        self.amplitude = _number(spec.get("amplitude", .016*short), "amplitude", .1*short)
        self.flicker = _number(spec.get("flicker", .22), "flicker")
        self.speed = _degrees(spec.get("speed", .55), "speed")
        width = _number(spec.get("width", max(1, .004*short)), "width", 64)
        self.stroke = round(2*width)
        seed = spec.get("seed", 0)
        branches = spec.get("branches", 9)
        if (width < .5 or type(seed) is not int or not 0 <= seed < 2**32 or
                type(branches) is not int or not 0 <= branches <= 32):
            raise ValueError("电光框线宽至少 0.5 像素，seed 为无符号 32 位整数，branches 为 0–32 的整数")
        # Preserve the axis-aligned rectangle as a bright core. The outer trace
        # has a separate, smooth phase for each point and a travelling bright crest.
        pad = math.ceil(4*self.amplitude + 3*self.glow + width + 2)
        self.tile = math.ceil(w)+2*pad, math.ceil(h)+2*pad
        self.position = tuple(round(c*n-d/2) for c, n, d in zip(center, size, self.tile))
        x, y = (center[i]*size[i]-self.position[i] for i in range(2))
        self.box = tuple(round(v) for v in (2*x-w, 2*y-h, 2*x+w-1, 2*y+h-1))
        self.path = []
        rng = random.Random(seed)
        left, top, right, bottom = self.box
        for x, y, dx, dy in ((left, top, right-left, 0), (right, top, 0, bottom-top),
                             (right, bottom, left-right, 0), (left, bottom, 0, top-bottom)):
            count = max(1, round(math.hypot(dx, dy) / max(4, short*.014)))
            normal = dy/math.hypot(dx, dy), -dx/math.hypot(dx, dy)
            for i in range(count):
                self.path.append((x+dx*i/count, y+dy*i/count, *normal,
                                  rng.random()*math.tau, rng.uniform(.6, 1.3)))
        self.forks = [(rng.random(), rng.uniform(-1, 1), rng.uniform(.5, 1))
                      for _ in range(branches)]

    def render(self, t):
        time = _number(t, "time", sys.float_info.max)
        phase = _degrees(time*self.speed, "电光游走进度")
        drift = phase % 1
        turn = math.tau*drift
        w, h = self.tile
        ink = Image.new("L", (2*w, 2*h))
        draw = ImageDraw.Draw(ink)
        pts = []
        n = len(self.path)
        for i, (x, y, nx, ny, offset, gain) in enumerate(self.path):
            a = math.tau*i/n
            crest = (.5+.5*math.cos(3*(a-turn)))**4
            jitter = (.5*math.sin(a*19-turn*7) + .38*math.sin(a*43+turn*11)
                      + .6*math.sin(offset+turn*5))
            d = self.amplitude*(.45+crest)*jitter*gain if i else 0
            pts.append((round(x+d*nx), round(y+d*ny)))
        draw.line(pts+[pts[0]], fill=215, width=max(1, self.stroke//2), joint="curve")
        for offset, slant, scale in self.forks:
            index = round(n*(offset + drift)) % n
            x, y = pts[index]
            nx, ny = self.path[index][2:4]
            pulse = (.5+.5*math.sin(5*turn+offset*math.tau))**2
            length = 4*self.amplitude*scale*(.35+pulse)
            fork = [(x, y)]
            for k in range(1, 6):
                u = k/5
                run = length*(u*slant + .18*math.sin(31*k+turn*3+offset))
                fork.append((round(x+length*u*nx-run*ny), round(y+length*u*ny+run*nx)))
            draw.line(fork, fill=round(130+125*pulse), width=max(1, round(self.stroke*.6)), joint="curve")
            draw.line([fork[2], (round(fork[3][0]+length*ny*.5),
                                 round(fork[3][1]-length*nx*.5))], fill=round(170*pulse))
        draw.rectangle(self.box, outline=245, width=self.stroke)
        core = ink.resize(self.tile, Image.Resampling.LANCZOS)
        power = 1-self.flicker*(.5+.3*math.sin(9*turn)+.2*math.sin(17*turn))
        tile = Image.new("RGBA", self.tile)
        if self.glow:
            bloom = core.filter(ImageFilter.GaussianBlur(self.glow))
            halo = core.filter(ImageFilter.GaussianBlur(self.glow*.3))
            haze = ImageChops.add(bloom, halo, scale=.48)
            tile.paste(self.color, (0, 0, w, h))
            tile.putalpha(haze.point(lambda v: round(v*self.strength*power)))
        tint = tuple(round(.55*255+.45*v) for v in ImageColor.getrgb(self.color))
        hot = Image.new("RGBA", self.tile, tint)
        hot.putalpha(core.point(lambda v: round(v*power)))
        tile.alpha_composite(hot)
        frame = Image.new("RGBA", self.size)
        frame.paste(tile, self.position)
        return frame
