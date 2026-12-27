"""Compile staggered, full-canvas cutouts into ordinary storyboard layers."""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-storyboard-edit") / "scripts"))
from roughcut import local_file, number


def fields(obj, required, optional):
    if not isinstance(obj, dict) or required - obj.keys() or obj.keys() - required - optional:
        raise ValueError(f"必填 {sorted(required)}，可选 {sorted(optional)}")


def frame(value):
    if type(value) is not int or value < 0:
        raise ValueError("帧号或帧数须为非负整数")
    return value


def pair(value):
    if (not isinstance(value, list) or len(value) != 2 or
            any(type(n) not in (float, int) or not math.isfinite(n) for n in value)):
        raise ValueError("位移需要两个有限数值")
    return value


def append_scenes(plan, sequence):
    """Leave all base clips, sound and earlier layers intact, even on validation failure."""
    fields(sequence, {"scenes", "end_frame"}, {"radius", "focus_frames", "exit_frames"})
    scenes = sequence["scenes"]
    if not isinstance(scenes, list) or not scenes or not isinstance(plan, dict) or not plan.get("clips"):
        raise ValueError("需要已有主镜和非空 scenes")
    fps = number(plan.get("fps", 24))
    if not fps or not isinstance(plan.get("layers", []), list):
        raise ValueError("fps 须为正，layers 须为数组")
    stop = frame(sequence["end_frame"])
    focus = frame(sequence.get("focus_frames", 4))
    exit_frames = frame(sequence.get("exit_frames", 0))
    radius = sequence.get("radius", .015)
    if not 0 < number(radius) <= Fraction(1, 2):
        raise ValueError("失焦半径须在 (0,0.5]")

    def seconds(n):
        return float(n / fps)

    for scene in scenes:
        fields(scene, {"at", "settle", "layers"}, {"drift"})
    boundaries = [frame(s["at"]) for s in scenes] + [stop - exit_frames]
    layers = []
    for i, scene in enumerate(scenes):
        first, next_at = boundaries[i:i+2]
        ready = frame(scene["settle"])
        if not first < ready < next_at:
            raise ValueError(f"第 {i+1} 幕需满足入场帧 < 到位帧 < 下一幕或退场帧")
        if i and focus > ready - first:
            raise ValueError("旧幕须在新幕到位前完成失焦，请缩短 focus_frames")
        dx, dy = pair(scene.get("drift", [0, 0]))
        if not isinstance(scene["layers"], list) or not scene["layers"]:
            raise ValueError("每幕须有素材层")
        for part in scene["layers"]:
            fields(part, {"source", "from"}, {"delay", "depth", "fade", "note"})
            source = part["source"]
            if not isinstance(source, str) or not source.lower().endswith(".png"):
                raise ValueError("每个纸片层须为本地全画幅静帧 PNG")
            start = first + frame(part.get("delay", 0))
            fade = frame(part.get("fade", 0))
            if start >= ready or start + fade > ready:
                raise ValueError("延迟及淡入须给到位留出时间")
            depth = float(number(part.get("depth", 1)))
            x, y = pair(part["from"])
            keys = [dict(time=0, x=x, y=y), dict(time=seconds(ready-start), x=0, y=0)]
            if fade:
                keys[0]["opacity"] = 0
                if start + fade == ready:
                    keys[1]["opacity"] = 1
                else:
                    keys.insert(1, dict(time=seconds(fade), opacity=1))
            if (dx or dy) and depth and ready < stop - 1:
                # Continue the common camera travel across subsequent entrances.
                keys.append(dict(time=seconds(stop-1-start), x=dx*depth, y=dy*depth))
            item = dict(source=source, start=0, end=seconds(stop-start), at=seconds(start),
                        motion=dict(easing="ease_out", keyframes=keys),
                        note=part.get("note", f"第 {i+1} 幕，成片第 {ready} 帧到位"))
            if next_at < stop:
                ramp = focus if i+1 < len(scenes) else exit_frames-1
                item["effects"] = {"defocus": dict(radius=radius, start=seconds(next_at-start),
                                                    fade_in=seconds(ramp))}
            layers.append(item)
    plan.setdefault("layers", []).extend(layers)
    return layers


def main():
    cli = argparse.ArgumentParser(description="将纸片场景追加到同目录的新分镜，素材相对原分镜定位")
    cli.add_argument("plan")
    cli.add_argument("sequence")
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        original = local_file(args.plan, Path.cwd())
        seq = local_file(args.sequence, Path.cwd())
        out = args.output.absolute()
        if (out.as_posix().startswith("//") or out.parent.resolve(strict=True) != original.parent or out.is_symlink()
                or out.suffix.lower() != ".json" or ":" in out.name or out.is_reserved()):
            raise ValueError("输出须为原分镜同目录下的新 JSON")
        plan = json.loads(original.read_text(encoding="utf-8-sig"))
        sequence = json.loads(seq.read_text(encoding="utf-8-sig"))
        added = append_scenes(plan, sequence)
        for item in added:
            local_file(item["source"], original.parent)
        data = json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False)
        with out.open("x", encoding="utf-8") as f:
            f.write(data + "\n")
        print(json.dumps({"layers_added": len(added), "output": str(out)}, ensure_ascii=False))
    except (KeyError, OSError, ValueError, TypeError, OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
