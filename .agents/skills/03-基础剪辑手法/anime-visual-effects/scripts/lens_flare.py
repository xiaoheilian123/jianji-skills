"""A soft source halo with coloured ghosts on the moving lens axis."""
from bisect import bisect_right
import math

import numpy as np
from PIL import Image, ImageColor

from composite import _edge_color, _pair
from effects import number


_GHOSTS = [
    dict(position=.53, radius=.024, color="#88EAFF", strength=.55),
    dict(position=.73, radius=.014, color="#FFB4D8", strength=.58),
    dict(position=.82, radius=.042, color="#FFDCAD", strength=.17),
    dict(position=1.34, radius=.028, color="#ABF9FC", strength=.52),
    dict(position=1.71, radius=.076, color="#A9C9FF", strength=.23),
]


def _color(spec, label, default="#FFFFFF"):
    return np.array(ImageColor.getrgb(_edge_color(spec, label, default)), dtype=np.float32) / 255


def _at(track, t):
    i = bisect_right(track, t, key=lambda item: item[0])
    if i == len(track):
        return track[-1][1:]
    a, *left = track[i-1]
    b, *right = track[i]
    u = (t-a)/(b-a)
    return tuple(x+(y-x)*u for x, y in zip(left, right))


class LensFlare:
    def __init__(self, params, duration):
        allowed = {"center", "axis_center", "intensity", "color", "halo", "radius",
                   "keyframes", "ghosts"}
        if not isinstance(params, dict) or params.keys() - allowed:
            raise ValueError("lens_flare 仅支持 " + "、".join(sorted(allowed)))
        self.duration = duration
        self.axis = _pair(params.get("axis_center", [.5, .5]), "axis_center")
        self.radius = number(params.get("radius", .42), "radius", .001, 3)
        self.halo = number(params.get("halo", .64), "halo", 0, 1)
        self.color = _color(params, "lens_flare", "#FFF8EB")
        self.centers = [(0, *_pair(params.get("center", [.32, .04]), "center"))]
        self.levels = [(0, number(params.get("intensity", .68), "intensity", 0, 1))]
        if "keyframes" in params:
            keys = params["keyframes"]
            if not isinstance(keys, list) or not keys:
                raise ValueError("keyframes 需要非空数组")
            previous = -1
            for key in keys:
                if (not isinstance(key, dict) or key.keys() - {"time", "center", "intensity"}
                        or not key.keys() & {"center", "intensity"}):
                    raise ValueError("关键帧需要 time 及 center 或 intensity")
                t = number(key.get("time"), "time", 0, duration + 1e-9)
                if t <= previous:
                    raise ValueError("关键帧时间须严格递增")
                previous = t
                if "center" in key:
                    self.centers.append((t, *_pair(key["center"], "center")))
                if "intensity" in key:
                    self.levels.append((t, number(key["intensity"], "intensity", 0, 1)))

        ghosts = params.get("ghosts", _GHOSTS)
        if not isinstance(ghosts, list) or len(ghosts) > 16:
            raise ValueError("ghosts 为至多 16 枚光斑的数组")
        self.ghosts = []
        for g in ghosts:
            if not isinstance(g, dict) or g.keys() - {"position", "radius", "color", "strength"}:
                raise ValueError("光斑需要 position，可选 radius、color 和 strength")
            self.ghosts.append((number(g.get("position"), "position", -2, 4),
                                number(g.get("radius", .03), "radius", .001, 1),
                                _color(g, "ghosts"),
                                number(g.get("strength", .5), "strength", 0, 1)))

    def apply(self, image, amount, t):
        if not isinstance(image, Image.Image) or image.mode != "RGBA" or min(image.size) < 1:
            raise ValueError("镜头眩光需要非空 RGBA 画面")
        number(t, "t", 0, self.duration + 1e-9)
        gain = number(amount, "amount", 0, 1) * _at(self.levels, t)[0]
        if not gain or not (self.halo or self.ghosts):
            return image
        w, h = image.size
        x, y = _at(self.centers, t)
        sx, sy = x*(w-1), y*(h-1)
        vx, vy = self.axis[0]*(w-1)-sx, self.axis[1]*(h-1)-sy
        # Fade the directional bias smoothly to zero as the source crosses the optical centre.
        scale = min(w, h)
        length = math.hypot(vx, vy, .04*scale)
        r = max(1, self.radius*scale)
        ghosts = [(sx+pos*vx, sy+pos*vy, max(1, radius*scale), color, strength)
                  for pos, radius, color, strength in self.ghosts if strength]
        out = np.array(image)
        # Screen in small strips. Each ghost contributes only within its own bounds.
        px = np.arange(w, dtype=np.float32)
        for top in range(0, h, 96):
            tile = out[top:top+96]
            py = np.arange(top, top+len(tile), dtype=np.float32)[:, None]
            light = np.zeros((*tile.shape[:2], 3), np.float32)
            if self.halo:
                dx, dy = (px-sx)/r, (py-sy)/r
                along = (dx*vx + dy*vy)/length
                d2 = dx*dx + dy*dy
                # A broad veil and a tapered beam pointing into the frame.
                beam = np.exp(-4*(d2 - .82*np.maximum(0, along)**2))
                field = .32*np.exp(-24*d2) + .68*beam
                light[:] = field[..., None] * (self.color*self.halo)
            for cx, cy, radius, color, strength in ghosts:
                x0, x1 = max(0, math.floor(cx-radius)), min(w, math.ceil(cx+radius)+1)
                y0 = max(0, math.floor(cy-radius)-top)
                y1 = min(len(tile), math.ceil(cy+radius)-top+1)
                if x1 <= x0 or y1 <= y0:
                    continue
                d = np.hypot(px[x0:x1]-cx, py[y0:y1]-cy)/radius
                # Feather the rim and retain a bright core on small ghosts.
                profile = .35*np.exp(-7*d*d) + .65*np.maximum(0, 1-d*d)
                profile += .17*np.exp(-90*(d-.69)**2)
                region = light[y0:y1, x0:x1]
                region += (1-region) * profile[..., None] * (color*strength)
            rgb = tile[..., :3]
            light *= (tile[..., 3:] != 0) * gain
            rgb += np.rint((255-rgb)*light).astype(np.uint8)
        return Image.fromarray(out)
