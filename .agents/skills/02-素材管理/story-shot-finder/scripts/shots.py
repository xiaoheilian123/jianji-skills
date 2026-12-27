"""Locate dialogue and inspect source footage. Times are playback seconds from zero."""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

VIDEO = {".mp4", ".mkv", ".mov", ".avi", ".m4v", ".webm", ".ts", ".m2ts", ".flv"}
TEXT = {"subrip", "srt", "ass", "ssa", "mov_text", "text", "webvtt"}
STAMP = r"(\d+):(\d\d):(\d\d)[,.](\d{3})"


def run(args, tool, *options):
    name = tool + ".exe" if sys.platform == "win32" else tool
    exe = args.bin_dir.resolve() / name if args.bin_dir else name
    result = subprocess.run([exe, *options], capture_output=True, timeout=900)
    errors = result.stderr.decode("utf-8", "replace")
    if result.returncode:
        raise ValueError(f"{tool} exited {result.returncode}: {errors[-1200:]}")
    return result.stdout, errors


def probe(args, path):
    fields = "format=start_time,duration:stream=index,codec_type,codec_name,width,height,avg_frame_rate,start_time,duration:stream_tags=language,title"
    data, _ = run(args, "ffprobe", "-v", "error", "-protocol_whitelist", "file",
                  "-show_entries", fields, "-of", "json", path)
    return {"source": str(path), **json.loads(data)}


def subtitles(args, path, skipped):
    if path.suffix.lower() == ".srt" or args.srt:
        sidecars = [args.srt.resolve(strict=True) if args.srt else path]
        if not sidecars[0].is_file():
            raise ValueError(f"无效 SRT {sidecars[0]}")
    else:
        sidecars = [path.with_suffix(".srt")]
        if path.parent.name in {"完整片段", "精简片段"}:
            for folder in ("简中字幕", "字幕"):
                sidecars.append(path.parent.parent / folder / sidecars[0].name)
    if args.stream is None:
        for sub in sidecars:
            if sub.is_file():
                yield str(sub), sub.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".srt" or args.srt:
        return
    streams = [s for s in probe(args, path)["streams"] if s["codec_type"] == "subtitle"]
    if args.stream is not None:
        streams = [s for s in streams if s["index"] == args.stream]
        if not streams:
            raise ValueError(f"{path}: 缺少字幕流 {args.stream}")
    for stream in streams:
        i = stream["index"]
        if stream.get("codec_name") not in TEXT:
            if args.stream is not None:
                raise ValueError(f"{path}: {i} 不是支持的文字字幕")
            skipped.append(i)
            continue
        data, errors = run(args, "ffmpeg", "-v", "error", "-nostdin", "-xerror",
                           "-protocol_whitelist", "file", "-i", path,
                           "-map", f"0:{i}", "-c:s", "srt", "-f", "srt", "pipe:1")
        if errors.strip():
            raise ValueError(f"{path}: {errors[-800:]}")
        yield i, data.decode("utf-8-sig")


def seconds(h, m, s, ms):
    return int(h)*3600 + int(m)*60 + int(s) + int(ms)/1000


def cues(data):
    for block in re.split(r"\n[ \t]*\n+", data.replace("\r\n", "\n").strip()):
        if not block.strip():
            continue
        lines = block.strip().splitlines()
        if lines[0].strip().isdigit():
            lines.pop(0)
        match = lines and re.match(STAMP + r"\s*-->\s*" + STAMP, lines[0])
        if not match:
            raise ValueError(f"无效 SRT 时间码 {block[:50]!r}")
        fields = match.groups()
        text = re.sub(r"<[^>]*>|\{\\[^}]*\}", "", " ".join(lines[1:])).strip()
        if text:
            yield seconds(*fields[:4]), seconds(*fields[4:]), text


def normalize(value):
    return re.sub(r"[\W_]", "", unicodedata.normalize("NFKC", value).casefold())


def search(args):
    keys = [normalize(s) for s in args.keyword]
    if not all(keys):
        raise ValueError("请提供非空关键词")
    files = {}
    for src in args.sources:
        p = src.resolve(strict=True)
        if p.is_dir():
            for file in sorted(p.rglob("*")):
                if file.suffix.lower() in VIDEO and file.is_file():
                    files[file.resolve()] = None
        elif p.is_file() and p.suffix.lower() in VIDEO | {".srt"}:
            files[p] = None
        else:
            raise ValueError(f"不支持的输入 {p}")
    if not files or (args.srt and len(files) != 1):
        raise ValueError("目录须含视频。--srt 仅适用于单个视频")
    for path in files:
        if path.suffix.lower() == ".srt" and (args.stream is not None or args.srt):
            raise ValueError("--stream 和 --srt 须配合视频使用")
        matches, skipped, tracks = {}, [], []
        for track, data in subtitles(args, path, skipped):
            tracks.append(track)
            for start, end, line in cues(data):
                clean = normalize(line)
                if any(word in clean for word in keys):
                    matches.setdefault((start, end, line), []).append(track)
        yield {"source": str(path), "tracks": tracks, "skipped_streams": skipped,
               "matches": [{"start": a, "end": b, "text": s, "tracks": refs}
                           for (a,b,s), refs in sorted(matches.items())]}


def frame_times(log, start, digits=3):
    # Integer PTS avoids rounding on long episodes and absent pts_time at zero.
    scale = re.search(r"Parsed_showinfo_.*?config in time_base:\s*(\d+)/(\d+)", log)
    if not scale or not all(int(v) for v in scale.groups()):
        raise ValueError("没有可用的视频时间基")
    return [round(start + int(pts)*int(scale[1])/int(scale[2]), digits)
            for pts in re.findall(r"Parsed_showinfo_.*?\bpts:\s*(-?\d+)\b", log)]


def sample(args, path, at):
    from PIL import Image
    if not path.is_file() or path.suffix.lower() not in VIDEO:
        raise ValueError(f"请提供本地视频文件 {path}")
    w, h = 96, 54
    raw, log = run(args, "ffmpeg", "-v", "info", "-nostats", "-nostdin", "-xerror",
                   "-ss", f"{at:.9f}", "-protocol_whitelist", "file", "-i", path,
                   "-map", "0:V:0", "-vf", f"trim=end_frame=1,scale={w}:{h}:flags=area,showinfo=checksum=0",
                   "-fps_mode", "passthrough", "-frames:v", "1", "-f", "rawvideo",
                   "-pix_fmt", "rgb24", "pipe:1")
    if len(raw) != w*h*3:
        raise ValueError(f"无法读取 {path} 在 {at} 秒的候选帧")
    times = frame_times(log, at, 6)
    if len(times) != 1:
        raise ValueError(f"候选帧时间码异常 {path} {at}")
    return Image.frombytes("RGB", (w, h), raw), times[0]


def sheet(args, path):
    from PIL import Image, ImageDraw, ImageFont
    length = args.end - args.start
    if not (0 <= args.start and 0 < length <= 1800 and args.step > 0
            and math.isfinite(args.step) and length/args.step <= 120):
        raise ValueError("需要 0 ≤ 起点 < 终点，单页最多 1800 秒、120 张，步长为正")
    dest = args.out.resolve()
    if dest.exists():
        raise FileExistsError(dest)
    kind = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}.get(dest.suffix.lower())
    if not kind:
        raise ValueError("预览图请使用 JPG 或 PNG")
    w,h = 320,180
    vf = (f"trim=end={length:.9f},select='gte(t,selected_n*{args.step:.9f})',"
          f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,showinfo=checksum=0")
    raw, log = run(args, "ffmpeg", "-v", "info", "-nostats", "-nostdin", "-xerror",
                   "-ss", f"{args.start:.9f}", "-t", f"{length:.9f}",
                   "-protocol_whitelist", "file", "-i", path, "-map", "0:V:0",
                   "-vf", vf, "-fps_mode", "passthrough", "-frames:v", "120",
                   "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1")
    times = frame_times(log, args.start)
    size = w*h*3
    if not times or len(raw) != len(times)*size:
        raise ValueError("没有可用视频帧或时间码与帧数不一致，检查选段范围")
    cols = min(4, len(times))
    img = Image.new("RGB", (cols*w, math.ceil(len(times)/cols)*(h+22)), "#111827")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    for j, t in enumerate(times):
        x,y = j % cols*w, j//cols*(h+22)
        img.paste(Image.frombytes("RGB", (w,h), raw[j*size:(j+1)*size]), (x,y))
        mins, sec = divmod(round(t*1000), 60000)
        stamp = f"{mins//60:02}:{mins%60:02}:{sec//1000:02}.{sec%1000:03}"
        draw.text((x+6,y+h+4), f"{j+1:03}   {stamp}", fill="white", font=font)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as file:
        img.save(file, format=kind, quality=92)
    return {"source": str(path), "output": str(dest), "times": times}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--bin-dir", type=Path, help="FFmpeg 与 FFprobe 所在目录")
    subs = cli.add_subparsers(dest="cmd", required=True)
    for cmd in ["probe", "sheet", "search", "rank"]:
        p = subs.add_parser(cmd)
        p.add_argument("--bin-dir", type=Path, default=argparse.SUPPRESS)
        if cmd == "rank":
            p.add_argument("plan", type=Path, help="前镜和本地候选的 JSON 清单")
        elif cmd != "search":
            p.add_argument("source", type=Path)
    p = subs.choices["search"]
    p.add_argument("sources", nargs="*", type=Path, help="指定本次文件或目录，省略时只查 paths.sources")
    p.add_argument("-k", "--keyword", action="append", required=True, help="任一关键词，支持重复 -k")
    choice = p.add_mutually_exclusive_group()
    choice.add_argument("--stream", type=int, help="仅查指定字幕流，使用绝对流号")
    choice.add_argument("--srt", type=Path, help="仅查指定 UTF-8 SRT")
    page = subs.choices["sheet"]
    page.add_argument("--start", type=float, default=0)
    page.add_argument("--end", type=float, required=True)
    page.add_argument("--step", type=float, default=1)
    page.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    if args.cmd == "search":
        if not args.sources:
            sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
            from jianji_config import CONFIG
            args.sources = CONFIG["paths"]["sources"]
            if not args.sources:
                cli.error("请指定视频或字幕目录，或在 jianji.local.toml 中设置 paths.sources")
        result = list(search(args))
    elif args.cmd == "rank":
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from match_shots import rank
        result = rank(args.plan, lambda path, at: sample(args, path, at))
    else:
        path = args.source.resolve(strict=True)
        if not path.is_file() or path.suffix.lower() not in VIDEO:
            cli.error("请提供本地视频文件")
        result = sheet(args, path) if args.cmd == "sheet" else probe(args, path)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ValueError, subprocess.TimeoutExpired, ImportError) as error:
        sys.exit(f"shots.py: {error}")
