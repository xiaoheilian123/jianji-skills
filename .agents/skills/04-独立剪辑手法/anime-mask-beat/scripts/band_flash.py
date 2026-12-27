"""Compile a locked shot, picture sequence and independent words into ordinary edit plans."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)] + [str(skill_dir(name) / "scripts") for name in
    ("anime-edit-director", "anime-visual-effects", "anime-lyric-design", "anime-storyboard-edit")]
import workflow
from composite import Mask, band_at
from flash_words import make_titles
from memory_grid import inspect_png
from roughcut import local_file, tool
from track_matte import inspect_video
from visual_edit import fields


def cuts(spec, count, frames):
    if "cuts" in spec:
        if "first" in spec or "step" in spec:
            raise ValueError("cuts 与 first/step 只能选一种")
        points = spec["cuts"]
    else:
        first, step = spec.get("first", 0), spec.get("step")
        if type(first) is not int or type(step) is not int or step <= 0:
            raise ValueError("first 需整数，step 需正整数帧数")
        points = [first + step*i for i in range(count+1)]
    if (not isinstance(points, list) or len(points) != count+1 or count < 1 or
            any(type(f) is not int or not 0 <= f <= frames for f in points) or
            any(a >= b for a, b in zip(points, points[1:]))):
        raise ValueError("图片序列需要每张的入点和一个结束帧，须在底片内严格递增")
    return points


def masks(band, points, fps, *, span=1):
    """Clip a continuous curve to cuts (one interval) or overlapping stills (two)."""
    if type(span) is not int or not 1 <= span < len(points):
        raise ValueError("光带跨度须在已有分段内")
    if band is None:
        return [None]*(len(points)-span)
    fields(band, {"center", "edge", "keyframes", "invert", "feather"})
    whole = dict(band, type="band")
    source = Mask(whole, (points[-1]-points[0])/fps)
    times = [(n-points[0])/fps for n in points]
    result = []
    for a, b in zip(times, times[span:]):
        knots = [a] + [k["time"] for k in source.keys if a < k["time"] < b] + [b]
        local = []
        for t in knots:
            angle, width = band_at(source.keys, t)
            local.append(dict(time=t-a, angle=angle, width=width))
        result.append(dict(whole, keyframes=local))
    return result


def picture(item, folder, out, size, index):
    if isinstance(item, dict):
        if set(item) != {"solid"} or item["solid"] not in ("white", "black"):
            raise ValueError("纯色位置仅接受 solid 为 white 或 black")
        name = item["solid"]
        png = out / (name + ".png")
        if not png.exists():
            Image.new("RGB", size, name).save(png)
        return png
    path = local_file(item, folder)
    with Image.open(path, formats=["PNG", "JPEG", "WEBP"]) as image:
        if getattr(image, "is_animated", False):
            raise ValueError(f"请先将动图选为单帧 {path}")
        src = ImageOps.exif_transpose(image)
        if src.convert("RGBA").getchannel("A").getextrema()[0] != 255:
            raise ValueError(f"第 {index} 张图有透明缺口，请先补底")
        if image.format == "PNG" and image.size == size and image.getexif().get(274, 1) == 1:
            return path
        png = out / f"image-{index:04}.png"
        ImageOps.fit(src.convert("RGB"), size, method=Image.Resampling.LANCZOS).save(png)
        return png


def subject(spec, override, folder, out, info, points, probe):
    """Use only the selected layer. Its source time is independent of its placement."""
    if spec is None and override is None:
        return None
    if spec is None or isinstance(spec, str):
        spec = {"source": spec}
    fields(spec, {"source", "first", "stop", "start_frame", "motion"})
    fg = local_file(override, Path.cwd()) if override is not None else local_file(spec["source"], folder)
    w, h, rate, frames = info
    a, b = spec.get("first", points[0]), spec.get("stop", points[-1])
    n = spec.get("start_frame", 0)
    if (any(type(i) is not int for i in (a, b, n)) or not 0 <= a < b <= frames or n < 0):
        raise ValueError("前景需要有效的成片帧区间和非负素材入点")
    duration = Fraction(b-a, 1) / rate
    if fg.suffix.lower() == ".png":
        if n:
            raise ValueError("透明立绘从 0 开始，换图片时请清除 start_frame")
        with Image.open(fg, formats=["PNG"]) as image:
            if image.is_animated:
                raise ValueError("前景立绘应为单帧 PNG")
            if image.size != (w,h) or image.getexif().get(274, 1) != 1:
                role = ImageOps.contain(ImageOps.exif_transpose(image).convert("RGBA"), (w,h))
                if role.getchannel("A").getextrema()[0] == 255:
                    raise ValueError("请先提供有透明背景的立绘")
                canvas = Image.new("RGBA", (w,h))
                canvas.paste(role, ((w-role.width)//2, (h-role.height)//2))
                fg = out / "foreground.png"
                canvas.save(fg)
        inspect_png(fg, (w,h), foreground=True)
        start = Fraction(0)
    else:
        _, _, src_rate, count = inspect_video(probe, fg, layer=True)
        start = Fraction(n, 1) / src_rate
        if start + duration > count / src_rate:
            raise ValueError("独立前景时长不足，请缩短前景区间或更换素材")
    layer = dict(source=fg.as_posix(), at=float(a/rate), start=float(start),
                 end=float(start+duration), note="独立前景")
    if "motion" in spec:
        layer["motion"] = spec["motion"]
    return layer


def compile_plans(args):
    path = local_file(args.request, Path.cwd())
    bin_dir = args.bin_dir
    spec = json.loads(path.read_text(encoding="utf-8-sig"))
    fields(spec, {"base", "images", "first", "step", "cuts", "band", "foreground", "titles"})
    out = args.output.absolute()
    if (out.as_posix().startswith("//") or ":" in out.as_posix()[len(out.drive):]
            or out.is_reserved() or out.is_symlink() or not out.parent.is_dir() or out.exists()):
        raise ValueError("输出请用本地未占用的新目录，父目录须存在")
    out = out.parent.resolve(strict=True) / out.name
    if bin_dir is None and not all(shutil.which(n) for n in ("ffmpeg", "ffprobe")):
        bin_dir = workflow.LOCAL_BIN
    probe = tool("ffprobe", bin_dir)
    base = local_file(spec["base"], path.parent)
    info = inspect_video(probe, base)
    w,h,rate,frames = info
    if w%2 or h%2 or not 1 <= rate <= 240:
        raise ValueError("请先锁画到偶数宽高、1–240 fps")
    fps = float(rate)
    images = spec["images"]
    if not isinstance(images, list):
        raise ValueError("images 须为按出场顺序排列的数组")
    points = cuts(spec, len(images), frames)
    first, stop = points[0], points[-1]
    bands = masks(spec.get("band"), points, fps)
    titles = None
    if args.words and "titles" not in spec:
        raise ValueError("替换词表需要先在 titles 指定字号和字体")
    if "titles" in spec and not args.no_words:
        style = spec["titles"]
        fields(style, {"font","words","size","x","y","weights","glow","spacing","color","first","stop"})
        style = dict({"first":first, "stop":stop}, **style)
        if args.words:
            words = local_file(args.words, Path.cwd()).read_text(encoding="utf-8-sig").splitlines()
            if "weights" in style and len(style["weights"]) != len(words):
                style.pop("weights")
                print("新词数与原权重数不同，按原字轨区间等分", file=sys.stderr)
            style["words"] = words
        style["font"] = local_file(style["font"], path.parent).as_posix()
        titles = make_titles(width=w, height=h, fps=fps, frames=frames, **style)

    out.mkdir()
    foreground = None if args.no_foreground else subject(
        spec.get("foreground"), args.foreground, path.parent, out, info, points, probe)
    layers = []
    for i, (item, a, b, mask) in enumerate(zip(images, points, points[1:], bands), 1):
        png = picture(item, path.parent, out, (w,h), i)
        layer = dict(source=png.as_posix(), at=a/fps, start=0, end=(b-a)/fps, note=f"快闪 {i}")
        if mask is not None:
            layer["mask"] = mask
        layers.append(layer)
    if foreground is not None:
        layers.append(foreground)
    plan = dict(width=w, height=h, fps=fps, layers=layers,
                clips=[dict(source=base.as_posix(), start=0, end=frames/fps)])

    def save(name, data):
        target = out / name
        with target.open("x", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
        return target

    def execute(*args):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", workflow.__file__, *args]
        if bin_dir:
            cmd.extend(["--bin-dir", bin_dir])
        return json.loads(subprocess.check_output(cmd, encoding="utf8"))

    edit = save("plan.json", plan)
    if titles:
        cues = save("titles.json", titles)
    report = execute("edit", edit, "--check")
    expected = [[a,b] for a,b in zip(points,points[1:])]
    if foreground is not None:
        role = spec.get("foreground")
        role = role if isinstance(role, dict) else {}
        expected.append([role.get("first", first), role.get("stop", stop)])
    if report["layer_frames"] != expected or report["frames"] != frames:
        raise ValueError("分镜预检与目标帧区间不符")
    report["plan"] = edit.as_posix()
    if args.render:
        picture_out = out / "picture.mp4"
        execute("edit", edit, picture_out)
        if titles:
            execute("titles", cues, out / "text", "--base", picture_out)
        report["preview"] = (out / "text/preview.mp4" if titles else picture_out).as_posix()
    return report


def main():
    cli = argparse.ArgumentParser(description="旋转光带、独立图片和短词快闪，生成计划并预检")
    cli.add_argument("request")
    cli.add_argument("output", type=Path)
    cli.add_argument("--bin-dir", type=Path)
    cli.add_argument("--render", action="store_true", help="预检通过后渲染内部预览")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--foreground", help="用另一张透明 PNG 或独立透明 MOV 替换角色")
    group.add_argument("--no-foreground", action="store_true", help="跳过独立前景层")
    text = cli.add_mutually_exclusive_group()
    text.add_argument("--words", help="换用 UTF-8 词表，每行一组，保持原字轨区间")
    text.add_argument("--no-words", action="store_true", help="不生成字轨")
    args = cli.parse_args()
    try:
        report = compile_plans(args)
        print(json.dumps(report, ensure_ascii=False))
    except (ValueError, KeyError, TypeError, OSError, OverflowError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
