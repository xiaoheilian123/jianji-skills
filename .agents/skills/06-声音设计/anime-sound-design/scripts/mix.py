"""Render synchronized stems and their stereo sum from user-selected local audio."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import wave

import numpy as np

RATE = 48000
STEMS = ("music", "dialogue", "ambience", "effects")


def samples(sec):
    if type(sec) not in (int, float) or not math.isfinite(sec) or sec < 0:
        raise ValueError("Invalid seconds")
    return round(sec * RATE)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plan", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--bin-dir", type=Path)
    args = ap.parse_args()
    ff = shutil.which(str(args.bin_dir.resolve() / "ffmpeg") if args.bin_dir else "ffmpeg")
    if not ff:
        raise ValueError("FFmpeg not found")
    spec = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    n = samples(spec["duration"])
    if not 0 < n <= 600*RATE or not spec["events"]:
        raise ValueError("Expected a nonempty short edit up to 600 seconds")
    if args.out.exists():
        raise FileExistsError(args.out)
    tracks = {}
    for e in spec["events"]:
        k = e["track"]
        at = samples(e["at"])
        start = samples(e["start"])
        length = samples(e["end"]) - start
        di, do = samples(e.get("fade_in", 0)), samples(e.get("fade_out", 0))
        db = float(e.get("gain_db", 0))
        if (k not in STEMS or length <= 0 or at+length > n or di+do > length
                or not math.isfinite(db) or db > 60):
            raise ValueError(f"Invalid event {e}")
        src = (args.plan.parent / e["source"]).resolve(strict=True)
        if not src.is_file() or str(src).startswith(("//", "\\\\")):
            raise ValueError("Expected a local audio source")
        stream = e.get("stream")
        if stream is not None and (type(stream) != int or stream < 0):
            raise ValueError("Invalid stream index")
        cmd = [ff, "-v", "error", "-nostdin", "-xerror", "-protocol_whitelist", "file",
               "-ss", f"{start/RATE:.9f}", "-i", str(src), "-t", f"{length/RATE:.9f}",
               "-map", "0:a:0" if stream is None else f"0:{stream}", "-vn", "-ac", "2",
               "-ar", str(RATE), "-f", "f32le", "pipe:1"]
        data = np.frombuffer(subprocess.check_output(cmd), dtype="<f4").reshape(-1, 2)
        if not len(data) or len(data) < length - 2 or not np.isfinite(data).all():
            raise ValueError(f"Short or invalid audio at {src}, expected {length}, got {len(data)}")
        y = data[:length].copy()
        y *= 10**(db/20)
        if di:
            y[:di] *= np.linspace(0,1,len(y[:di]))[:,None]
        if do:
            y[-do:] *= np.linspace(1,0,len(y[-do:]))[:,None]
        if k not in tracks:
            tracks[k] = np.zeros((n,2), np.float32)
        tracks[k][at:at+len(y)] += y
    tracks["mix"] = sum(tracks.values())
    peak = max(float(np.max(np.abs(y))) for y in tracks.values())
    if not math.isfinite(peak) or not np.any(tracks["mix"]):
        raise ValueError("Empty or invalid mix")
    factor = min(1., 10**(-1/20)/peak)
    args.out.mkdir(parents=True, exist_ok=False)
    for name, y in tracks.items():
        p = args.out / (name + ".wav")
        with wave.open(str(p), "wb") as w:
            w.setparams((2, 3, RATE, n, "NONE", "not compressed"))
            for i in range(0, n, RATE):
                pcm = np.rint(y[i:i+RATE] * (factor * 8388607)).astype("<i4")
                w.writeframesraw(pcm.view("u1").reshape(-1, 4)[:, :3].tobytes())
        with wave.open(str(p)) as w:
            if w.getnframes() != n:
                raise ValueError(f"Incomplete stem {p}")
    print(json.dumps(dict(folder=str(args.out.resolve()), seconds=n/RATE, stems=list(tracks),
                          common_gain_db=20*math.log10(factor)), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"mix: {exc}")
