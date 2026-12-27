"""Animate gain in stops and a linear-light pedestal on straight-alpha sRGB."""
from bisect import bisect_right
from pathlib import Path
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-motion-design") / "scripts"))
from motion import _ease
from effects import number


def linear(x):
    return x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4


def encoded(x):
    x = min(1, max(0, x))
    return 12.92 * x if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055


LINEAR = tuple(linear(i / 255) for i in range(256))


class ExposureCurve:
    def __init__(self, params, duration):
        keys = params.get("keyframes")
        if params.keys() - {"keyframes", "easing"} or not isinstance(keys, list) or not keys:
            raise ValueError("需要非空 keyframes 数组和可选 easing")
        self.ease = _ease(params.get("easing", "linear"))
        limits = {"exposure": 16, "offset": 1}
        self.tracks = {key: [] for key in limits}
        previous = -1
        for key in keys:
            if (not isinstance(key, dict) or key.keys() - {"time", *limits}
                    or not key.keys() & limits.keys()):
                raise ValueError("关键帧须给 time 及 exposure 或 offset")
            t = number(key.get("time"), "time", 0, duration + 1e-9)
            if t <= previous:
                raise ValueError("关键帧时间须严格递增")
            previous = t
            for prop, bound in limits.items():
                if prop in key:
                    self.tracks[prop].append((t, number(key[prop], prop, -bound, bound)))

    def value(self, prop, t):
        points = self.tracks[prop]
        if not points:
            return 0
        i = bisect_right(points, t, key=lambda p: p[0])
        if not i:
            return points[0][1]
        if i == len(points):
            return points[-1][1]
        a, left = points[i - 1]
        b, right = points[i]
        return left + (right - left) * self.ease((t - a) / (b - a))

    def apply(self, image, amount, t):
        exposure, offset = self.value("exposure", t), self.value("offset", t)
        if not amount or (not exposure and not offset):
            return image
        # One 256-entry LUT per frame. Blend the timing envelope in display space.
        gain = 2 ** exposure
        table = [round(i + amount * (255 * encoded(x * gain + offset) - i))
                 for i, x in enumerate(LINEAR)]
        output = image.point(table * 3 + list(range(256)))
        alpha = image.getchannel("A")
        if alpha.getextrema()[0] == 0:
            output = Image.composite(output, image, alpha.point([0] + [255] * 255))
        return output
