"""Extract a single reusable clip with a source receipt. Times are absolute source seconds."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from fractions import Fraction

KINDS = {"full": "完整片段", "short": "精简片段", "audio": "原声"}


def run(cmd):
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode:
        raise ValueError(p.stderr.decode("utf-8", "replace").strip() or f"exit {p.returncode}")
    return p.stdout.decode("utf-8-sig")


def media_info(probe, path):
    return json.loads(run([probe, "-v", "error", "-protocol_whitelist", "file",
                           "-show_streams", "-show_format", "-of", "json", path]))


def stamp(ms):
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def slice_srt(text, start, end):
    def millis(tc):
        h, m, s, ms = map(int, re.split(r"[:,.]", tc))
        return ((h * 60 + m) * 60 + s) * 1000 + ms
    lines = []
    time = r"(\d+:\d\d:\d\d[,.]\d{3})"
    for block in re.split(r"\n\s*\n", text.replace("\r", "").strip()):
        if not block.strip():
            continue
        row = re.match(rf"(?:\d+\s+)?{time}\s*-->\s*{time}[^\n]*\n(.+)", block, re.S)
        if not row:
            raise ValueError("字幕内容异常，请先核对源字幕")
        a, b = max(start, millis(row[1])), min(end, millis(row[2]))
        if b > a:
            lines.append(f"{len(lines)+1}\n{stamp(a-start)} --> {stamp(b-start)}\n{row[3].strip()}\n")
    return "\n".join(lines)


def h264(ff, choice):
    choices = {"libx264": ["-crf", "16", "-preset", "fast"],
               "h264_nvenc": ["-preset", "p5", "-rc", "vbr", "-cq", "16", "-b:v", "0"],
               "libbytevc0": ["-crf", "16"]}
    names = list(choices) if choice == "auto" else [choice]
    for name in names:
        opts = ["-c:v", name, *choices[name]]
        # Device encoders may be listed even when not usable.
        check = subprocess.run([*ff, "-f", "rawvideo", "-pix_fmt", "yuv420p",
                                "-s", "320x240", "-i", "pipe:0", *opts, "-frames:v", "1",
                                "-f", "null", "-"], input=bytes(320*240*3//2), capture_output=True)
        if check.returncode == 0:
            return opts
    raise ValueError(f"H.264 编码器不可用 {names}，请检查 FFmpeg 和显卡")


def write_new(path, content, encoding="utf-8"):
    with path.open("x", encoding=encoding, newline="\n") as f:
        f.write(content)


def extract(args):
    src = args.source.resolve(strict=True)
    if not src.is_file():
        raise ValueError("需要本地视频文件")
    name = args.name
    if (not name.strip() or name.endswith((".", " ")) or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or re.fullmatch(r"(?i)(CON|PRN|AUX|NUL|COM\d|LPT\d)", name.split(".")[0])):
        raise ValueError("请用不带路径和扩展名的合法文件名")
    def binary(exe):
        if args.bin_dir:
            return (args.bin_dir / (exe + (".exe" if os.name == "nt" else ""))).resolve(strict=True)
        found = shutil.which(exe)
        if not found:
            raise ValueError(f"请用 --bin-dir 指定 {exe} 所在目录")
        return found
    ff = [binary("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-n"]
    probe = binary("ffprobe")
    data = media_info(probe, src)
    start, end = args.start, args.end
    if not (0 <= start < end <= float(data["format"]["duration"]) and math.isfinite(end)):
        raise ValueError("时间区间必须在片源时长内，单位为秒")
    streams = data["streams"]
    video = next((s for s in streams if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audio = next((s for s in streams if s["codec_type"] == "audio"
                  and args.audio_stream in (None, s["index"])), None)
    wave = args.kind == "audio"
    if (wave or args.audio_stream is not None) and not audio:
        raise ValueError("未找到指定音轨")
    if not wave and not video:
        raise ValueError("源视频没有画面")
    if not wave and video.get("color_transfer") in ("smpte2084", "arib-std-b67"):
        raise ValueError("HDR 片源需要单独确认色彩转换，未输出 SDR 副本")
    srt = ""
    sub_source = None
    if args.srt or args.subtitle_stream is not None:
        subtitle_file = args.srt.resolve(strict=True) if args.srt else src
        submap = "0:s:0" if args.srt else f"0:{args.subtitle_stream}"
        if not args.srt and not any(s["index"] == args.subtitle_stream and s["codec_type"] == "subtitle" for s in streams):
            raise ValueError("指定的字幕流不存在")
        full = run([*ff, "-protocol_whitelist", "file", "-i", subtitle_file, "-map", submap,
                    "-c:s", "srt", "-f", "srt", "pipe:1"])
        srt = slice_srt(full, round(start*1000), round(end*1000))
        sub_source = {"source": str(subtitle_file), "stream": submap}
    root = args.out.resolve()
    def dest(folder, filename):
        p = root / folder / filename
        if p.parent.resolve() != p.parent or p.exists() or p.is_symlink():
            raise ValueError(f"目标冲突或目录为链接，未覆盖 {p}")
        return p
    out = dest(KINDS[args.kind], name + (".wav" if wave else ".mp4"))
    receipt = dest("素材索引", f"{args.kind}_{name}.json")
    subtitle = dest(args.sub_dir, name+".srt") if srt else None
    cmd = [*ff, "-ss", str(start), "-protocol_whitelist", "file", "-i", src, "-t", f"{end-start:.9f}",
           "-map_metadata", "-1", "-map_chapters", "-1", "-sn", "-dn"]
    if not wave:
        cmd += ["-map", f"0:{video['index']}", *h264(ff, args.encoder), "-pix_fmt", "yuv420p",
                "-fps_mode", "passthrough", "-movflags", "+faststart"]
    if audio:
        cmd += ["-map", f"0:{audio['index']}"]
        cmd += ["-c:a", "pcm_s24le"] if wave else ["-c:a", "aac", "-b:a", "256k"]
    for p in (out, receipt, subtitle):
        if p:
            p.parent.mkdir(parents=True, exist_ok=True)
    run([*cmd, out])
    actual = media_info(probe, out)
    length = float(actual["format"]["duration"])
    types = {s["codec_type"] for s in actual["streams"]}
    fps = video.get("avg_frame_rate") if video else None
    tolerance = 0.005 if wave else max(.06, 1.1/float(Fraction(fps))) if fps not in (None,"0/0","0/1") else .1
    if (("audio" in types) != bool(audio) or ("video" in types) != (not wave)
            or abs(length-(end-start)) > tolerance):
        raise ValueError(f"输出流或时长异常，未登记，请检查 {out}")
    if subtitle:
        write_new(subtitle, srt, "utf-8-sig")
    record = dict(source=str(src), start=start, end=end, kind=args.kind, name=name,
                  source_fps=fps, audio_stream=audio["index"] if audio else None,
                  subtitle_source=sub_source, subtitle=str(subtitle) if subtitle else None,
                  file=str(out), duration=length, index=str(receipt))
    result = json.dumps(record, ensure_ascii=False, indent=2)
    write_new(receipt, result+"\n")
    print(result)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("--start", type=float, required=True)
    ap.add_argument("--end", type=float, required=True)
    ap.add_argument("--out", type=Path, required=True, help="Parent of 完整片段, 精简片段, 原声 and 素材索引")
    ap.add_argument("--name", required=True)
    ap.add_argument("--kind", choices=KINDS, default="short")
    ap.add_argument("--bin-dir", type=Path)
    ap.add_argument("--encoder", choices=["auto", "libx264", "h264_nvenc", "libbytevc0"], default="auto")
    ap.add_argument("--audio-stream", type=int, help="Absolute stream index")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--srt", type=Path)
    group.add_argument("--subtitle-stream", type=int, help="Absolute stream index")
    ap.add_argument("--sub-dir", choices=["字幕", "简中字幕"], default="字幕")
    try:
        extract(ap.parse_args())
    except (ValueError, OSError, KeyError, ZeroDivisionError) as exc:
        ap.error(str(exc))


if __name__ == "__main__":
    main()
