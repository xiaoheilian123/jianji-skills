"""Frame-local inverse warp, repeatable micro-motion and channel displacement."""
import math

import numpy as np
from PIL import Image

from effects import number


def _shift(image, x, y):
    """Replicate the outermost pixels. Pillow filters RGBA in premultiplied space."""
    x, y = round(x, 9), round(y, 9)
    if not x and not y:
        return image
    px, py = math.ceil(abs(x)), math.ceil(abs(y))
    padding = [(py, py), (px, px)] + ([(0, 0)] if image.mode == "RGBA" else [])
    padded = Image.fromarray(np.pad(np.asarray(image), padding, mode="edge"))
    return padded.transform(image.size, Image.Transform.AFFINE, (1, 0, px-x, 0, 1, py-y),
                            Image.Resampling.BILINEAR)


def _split(image, x, y):
    """Retain the original alpha. Missing channel samples fall back to this pixel."""
    red, green, blue, alpha = image.split()
    if alpha.getextrema()[0] == 255:
        return Image.merge("RGBA", (_shift(red, x, y), green, _shift(blue, -x, -y), alpha))
    hidden = alpha.point([255] + [0] * 255)
    for channel, name, sign in ((red, "R", 1), (blue, "B", -1)):
        shifted = _shift(image, sign*x, sign*y)
        weight = shifted.getchannel("A")
        weight.paste(0, mask=hidden)
        channel.paste(shifted.getchannel(name), mask=weight)
    return Image.merge("RGBA", (red, green, blue, alpha))


def _sample(source, x, y):
    """Bilinear lookup with edge extension and alpha-weighted color interpolation."""
    h, w = source.shape[:2]
    np.clip(x, 0, w-1, out=x)
    np.clip(y, 0, h-1, out=y)
    x0, y0 = x.astype(np.int32), y.astype(np.int32)
    x1, y1 = np.minimum(x0+1, w-1), np.minimum(y0+1, h-1)
    x -= x0
    y -= y0
    result = np.zeros((*x.shape, 4), dtype=np.float32)
    rgb, alpha = result[..., :3], result[..., 3]
    for xx, yy, weight in ((x0, y0, (1-x)*(1-y)), (x1, y0, x*(1-y)),
                           (x0, y1, (1-x)*y), (x1, y1, x*y)):
        pixel = source[yy, xx]
        weight *= pixel[..., 3]
        rgb += pixel[..., :3] * weight[..., None]
        alpha += weight
    np.divide(rgb, alpha[..., None], out=rgb, where=alpha[..., None] > 0)
    return np.rint(result).astype(np.uint8)


class Distortion:
    def __init__(self, kind, params, fps):
        self.kind = kind

        def value(key, default, low, high):
            return number(params.pop(key, default), key, low, high)

        if kind == "warp":
            center = params.pop("center", [.5, .5])
            if not isinstance(center, list) or len(center) != 2:
                raise ValueError("center 需要两个归一化坐标")
            self.center = tuple(number(v, "center", 0, 1) for v in center)
            self.radius = value("radius", .75, .000001, 3)
            self.twist = math.radians(value("twist", 0, -720, 720))
            self.stretch = value("stretch", 0, -.9, .9)
            self.wave = value("wave", 0, -512, 512)
            if self.wave:
                self.wavelength = value("wavelength", 120, 2, 16384)
            elif not self.twist and not self.stretch:
                raise ValueError("twist、stretch 或 wave 至少一项非零")
        else:
            default = min(2, fps/4) if kind == "shake" else 0
            self.frequency = value("frequency", default, 0, fps/2)
            if self.frequency >= fps/2:
                raise ValueError("frequency 须小于帧率的一半")
            if kind == "shake":
                self.x = value("x", 2, 0, 64)
                self.y = value("y", 1, 0, 64)
                if not self.frequency or not (self.x or self.y):
                    raise ValueError("微晃需要非零频率和位移")
            else:
                distance = value("distance", 2, 0, 128)
                if not distance:
                    raise ValueError("distance 须大于零")
                angle = math.radians(value("angle", 0, -360, 360))
                self.x, self.y = distance*math.cos(angle), distance*math.sin(angle)
        if params:
            raise ValueError(f"不支持的参数 {sorted(params)}")

    def apply(self, image, amount, elapsed):
        if self.kind == "warp":
            return self._warp(image, amount)
        phase = math.tau * self.frequency * elapsed
        if self.kind == "shake":
            return _shift(image, self.x*amount*math.cos(phase), self.y*amount*math.sin(phase))
        magnitude = amount * math.cos(phase)
        return _split(image, self.x*magnitude, self.y*magnitude)

    def _warp(self, image, amount):
        # Compute inverse coordinates in strips, keeping memory bounded on 4K frames.
        w, h = image.size
        cx, cy = self.center[0]*(w-1), self.center[1]*(h-1)
        radius = self.radius * min(w, h)
        left, right = max(0, math.floor(cx-radius)), min(w, math.ceil(cx+radius)+1)
        bottom = min(h, math.ceil(cy+radius)+1)
        dx = np.arange(left, right, dtype=np.float32) - cx
        source = np.asarray(image)
        result = image.copy()
        for top in range(max(0, math.floor(cy-radius)), bottom, 64):
            dy = np.arange(top, min(top+64, bottom), dtype=np.float32)[:, None] - cy
            u = np.maximum(0, 1 - np.hypot(dx, dy)/radius)
            weight = amount * u*u*(3-2*u)
            angle = self.twist * weight
            scale = 1 - self.stretch * weight
            cos, sin = np.cos(angle)*scale, np.sin(angle)*scale
            x = cx + dx*cos + dy*sin
            y = cy - dx*sin + dy*cos
            if self.wave:
                x -= self.wave * weight * np.sin(dy * (math.tau/self.wavelength))
            strip = Image.fromarray(_sample(source, x, y))
            result.paste(strip, (left, top), Image.fromarray(weight > 0))
        return result
