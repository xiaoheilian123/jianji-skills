"""Prepare a full-canvas paper figure from an artist-supplied matte or outline."""
import argparse
import json
from pathlib import Path
import re
import sys

from PIL import Image, ImageChops, ImageColor, ImageFilter, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(skill_dir("anime-storyboard-edit") / "scripts")]
from composite import Mask
from roughcut import local_file


def polygon(size, points):
    mask = Mask({"type": "polygon", "points": points}, 1)
    return mask.apply(Image.new("RGBA", size, "white"), 0).getchannel("A")


def cutout(image, spec, base=Path(".")):
    """Return an RGBA still. Coordinates and feather use the storyboard conventions."""
    if not isinstance(spec, dict) or spec.keys() - {"mask", "points", "feather", "bits", "faces"}:
        raise ValueError("纸片参数只支持 mask、points、feather、bits、faces")
    if ("mask" in spec) == ("points" in spec):
        raise ValueError("mask 和 points 须提供其中一项")
    feather = spec.get("feather", 0)
    bits = spec.get("bits", 8)
    if type(feather) not in (float, int) or not 0 <= feather <= 1:
        raise ValueError("feather 须为 0 到 1 的短边比例")
    if type(bits) is not int or not 1 <= bits <= 8:
        raise ValueError("bits 须为 1 到 8 的整数")
    if not isinstance(spec.get("faces", []), list):
        raise ValueError("faces 须为数组")

    if "mask" in spec:
        with Image.open(local_file(spec["mask"], base), formats=["PNG"]) as matte:
            if (matte.mode != "L" or matte.size != image.size or "transparency" in matte.info
                    or matte.is_animated):
                raise ValueError("mask 须为同尺寸的单帧 8 位灰度 PNG，不带透明度")
            alpha = matte.copy()
    else:
        alpha = polygon(image.size, spec["points"])
    if feather:
        alpha = alpha.filter(ImageFilter.GaussianBlur(feather * min(image.size)))
    source = image.convert("RGBA")
    alpha = ImageChops.multiply(source.getchannel("A"), alpha)
    if not alpha.getbbox():
        raise ValueError("遮罩与原图没有可见交集")

    rgb = source.convert("RGB")
    if bits < 8:
        rgb = ImageOps.posterize(rgb, bits)
    for i, face in enumerate(spec.get("faces", [])):
        if (not isinstance(face, dict) or face.keys() != {"points", "color"}
                or not isinstance(face["color"], str) or not re.fullmatch("#[0-9a-fA-F]{6}", face["color"])):
            raise ValueError(f"faces[{i}] 需要 points 和 #RRGGBB 格式的 color")
        area = polygon(image.size, face["points"])
        if not ImageChops.multiply(area, alpha).getbbox():
            raise ValueError(f"faces[{i}] 未覆盖可见人物")
        rgb.paste(ImageColor.getrgb(face["color"]), (0, 0, *image.size), area)
    rgb.paste("black", (0, 0, *image.size), alpha.point(lambda x: 0 if x else 255))
    rgb.putalpha(alpha)
    return rgb


def main():
    cli = argparse.ArgumentParser(description="按手工轮廓或灰度遮罩输出全幅透明纸片 PNG")
    cli.add_argument("plan", help="含 source 的本地 JSON 计划")
    cli.add_argument("output", type=Path, help="未占用的 PNG 文件")
    args = cli.parse_args()
    try:
        plan = local_file(args.plan, Path.cwd())
        spec = json.loads(plan.read_text(encoding="utf-8-sig"))
        if not isinstance(spec, dict) or "source" not in spec:
            raise ValueError("计划需要 source")
        source = local_file(spec.pop("source"), plan.parent)
        target = args.output.absolute()
        if (target.suffix.lower() != ".png" or target.as_posix().startswith("//")
                or ":" in str(target)[len(target.drive):] or target.is_reserved()
                or target.is_symlink() or not target.parent.is_dir()):
            raise ValueError("输出须为已有本地目录内的新 PNG 文件")
        with Image.open(source, formats=["PNG", "JPEG"]) as frame:
            if getattr(frame, "is_animated", False) or frame.getexif().get(274, 1) != 1:
                raise ValueError("请先把素材保存为正向静帧")
            result = cutout(frame, spec, plan.parent)
        with target.open("xb") as stream:
            result.save(stream, format="PNG")
        print(json.dumps(dict(output=target.as_posix(), width=result.width, height=result.height,
                              bbox=result.getchannel("A").getbbox()), ensure_ascii=False))
    except (OSError, ValueError, OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
