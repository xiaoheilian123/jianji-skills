"""Two independent full-size RGBA overlays. Times are local to the layer."""
import math

import numpy as np
from PIL import Image

from composite import _edge_color, _pair
from effects import number


class Shutter:
    """Opposite matte edges meet on a chosen horizontal or vertical line."""

    def __init__(self, spec, size, fps, frames):
        if frames < 2 or spec.keys() - {"axis", "center", "travel", "reverse", "color", "power"}:
            raise ValueError("shutter 至少两帧，可选 axis、center、travel、reverse、color、power")
        self.size, self.fps = size, fps
        self.travel = number(spec.get("travel", frames-1), "travel", 1, frames-1, True)
        self.power = number(spec.get("power", 2), "power", .25, 6)
        self.axis = spec.get("axis", "y")
        self.center = number(spec.get("center", .5), "center", 0, 1)
        self.color = _edge_color(spec, "shutter", "#000000")
        self.reverse = spec.get("reverse", False)
        if self.axis not in ("x", "y") or type(self.reverse) is not bool:
            raise ValueError("axis 只接受 x 或 y，reverse 为布尔值")

    def render(self, t):
        p = min(1., max(0., t*self.fps/self.travel))
        q = (1-p if self.reverse else p) ** self.power
        w, h = self.size
        n = h if self.axis == "y" else w
        # Fractional coverage of each pixel. The two sides always close together.
        a, b = n*self.center*q, n*(1-(1-self.center)*q)
        u = np.arange(n)
        cover = np.clip(a-u, 0, 1) + np.clip(u+1-b, 0, 1)
        levels = np.rint(255*cover).astype(np.uint8)
        alpha = Image.fromarray(levels[:, None] if self.axis == "y" else levels[None, :])
        frame = Image.new("RGBA", self.size, self.color)
        frame.putalpha(alpha.resize(self.size, Image.Resampling.NEAREST))
        return frame


class Starburst:
    """A transparent decaying light with an optional horizontal flare and ray pairs."""

    def __init__(self, spec, size, fps, frames):
        allowed = {"center", "color", "peak", "radius", "strength", "decay",
                   "pairs", "angle", "streak", "halo"}
        if frames < 2 or spec.keys() - allowed:
            raise ValueError(f"starburst 至少两帧，未知字段 {sorted(spec.keys() - allowed)}")
        self.size, self.fps, self.last = size, fps, frames-1
        self.center = _pair(spec.get("center", [.5,.5]), "center")
        self.peak = number(spec.get("peak", 0), "peak", 0, frames-2, True)
        self.radius = number(spec.get("radius", .34), "radius", .001, 2)
        self.power = number(spec.get("decay", 2), "decay", .25, 8)
        self.strength = number(spec.get("strength", 1), "strength", 0, 1)
        self.pairs = number(spec.get("pairs", 5), "pairs", 0, 16, True)
        self.angle = math.radians(number(spec.get("angle", 15), "angle", -360, 360))
        self.streak = number(spec.get("streak", 1), "streak", 0, 2)
        self.halo = number(spec.get("halo", .48), "halo", 0, 1)
        self.color = _edge_color(spec, "starburst")

    def render(self, t):
        f = max(0., t*self.fps)
        weight = (f/self.peak if f < self.peak else
                  max(0., (self.last-f)/(self.last-self.peak)) ** self.power)
        if weight < 1e-7 or not self.strength:
            return Image.new("RGBA", self.size)
        w, h = self.size
        radius = max(1., self.radius*min(w,h)*(.12+.88*weight))
        cx, cy = self.center
        x = np.arange(w, dtype=np.float32) - cx*(w-1)
        alpha = np.empty((h,w), np.uint8)
        # Work in strips to keep temporary arrays small on 4K.
        for top in range(0,h,96):
            y = np.arange(top,min(h,top+96), dtype=np.float32)[:,None] - cy*(h-1)
            r = np.hypot(x,y)
            u = r/radius
            light = 2.6*np.exp(-np.square(r/max(1., .106*radius)))
            light += self.halo*np.exp(-3*u)
            if self.pairs:
                phase = (np.arctan2(y,x)-self.angle)*self.pairs
                ray = r*np.sin(phase)/(self.pairs*(.68+.007*radius))
                light += .87*np.exp(-np.square(ray)-2.3*u)
            if self.streak:
                line = np.square(y/max(.76, radius*.007))
                light += self.streak*np.exp(-line - np.abs(x)/(1.42*radius))
            alpha[top:top+len(y)] = np.rint(
                255*self.strength*math.sqrt(weight)*np.minimum(light,1.))
        frame = Image.new("RGBA", self.size, self.color)
        frame.putalpha(Image.fromarray(alpha))
        return frame
