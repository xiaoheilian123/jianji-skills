"""Compare every native H.264 yuv420p frame decoded by software and selected GPUs."""
import argparse
from fractions import Fraction
from itertools import groupby
import json
from pathlib import Path
import re
import subprocess
import sys


# hwdownload requires actual hardware frames. CUVID uses a dedicated decoder.
HW = {
    # Auto frame threading can exhaust D3D11VA's surface pool on UHD inputs.
    "d3d11va": ["-hwaccel", "d3d11va", "-hwaccel_output_format", "d3d11", "-threads", "1"],
    "dxva2": ["-hwaccel", "dxva2", "-hwaccel_output_format", "dxva2_vld"],
    "cuvid": ["-c:v", "h264_cuvid"],
}


class Unsupported(Exception):
    """The input or requested hardware path cannot be checked."""


def parse_hashes(text):
    headers = dict(line[1:].split(": ", 1) for line in text.splitlines()
                   if line.startswith("#") and ": " in line)
    tick = Fraction(headers["tb 0"])
    width, height = map(int, headers["dimensions 0"].split("x"))
    if tick <= 0 or min(width, height) <= 0 or headers["hash"] != "MD5":
        raise ValueError("Invalid framemd5 header")
    size = width * height + 2 * ((width + 1) // 2) * ((height + 1) // 2)
    frames = []
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        stream, _, pts, duration, count, digest = map(str.strip, line.split(","))
        start, length = tick * int(pts), tick * int(duration)
        if stream != "0" or int(count) != size or not re.fullmatch("[0-9a-f]{32}", digest):
            raise ValueError(f"Invalid raw frame at index {len(frames)}")
        if length <= 0 or (frames and start <= frames[-1][0]):
            raise ValueError(f"Invalid display time at index {len(frames)}")
        frames.append((start, length, digest))
    if not frames:
        raise ValueError("No frames decoded")
    return headers["dimensions 0"], frames


def decode(ffmpeg, path, backend):
    options = HW[backend] if backend else ["-hwaccel", "none"]
    download = "hwdownload,format=nv12," if backend in ("d3d11va", "dxva2") else ""
    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-nostats", "-loglevel", "level+info",
           "-xerror", "-protocol_whitelist", "file", "-noautorotate", *options, "-i", path,
           "-map", "0:V:0", "-vf", download + "format=yuv420p", "-fps_mode", "passthrough",
           "-enc_time_base", "demux", "-f", "framemd5", "pipe:1"]
    p = subprocess.run(cmd, capture_output=True, encoding="utf8", errors="replace")
    errors = [line for line in p.stderr.splitlines() if re.search(r"\[(error|fatal|panic)\]", line)]
    if p.returncode or errors:
        detail = "\n".join(errors)[:900] or p.stderr[-900:]
        if re.search(r"unknown decoder|unrecognized hwaccel|no device available|device creation failed|"
                     r"cannot load (?:nvcuda|nvcuvid|libcuda)|no such filter|not supported on this device",
                     p.stderr, re.I):
            raise Unsupported(detail)
        raise ValueError(f"FFmpeg exit {p.returncode}: {detail}")
    if not backend and not re.search(r"Stream #0:\d+.*?: Video: h264\b.*?, yuv420p\b", p.stderr):
        raise Unsupported("This check requires 8-bit H.264 yuv420p")
    return parse_hashes(p.stdout)


def compare(reference, actual):
    size, frames = reference
    other_size, decoded = actual
    result = dict(status="mismatch", dimensions=other_size, frames=len(decoded))
    if size != other_size or len(frames) != len(decoded):
        return dict(result, error="Different dimensions or frame count")
    for i, (a, b) in enumerate(zip(frames, decoded)):
        if a[:2] != b[:2]:
            return dict(result, error="Different display timing", index=i,
                        expected_seconds=str(a[0]), actual_seconds=str(b[0]),
                        expected_duration=str(a[1]), actual_duration=str(b[1]))
    changed = [i for i, (a, b) in enumerate(zip(frames, decoded)) if a[2] != b[2]]
    spans = []
    for _, group in groupby(enumerate(changed), key=lambda pair: pair[1] - pair[0]):
        run = [n for _, n in group]
        first, last = run[0], run[-1]
        spans.append(dict(first=first, last=last, start_s=round(float(frames[first][0]), 6),
                          end_exclusive_s=round(float(sum(frames[last][:2])), 6)))
    if not changed:
        result["status"] = "match"
    return dict(result, different_frames=len(changed), ranges=spans)


def check_file(file, ffmpeg, backends):
    """Run the same read-only check from the review workflow and the standalone CLI."""
    report = dict(file=str(file), ok=False, checks={})
    code = 0
    for name in [None, *dict.fromkeys(backends or ["d3d11va"])]:
        try:
            path = file.resolve(strict=True)
            if not path.is_file() or not path.stat().st_size:
                raise ValueError("Expected a nonempty local file")
            data = decode(ffmpeg, path, name)
            if name is None:
                reference = data
                report["software"] = dict(dimensions=data[0], frames=len(data[1]))
                continue
            result = compare(reference, data)
            if result["status"] != "match":
                code = max(code, 1)
        except (Unsupported, OSError, ValueError, KeyError, ZeroDivisionError) as exc:
            result = dict(status="unsupported" if isinstance(exc, Unsupported) else "error", error=str(exc))
            code = 2
            if name is None:
                report["software"] = result
                break
        report["checks"][name] = result
    report["ok"] = code == 0
    return report, code


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--ffmpeg", default="ffmpeg", help="FFmpeg executable (tested with 7.1)")
    cli.add_argument("--backend", choices=HW, action="append", help="Repeat per hardware path, default d3d11va")
    args = cli.parse_args()
    report, code = check_file(args.file, args.ffmpeg, args.backend)
    print(json.dumps(report, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    sys.exit(main())
