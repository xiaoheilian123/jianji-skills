"""Place a moving recollection on one side of a continuous base shot."""
from fractions import Fraction

from roughcut import number
from visual_edit import fields
from split_screen import _motion


def build(spec, frames, fps, width, height):
    """First and dissolve are segment-local output frames. Start is source seconds."""
    fields(spec, {"side", "boundary", "feather", "shots", "dissolve"})
    side = spec.get("side", "right")
    if side not in ("left", "right"):
        raise ValueError("side 选 left 或 right，指回忆所在侧")
    boundary = float(number(spec.get("boundary", .5)))
    feather = float(number(spec.get("feather", .05)))
    if not 0 < round(boundary * width) < width or feather > 1:
        raise ValueError("boundary 须在画幅内部，feather 为短边比例 0 到 1")
    # Mask direction describes the moving reveal edge, not the visible side.
    mask = dict(type="linear", center=[boundary, .5], feather=feather,
                direction="left" if side == "right" else "right")
    offset = boundary / 2 if side == "right" else (boundary - 1) / 2
    shots = spec.get("shots")
    if not isinstance(shots, list) or len(shots) < 2:
        raise ValueError("单侧动态回忆至少需要两镜 shots")
    default = spec.get("dissolve", max(2, round(fps / 4)))
    if type(default) is not int or default < 2:
        raise ValueError("dissolve 为至少两帧的整数")
    firsts, overlaps = [], []
    for i, shot in enumerate(shots):
        fields(shot, {"source", "start", "first", "motion", "effects", "note", "dissolve"})
        first = shot.get("first", round(Fraction(i * frames, len(shots))))
        if (type(first) is not int or not 0 <= first < frames
                or (first <= firsts[-1] if i else first != 0)):
            raise ValueError("first 须从 0 开始，在段内按整数帧严格递增")
        overlap = shot.get("dissolve", default if i else 0)
        if type(overlap) is not int or (overlap < 2 if i else "dissolve" in shot):
            raise ValueError("首镜不填 dissolve，后续镜头叠化至少两帧")
        firsts.append(first)
        overlaps.append(overlap)

    layers = []
    for i, (shot, first) in enumerate(zip(shots, firsts)):
        following = i + 1 < len(shots)
        next_first = firsts[i+1] if following else frames
        if first + overlaps[i] >= next_first:
            raise ValueError(f"回忆第 {i+1} 镜叠化后至少留一帧独立画面，请缩短 dissolve 或推迟下一镜")
        stop = next_first + overlaps[i+1] if following else frames
        start = number(shot.get("start", 0))
        duration = (stop - first) / fps
        layer = dict(source=shot["source"], start=float(start),
                     end=float(start + Fraction(stop-first) / number(fps)), at=first/fps,
                     motion=_motion(shot.get("motion", {}), duration, "x", offset),
                     mask=mask.copy())
        if following:
            layer["dissolve_next"] = True
        for key in ("effects", "note"):
            if key in shot:
                layer[key] = shot[key]
        layers.append(layer)
    return layers
