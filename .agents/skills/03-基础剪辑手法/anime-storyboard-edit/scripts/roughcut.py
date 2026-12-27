"""Render a local storyboard with optional motion, retiming, transitions, layers, color and effects."""
import argparse
import json
import math
import os
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
import shutil
import subprocess
import sys


def run(cmd):
    result = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise ValueError(f"{Path(cmd[0]).name}: {result.stderr.strip() or result.returncode}")
    return result.stdout


def local_file(value, base):
    if (not isinstance(value, str) or not value or value.startswith(("//", "\\\\"))
            or ":" in os.path.splitdrive(value)[1] or "\0" in value):
        raise ValueError(f"需要本地文件路径: {value!r}")
    path = (base / value).resolve(strict=True)
    if not path.is_file():
        raise ValueError(f"不是文件: {path}")
    return path


def number(x):
    if type(x) not in (float, int) or not math.isfinite(x) or x < 0:
        raise ValueError(f"需要非负有限数值: {x!r}")
    return Fraction(str(x))


def tool(name, folder):
    path = shutil.which(name, path=str(folder) if folder else None)
    if not path:
        raise ValueError(f"找不到 {name}，请提供 --bin-dir")
    return path


def encoder(ff):
    encoders = run([ff, "-hide_banner", "-encoders"]).split()
    cpu = next((e for e in ("libx264", "libbytevc0") if e in encoders), None)
    return ["-c:v", cpu, "-crf", "18"] if cpu else ["-c:v", "h264_nvenc", "-cq", "18", "-b:v", "0"]


def verify_output(probe, target, w, h, frames, fps, seconds):
    streams, _ = probe(target)
    v, a = streams["video"], streams["audio"]
    if ((v["width"], v["height"], int(v["nb_frames"])) != (w, h, frames)
            or abs(Fraction(v["avg_frame_rate"])-fps) > 0.001
            or abs(float(a["duration"])-float(seconds)) > 0.025
            or v["codec_name"] != "h264" or a["codec_name"] != "aac"):
        raise ValueError(f"成片规格或音画时长不符，请检查 {target}")


def edit(args):
    ffprobe = tool("ffprobe", args.bin_dir)
    plan = local_file(args.plan, Path.cwd())
    spec = json.loads(plan.read_text(encoding="utf-8-sig"))
    if not isinstance(spec, dict) or not isinstance(spec.get("clips"), list) or not spec["clips"]:
        raise ValueError("计划需要非空 clips 数组")
    w, h = spec.get("width", 1920), spec.get("height", 1080)
    fps = number(spec.get("fps", 24))
    if not fps or any(type(i) is not int or i < 2 or i % 2 for i in (w, h)):
        raise ValueError("宽高必须为正偶数，fps 必须为正数")
    target = Path(args.output).absolute() if args.output else None
    if target and (target.suffix.lower() != ".mp4" or not target.parent.is_dir()
                   or os.path.lexists(target) or ":" in target.as_posix()[len(target.drive):]
                   or target.as_posix().startswith("//") or target.is_reserved()):
        raise ValueError(f"输出必须是已有本地目录内未占用的 MP4 文件名: {target}")

    @lru_cache(None)
    def probe(path):
        info = json.loads(run([ffprobe, "-v", "error", "-protocol_whitelist", "file",
                               "-show_streams", "-show_format", "-of", "json", str(path)]))
        streams = {}
        for s in info["streams"]:
            streams.setdefault(s["codec_type"], s)
        return streams, info["format"].get("duration")

    def source(name, kind, end):
        path = local_file(name, plan.parent)
        streams, duration = probe(path)
        if kind not in streams or streams[kind].get("disposition", {}).get("attached_pic"):
            raise ValueError(f"{path} 缺少可用的 {kind} 轨")
        length = streams[kind].get("duration", duration)
        if length is None or end > Fraction(length) + Fraction(1, 1_000_000):
            raise ValueError(f"{path} 需要到 {float(end):.6f}s，{kind} 时长为 {length}s")
        return path, "audio" in streams

    visual_keys = {"layers", "motion", "speed_curve", "transition_out", "mask", "blend",
                   "keyframes", "transition", "effects", "tracks"}
    window, audit = getattr(args, "window", None), getattr(args, "audit_dir", None)
    if window or audit or visual_keys.intersection(spec) or any(
            isinstance(c, dict) and visual_keys.intersection(c) for c in spec["clips"]):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from visual_edit import render
        return render(spec, fps, source, probe, target, args.check, args.bin_dir,
                      lambda name: local_file(name, plan.parent), window=window, audit=audit)

    inputs, graph = [], []
    mix = spec.get("audio")
    if "audio" in spec and not mix:
        raise ValueError("使用原片声音时请省略 audio 字段")
    elapsed, frames, samples = Fraction(0), 0, 0
    clip_frames = []
    n = len(spec["clips"])
    # Quantize cumulative boundaries so rounding does not drift across cuts.
    for i, clip in enumerate(spec["clips"]):
        if not isinstance(clip, dict):
            raise ValueError(f"第 {i+1} 个镜头格式不符")
        start, end = number(clip["start"]), number(clip["end"])
        elapsed += end - start
        boundary = round(elapsed * fps)
        if boundary <= frames:
            raise ValueError(f"第 {i+1} 个区间无效或不足一个输出帧")
        clip_frames.append([frames, boundary])
        path, sound = source(clip["source"], "video", end)
        inputs.extend(["-protocol_whitelist", "file", "-ss", f"{float(start):.6f}",
                       "-t", f"{float(end-start):.6f}", "-i", str(path)])
        graph.append(f"[{i}:v:0]fps={fps}:start_time=0:eof_action=pass,"
                     f"tpad=stop_mode=clone:stop=2,trim=end_frame={boundary-frames},"
                     f"scale='max(2,trunc(min({w},{h}*dar)/2)*2)':"
                     f"'max(2,trunc(min({h},{w}/dar)/2)*2)',"
                     f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{i}]")
        until = round(boundary * 48000 / fps)
        if not mix:
            audio = f"[{i}:a:0]aresample=48000:async=1:first_pts=0" if sound else "anullsrc=r=48000:cl=stereo"
            graph.append(f"{audio},aformat=channel_layouts=stereo,apad,"
                         f"atrim=end_sample={until-samples},asetpts=N/SR/TB[a{i}]")
        frames, samples = boundary, until

    seconds = frames / fps
    graph.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0,setpts=N/({float(fps)}*TB)[v]")
    if mix:
        path, _ = source(mix, "audio", min(seconds, elapsed))
        inputs.extend(["-protocol_whitelist", "file", "-i", str(path)])
        graph.append(f"[{n}:a:0]aresample=48000:first_pts=0,aformat=channel_layouts=stereo,"
                     f"apad,atrim=end_sample={samples},asetpts=N/SR/TB[a]")
    else:
        graph.append("".join(f"[a{i}]" for i in range(n)) + f"concat=n={n}:v=0:a=1[a]")
    summary = dict(clips=n, frames=frames, seconds=float(seconds), fps=float(fps),
                   width=w, height=h, audio="mix" if mix else "original")
    if getattr(args, "clip_frames", False):
        summary["clip_frames"] = clip_frames
    if not args.check:
        ff = tool("ffmpeg", args.bin_dir)
        encode = encoder(ff)
        run([ff, "-nostdin", "-n", "-v", "error", "-xerror", *inputs,
             "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", "-r", str(fps),
             *encode, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)])
        verify_output(probe, target, w, h, frames, fps, seconds)
        summary["output"] = str(target)
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan")
    cli.add_argument("output", nargs="?")
    cli.add_argument("--check", action="store_true", help="只核验计划、媒体流和区间")
    cli.add_argument("--clip-frames", action="store_true", help="普通分镜也输出主镜实际帧界，供创意验收")
    cli.add_argument("--bin-dir", type=Path)
    cli.add_argument("--window", nargs=2, type=int, metavar=("FIRST", "STOP"),
                     help="只合成指定成片帧区间，含入不含出，保持原时间坐标和音轨")
    cli.add_argument("--audit-dir", type=Path, help="在新目录保存帧映射与压前摘要")
    options = cli.parse_intermixed_args()
    if not options.check and not options.output:
        cli.error("渲染需要提供输出文件")
    try:
        edit(options)
    except (ValueError, OSError, KeyError, TypeError, ZeroDivisionError, OverflowError) as exc:
        cli.error(str(exc))
