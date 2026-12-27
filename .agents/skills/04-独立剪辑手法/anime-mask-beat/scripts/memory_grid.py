"""Append a four-corner memory sequence to a copy of a storyboard."""
import argparse
import json
from pathlib import Path
import sys

from PIL import Image, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-storyboard-edit") / "scripts"))
from roughcut import local_file, number


# Order is chronological. Each position gives the top-left in half-screen units.
CORNERS = {"br": (1, 1), "bl": (0, 1), "tr": (1, 0), "tl": (0, 0)}


def boundaries(fps, frames=None, beats=None):
    if (frames is None) == (beats is None):
        raise ValueError("指定一组帧号或成片秒数")
    if beats is not None:
        frames = [round(number(sec) * fps) for sec in beats]
    if (len(frames) != 17 or any(type(n) is not int or n < 0 for n in frames)
            or any(a >= b for a, b in zip(frames, frames[1:]))):
        raise ValueError("需 16 个入点和 1 个不含的结束点，量化后须为严格递增的非负帧号")
    return frames


def inspect_png(path, size, foreground=False):
    if path.suffix.lower() != ".png":
        raise ValueError(f"{path} 请先转为全幅静帧 PNG")
    with Image.open(path, formats=["PNG"]) as im:
        if im.size != size or im.is_animated or im.getexif().get(274, 1) != 1:
            raise ValueError(f"{path} 需要正向单帧 PNG，尺寸 {size}")
        alpha = im.convert("RGBA").getchannel("A")
    lo, hi = alpha.getextrema()
    if foreground:
        if not hi or lo == 255:
            raise ValueError("人物前景须有可见主体和透明区域")
        return alpha
    if lo != 255:
        raise ValueError(f"{path} 底图与回忆图须铺满画幅，请先处理透明缺口")


def check_visibility(alpha, order, focus):
    """Map points in each original image to their displayed positions under the foreground."""
    if len(order) != 4 or set(order) != set(CORNERS):
        raise ValueError("四角须各出现一次")
    if not isinstance(focus, list) or len(focus) != 16:
        raise ValueError("重点清单按图片顺序填 16 个 [x,y] 或 null")
    w, h = alpha.width // 2, alpha.height // 2
    coverage = {}
    hidden = []
    for group, name in enumerate(order):
        col, row = CORNERS[name]
        x, y = col * w, row * h
        region = alpha.crop((x, y, x+w, y+h))
        if region.getextrema()[0] == 255:
            raise ValueError(f"前景完全挡住 {name}")
        coverage[name] = round(ImageStat.Stat(region).mean[0] / 255, 4)
        for i in range(group * 4, group * 4 + 4):
            point = focus[i]
            if point is None:
                continue
            if (not isinstance(point, list) or len(point) != 2
                    or any(type(a) not in (float, int) or not 0 <= a <= 1 for a in point)):
                raise ValueError(f"图 {i+1} 的重点须为归一化 [x,y] 或 null")
            px, py = round(point[0]*(w-1)), round(point[1]*(h-1))
            if region.getpixel((px, py)) >= 128:
                hidden.append(f"{i+1}({name})")
    if hidden:
        raise ValueError("前景遮住重点，请调整顺序或构图，图号 " + ", ".join(hidden))
    return coverage


def append_grid(plan, images, foreground, *, background=None, frames=None, beats=None,
                order=tuple(CORNERS), focus=None, vignette=0, glow=0):
    if (not isinstance(plan, dict) or not isinstance(plan.get("clips"), list)
            or not plan["clips"] or not isinstance(plan.get("layers", []), list)):
        raise ValueError("需要含主镜的分镜，layers 须为数组")
    fps = number(plan.get("fps", 24))
    size = plan.get("width", 1920), plan.get("height", 1080)
    if not fps or any(type(n) is not int or n < 2 or n % 2 for n in size):
        raise ValueError("需正帧率，宽高须为正偶数")
    if len(images) != 16:
        raise ValueError("按出场顺序提供四组各四张回忆图")
    cuts = boundaries(fps, frames, beats)
    effects = {}
    for key, value in (("vignette", vignette), ("glow", glow)):
        if number(value) > 1:
            raise ValueError(f"{key} 强度须在 0 到 1 之间")
        if value:
            effects[key] = dict(intensity=value)
    alpha = inspect_png(foreground, size, foreground=True)
    points = [None] * 16 if focus is None else focus
    coverage = check_visibility(alpha, order, points)
    layers = []

    def still(path, first, stop, note):
        return dict(source=path.as_posix(), at=float(first / fps), start=0,
                    end=float((stop - first) / fps), note=note)

    if background is not None:
        inspect_png(background, size)
        layers.append(still(background, cuts[0], cuts[-1], "四分屏回忆卡点，主画面定格"))
    for i, path in enumerate(images):
        inspect_png(path, size)
        name = order[i // 4]
        col, row = CORNERS[name]
        stop = cuts[-1] if i % 4 == 3 else cuts[i+1]
        tile = still(path, cuts[i], stop, f"四分屏回忆卡点，{name} 图 {i+1} [{cuts[i]},{stop})")
        tile["motion"] = dict(keyframes=[dict(time=0, scale=.5, x=col*.5-.25, y=row*.5-.25)])
        layers.append(tile)
    # The editor transforms first, so light is evaluated in screen coordinates.
    if effects:
        for layer in layers:
            layer["effects"] = effects
    layers.append(still(foreground, cuts[0], cuts[-1], "四分屏回忆卡点，原位人物"))
    plan.setdefault("layers", []).extend(layers)
    return dict(frames=cuts, order=list(order), layers_added=len(layers),
                foreground_coverage=coverage, focus_checked=sum(p is not None for p in points))


def main():
    cli = argparse.ArgumentParser(description="四分屏回忆卡点，按四组各四张图依次换图并保留末张")
    cli.add_argument("plan")
    cli.add_argument("output", type=Path, help="与原分镜同目录的新 JSON")
    cli.add_argument("--images", nargs=16, required=True, metavar="PNG")
    cli.add_argument("--foreground", required=True, help="全幅透明人物 PNG")
    cli.add_argument("--background", help="全幅定格 PNG，省略时沿用已排好的底片")
    cli.add_argument("--order", nargs=4, choices=CORNERS, default=list(CORNERS))
    cli.add_argument("--focus", help="包含 16 个重点坐标或 null 的 JSON 数组")
    cli.add_argument("--vignette", type=float, default=0)
    cli.add_argument("--glow", type=float, default=0)
    time = cli.add_mutually_exclusive_group(required=True)
    time.add_argument("--frames", type=int, nargs=17, metavar="N", help="16 个入点帧和结束帧（不含）")
    time.add_argument("--beats", type=float, nargs=17, metavar="S", help="对应 17 个成片绝对秒数")
    args = cli.parse_args()

    def local(name):
        return local_file(name, Path.cwd())

    try:
        src = local(args.plan)
        out = args.output.absolute()
        if (out.as_posix().startswith("//") or ":" in out.name or out.is_reserved() or out.is_symlink()
                or out.parent.resolve(strict=True) != src.parent or out.suffix.lower() != ".json"):
            raise ValueError("请在原分镜同目录另存新 JSON")
        plan = json.loads(src.read_text(encoding="utf-8-sig"))
        focus = None
        if args.focus:
            focus = json.loads(local(args.focus).read_text(encoding="utf-8-sig"))
            if not isinstance(focus, list):
                raise ValueError("重点清单须为数组")
        info = append_grid(plan, [local(p) for p in args.images], local(args.foreground),
                           background=local(args.background) if args.background else None,
                           frames=args.frames, beats=args.beats, order=args.order, focus=focus,
                           vignette=args.vignette, glow=args.glow)
        data = json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False)
        with out.open("x", encoding="utf-8") as f:
            f.write(data + "\n")
        print(json.dumps(dict(output=out.as_posix(), **info), ensure_ascii=False))
    except (ValueError, OverflowError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
