"""Synthesize a stereo sweep, impact and spinning electronic tail for an X reveal."""
import argparse
import json
from pathlib import Path
import sys
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mix import RATE


def synthesize(samples, *, gain=1.0):
    """Return stereo PCM16 and event offsets on the actual sample grid."""
    if type(samples) is not int or not RATE//4 <= samples <= 12*RATE:
        raise ValueError("samples 须为 0.25–12 秒内的每声道整数采样数")
    if type(gain) not in (int, float) or not 0 <= gain <= 1:
        raise ValueError("gain 须在 0–1 之间")
    if not gain:
        return np.zeros((samples, 2), dtype="<i2"), []

    # Scale the envelopes and timing with the cut. Keep the oscillators in Hz.
    start, hit, tail = (round(samples*c/260) for c in (5, 53, 170))
    events = [dict(kind=kind, sample=i) for kind, i in
              (("sweep", start), ("impact", hit), ("tail", tail))]
    scale = samples / (2.6*RATE)
    tau = 2*np.pi
    rng = np.random.default_rng(53)
    mix = np.zeros((samples, 2))

    # Moving air crosses the screen from left to right before the opening.
    n = hit - start
    u = np.arange(n)/n
    noise = rng.standard_normal(n+14)
    air = np.convolve(noise, np.hanning(15), "valid")
    air -= np.convolve(noise, np.hanning(5), "valid")[5:-5] * 3.5
    phase = tau*np.cumsum(340 + 1270*u**3)/RATE
    sweep = (.042*air + .06*np.sin(phase)) * np.sin(np.pi*u)**.55 * (.5+u)
    mix[start:hit] = sweep[:, None] * np.column_stack((1.55-1.1*u, .45+1.1*u))

    # Centre the bass hit. The short upper partial keeps it audible on a phone.
    t = np.arange(samples-hit)/RATE
    r = t/scale
    phase = tau*scale*(55*r + 148*.038*(1-np.exp(-r/.038)))
    body = np.sin(phase) + .32*np.sin(2*phase) + .14*np.sin(3*phase)
    snap = np.convolve(rng.standard_normal(len(r)+8), np.hanning(9), "valid")
    impact = body*np.exp(-3.8*r) + .22*snap*np.exp(-50*r)
    mix[hit:] += (impact*(1-np.exp(-850*r)))[:, None]

    # A softer, slowly beating low chord decays across the handoff.
    bed = np.sin(tau*82.4*t) + .46*np.sin(tau*123.5*t) + .34*np.sin(tau*165.6*t)
    bed *= .20*(1-np.exp(-4*r))*np.exp(-1.3*r)
    mix[hit:] += bed[:, None]

    # Accelerating amplitude modulation and stereo echoes follow the arcs.
    p = np.clip(r/1.17, 0, 1)
    pulse = tau*(6*p + 7*p*p)
    tone = tau*np.cumsum(330 + 330*p**1.6)/RATE
    ring = np.sin(tone + 1.1*np.sin(2*tone)) + .34*np.sin(1.502*tone)
    ring *= .21*(.55+.45*np.cos(pulse)) * (1-np.exp(-24*r))
    ring *= np.exp(-.55*r-5*np.maximum(0, r-1.17))
    pan = .48*np.sin(.36*pulse)
    mix[hit:] += ring[:, None]*np.column_stack((1-pan, 1+pan))
    for delay, level in ((.091, .27), (.153, .19), (.276, .12), (.405, .07)):
        offset = round(delay*scale*RATE)
        mix[hit+offset:, :] += level*ring[:-offset, None]*[1+level, 1-level]

    # Glassy partials answer the hit, then climb in short, overlapping pulses.
    for i, hz in enumerate((660, 990, 1320, 1480, 1760, 1980, 2220, 2640)):
        offset = round((.024 + .19*i - .007*i*i)*scale*RATE)
        dt = r[offset:]-r[offset]
        carrier = tau*hz*t[:len(dt)]
        glass = np.sin(carrier + .54*np.sin(1.41*carrier)*np.exp(-36*dt))
        glass += .32*np.sin(2.01*carrier)
        glass *= .19*np.exp(-12*dt)*(1-np.exp(-470*dt))
        mix[hit+offset:] += glass[:, None]*([.7, 1.2] if i%2 else [1.2, .7])

    fade = round(.18*scale*RATE)
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None]**2
    mix *= gain*32767*10**(-4/20) / np.max(np.abs(mix))
    return np.rint(mix).astype("<i2"), events


def write_x_sound(path, samples, *, gain=1.0):
    path = Path(path).absolute()
    if (path.suffix.lower() != ".wav" or path.as_posix().startswith("//")
            or ":" in path.as_posix()[len(path.drive):] or path.is_reserved()):
        raise ValueError("请指定未占用的本地 .wav 文件")
    signal, events = synthesize(samples, gain=gain)
    with path.open("xb") as fp, wave.open(fp, "wb") as out:
        out.setparams((2, 2, RATE, samples, "NONE", "not compressed"))
        out.writeframes(signal.tobytes())
    return events


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--samples", type=int, default=124800, help="每声道采样数，默认 2.6 秒")
    ap.add_argument("--gain", type=float, default=1, help="线性增益 0–1")
    args = ap.parse_args()
    events = write_x_sound(args.out, args.samples, gain=args.gain)
    print(json.dumps(dict(file=str(args.out), samples=args.samples, seconds=args.samples/RATE,
                          events=events), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, wave.Error) as exc:
        raise SystemExit(f"x_sound: {exc}")
