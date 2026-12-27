"""Find irregular attack candidates or group already reviewed output-frame marks."""
import argparse
from bisect import bisect_left
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from scipy.fft import rfft
from scipy.signal import find_peaks

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(name) / "scripts") for name in
                ("anime-edit-director", "anime-storyboard-edit")]
from roughcut import local_file, number, tool
from workflow import LOCAL_BIN

RATE, WINDOW, HOP = 24000, 480, 48


def validate(marks):
    if (any(type(f) is not int or f < 0 for f in marks)
            or any(a >= b for a, b in zip(marks, marks[1:]))):
        raise ValueError("成片帧号须为严格递增的非负整数")


def groups(frames, size):
    """Only first-visible frames here. A segment's exclusive end is decided separately."""
    validate(frames)
    if not frames or type(size) is not int or size < 1:
        raise ValueError("请提供已确认的帧号和正整数组长")
    result = []
    for i in range(0, len(frames), size):
        part = frames[i:i+size]
        result.append(dict(at=part[0], frames=part, offsets=[f-part[0] for f in part],
                           missing=size-len(part)))
    return result


def attacks(audio, sensitivity):
    # As in memory_beats, look for positive log-spectral flux. Use local peaks
    # across the whole passage instead of searching near equally spaced beats.
    windows = np.lib.stride_tricks.sliding_window_view(audio, WINDOW)[::HOP]
    hann = np.hanning(WINDOW).astype(np.float32)
    flux = np.empty(len(windows)-1, dtype=np.float32)
    for i in range(0, len(flux), 2048):
        block = windows[i:i+2049]
        spectrum = np.abs(rfft(block*hann))[:, 1:150]
        diff = np.diff(np.log1p(10*spectrum), axis=0)
        flux[i:i+len(diff)] = np.maximum(0, diff).sum(axis=1)
    baseline = np.median(flux)
    threshold = max(1., baseline + sensitivity * 1.4826 * np.median(np.abs(flux-baseline)))
    indices, _ = find_peaks(flux, height=threshold)
    for i in sorted(indices, key=flux.__getitem__, reverse=True):
        yield Fraction(WINDOW//2 + int(i)*HOP + HOP//2, RATE), float(flux[i])


def timing(start, end, fps, at, locked, gap, sensitivity):
    rate, offset = number(fps), number(at)
    seconds = number(end) - number(start)
    if not 1 <= rate <= 240 or not Fraction(1, 20) <= seconds <= 600:
        raise ValueError("要求 1–240 fps 和 0.05–600 秒的音频区间")
    if type(gap) is not int or gap < 1 or not number(sensitivity):
        raise ValueError("补点间隔须为正整数帧，检测阈值系数须为正数")
    validate(locked)
    first, stop = round(offset*rate), round((offset+seconds)*rate)
    if first >= stop or any(not first <= f < stop for f in locked):
        raise ValueError(f"所选区间没有可用帧，或手工标记不在成片 [{first}, {stop}) 帧内")
    return rate, offset, seconds, first, stop


def scan(audio, start, end, fps, at, locked, gap=2, sensitivity=3):
    rate, offset, seconds, first, stop = timing(start, end, fps, at, locked, gap, sensitivity)
    samples = round(seconds*RATE)
    if len(audio) < samples-2 or not np.isfinite(audio).all():
        raise ValueError("音轨未覆盖所选区间或含无效采样")
    suggested = list(locked)
    peaks = []
    for t, score in attacks(audio[:samples], sensitivity):
        frame = round((offset+t)*rate)
        if not first <= frame < stop:
            continue
        # Stronger attacks win inside the refractory gap. Locks always win.
        pos = bisect_left(suggested, frame)
        if ((pos and frame-suggested[pos-1] < gap)
                or (pos < len(suggested) and suggested[pos]-frame < gap)):
            continue
        suggested.insert(pos, frame)
        peaks.append(dict(frame=frame, source=round(float(start+t), 9),
                          time=round(float(offset+t), 9), strength=round(score, 4)))
    peaks.sort(key=lambda p: p["frame"])
    return dict(source=[start, end], at=at, fps=fps, locked=locked, review_required=True,
                candidates=[p["frame"] for p in peaks], suggested=suggested, peaks=peaks)


def read_mono(ff, path, start, seconds):
    """Share the first-track sample clock with visual waveform layers."""
    cmd = [ff, "-v", "error", "-nostdin", "-xerror", "-protocol_whitelist", "file",
           "-ss", f"{float(start):.9f}", "-i", str(path), "-t", f"{float(seconds):.9f}",
           "-map", "0:a:0", "-vn", "-ac", "1", "-af", f"aresample={RATE}:async=1:first_pts=0",
           "-ar", str(RATE), "-f", "f32le", "pipe:1"]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode:
        raise ValueError(proc.stderr.decode("utf-8", "replace") or "音频解码失败")
    return np.frombuffer(proc.stdout, dtype="<f4")


def analyze(args):
    at = args.start if args.at is None else args.at
    _, _, seconds, _, _ = timing(args.start, args.end, args.fps, at, args.locked,
                                 args.gap, args.sensitivity)
    path = local_file(args.audio, Path.cwd())
    ff = tool("ffmpeg", args.bin_dir or (None if shutil.which("ffmpeg") else LOCAL_BIN))
    return scan(read_mono(ff, path, args.start, seconds), args.start, args.end, args.fps, at,
                args.locked, args.gap, args.sensitivity)


def main():
    parser = argparse.ArgumentParser(description="非等距标拍，候选须核听后再分组")
    modes = parser.add_subparsers(dest="mode", required=True)
    detector = modes.add_parser("scan", help="检测不等距起音，保留已锁定的成片帧")
    detector.add_argument("audio", help="本地音视频，取第一条音轨")
    detector.add_argument("--start", required=True, type=float, help="素材起点秒")
    detector.add_argument("--end", required=True, type=float, help="素材终点秒，不含")
    detector.add_argument("--fps", required=True, type=float, help="成片帧率")
    detector.add_argument("--at", type=float, help="素材起点对应的成片秒，默认等于 --start")
    detector.add_argument("--locked", nargs="+", type=int, default=[], help="已确认成片帧号")
    detector.add_argument("--gap", type=int, default=2, help="候选与其他标记最小间隔帧数")
    detector.add_argument("--sensitivity", type=float, default=3, help="阈值系数，越高候选越少")
    detector.add_argument("--bin-dir", type=Path)
    grouping = modes.add_parser("group", help="按已确认的帧号依次分组，无需音频")
    grouping.add_argument("--frames", required=True, nargs="+", type=int, help="已确认的成片帧号")
    grouping.add_argument("--size", required=True, type=int, help="每组标记点数")
    args = parser.parse_args()
    try:
        if args.mode == "scan":
            result = analyze(args)
        else:
            result = dict(size=args.size, groups=groups(args.frames, args.size))
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    except (OSError, OverflowError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
