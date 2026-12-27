"""Synthesize a frame-timed projector motor and claw mechanism as a local WAV."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import sys
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mix import RATE


def synthesize(frames, fps, rate=24, seed=42):
    """Generate a mono PCM signal, with spin-up and rundown inside the interval."""
    try:
        fps = Fraction(str(fps))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("fps 须为正数或分数") from exc
    if type(frames) is not int or not 1 <= fps <= 240 or not 1 <= frames <= 600*fps:
        raise ValueError("frames 须为正整数，fps 须在 1–240，时长不超过 600 秒")
    if type(rate) not in (int, float) or not 6 <= rate <= 60:
        raise ValueError("rate 须在 6–60 次/秒")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("seed 须为无符号 32 位整数")

    n = round(frames*RATE/fps)
    end = (n-1)/RATE
    rise, fall = min(.18, end*.3), min(.24, end*.4)
    ramp = min(.007, end*.1)
    rng = np.random.default_rng(seed)
    mono = np.empty(n, np.float32)
    peak = 0.
    for i in range(0, n, RATE):
        t = np.arange(i, min(i+RATE, n), dtype=np.float64) / RATE
        # Integrate a linear speed ramp at each end. Shaft phase stays continuous.
        up, down = np.minimum(t, rise), np.maximum(0, t-end+fall)
        phase = rate * (t - .6*up*(1-.5*up/rise) - .4*down**2/fall)
        shaft = 2*np.pi*phase
        motor = .09*np.sin(4*shaft) + .045*np.sin(9*shaft) + .02*np.sin(19*shaft)
        # Two unequal impacts per cycle, with case resonance and a short noise burst.
        tap = phase % 1 / rate
        latch = (phase-.25) % 1 / rate
        impact = np.exp(-350*tap) + .42*np.exp(-480*latch)
        noise = np.convolve(rng.standard_normal(len(t)+6),
                            [.1, .2, .3, .32, .3, .2, .1], "valid")
        case = .33*np.sin(2*np.pi*729*t) + .18*np.sin(2*np.pi*1635*t)
        sound = motor + .045*noise + impact*(case + .65*noise)
        sound *= (1-.4*(1-up/rise)-.8*down/fall)
        sound *= np.minimum(1, np.minimum(t, end-t)/ramp)
        mono[i:i+len(t)] = sound
        peak = max(peak, float(np.max(np.abs(sound))))
    mono *= 32767 * 10**(-6/20) / peak
    return np.rint(mono, out=mono).astype("<i2")


def write_wav(path, frames, fps, rate=24, seed=42):
    path = Path(path).absolute()
    if (path.suffix.lower() != ".wav" or path.as_posix().startswith("//")
            or ":" in path.as_posix()[len(path.drive):] or path.is_reserved()):
        raise ValueError("请指定未占用的本地 .wav 文件")
    signal = synthesize(frames, fps, rate, seed)
    with path.open("xb") as fp, wave.open(fp, "wb") as out:
        out.setparams((2, 2, RATE, len(signal), "NONE", "not compressed"))
        for i in range(0, len(signal), RATE):
            out.writeframesraw(signal[i:i+RATE].repeat(2).tobytes())
    return len(signal)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--frames", required=True, type=int, help="成片帧数")
    ap.add_argument("--fps", required=True, help="成片帧率，可用 30000/1001")
    ap.add_argument("--rate", type=float, default=24, help="稳定时每秒走片次数")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    n = write_wav(args.out, args.frames, args.fps, args.rate, args.seed)
    print(json.dumps(dict(file=str(args.out), samples=n, seconds=n/RATE), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, wave.Error) as exc:
        raise SystemExit(f"projector_sound: {exc}")
