"""Per-shot colour correction and light effects on straight-alpha RGBA frames."""
import colorsys
from functools import lru_cache
import re

import numpy as np
from PIL import Image, ImageChops, ImageFilter


def _number(value, key, low=0, high=1):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"{key} 须为 {low} 到 {high} 之间的数值")
    return float(value)


def _cube(path):
    """Decode a normalized, red-fastest 3D .cube into Pillow's RGB table order."""
    if path.suffix.lower() != ".cube" or path.stat().st_size > 16 * 1024 * 1024:
        raise ValueError("调色表须为不超过 16 MiB 的本地 .cube 文件")
    headers = {"DOMAIN_MIN": [0, 0, 0], "DOMAIN_MAX": [1, 1, 1], "LUT_3D_INPUT_RANGE": [0, 1]}
    seen = set()
    table = None
    count = 0
    with path.open(encoding="utf-8-sig") as file:
        for line_no, line in enumerate(file, 1):
            fields = line.partition("#")[0].split()
            if not fields:
                continue
            key, *args = fields
            if key in headers or key in ("TITLE", "LUT_3D_SIZE"):
                if count or key in seen or not args:
                    raise ValueError(f".cube 第 {line_no} 行表头错误")
                seen.add(key)
                if key == "LUT_3D_SIZE":
                    if len(args) != 1 or not 2 <= int(args[0]) <= 65:
                        raise ValueError(".cube 需要 2 至 65 阶三维表")
                    size = int(args[0])
                    table = np.empty((size ** 3, 3), dtype=np.float32)
                elif key in headers and list(map(float, args)) != headers[key]:
                    raise ValueError(".cube 只支持 0 到 1 的输入域")
                continue
            if table is None or count >= len(table) or len(fields) != 3:
                raise ValueError(f".cube 第 {line_no} 行格式或数据行数错误")
            rgb = tuple(map(float, fields))
            if not all(0 <= value <= 1 for value in rgb):
                raise ValueError(f".cube 第 {line_no} 行输出须在 0 到 1 之间")
            table[count] = rgb
            count += 1
    if table is None or count != len(table):
        raise ValueError(".cube 缺少 LUT_3D_SIZE 或数据行数不足")
    return ImageFilter.Color3DLUT(size, table)


@lru_cache(maxsize=4)
def _correction(exposure, contrast, saturation, temperature, hue, brightness):
    """Bake the RGB and HSL controls once rather than looping over pixels in Python."""
    if (exposure, contrast, saturation, temperature, hue, brightness) == (0, 1, 1, 0, 0, 0):
        return None

    def clamp(x):
        return min(1, max(0, x))

    def channel(x, warmth):
        linear = x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4
        linear *= 2 ** (exposure + warmth)
        encoded = 12.92 * linear if linear <= 0.0031308 else 1.055 * linear ** (1 / 2.4) - 0.055
        return clamp(0.5 + (encoded - 0.5) * contrast)

    def correct(r, g, b):
        rgb = channel(r, temperature), channel(g, 0), channel(b, -temperature)
        h, lightness, sat = colorsys.rgb_to_hls(*rgb)
        return colorsys.hls_to_rgb((h + hue / 360) % 1, clamp(lightness + brightness),
                                   clamp(sat * saturation))

    return ImageFilter.Color3DLUT.generate(33, correct)


class Look:
    """One configured effect. The caller owns timing and fade envelopes."""

    def __init__(self, kind, params, resolve_file):
        fields = {
            "grade": {"exposure", "contrast", "saturation", "temperature", "hue",
                      "brightness", "lut", "lut_strength"},
            "glow": {"threshold", "radius", "intensity"},
            "light_leak": {"center", "radius", "intensity", "color"},
            "vignette": {"center", "radius", "intensity"},
        }
        if not isinstance(kind, str) or kind not in fields or not isinstance(params, dict):
            raise ValueError("调色与光影需要已知类型和参数对象")
        if extra := params.keys() - fields[kind]:
            raise ValueError(f"{kind} 不支持的字段 {extra}")
        self.kind = kind

        def number(key, default, low=0, high=1):
            return _number(params.get(key, default), key, low, high)

        if kind == "grade":
            self.lut_strength = number("lut_strength", 1)
            self.lut = None
            if "lut" in params:
                if not isinstance(params["lut"], str) or not params["lut"].strip():
                    raise ValueError("lut 需要文件路径")
                self.lut = _cube(resolve_file(params["lut"]))
            elif "lut_strength" in params:
                raise ValueError("lut_strength 需要指定 lut")
            self.correction = _correction(
                number("exposure", 0, -4, 4), number("contrast", 1, 0, 3),
                number("saturation", 1, 0, 3), number("temperature", 0, -1, 1),
                number("hue", 0, -180, 180), number("brightness", 0, -1, 1))
            return
        self.intensity = number("intensity", 0.3 if kind == "vignette" else 0.35)
        self.radius = number("radius", {"glow": 0.03, "light_leak": 0.9, "vignette": 1}[kind],
                             0, 0.5 if kind == "glow" else 3)
        if not self.radius:
            raise ValueError("radius 需要大于 0")
        if kind == "glow":
            threshold = number("threshold", 0.7) * 255
            self.gate = [round(255 * self.intensity * max(0, x - threshold) / max(1, 255 - threshold))
                         for x in range(256)]
            return
        center = params.get("center", [0, 0] if kind == "light_leak" else [0.5, 0.5])
        if not isinstance(center, list) or len(center) != 2:
            raise ValueError("center 需要两个归一化坐标")
        self.center = tuple(_number(x, "center") for x in center)
        if kind == "light_leak":
            self.color = params.get("color", "#FFB873")
            if not isinstance(self.color, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", self.color):
                raise ValueError("color 需要 #RRGGBB")
        self.mask = None

    def _radial_mask(self, size):
        if self.mask is None or self.mask.size != size:
            w, h = size
            x = np.arange(w, dtype=np.float32) - self.center[0] * (w - 1)
            y = np.arange(h, dtype=np.float32) - self.center[1] * (h - 1)
            d = np.hypot(x, y[:, None]) / max(1e-8, self.radius * min(size))
            np.minimum(d, 1, out=d)
            smooth = d * d * (3 - 2 * d)
            if self.kind == "light_leak":
                smooth = 1 - smooth
            self.mask = Image.fromarray(np.rint(smooth * (255 * self.intensity)).astype("uint8"))
        return self.mask

    def apply(self, image, amount):
        if not isinstance(image, Image.Image) or image.mode != "RGBA" or min(image.size) <= 0:
            raise ValueError("调色与光影需要非空 RGBA 画面")
        amount = _number(amount, "amount")
        if amount == 0:
            return image
        alpha = image.getchannel("A")
        rgb = image.convert("RGB")
        if self.kind == "grade":
            output = rgb.filter(self.correction) if self.correction else rgb
            if self.lut and self.lut_strength:
                output = Image.blend(output, output.filter(self.lut), self.lut_strength)
        elif self.kind == "glow":
            # Unseen pixels must not contribute to the glow of adjacent visible pixels.
            gate = ImageChops.multiply(rgb.convert("L").point(self.gate), alpha)
            light = Image.composite(rgb, Image.new("RGB", image.size), gate)
            blur = light.filter(ImageFilter.GaussianBlur(self.radius * min(image.size)))
            output = ImageChops.screen(rgb, blur)
        elif self.kind == "light_leak":
            lit = ImageChops.screen(rgb, Image.new("RGB", image.size, self.color))
            output = Image.composite(lit, rgb, self._radial_mask(image.size))
        else:
            output = Image.composite(Image.new("RGB", image.size), rgb, self._radial_mask(image.size))
        if amount != 1:
            output = Image.blend(rgb, output, amount)
        if alpha.getextrema()[0] == 0:
            output = Image.composite(output, rgb, alpha.point([0] + [255] * 255))
        output.putalpha(alpha)
        return output
