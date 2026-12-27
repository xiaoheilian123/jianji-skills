"""Check one generated still and archive its original bytes and prompt without overwriting."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-storyboard-edit") / "scripts"))
from roughcut import local_file


def inspect_image(data, size, transparent, opaque):
    with Image.open(BytesIO(data), formats=["PNG", "JPEG", "WEBP"]) as check:
        check.verify()
    with Image.open(BytesIO(data)) as frame:
        if getattr(frame, "is_animated", False) or frame.getexif().get(274, 1) != 1:
            raise ValueError("请使用正向单帧图片")
        if (size or transparent) and frame.format != "PNG":
            raise ValueError("全幅图层和透明图须为 PNG")
        if size and frame.size != tuple(size):
            raise ValueError(f"实际尺寸 {frame.size} 与要求 {tuple(size)} 不符")
        alpha = frame.convert("RGBA").getchannel("A")
        low, high = alpha.getextrema()
        if not high:
            raise ValueError("图片全透明，没有可见内容")
        if transparent and low != 0:
            raise ValueError("前景缺少全透明背景")
        if opaque and low != 255:
            raise ValueError("底图含透明像素")
        return dict(format=frame.format, width=frame.width, height=frame.height,
                    alpha_range=[low, high], bbox=alpha.getbbox())


def new_version(project, name):
    if (not name or name != name.strip() or name.endswith(".") or Path(name).is_reserved()
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)):
        raise ValueError("素材名须为单个有效的本地目录名")
    folder = project
    for component in ("工作区", "生图", name):
        folder /= component
        if folder.is_symlink() or folder.is_junction():
            raise ValueError(f"输出目录不能是链接或联接点: {folder}")
        folder.mkdir(exist_ok=True)
    versions = [int(p.name[1:]) for p in folder.iterdir() if re.fullmatch(r"v[0-9]+", p.name, re.I)]
    number = max(versions, default=0) + 1
    while True:
        version = folder / f"v{number:03d}"
        try:
            version.mkdir()
            return version
        except FileExistsError:
            number += 1


def save(args):
    if not args.prompt.strip():
        raise ValueError("需要本次实际提示词")
    project = Path(args.project)
    if project.as_posix().startswith("//") or ":" in str(project)[len(project.drive):]:
        raise ValueError("请指定本地作品目录")
    project = project.resolve(strict=True)
    if not project.is_dir():
        raise ValueError("作品目录不存在")
    source = local_file(args.image, Path.cwd())
    data = source.read_bytes()
    info = inspect_image(data, args.size, args.transparent, args.opaque)
    references = []
    for value in args.reference:
        path = local_file(value, Path.cwd())
        with Image.open(path, formats=["PNG", "JPEG", "WEBP"]) as reference:
            reference.verify()
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        label = path.relative_to(project).as_posix() if path.is_relative_to(project) else path.name
        references.append(dict(source=label, sha256=digest))
    version = new_version(project, args.name)
    extension = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}[info["format"]]
    output = version / ("image" + extension)
    with output.open("xb") as stream:
        stream.write(data)
    digest = hashlib.sha256(data).hexdigest()
    with output.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise OSError("图片回读校验失败")
    record = version / "记录.json"
    with record.open("x", encoding="utf-8") as stream:
        json.dump(dict(image=output.name, sha256=digest, prompt=args.prompt,
                       references=references, **info), stream, indent=2, ensure_ascii=False)
        stream.write("\n")
    return dict(output=output.as_posix(), record=record.as_posix(), **info)


def main():
    cli = argparse.ArgumentParser(description="核验一张生图结果，在作品工作区保存新版本和提示词")
    cli.add_argument("project", help="已有作品主题目录")
    cli.add_argument("name", help="同一素材沿用的短名")
    cli.add_argument("image", help="本次生成的本地静帧")
    cli.add_argument("--prompt", required=True, help="实际使用的提示词")
    cli.add_argument("--reference", action="append", default=[], help="按图序逐个指定本地输入文件")
    cli.add_argument("--size", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"), help="校验全幅 PNG 尺寸")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--transparent", action="store_true", help="要求全透明背景和可见主体")
    mode.add_argument("--opaque", action="store_true", help="要求完全不透明")
    try:
        result = save(cli.parse_args())
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        cli.error(str(exc))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
