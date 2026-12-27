"""Reassemble strips of one moving image, retaining a single playback clock."""
from pathlib import Path
import sys

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(n) / "scripts") for n in
                ("anime-storyboard-edit", "anime-motion-design", "anime-visual-effects")]
from effects import number
from motion import _ease
from roughcut import number as seconds


def _per_strip(value, n, name):
    if not isinstance(value, list):
        return [value] * n
    if len(value) != n:
        raise ValueError(f"{name} 数量须与 cuts 一致")
    return value


class SliceMotion:
    """A cut is the off-screen frame. cut + travel is the first aligned frame."""
    def __init__(self, params, fps, frames):
        allowed = {"axis", "cuts", "travel", "direction", "limits", "easing"}
        if not isinstance(params, dict) or params.keys() - allowed:
            raise ValueError("切片只支持 axis、cuts、travel、direction、limits 和 easing")
        self.fps = number(fps, "fps", 1, 240)
        if type(frames) is not int or frames < 2:
            raise ValueError("切片回拼至少需要两帧")
        axis = params.get("axis", "columns")
        if axis not in ("columns", "rows"):
            raise ValueError("axis 须为 columns 或 rows")
        self.vertical = axis == "columns"
        sides = ("down", "up") if self.vertical else ("right", "left")
        cuts = params.get("cuts")
        if not isinstance(cuts, list) or not cuts:
            raise ValueError("cuts 需要按画面顺序填写每条的起始帧")
        count = len(cuts)
        edges = params.get("limits", [i / count for i in range(count + 1)])
        if (not isinstance(edges, list) or len(edges) != count + 1
                or edges[0] != 0 or edges[-1] != 1
                or any(number(x, "limits", 0, 1) >= number(y, "limits", 0, 1)
                       for x, y in zip(edges, edges[1:]))):
            raise ValueError("limits 须从 0 严格递增至 1，长度为条数加一")
        self.edges = tuple(edges)
        direction = params.get("direction", "alternate")
        directions = ([sides[i % 2] for i in range(count)] if direction == "alternate"
                      else _per_strip(direction, count, "direction"))
        travel = _per_strip(params.get("travel"), count, "travel")
        easing = params.get("easing", "ease_out")
        if isinstance(easing, list) and len(easing) == 4 and all(type(x) in (int,float) for x in easing):
            easing = [easing] * count
        easing = _per_strip(easing, count, "easing")
        self.tracks = []
        for i, (cut, span, side, curve) in enumerate(zip(cuts, travel, directions, easing)):
            number(cut, "cuts", 0, frames-2, True)
            number(span, "travel", 1, frames-1-cut, True)
            if side not in sides:
                raise ValueError(f"第 {i+1} 条的运动方向须为 {sides[0]} 或 {sides[1]}")
            self.tracks.append((cut, span, -1 if side == sides[0] else 1, _ease(curve)))
        self.settled = max(cut + span for cut, span, _, _ in self.tracks)

    def boundaries(self, width, height):
        across = width if self.vertical else height
        edges = [round(x * across) for x in self.edges]
        if any(a >= b for a, b in zip(edges, edges[1:])):
            raise ValueError("某条切片在输出尺寸下不足一个像素")
        return edges

    def apply(self, image, amount, t):
        # Fractional frame rates may put the exact endpoint a few ulps early.
        frame = round(t * self.fps, 9)
        if not amount or frame >= self.settled:
            return image
        w, h = image.size
        edges = self.boundaries(w, h)
        length = h if self.vertical else w
        out = Image.new("RGBA", image.size)
        for a, b, (cut, span, sign, ease) in zip(edges, edges[1:], self.tracks):
            progress = min(1, max(0, (frame-cut)/span))
            # Snap subpixel solver noise so exact integer shifts preserve RGBA bytes.
            delta = round(sign * length * amount * (1 - ease(progress)), 5)
            if abs(delta) >= length:
                continue
            box = (a, 0, b, h) if self.vertical else (0, a, w, b)
            strip = image.crop(box)
            dx, dy = (0, delta) if self.vertical else (delta, 0)
            if delta % 1 == 0:
                out.paste(strip, (box[0]+int(dx), box[1]+int(dy)))
            else:
                # One transparent border pixel gives partial coverage at the moving edge.
                # Pillow interpolates RGBA in premultiplied space, avoiding color spill.
                padded = ImageOps.expand(strip, 1, (0, 0, 0, 0))
                strip = padded.transform(strip.size, Image.Transform.AFFINE,
                                         (1, 0, 1-dx, 0, 1, 1-dy), Image.Resampling.BILINEAR)
                out.paste(strip, box)
        return out


def build(options, frames, fps, w, h):
    """Emit one layer for all strips, preserving the caller's other effects."""
    params = dict(options)
    source = params.pop("source", None)
    if not isinstance(source, str) or not source.strip():
        raise ValueError("切片需要新镜视频或全幅 PNG")
    start = float(seconds(params.pop("start", 0)))
    if start and source.lower().endswith(".png"):
        raise ValueError("PNG 切片须从 0 开始")
    effects = params.pop("effects", {})
    if not isinstance(effects, dict) or "slices" in effects:
        raise ValueError("effects 须为对象且不得重复声明 slices")
    SliceMotion(params, fps, frames).boundaries(w, h)
    return [dict(source=source, start=start, end=start+frames/fps, at=0,
                 effects=dict(effects, slices=params))]
