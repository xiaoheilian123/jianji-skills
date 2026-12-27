"""Directionally unroll the incoming image over a dimmed shot, frame by frame."""
import math

import numpy as np
from PIL import Image, ImageFilter

from distortion import _sample
from effects import number
from scene_wipes import _Wipe


def _shade(image, mask, strength):
    """Darken only the RGB plane through a single-channel matte."""
    matte = mask.point(lambda v: round(v * strength))
    image.paste((0, 0, 0), mask=matte)


class PageCurl(_Wipe):
    """Roll B from the left toward the lower right. Frame zero is A, last is B."""

    def __init__(self, size, frames, *, radius=.11, tilt=52, inset=.09, shadow=.38):
        super().__init__(size, frames, 0)
        self.radius = number(radius, "radius", .02, .25) * min(size)
        self.tilt = math.radians(number(tilt, "tilt", 0, 75))
        self.inset = number(inset, "inset", 0, .22)
        self.shadow = number(shadow, "shadow", 0, 1)

    def _mix(self, before, after, i):
        w, h = self.size
        t = i / self.last
        settle = min(1., (1-t) / .65)
        scale = 1 - 2*self.inset*settle**2 * (3-2*settle)
        pw, ph = max(1, round(w*scale)), max(1, round(h*scale))
        ox, oy = (w-pw)//2, (h-ph)//2
        paper = after.convert("RGBA").resize((pw, ph), Image.Resampling.LANCZOS)
        source = np.asarray(paper)
        front = Image.new("RGBA", self.size)
        front.paste(paper, (ox, oy))
        reverse = Image.new("RGBA", self.size)

        angle = self.tilt * math.sin(t*math.pi/2)
        nx, ny = math.cos(angle), math.sin(angle)
        r = max(.5, self.radius * min(1., t/.1, (1-t)/.28))
        travel = (w*nx+h*ny) * (1-(1-t)**1.6)
        bow = .45*r*math.sin(math.pi*t)*math.sin(angle)
        x = np.arange(w, dtype=np.float32)[None, :]
        # After the visible half-cylinder the folded sheet continues along
        # its tangent. Invert both branches to recover the original print.
        beta = 2.05
        join = r*math.sin(beta)
        for top in range(0, h, 96):
            y = np.arange(top, min(h, top+96), dtype=np.float32)[:, None]
            d = (x+.5)*nx + (y+.5)*ny - travel + r
            d -= bow * (1 - (2*(y+.5)/h - 1)**2)
            base = np.array(front.crop((0, top, w, top+len(y))))
            base[d >= r+.5] = 0
            back = np.zeros_like(base)
            for flipped, layer in ((False, base), (True, back)):
                active = d < r+.5
                if not flipped:
                    active &= d > 0
                rows, cols = np.nonzero(active)
                if not len(rows):
                    continue
                depth = d[rows, cols]
                theta = np.arcsin(np.clip(depth/r, 0, 1))
                if flipped:
                    theta = np.where(depth >= join, np.pi-theta, beta)
                    shift = r*theta + np.maximum(join-depth, 0)/-math.cos(beta) - depth
                else:
                    shift = r*theta - depth
                sx = cols.astype(np.float32) - ox + nx*shift
                sy = rows.astype(np.float32) + top - oy + ny*shift
                edge = np.minimum(np.minimum(sx+1, pw-sx), np.minimum(sy+1, ph-sy))
                keep = edge > 0
                if not np.any(keep):
                    continue
                tex = _sample(source, sx[keep], sy[keep]).astype(np.float32)
                a = theta[keep]
                # A narrow glint on the roll and softer grazing light on the back.
                shade = 1 - .29*np.sin(a)**2
                glint = .22*np.exp(-((a-.82)/.3)**2) + .44*np.exp(-((a-1.78)/.18)**2)
                rgb = tex[:, :3] * shade[:, None]
                tex[:, :3] = rgb + (255-rgb)*glint[:, None]
                tex[:, 3] *= np.clip(np.minimum(edge[keep], r+.5-depth[keep]), 0, 1)
                layer[rows[keep], cols[keep]] = np.rint(tex).astype(np.uint8)
            front.paste(Image.fromarray(base), (0, top))
            reverse.paste(Image.fromarray(back), (0, top))

        old = before.convert("RGBA")
        strength = self.shadow * min(1, t/.2)
        if strength:
            alpha = old.getchannel("A")
            old = old.convert("RGB").point(lambda v: round(v*(1-.72*strength)))
            mask = Image.new("L", self.size)
            mask.paste(front.getchannel("A"), (round(.32*r), round(.28*r)))
            _shade(old, mask.filter(ImageFilter.GaussianBlur(.28*r)), strength)
            old.putalpha(alpha)
            alpha = front.getchannel("A")
            front = front.convert("RGB")
            _shade(front, reverse.getchannel("A").filter(ImageFilter.GaussianBlur(.23*r)), strength)
            front.putalpha(alpha)
        old.alpha_composite(front)
        old.alpha_composite(reverse)
        return old.convert(before.mode)
