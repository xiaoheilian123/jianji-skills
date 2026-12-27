"""A reproducible brush stroke in screen space, followed by a full reveal."""
import math

import numpy as np
from PIL import Image

from effects import number
from scene_wipes import _Wipe


class BrushWipe(_Wipe):
    """The brush moves at constant arc speed. Its wet edge never retracts."""

    def __init__(self, size, frames, *, seed=0, path=((0, .58), (.24, .39),
                 (.44, .56), (.68, .42), (1, .49)), width=.68, roughness=.12, finish=.2):
        super().__init__(size, frames, seed)
        if not isinstance(path, (list, tuple)) or len(path) < 2:
            raise ValueError("笔刷至少需要两点")
        w, h = size
        points = []
        for point in path:
            if not isinstance(point, (tuple, list)) or len(point) != 2:
                raise ValueError("路径点需要 [x,y]")
            points.append(tuple(number(v, "path", 0, 1)*(n-1) for v,n in zip(point, size)))
        length = [math.dist(a, b) for a,b in zip(points, points[1:])]
        if not all(length):
            raise ValueError("相邻路径点不能重合")
        radius = number(width, "width", .02, 2)*min(w,h)/2
        jitter = number(roughness, "roughness", 0, .35)*radius
        self.end = 1-number(finish, "finish", .05, .5)
        rng = np.random.default_rng(seed)
        # A stationary bristle texture perturbs the footprint, not the clock.
        noise = np.zeros((h,w), np.float32)
        for count, gain in ((14, .56), (53, .28), (143, .16)):
            grid = rng.uniform(-1, 1, (min(h,count), min(w,count))).astype('f')
            noise += gain*np.asarray(Image.fromarray(grid).resize(size, Image.Resampling.BICUBIC))
        self.arrival = np.full((h,w), 2, np.float32)
        total = sum(length)
        # Sweep a circle along each line segment. Solve for the first time
        # its leading edge reaches each pixel, including the rounded caps.
        advance = radius*(1+1.6*roughness)
        x = np.arange(w, dtype=np.float32)
        for top in range(0,h,96):
            rows = slice(top,top+96)
            y = np.arange(top,min(h,top+96),dtype=np.float32)[:,None]
            r2 = (radius+noise[rows]*jitter)**2
            covered = self.arrival[rows]
            start = 0
            for ((ax,ay),(bx,by)), dist in zip(zip(points,points[1:]),length):
                ux, uy = (bx-ax)/dist, (by-ay)/dist
                along = (x-ax)*ux+(y-ay)*uy
                disc = r2-((x-ax)*uy-(y-ay)*ux)**2
                span = np.sqrt(np.maximum(disc,0))
                left = along-span
                valid = (disc>=0) & (along+span>=0) & (left<=dist)
                t = (start+np.maximum(left,-advance if start == 0 else 0)+advance)/(total+advance)
                np.minimum(covered, t*self.end, out=covered, where=valid)
                start += dist
        self.feather = max(.002, 1.5*self.end/(total+advance))

    def _mix(self, before, after, i):
        t = i/self.last
        fill = max(0, (t-self.end)/(1-self.end))
        alpha = np.clip((t-self.arrival)/self.feather, fill*fill*(3-2*fill), 1)
        mask = Image.fromarray(np.rint(alpha*255).astype('uint8'))
        mode = "RGBa" if before.mode == "RGBA" else "RGB"
        return Image.composite(after.convert(mode), before.convert(mode), mask).convert(before.mode)
