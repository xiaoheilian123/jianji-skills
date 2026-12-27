"""Append one four-step reveal to a copy of a jianji storyboard."""
import argparse
import json
import math
from pathlib import Path


SHAPES = ("columns", "rows", "grid", "triangles", "circle")


def masks(shape, width, height, inset):
    if shape == "circle":
        # Diameters in fractions of the short side, as seen in the example.
        return [dict(type="ellipse", center=[.5, .5], size=[d / width, d / height])
                for d in (s * min(width, height) for s in (.48, .64, .78, .89))]
    if shape == "triangles":
        corners = [[0, 1], [0, 0], [1, 0], [1, 1], [0, 1]]
        return [dict(type="polygon", points=[a, b, [.5, .5]])
                for a, b in zip(corners, corners[1:])]
    cols, rows = {"columns": (4, 1), "rows": (1, 4), "grid": (2, 2)}[shape]
    w, h = inset
    return [dict(type="rectangle", size=[w / cols, h / rows],
                 center=[.5 + w * ((i % cols + .5) / cols - .5),
                         .5 + h * ((i // cols + .5) / rows - .5)])
            for i in range(4)]


def append_group(plan, source, start, frames, shape, flash, inset):
    if (not isinstance(plan, dict) or not isinstance(plan.get("clips"), list)
            or not plan["clips"] or not isinstance(plan.get("layers", []), list)):
        raise ValueError("需要带 clips 数组的分镜，layers 须为数组")
    fps = plan.get("fps", 24)
    width, height = plan.get("width", 1920), plan.get("height", 1080)
    if type(fps) not in (int, float) or not math.isfinite(fps) or fps <= 0:
        raise ValueError("请先核实分镜 fps")
    if any(type(n) is not int or n < 2 or n % 2 for n in (width, height)):
        raise ValueError("画幅宽高须为正偶数")
    if not math.isfinite(start) or start < 0 or not 0 <= flash <= 1:
        raise ValueError("入点须非负，闪白明度须在 0 到 1 之间")
    if len(frames) != 5 or frames[0] < 0 or any(a >= b for a, b in zip(frames, frames[1:])):
        raise ValueError("传四个递增的入场帧和一个不含的结束帧，从第 0 帧计")
    if any(not 0 < n <= 1 for n in inset) or (shape in ("circle", "triangles") and inset != [1, 1]):
        raise ValueError("仅条带和四格可设可见区域比例，范围 (0, 1]")
    stop = start + (frames[-1] - frames[0]) / fps
    layers = []
    for mask, first, nxt in zip(masks(shape, width, height, inset), frames, frames[1:]):
        # Offset the source too, so all visible pieces show the same instant.
        src_in = start + (first - frames[0]) / fps
        layer = dict(source=source, start=src_in, end=stop, at=first / fps, mask=mask)
        if flash:
            count = nxt - first
            if count < 3:
                raise ValueError("局部闪白至少留三帧，拍距不足可用 --flash 0")
            duration = count / fps
            rise = ((count - 1) // 2) / fps
            grade = dict(brightness=flash, fade_in=rise, fade_out=duration - rise)
            # Let the editor use the exact remaining duration for the last layer.
            if nxt < frames[-1]:
                grade["end"] = duration
            layer["effects"] = {"grade": grade}
        layers.append(layer)
    plan.setdefault("layers", []).extend(layers)
    return stop


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path, help="与原分镜同目录的新 JSON")
    parser.add_argument("--source", type=Path, required=True, help="新镜视频，按当前工作目录定位")
    parser.add_argument("--start", type=float, required=True, help="新镜第一块入点，素材秒")
    parser.add_argument("--frames", type=int, nargs=5, required=True, help="成片四次出现帧和结束帧")
    parser.add_argument("--shape", choices=SHAPES, required=True)
    parser.add_argument("--flash", type=float, default=.4, help="局部 HSL 明度偏移，0 关闭")
    parser.add_argument("--inset", nargs=2, type=float, default=[1, 1], help="条带或四格的可见宽高比例")
    args = parser.parse_args()
    try:
        if args.plan.resolve().parent != args.output.resolve().parent or args.output.suffix.lower() != ".json":
            raise ValueError("请在原分镜同目录另存新 JSON，以保留相对引用")
        if not args.source.is_file():
            raise ValueError("找不到新镜视频")
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        stop = append_group(plan, args.source.resolve().as_posix(), args.start,
                            args.frames, args.shape, args.flash, args.inset)
        content = json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False)
        with args.output.open("x", encoding="utf-8") as file:
            file.write(content + "\n")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(dict(plan=str(args.output), frames=args.frames, next_source_start=stop),
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
