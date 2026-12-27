"""Compile independent, overlapping screen windows. Media I/O stays in segments.py."""
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reveal import pair, pulse
from roughcut import number
from visual_edit import Mask, Motion, fields


def align_points(spec, width, height):
    """Solve a similarity transform between two ordered, normalized landmark pairs."""
    fields(spec, {"from", "to"})

    def measure(points):
        if not isinstance(points, list) or len(points) != 2:
            raise ValueError("对位需要两个有顺序的参考点")
        a, b = map(pair, points)
        x, y = (b[0]-a[0])*width, (b[1]-a[1])*height
        if math.hypot(x, y) < 1:
            raise ValueError("对位参考点至少相距一个像素")
        return a, math.hypot(x, y), math.atan2(y, x)

    source, length, angle = measure(spec["from"])
    target, span, tilt = measure(spec["to"])
    key = dict(time=0, x=target[0]-source[0], y=target[1]-source[1],
               scale=span/length, rotation=math.degrees(tilt-angle))
    return dict(anchor=source, keyframes=[key])


def build(spec, frames, fps, width, height):
    """Each card runs its own clock. Later array entries paint over earlier ones."""
    style = {"flash", "flash_frames", "peak", "outer_stroke"}
    fields(spec, {"cards", "cuts"} | style)
    cards = spec["cards"]
    if not isinstance(cards, list) or not cards:
        raise ValueError("collage.cards 需要至少一个窗口")
    if type(frames) is not int or frames < 1 or not 1 <= number(fps) <= 240:
        raise ValueError("拼贴需要正整数帧数和 1–240 fps")
    cuts = spec.get("cuts")
    if "cuts" in spec and (not isinstance(cuts, list) or len(cuts) != len(cards)
                           or any(type(k) is not int for k in cuts)
                           or any(a > b for a, b in zip(cuts, cuts[1:]))):
        raise ValueError("拼贴 cuts 每窗一个非递减的整数入点，不含段尾")
    layers = []
    for i, card in enumerate(cards):
        fields(card, {"source", "start", "first", "stop", "center", "size",
                      "motion", "align", "note"} | style)
        if cuts is not None and "first" in card:
            raise ValueError("拼贴 cuts 与单窗 first 不能同时指定")
        first = cuts[i] if cuts is not None else card.get("first", 0)
        stop = card.get("stop", frames)
        if type(first) is not int or type(stop) is not int or not 0 <= first < stop <= frames:
            raise ValueError(f"第 {i+1} 窗需在段内，使用整数帧 [first,stop)")
        name = card["source"]
        start = float(number(card.get("start", 0)))
        if not isinstance(name, str) or not name.strip() or "\0" in name:
            raise ValueError("每窗需提供素材路径")
        if name.lower().endswith(".png") and start:
            raise ValueError("PNG 只接受素材起点 0")
        end = start + (stop-first)/fps
        duration = float(number(end)-number(start))
        if duration <= 0:
            raise ValueError("无效的素材区间")
        center, size = pair(card.get("center", [.5, .5])), pair(card.get("size", [1, 1]))
        for c, d, pixels in zip(center, size, (width, height)):
            if round((c+d/2)*pixels) == round((c-d/2)*pixels):
                raise ValueError(f"第 {i+1} 窗没有可见像素")
        mask = dict(type="rectangle", center=center, size=size)
        opts = {**{k: spec[k] for k in style if k in spec}, **card}
        if "outer_stroke" in opts and opts["outer_stroke"] is not False:
            mask["outer_stroke"] = opts["outer_stroke"]
        Mask(mask, duration)
        layer = dict(source=name, start=start, end=end, at=first/fps, mask=mask)
        if "align" in card and "motion" in card:
            raise ValueError("同一窗只选 align 或 motion")
        if "align" in card or "motion" in card:
            motion = align_points(card["align"], width, height) if "align" in card else card["motion"]
            Motion(motion, duration)
            layer["motion"] = motion
        grade = pulse(opts.get("flash", 0), opts.get("flash_frames", 2),
                      opts.get("peak", 0), stop-first, fps, duration)
        if grade:
            layer["effects"] = {"grade": grade}
        if "note" in card:
            if not isinstance(card["note"], str):
                raise ValueError("note 需要文字")
            layer["note"] = card["note"]
        layers.append(layer)
    return layers
