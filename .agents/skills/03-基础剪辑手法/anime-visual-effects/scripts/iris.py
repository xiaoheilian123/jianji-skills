"""Continuous circular reveal, refracting ridges and a sharp center on a zoom blur."""
from bisect import bisect_right
import math

import numpy as np
from PIL import Image

from composite import _pair
from effects import number
from distortion import _sample
from exposure_curve import _ease
from optics import Optical


class Iris:
    def __init__(self, params, duration, step):
        cfg = dict(params)
        self.center = _pair(cfg.pop("center", [.5, .5]), "center")
        self.mode = cfg.pop("mode", "focus")
        if self.mode not in ("focus", "reveal"):
            raise ValueError("mode 仅支持 focus 或 reveal")
        self.count = number(cfg.pop("rings", 1), "rings", 1, 6, True)
        self.gap = number(cfg.pop("spacing", .14), "spacing", .001, 1)
        self.width = number(cfg.pop("width", .032), "width", .001, .4)
        self.soft = number(cfg.pop("feather", .008), "feather", 0, .4)
        self.glow = number(cfg.pop("glow", .55), "glow", 0, 1)
        self.shadow = number(cfg.pop("shadow", .14), "shadow", 0, 1)
        self.zoom = number(cfg.pop("magnify", .45), "magnify", 0, .94)
        self.ease = _ease(cfg.pop("easing", "linear"))
        blur = number(cfg.pop("blur", .10 if self.mode == "focus" else 0), "blur", 0, .5)
        if blur and self.mode == "reveal":
            raise ValueError("reveal 外圈透明，请把模糊放在底片")
        self.blur = Optical("radial_blur", dict(center=list(self.center), distance=blur)) if blur else None
        keys = cfg.pop("keyframes", None)
        if cfg:
            raise ValueError(f"未知扩圈参数 {sorted(cfg)}")
        if "keyframes" not in params:
            if duration <= step:
                raise ValueError("自动扩圈至少需要两帧，静止半径请指定 keyframes")
            keys = [dict(time=0, progress=0), dict(time=duration-step, progress=1)]
        if not isinstance(keys, list) or not keys:
            raise ValueError("keyframes 需要非空数组")
        self.times, self.values = [], []
        for key in keys:
            if not isinstance(key, dict) or key.keys() != {"time", "progress"}:
                raise ValueError("扩圈关键帧需要 time 和 progress")
            t = number(key["time"], "time", 0, duration+1e-9)
            if (not self.times and t != 0) or (self.times and t <= self.times[-1]):
                raise ValueError("扩圈关键帧从零开始，时间严格递增")
            self.times.append(t)
            self.values.append(number(key["progress"], "progress", 0, 1))

    def progress(self, t):
        i = bisect_right(self.times, t)
        if i == 0 or i == len(self.times):
            return self.values[max(0, i-1)]
        a, b = self.times[i-1:i+1]
        left, right = self.values[i-1:i+1]
        return left + (right-left)*self.ease((t-a)/(b-a))

    def apply(self, image, amount, t):
        p = self.progress(t)
        if not amount or p >= 1-1e-9:
            return image
        w, h = image.size
        x0, y0 = self.center[0]*(w-1), self.center[1]*(h-1)
        unit = min(w, h)
        reach = math.hypot(max(x0, w-1-x0), max(y0, h-1-y0))
        width = max(1., self.width*unit)
        soft = max(.5, self.soft*unit)
        gap = self.gap*unit
        # The last ridge carries the sharp interior. The first ones lead it.
        span = gap*(self.count-1)
        front = p * (reach + span + max(4*width, soft))
        radius = front-span
        base = np.asarray(image)
        out = np.empty_like(base)
        background = (np.asarray(self.blur.apply(image, 1))
                      if self.blur and radius-soft < reach else base)
        xs = np.arange(w, dtype=np.float32) - x0
        for top in range(0, h, 96):
            sl = slice(top, min(top+96, h))
            ys = np.arange(top, sl.stop, dtype=np.float32)[:, None] - y0
            dist = np.hypot(xs, ys)
            edge = dist - radius
            # Select the nearest ridge without allocating one image per ring.
            band = np.clip(np.rint(edge/gap), 0, self.count-1)
            offset = edge - band*gap
            delta = offset/width
            envelope = np.clip((radius+band*gap)/width, 0, 1)
            ridge = np.exp(-delta**2)*envelope
            cut = radius if self.mode == "focus" else front
            clean = np.clip(.5 + (cut-dist)/(2*soft), 0, 1)*min(1., max(0., cut/soft))
            src = base[sl]
            rgb = src[..., :3].astype(np.float32)
            if self.blur:
                rgb += (background[sl, :, :3]-rgb)*(1-clean[..., None])
            if self.zoom:
                hit = (ridge > .0001) & (dist > 0)
                row, col = np.nonzero(hit)
                factor = 1-self.zoom*offset[hit]*ridge[hit]/dist[hit]
                if row.size:
                    warped = _sample(base, x0+xs[col]*factor, y0+ys[row, 0]*factor)
                    mix = (np.exp(-.25*delta[hit]**2)*(warped[:, 3] > 0))[:, None]
                    rgb[hit] += mix*(warped[:, :3]-rgb[hit])
            shade = self.shadow*envelope*np.exp(-((delta-.7)*2)**2)
            rgb *= 1-shade[..., None]
            rgb += (255-rgb)*(self.glow*ridge**3)[..., None]
            if amount < 1:
                rgb += (src[..., :3]-rgb)*(1-amount)
            out[sl, :, :3] = np.rint(rgb).clip(0, 255).astype(np.uint8)
            alpha = src[..., 3]
            if self.mode == "reveal":
                alpha = np.rint(alpha*(1-amount+amount*clean)).astype(np.uint8)
            out[sl, :, :3][alpha == 0] = src[..., :3][alpha == 0]
            out[sl, :, 3] = alpha
        return Image.fromarray(out)
