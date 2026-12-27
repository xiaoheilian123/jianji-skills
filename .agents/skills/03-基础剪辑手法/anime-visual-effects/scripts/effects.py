"""Optional, shot-local exposure, echo, color and light stages."""
from collections import deque
import math

from PIL import Image, ImageFilter


LOOKS = ("grade", "glow", "light_leak", "vignette")
DISTORTIONS = ("warp", "shake", "rgb_split")
OPTICS = ("radial_blur", "radial_split", "bokeh")
STAGES = ("motion_blur", "echo", "defocus", *DISTORTIONS, *OPTICS, "spin_blur", "iris", *LOOKS,
          "lens_flare", "exposure_curve", "film", "slices")
TIMING = {"start", "end", "fade_in", "fade_out"}


def number(x, field, lo, hi, integer=False):
    if type(x) not in ((int,) if integer else (int, float)) or not lo <= x <= hi:
        raise ValueError(f"{field} 须为 {lo} 到 {hi} 的{'整数' if integer else '数值'}")
    return x


class Window:
    """The interval is relative to the retimed shot, never to the source file."""

    def __init__(self, spec, duration, fps, frames):
        self.start = number(spec.get("start", 0), "start", 0, duration)
        self.end = number(spec.get("end", duration), "end", 0, duration)
        self.rise = number(spec.get("fade_in", 0), "fade_in", 0, duration)
        self.fall = number(spec.get("fade_out", 0), "fade_out", 0, duration)
        if self.end <= self.start or self.rise + self.fall > self.end - self.start + 1e-9:
            raise ValueError("效果区间或渐变时长无效")
        first = math.ceil(self.start * fps - 1e-9)
        if first / fps < self.start:
            first += 1
        if self.rise and first / fps == self.start:
            first += 1  # A fade starts at zero; the next frame must still be inside the window.
        if first >= frames or first / fps >= self.end:
            raise ValueError("效果区间没有非零权重的输出帧，请延长区间或取消渐入")

    def weight(self, t):
        if not self.start <= t < self.end:
            return 0
        up = (t - self.start) / self.rise if self.rise else 1
        down = (self.end - t) / self.fall if self.fall else 1
        return min(1, up, down)


class FocusWindow:
    """Bokeh at shot boundaries with at least one fully sharp output frame."""

    def __init__(self, params, fps, frames):
        self.fps = fps
        self.last = frames - 1
        self.head = number(params.pop("in_frames", 0), "in_frames", 0, self.last, True)
        self.tail = number(params.pop("out_frames", 0), "out_frames", 0, self.last, True)
        if not 0 < self.head + self.tail <= self.last:
            raise ValueError("入焦与出焦至少开启一端，且中间须留清晰帧")

    def weight(self, t):
        i = round(t * self.fps)
        if not 0 <= i <= self.last:
            return 0
        if i < self.head:
            return 1 - i / self.head
        if i > self.last - self.tail:
            return 1 - (self.last - i) / self.tail
        return 0


def average(samples):
    """Weighted mean in premultiplied alpha, so transparent edges stay clean."""
    total = 0.0
    for image, weight in samples:
        if not weight:
            continue
        value = image.convert("RGBa")
        total += weight
        result = value if total == weight else Image.blend(result, value, weight / total)
    return result.convert("RGBA")


class Blur:
    def __init__(self, params):
        self.samples = number(params.pop("samples", 5), "samples", 2, 24, True)
        if "distance" in params:
            length = number(params.pop("distance"), "distance", 0, 512)
            angle = math.radians(number(params.pop("angle", 0), "angle", -360, 360))
            self.offset = length * math.cos(angle), length * math.sin(angle)
        else:
            self.offset = None
            self.shutter = number(params.pop("shutter", 0.5), "shutter", 0, 1)
        if params:
            raise ValueError(f"不支持的模糊参数 {sorted(params)}")

    def apply(self, sample, image, t, step, end, amount):
        if not amount:
            return image
        if self.offset is None:
            # Sample only inside this output frame's exposure. The decoder is forward-only.
            width = min(end - t, self.shutter * amount * step)
            if not width:
                return image
            return average((sample(t + width * (i + 0.5) / self.samples), 1)
                           for i in range(self.samples))
        import numpy as np
        dx, dy = self.offset
        # Extend edge pixels instead of revealing black around the original frame.
        px, py = math.ceil(abs(dx) / 2), math.ceil(abs(dy) / 2)
        padded = Image.fromarray(np.pad(np.asarray(image), ((py, py), (px, px), (0, 0)), "edge"))

        def shifted(i):
            f = (i / (self.samples - 1) - 0.5) * amount
            return padded.transform(image.size, Image.Transform.AFFINE, (1, 0, px+dx*f, 0, 1, py+dy*f),
                                   Image.Resampling.BILINEAR)
        return average((shifted(i), 1) for i in range(self.samples))


class Defocus:
    """Scale a Gaussian radius by the timing envelope, retaining straight RGBA."""
    def __init__(self, params):
        self.radius = number(params.pop("radius", .015), "radius", 0, .5)
        if not self.radius or params:
            raise ValueError("失焦仅接受大于 0 的 radius 和时间参数")

    def apply(self, image, amount):
        radius = self.radius * min(image.size) * amount
        return image.convert("RGBa").filter(ImageFilter.GaussianBlur(radius)).convert("RGBA")


class Echo:
    def __init__(self, params):
        self.count = number(params.pop("count", 3), "count", 1, 6, True)
        self.spacing = number(params.pop("spacing", 2), "spacing", 1, 12, True)
        self.strength = number(params.pop("strength", 0.3), "strength", 0, 1)
        self.decay = number(params.pop("decay", 0.6), "decay", 0, 1)
        self.span = self.count * self.spacing
        if self.span > 12 or params:
            raise ValueError("残影缓存最多 12 帧，仅支持 count、spacing、strength、decay")

    def apply(self, history, image, amount):
        # Store only clean frames; feeding a previous blend back would create an infinite trail.
        taps = [(history[-delay], self.decay ** i)
                for i, delay in enumerate(range(self.spacing, len(history)+1, self.spacing))]
        history.append(image)
        if not taps or not self.strength or not amount:
            return image
        mix = self.strength * amount
        scale = mix / sum(w for _, w in taps)
        return average([(image, 1 - mix)] + [(frame, w * scale) for frame, w in taps])


class Effects:
    def __init__(self, spec, duration, fps, frames, resolve_file):
        if not isinstance(spec, dict):
            raise ValueError("不支持的字段格式，effects 须为效果名到参数的对象")
        if extra := spec.keys() - set(STAGES):
            raise ValueError(f"不支持的字段 effects.{sorted(extra)}")
        self.step = 1 / float(fps)
        self.stages = {}
        for name in STAGES:
            if name not in spec:
                continue
            try:
                cfg = spec[name]
                if not isinstance(cfg, dict):
                    raise ValueError("效果参数须为对象")
                params = {key: value for key, value in cfg.items() if key not in TIMING}
                if name == "bokeh" and params.keys() & {"in_frames", "out_frames"}:
                    if cfg.keys() & TIMING:
                        raise ValueError("按帧换焦不能混用 start/end/fade_in/fade_out")
                    window = FocusWindow(params, float(fps), frames)
                else:
                    window = Window(cfg, duration, float(fps), frames)
                if name == "motion_blur":
                    stage = Blur(params)
                elif name == "echo":
                    stage = Echo(params)
                elif name == "defocus":
                    stage = Defocus(params)
                elif name in DISTORTIONS:
                    from distortion import Distortion
                    stage = Distortion(name, params, float(fps))
                elif name in OPTICS:
                    from optics import Optical
                    stage = Optical(name, params)
                elif name == "spin_blur":
                    from spin_blur import SpinBlur
                    stage = SpinBlur(params)
                elif name == "iris":
                    from iris import Iris
                    stage = Iris(params, window.end - window.start, self.step)
                elif name == "lens_flare":
                    from lens_flare import LensFlare
                    stage = LensFlare(params, window.end - window.start)
                elif name == "film":
                    from film import Film
                    stage = Film(params, float(fps))
                elif name == "slices":
                    import sys
                    from pathlib import Path
                    root = str(Path(__file__).resolve().parents[3])
                    if root not in sys.path:
                        sys.path.insert(0, root)
                    from skill_paths import skill_dir
                    folder = str(skill_dir("anime-mask-beat") / "scripts")
                    if folder not in sys.path:
                        sys.path.insert(0, folder)
                    from slice_motion import SliceMotion
                    stage = SliceMotion(params, float(fps), frames)
                elif name == "exposure_curve":
                    from exposure_curve import ExposureCurve
                    stage = ExposureCurve(params, window.end - window.start)
                else:
                    from looks import Look
                    stage = Look(name, params, resolve_file)
                self.stages[name] = window, stage
            except (ValueError, OSError) as exc:
                raise ValueError(f"effects.{name}: {exc}") from exc

    def renderer(self, sample):
        """Keep history only for an active decoder, never on the persistent shot plan."""
        if not self.stages:
            return sample
        history = deque(maxlen=self.stages["echo"][1].span) if "echo" in self.stages else None

        def render(t):
            image = sample(t)
            for name, (window, stage) in self.stages.items():
                amount = window.weight(t)
                if name == "motion_blur":
                    image = stage.apply(sample, image, t, self.step, window.end, amount)
                elif name == "echo":
                    if window.start <= t < window.end:
                        image = stage.apply(history, image, amount)
                    elif history:
                        history.clear()
                elif amount and name == "slices":
                    image = stage.apply(image, amount, t)
                elif amount and name in (*DISTORTIONS, "exposure_curve", "iris", "lens_flare", "film"):
                    image = stage.apply(image, amount, t - window.start)
                elif amount:
                    image = stage.apply(image, amount)
            return image
        return render
