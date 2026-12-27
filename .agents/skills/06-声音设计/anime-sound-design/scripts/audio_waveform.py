"""Draw a centered, time-domain audio envelope without modifying the soundtrack."""
import re

import numpy as np
from PIL import Image, ImageColor, ImageDraw

from beat_marks import RATE, read_mono
from effects import number
from roughcut import number as seconds


class Waveform:
    def __init__(self, spec, size, ff, resolve_file, at, duration):
        opts = dict(spec)
        audio = resolve_file(opts.pop("audio"))
        offset = seconds(opts.pop("offset", float(at)))
        if not 0 < duration <= 600:
            raise ValueError("波形要求正时长且单层不超过 600 秒")
        self.size = w, h = size
        self.y = round(number(opts.pop("y", .5), "y", 0, 1) * (h-1))
        self.height = number(opts.pop("height", .09), "height", 0, 1) * h / 2
        span = number(opts.pop("span", .94), "span", .01, 1) * (w-1)
        count = number(opts.pop("dots", min(161, max(2, w//5))), "dots", 2, w, True)
        self.width = number(opts.pop("width", max(1, round(w/750))), "width", 1, w, True)
        if self.width * (count-1) > span or self.y + self.height > h or self.y < self.height or not self.height:
            raise ValueError("波形越界或点线过密，请调整高度、位置、点数或线宽")
        self.x = np.rint(np.linspace((w-1-span)/2, (w-1+span)/2, count)).astype(int).tolist()
        self.gain = number(opts.pop("gain", 2), "gain", 0.01, 100)
        color = opts.pop("color", "#FFFFFF")
        if not isinstance(color, str) or not re.fullmatch("#[0-9a-fA-F]{6}", color):
            raise ValueError("波形 color 须为 #RRGGBB")
        self.color = ImageColor.getrgb(color)
        window = number(opts.pop("window", .18), "window", .01, 2)
        if opts:
            raise ValueError(f"不支持的波形字段 {sorted(opts)}")
        block = max(1, round(window * RATE / count))
        self.window = block * count
        self.shape = count, block
        samples = read_mono(ff, audio, offset, duration)
        n = round(duration * RATE)
        if len(samples) < n-2 or not len(samples) or not np.isfinite(samples).all():
            raise ValueError("波形音轨长度不足或采样无效")
        # Silence outside the request prevents the preceding shot bleeding into the waveform.
        self.data = np.pad(samples[:n], (self.window//2, self.window + 2))
        self.last = n

    def render(self, t):
        i = min(self.last, max(0, round(t * RATE)))
        data = self.data[i:i+self.window].reshape(self.shape)
        level = np.minimum(1., self.gain * np.sqrt(np.mean(data*data, axis=1)))
        image = Image.new("RGBA", self.size)
        draw = ImageDraw.Draw(image)
        for x, dy in zip(self.x, np.rint(level*self.height).astype(int).tolist()):
            draw.line((x, self.y-dy, x, self.y+dy), fill=self.color, width=self.width)
        return image
