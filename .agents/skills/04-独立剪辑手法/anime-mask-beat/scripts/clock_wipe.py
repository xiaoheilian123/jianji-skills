"""Append a clock wipe and an optional transparent hand to a storyboard copy."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(name) / "scripts") for name in
                ("anime-visual-effects", "anime-storyboard-edit")]
from composite import Mask
from roughcut import local_file


def append_clock(plan, source, start, frames, angles, *, pointer=None, center=(.5, .5),
                 sectors=2, radius=.22, offset=90, shutter=.5, samples=5):
    """Use absolute output frames. The exclusive stop's angle lands one frame earlier."""
    if (not isinstance(plan, dict) or not isinstance(plan.get("clips"), list)
            or not plan["clips"] or not isinstance(plan.get("layers", []), list)):
        raise ValueError("需要带 clips 数组的分镜，layers 须为数组")
    fps = plan.get("fps", 24)
    if type(fps) not in (float, int) or not math.isfinite(fps) or fps <= 0:
        raise ValueError("请先核实分镜 fps")
    if type(start) not in (float, int) or not math.isfinite(start) or start < 0:
        raise ValueError("新镜入点须为非负素材秒")
    if (not isinstance(frames, (list, tuple)) or not isinstance(angles, (list, tuple))
            or len(frames) != len(angles) or len(frames) < 2
            or any(type(n) is not int or n < 0 for n in frames)
            or any(a >= b for a, b in zip(frames, frames[1:])) or frames[-1] - frames[-2] < 2):
        raise ValueError("帧号与角度须成对，帧号从零计且严格递增，末段至少两帧")
    if not isinstance(center, (list, tuple)):
        raise ValueError("center 需要两个归一化坐标")
    if (type(shutter) not in (float, int) or not 0 <= shutter <= 1
            or type(samples) is not int or not 2 <= samples <= 24):
        raise ValueError("快门须在 0–1，采样数须为 2–24 的整数")
    for path in [source] + ([] if pointer is None else [pointer]):
        if not isinstance(path, (str, Path)) or not str(path).strip():
            raise ValueError("素材须为非空本地路径")

    at = frames[0] / fps
    duration = (frames[-1] - frames[0]) / fps
    stop = start + duration
    visible = [*frames[:-1], frames[-1] - 1]
    keys = [dict(time=(n - frames[0]) / fps, angle=a) for n, a in zip(visible, angles)]
    mask = dict(type="sector", center=list(center), sectors=sectors,
                radius=radius, offset=offset, keyframes=keys)
    # Validate through the renderer before changing the caller's plan.
    checked = Mask(mask, duration)
    if not math.isclose(checked.sweeps[-1], checked.period, rel_tol=0, abs_tol=1e-9):
        raise ValueError(f"整镜接管前须扫满 {checked.period:g} 度")
    layers = [dict(source=str(source), start=start, end=stop, at=at, mask=mask)]
    if pointer is not None:
        motion = dict(anchor=list(center), keyframes=[
            dict(time=k["time"], rotation=k["angle"]) for k in keys])
        hand = dict(source=str(pointer), start=0, end=duration, at=at, motion=motion)
        if shutter:
            hand["effects"] = dict(motion_blur=dict(shutter=shutter, samples=samples))
        layers.append(hand)
    plan.setdefault("layers", []).extend(layers)
    return stop


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path, help="同目录未占用的新 JSON")
    parser.add_argument("--source", type=Path, required=True, help="新镜视频")
    parser.add_argument("--start", type=float, required=True, help="扇区开始时新镜的素材秒")
    parser.add_argument("--frames", type=int, nargs="+", required=True,
                        help="成片帧号，最后一个为整镜接管帧，不含")
    parser.add_argument("--angles", type=float, nargs="+", required=True,
                        help="与帧号一一对应，向右为零，顺时针为正，末角落在换底前一帧")
    parser.add_argument("--pointer", type=Path, help="同画幅透明指针 PNG 或视频")
    parser.add_argument("--center", type=float, nargs=2, default=(.5, .5))
    parser.add_argument("--sectors", type=int, choices=(1, 2), default=2)
    parser.add_argument("--radius", type=float, default=.22, help="内圈半径占短边比例，0 关闭")
    parser.add_argument("--offset", type=float, default=90, help="内圈相对外圈的角偏移")
    parser.add_argument("--shutter", type=float, default=.5, help="指针快门，0 关闭转动模糊")
    parser.add_argument("--samples", type=int, default=5)
    args = parser.parse_args()
    try:
        original = local_file(str(args.plan), Path.cwd())
        out = args.output.absolute()
        if (out.as_posix().startswith("//") or ":" in out.name or out.is_reserved() or out.is_symlink()
                or out.parent.resolve(strict=True) != original.parent or out.suffix.lower() != ".json"):
            raise ValueError("请在原分镜同目录另存新 JSON，以保留相对引用")
        source = local_file(str(args.source), Path.cwd())
        pointer = local_file(str(args.pointer), Path.cwd()) if args.pointer else None
        plan = json.loads(original.read_text(encoding="utf-8-sig"))
        stop = append_clock(plan, source.as_posix(), args.start, args.frames,
                            args.angles, pointer=pointer.as_posix() if pointer else None,
                            center=args.center, sectors=args.sectors, radius=args.radius,
                            offset=args.offset, shutter=args.shutter, samples=args.samples)
        content = json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as file:
            file.write(content + "\n")
    except (OSError, ValueError, OverflowError) as error:
        parser.error(str(error))
    print(json.dumps(dict(plan=str(args.output), frames=args.frames, next_source_start=stop),
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
