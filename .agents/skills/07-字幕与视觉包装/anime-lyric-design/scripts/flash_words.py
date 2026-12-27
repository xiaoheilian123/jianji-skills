"""Compile a list of short words into contiguous, frame-accurate title cues."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys

from PIL import ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(skill_dir("anime-storyboard-edit") / "scripts")]
from roughcut import local_file, number
from title_styles import _integer, _one_line, styled_glyph


def _boundaries(first, stop, count, weights):
    if count > stop-first:
        raise ValueError("词数超过可用帧数，需延长区间或减少词数")
    if weights is None:
        weights = [1] * count
    if not isinstance(weights, list) or len(weights) != count:
        raise ValueError("每个短词须对应一个正权重")
    weights = [number(w) for w in weights]
    if not all(weights):
        raise ValueError("每个短词须对应一个正权重")
    total = sum(weights)
    elapsed = Fraction(0)
    cuts = [first]
    for i, weight in enumerate(weights, 1):
        elapsed += weight
        # Quantize cumulative boundaries, never the length of each individual word.
        end = first + round((stop-first)*elapsed/total)
        if end <= cuts[-1]:
            raise ValueError(f"第 {i} 个短词不足一帧，请调整权重或延长区间")
        cuts.append(end)
    return cuts


def make_titles(*, width, height, fps, frames, first, stop, words, font, size,
                weights=None, spacing=0, glow=0, x=None, y=None, color="#FFFFFF"):
    """Use absolute output frames [first, stop) within a full-length title layer."""
    _integer(width, 1, 8192, "width")
    _integer(height, 1, 8192, "height")
    _integer(size, 1, height, "size")
    if not 1 <= number(fps) <= 240 or type(frames) is not int or frames < 1:
        raise ValueError("帧率须为 1–240，总帧数须为正整数")
    _integer(first, 0, frames-1, "first")
    _integer(stop, first+1, frames, "stop")
    if not isinstance(words, list) or not words:
        raise ValueError("词表须为非空数组，每项一行")
    cuts = _boundaries(first, stop, len(words), weights)
    font = local_file(font, Path.cwd()).as_posix()
    ft = ImageFont.truetype(font, size)
    cues = []
    for i, word in enumerate(words):
        text = _one_line(word, "word").strip()
        if "-->" in text:
            raise ValueError("短词不能含 SRT 时间分隔符")
        cue = dict(text=text, start=cuts[i]/fps, end=cuts[i+1]/fps,
                   x=width/2 if x is None else x, y=height/2 if y is None else y,
                   size=size, color=color, spacing=spacing, glow=glow)
        _, (l,t,r,b) = styled_glyph(cue, ft, ImageFont.truetype, font, (width, height))
        if l < 0 or t < 0 or r > width or b > height:
            raise ValueError(f"短词或柔光超出画面：{text}")
        cues.append(cue)
    return dict(width=width, height=height, fps=fps, duration=frames/fps, font=font, cues=cues)


def main():
    cli = argparse.ArgumentParser(description="按帧分配短词快闪，生成独立字轨计划")
    cli.add_argument("words", help="UTF-8 词表，每行一个短词")
    cli.add_argument("output", type=Path, help="新的字轨 JSON 文件")
    for name in ("width", "height", "frames", "first", "stop", "size"):
        cli.add_argument("--"+name, type=int, required=True)
    cli.add_argument("--fps", type=float, required=True)
    cli.add_argument("--font", required=True)
    cli.add_argument("--weights", type=float, nargs="+", help="按词表顺序指定相对时长")
    cli.add_argument("--x", type=float)
    cli.add_argument("--y", type=float)
    cli.add_argument("--color", default="#FFFFFF")
    cli.add_argument("--spacing", type=int, default=0, help="额外字间距，像素")
    cli.add_argument("--glow", type=float, default=0, help="白色柔光半径，像素")
    args = vars(cli.parse_args())
    try:
        src = local_file(args.pop("words"), Path.cwd())
        out = args.pop("output").absolute()
        if (out.as_posix().startswith("//") or ":" in out.name or out.is_reserved()
                or out.is_symlink() or out.suffix.lower() != ".json"):
            raise ValueError("请另存为本地新 JSON 文件")
        words = src.read_text(encoding="utf-8-sig").splitlines()
        plan = make_titles(words=words, **args)
        data = json.dumps(plan, ensure_ascii=False, indent=2, allow_nan=False)
        with out.open("x", encoding="utf-8") as f:
            f.write(data + "\n")
        print(json.dumps(dict(output=out.as_posix(), cues=len(words)), ensure_ascii=False))
    except (ValueError, OSError, OverflowError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
