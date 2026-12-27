"""Compile independently timed moving rectangles using the existing collage clocks."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collage
from reveal import pair
from visual_edit import Mask, fields


def build(spec, frames, fps, width, height):
    """Panel frame numbers are relative to each card's own first visible frame."""
    shared = {"outer_stroke", "mode", "flash", "flash_frames", "peak"}
    fields(spec, {"cards", "cuts"} | shared)
    cards = spec["cards"]
    if not isinstance(cards, list) or not cards:
        raise ValueError("windows.cards 需要至少一个动态窗")
    # Keep media clocks, entry flashes, motion and validation identical to collage.
    layout = {k: v for k, v in spec.items() if k not in ("cards", "mode")}
    layout["cards"] = []
    for card in cards:
        fields(card, shared | {"keys", "source", "start", "first", "stop", "motion", "effects", "note"})
        layout["cards"].append({k: v for k, v in card.items() if k not in ("keys", "effects", "mode")})
    layers = collage.build(layout, frames, fps, width, height)
    for card, layer in zip(cards, layers, strict=True):
        keys = card.get("keys")
        if not isinstance(keys, list) or not keys:
            raise ValueError("动态窗需要非空 keys 数组")
        panel = layer["mask"]
        panel.pop("center")
        panel.pop("size")
        panel.update(type="panel", mode=card.get("mode", spec.get("mode", "crop")), keyframes=[])
        duration = layer["end"] - layer["start"]
        count = round(duration * fps)
        for key in keys:
            fields(key, {"frame", "center", "size"})
            frame = key.get("frame")
            if type(frame) is not int or not 0 <= frame < count:
                raise ValueError("动态窗 frame 须为窗内的局部整数帧")
            size = pair(key.get("size"))
            if size[0]*width < 1 or size[1]*height < 1:
                raise ValueError("动态窗宽高不得小于一个像素")
            panel["keyframes"].append(dict(time=frame/fps,
                                            center=key.get("center", [.5, .5]), size=size))
        Mask(panel, duration)
        if "effects" in card:
            effects = card["effects"]
            if not isinstance(effects, dict) or effects.keys() & layer.get("effects", {}).keys():
                raise ValueError("动态窗 effects 须为对象，闪白与 grade 不能同时使用")
            layer.setdefault("effects", {}).update(effects)
    return layers
