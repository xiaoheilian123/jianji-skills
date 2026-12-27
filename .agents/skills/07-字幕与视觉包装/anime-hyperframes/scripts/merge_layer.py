"""Insert a silent, straight-alpha QTRLE clip into a full-length lyric track."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import sys


def probe(ffprobe, path):
    # QTRLE has one packet per frame, in display order. Check real PTS, not just the average.
    raw = subprocess.check_output([
        ffprobe, "-v", "error", "-protocol_whitelist", "file", "-show_entries",
        "stream=codec_name,pix_fmt,width,height,avg_frame_rate,time_base,nb_frames:packet=pts,duration",
        "-of", "json", path,
    ])
    data = json.loads(raw)
    streams = data["streams"]
    if len(streams) != 1 or (streams[0]["codec_name"], streams[0].get("pix_fmt")) != ("qtrle", "argb"):
        raise ValueError(f"Expected one silent QTRLE/ARGB video stream: {path}")
    stream = streams[0]
    fps = Fraction(stream["avg_frame_rate"])
    count = int(stream["nb_frames"])
    step = 1 / (fps * Fraction(stream["time_base"]))
    packets = data["packets"]
    if (fps <= 0 or count < 1 or len(packets) != count
            or any(p["pts"] != i * step or p["duration"] != step for i, p in enumerate(packets))):
        raise ValueError(f"Expected CFR starting at frame zero: {path}")
    return stream["width"], stream["height"], fps, count


def splice(start, stop, count, fps, mode):
    # Concat emits microseconds. Restore exact frame timestamps even for one-frame segments.
    ranges = [(0, start, "before"), (start, stop, "active"), (stop, count, "after")]
    parts = [(a, b, key) for a, b, key in ranges if b > a]
    inputs = [key for _, _, key in parts if mode == "under" or key != "active"]
    graph = []
    if inputs:
        graph.append(f"[0:v]split={len(inputs)}" + "".join(f"[raw_{k}]" for k in inputs))
    for a, b, key in parts:
        if key in inputs:
            dst = "glyphs" if key == "active" else key
            graph.append(f"[raw_{key}]trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS[{dst}]")
    if mode == "under":
        graph.append("[1:v][glyphs]overlay=alpha=straight:format=auto:shortest=1[active]")
    else:
        graph.append("[1:v]null[active]")
    graph.append("".join(f"[{k}]" for _, _, k in parts)
                 + f"concat=n={len(parts)}:v=1:a=0,settb={1/fps},setpts=N,format=argb[out]")
    return ";".join(graph)


def differences(ff, first, second, count, offset=0):
    # Compare all four decoded channels losslessly. Only an exact match has infinite PSNR.
    graph = (f"[0:v]trim=start_frame={offset}:end_frame={offset+count},setpts=PTS-STARTPTS,format=gbrap[a];"
             "[1:v]format=gbrap[b];[a][b]psnr=stats_file=-:shortest=1")
    stats = subprocess.check_output([*ff, "-protocol_whitelist", "file", "-i", first,
                                     "-protocol_whitelist", "file", "-i", second,
                                     "-filter_complex", graph, "-f", "null", "-"])
    rows = stats.splitlines()
    if len(rows) != count or any(b"psnr_a:" not in row for row in rows):
        raise ValueError("Incomplete frame or alpha comparison")
    return [i for i, row in enumerate(rows) if b"psnr_avg:inf" not in row]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("original", type=Path)
    cli.add_argument("effect", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--start-frame", required=True, type=int, help="Zero-based frame on the final timeline")
    cli.add_argument("--mode", choices=("under", "replace"), default="under")
    cli.add_argument("--bin-dir", type=Path)
    args = cli.parse_args()
    if args.output.exists() or args.output.is_symlink() or args.output.suffix.lower() != ".mov":
        raise ValueError("Choose a new .mov output")
    original, effect = (p.resolve(strict=True) for p in (args.original, args.effect))
    output = args.output.resolve()
    if any(str(p).startswith(("//", "\\\\")) for p in (original, effect, output)):
        raise ValueError("Local paths required")
    bin_dir = str(args.bin_dir.resolve(strict=True)) if args.bin_dir else None
    ffmpeg, ffprobe = (shutil.which(name, path=bin_dir) for name in ("ffmpeg", "ffprobe"))
    if not ffmpeg or not ffprobe:
        raise ValueError("Missing ffmpeg or ffprobe, specify --bin-dir")
    ff = [ffmpeg, "-nostdin", "-n", "-v", "error", "-xerror"]
    info = probe(ffprobe, original)
    width, height, fps, count = info
    clip = probe(ffprobe, effect)
    if clip[:3] != info[:3]:
        raise ValueError("Effect size or frame rate differs from the original")
    start = args.start_frame
    stop = start + clip[3]
    if not 0 <= start < stop <= count:
        raise ValueError("Effect extends outside the original track")
    subprocess.run([*ff, "-protocol_whitelist", "file", "-i", original,
                    "-protocol_whitelist", "file", "-i", effect,
                    "-filter_complex", splice(start, stop, count, fps, args.mode),
                    "-map", "[out]", "-an", "-c:v", "qtrle", "-pix_fmt", "argb",
                    "-fps_mode", "cfr", "-r", str(fps), output], check=True)
    if probe(ffprobe, output) != info:
        raise ValueError("Output geometry, frame rate or length changed")
    changed = differences(ff, output, original, count)
    if not changed or changed[0] < start or changed[-1] >= stop:
        raise ValueError("No change in the selected interval or unexpected changes outside it")
    if args.mode == "replace" and differences(ff, output, effect, clip[3], start):
        raise ValueError("Replacement frames do not match the effect")
    print(json.dumps(dict(output=str(output), mode=args.mode, width=width, height=height,
                          fps=str(fps), frames=count, start_frame=start, end_frame=stop,
                          changed_frames=len(changed), unchanged_outside=count-clip[3]), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"merge_layer: {exc}")
