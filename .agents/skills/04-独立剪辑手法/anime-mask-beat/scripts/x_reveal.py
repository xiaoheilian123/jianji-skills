"""Opposed silver wedges and a widening diagonal slit, on one RGBA frame."""
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-visual-effects") / "scripts"))
from effects import number


def _ease(v):
    x = min(1., max(0., v))
    return x*x*(3-2*x)


class XReveal:
    """Use progress 0..1 for the reveal alone. The cutout is transparent."""
    def __init__(self, center=(.5, .5)):
        if not isinstance(center, (tuple, list)) or len(center) != 2:
            raise ValueError("center 需要两个归一化坐标")
        self.center = [number(v, "center", .1, .9) for v in center]

    def apply(self, image, progress):
        if image.mode != "RGBA":
            raise ValueError("X 型揭幕需要 RGBA 帧")
        p = number(progress, "progress", 0, 1)
        if p == 0:
            return Image.new("RGBA", image.size)
        if p == 1:
            return image
        w, h = image.size
        cx, cy = self.center
        side = min(w, h)
        # Work in square pixels. The main slash follows the canvas diagonal.
        a = math.atan2(h, w)
        sa, ca = math.sin(a), math.cos(a)
        x = (np.arange(w, dtype='f') + .5 - w*cx) / side
        ymax = h*max(cy, 1-cy)/side
        xmax = w*max(cx, 1-cx)/side
        far = xmax*sa + ymax*ca
        left, right = (w*cx*ca+h*cy*sa)/side, (w*(1-cx)*ca+h*(1-cy)*sa)/side
        # The second edge rotates while the main diagonal stays anchored.
        b = math.radians(9 - 21*_ease((p-.04)/.78))
        end = (p-.215)/(.215 if p < .215 else .32)
        front = end*left if end < 0 else end*right
        width = max(.65/side, .008) + (far+.01)*max(0., (p-.56)/.44)**2.35
        src = np.asarray(image)
        result = np.empty_like(src)
        # Bound temporary arrays independently of the size of a large frame.
        for row in range(0, h, 192):
            sl = slice(row, min(row+192, h))
            y = (np.arange(sl.start, sl.stop, dtype='f')[:, None] + .5 - h*cy) / side
            d = x*sa + y*ca
            u = x*ca - y*sa
            other = y*math.cos(b) - x*math.sin(b)
            wedge = np.maximum(np.minimum(d, -other), np.minimum(-d, other))
            gap = width-np.abs(d)
            opening = np.clip(gap*side+.5, 0, 1)
            # A curved leading glint crosses the left and right wings in turn.
            travel = front-u - .38*d*d
            gate = np.clip(travel/.18, 0, 1)
            gate = np.maximum(gate*gate*(3-2*gate), _ease((p-.63)/.18))
            silver = (48 + 154*np.exp(-((u+.66*left)/(.33*left))**2)
                      + 192*np.exp(-((u-.51*right)/(.32*right))**2)
                      + 130*np.exp(-((travel-.18)/.145)**2))
            silver *= .86 + .14*np.cos(10*d)
            edge = np.maximum(0, 1-np.abs(gap)/.018)
            coverage = np.clip(np.maximum(gap, wedge)*side+.5, 0, 1)
            alpha = coverage*gate*src[sl, :, 3]
            result[sl, :, 3] = np.rint(alpha).astype('uint8')
            # Desaturate the narrow slit to silver before the image breaks through.
            reveal = _ease((p-.61)/.32)
            for c, tint in enumerate((.96, .98, 1.)):
                lum = src[sl, :, c].astype('f')*reveal + 255*(1-reveal)
                lum += edge*60*(1-p)
                vals = (1-opening)*silver*tint + opening*lum
                result[sl, :, c] = np.where(alpha > 0, vals.clip(0, 255), 0).astype('uint8')
        return Image.fromarray(result)
