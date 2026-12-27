"""Suggest 16 memory cuts inside a user-selected, steady 16-beat passage."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from scipy.fft import rfft

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(name) / "scripts") for name in
                ("anime-edit-director", "anime-storyboard-edit")]
from roughcut import local_file, tool
from workflow import LOCAL_BIN

RATE = 24000
WINDOW, HOP = 480, 48  # 20 ms Hann window, 2 ms hop


def validate_duration(duration):
    if not 1.6 <= duration <= 32:
        raise ValueError("请选 1.6–32 秒的稳定 16 拍片段")


def candidates(audio, duration):
    """Measure 15 interior attacks. Keep both user-supplied boundaries fixed."""
    validate_duration(duration)
    if len(audio) + 24 < round(duration * RATE) or not np.isfinite(audio).all():
        raise ValueError("音轨未覆盖所选区间或含无效采样")
    frames = np.lib.stride_tricks.sliding_window_view(audio, WINDOW)[::HOP]
    spectrum = np.abs(rfft(frames * np.hanning(WINDOW).astype(np.float32)))[:, 1:150]
    flux = np.maximum(0, np.diff(np.log1p(10 * spectrum), axis=0)).sum(axis=1)
    times = (WINDOW / 2 + (np.arange(len(flux)) + .5) * HOP) / RATE
    # Suppress sustained tones, quiet passages and the noisy background between hits.
    baseline = np.median(flux)
    threshold = max(1., baseline + 4 * 1.4826 * np.median(np.abs(flux - baseline)))
    step = duration / 16
    beats = [0.]
    weak = []
    for i in range(1, 16):
        nearby = np.flatnonzero(np.abs(times - i * step) <= min(.1, step * .2))
        k = nearby[np.argmax(flux[nearby])]
        if flux[k] < threshold:
            weak.append(i + 1)
        beats.append(float(times[k]))
    if weak:
        raise ValueError(f"第 {weak} 张附近起音不清，请复听后手动标拍")
    return [*beats, duration]


def main():
    parser = argparse.ArgumentParser(description="四分屏回忆卡点：对已选 16 拍区间估计中间 15 个起音，须复听")
    parser.add_argument("audio", help="本地媒体，取第一条音轨")
    parser.add_argument("--start", required=True, type=float, help="素材首拍秒")
    parser.add_argument("--end", required=True, type=float, help="素材结束秒，不含")
    parser.add_argument("--at", type=float, help="成片首拍秒，默认同 --start")
    parser.add_argument("--bin-dir", type=Path)
    args = parser.parse_args()
    try:
        at = args.start if args.at is None else args.at
        if not all(math.isfinite(t) and t >= 0 for t in (at, args.start, args.end)):
            raise ValueError("时间须为非负有限秒数")
        duration = args.end - args.start
        validate_duration(duration)
        path = local_file(args.audio, Path.cwd())
        ff = tool("ffmpeg", args.bin_dir or (None if shutil.which("ffmpeg") else LOCAL_BIN))
        cmd = [ff, "-v", "error", "-nostdin", "-xerror", "-protocol_whitelist", "file",
               "-ss", f"{args.start:.9f}", "-i", str(path), "-t", f"{duration:.9f}",
               "-map", "0:a:0", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "pipe:1"]
        proc = subprocess.run(cmd, capture_output=True)
        if proc.returncode:
            raise ValueError(proc.stderr.decode("utf-8", "replace") or "音频解码失败")
        points = candidates(np.frombuffer(proc.stdout, dtype="<f4"), duration)
        beats = [round(at + t, 9) for t in points]
        if any(a >= b for a, b in zip(beats, beats[1:])):
            raise ValueError("成片时间精度不足")
        print(json.dumps(dict(beats=beats, source=[args.start, args.end], review_required=True),
                         allow_nan=False))
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
