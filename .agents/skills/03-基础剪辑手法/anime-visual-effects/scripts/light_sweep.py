"""One movable, feathered stripe or full-frame pulse on a shared solid PNG."""

from roughcut import number
from visual_edit import fields


def build(spec, frames, fps, solid):
    fields(spec, {"direction", "width", "strength", "peak", "feather", "color"})
    direction = spec.get("direction", "down")
    peak = spec.get("peak", (frames - 1) // 2)
    strength = spec.get("strength", 0.65)
    if type(peak) is not int or not 0 < peak < frames - 1 or not 0 < number(strength) <= 1:
        raise ValueError("扫光需至少三帧，peak 在首尾之间，strength 大于 0 且不超过 1")
    end = (frames - 1) / fps
    keys = [dict(time=0, opacity=0), dict(time=peak / fps, opacity=strength), dict(time=end, opacity=0)]
    item = dict(source=solid, start=0, end=frames / fps, at=0, motion={"keyframes": keys})
    if direction == "full":
        if spec.keys() & {"width", "feather"}:
            raise ValueError("全屏闪光无需 width 和 feather")
    else:
        if direction not in ("up", "down", "left", "right"):
            raise ValueError("direction 仅支持 up/down/left/right/full")
        width = spec.get("width", 0.3)
        if not 0 < number(width) <= 1:
            raise ValueError("width 取值 (0,1]")
        vertical = direction in ("up", "down")
        a, b = (0, 1) if direction in ("down", "right") else (1, 0)
        centers = [[0.5, a], [0.5, b]] if vertical else [[a, 0.5], [b, 0.5]]
        item["mask"] = dict(
            type="rectangle",
            size=[1, width] if vertical else [width, 1],
            feather=spec.get("feather", 0.06),
            keyframes=[dict(time=0, center=centers[0]), dict(time=end, center=centers[1])],
        )
    return [item]
