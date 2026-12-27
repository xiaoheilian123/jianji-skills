"""Read-only comparison of two local short edits with locked display times."""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from numbers import Integral, Real
from pathlib import Path
import statistics
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review import run


def local(path):
    p = path.resolve(strict=True)
    if not p.is_file() or not p.stat().st_size:
        raise ValueError(f"Expected a nonempty file: {p}")
    return p


def inspect(path, bin_dir, audio):
    if audio:
        fields = ("stream=codec_name,sample_rate,channels,extradata_hash,time_base,start_pts,duration_ts:"
                  "packet=pts,duration,data_hash:packet_side_data=skip_samples,discard_padding")
        options = ["-select_streams", "a", "-show_packets", "-show_data_hash", "sha256"]
    else:
        fields = "stream=width,height,time_base,start_pts,duration_ts:frame=pts,duration,pkt_duration"
        options = ["-select_streams", "V", "-show_frames"]
    p = run(bin_dir, "ffprobe", "-v", "error", "-protocol_whitelist", "file",
            *options, "-show_entries", fields, "-of", "json", path)
    if p.stderr.strip():
        raise ValueError(f"{path.name}: {p.stderr[-800:]}")
    result = json.loads(p.stdout)
    kind = "audio" if audio else "video"
    if len(result.get("streams", [])) != 1:
        raise ValueError(f"{path.name}: need exactly one {kind} stream")
    stream = result["streams"][0]
    tick = Fraction(stream["time_base"])
    if tick <= 0 or stream["duration_ts"] <= 0:
        raise ValueError(f"{path.name}: invalid {kind} time base or duration")
    meta = {"start": str(tick * stream["start_pts"]), "length": str(tick * stream["duration_ts"])}
    keys = ("codec_name", "sample_rate", "channels", "extradata_hash") if audio else ("width", "height")
    for key in keys:
        meta[key] = stream[key]
    if audio and meta["codec_name"] != "aac":
        raise ValueError(f"{path.name}: --lock-audio requires AAC")
    rows = []
    for n, item in enumerate(result["packets" if audio else "frames"]):
        pts = tick * item["pts"]
        duration = tick * (item["duration"] if "duration" in item else item["pkt_duration"])
        if duration <= 0 or (rows and pts <= rows[-1]["pts"]):
            raise ValueError(f"{path.name}: invalid {kind} timing at index {n}")
        row = dict(pts=pts, duration=duration)
        if audio:
            row["sha256"] = item["data_hash"]
            row["padding"] = [s for s in item.get("side_data_list", []) if s]
        rows.append(row)
    if not rows:
        raise ValueError(f"{path.name}: empty {kind} stream")
    return meta, rows


def compare(left, right):
    a, x = left
    b, y = right
    diff = [k for k in a if a[k] != b[k]]
    if len(x) != len(y):
        diff.append("count")
    mismatch = None
    for n, (old, new) in enumerate(zip(x, y)):
        if old != new:
            mismatch = dict(index=n, fields=[k for k in old if old[k] != new[k]],
                            before_pts=str(old["pts"]), after_pts=str(new["pts"]))
            break
    return dict(equal=not diff and mismatch is None, before=a, after=b, counts=[len(x), len(y)],
                changed=diff, first_difference=mismatch)


def _bounded(value, upper=math.inf):
    return (isinstance(value, Real) and not isinstance(value, bool)
            and math.isfinite(value) and 0 <= value <= upper)


def _runs(mask, start):
    """Convert contiguous True samples into absolute half-open ranges."""
    begin = None
    for i, flag in enumerate(mask, start):
        if flag and begin is None:
            begin = i
        elif not flag and begin is not None:
            yield [begin, i]
            begin = None
    if begin is not None:
        yield [begin, start + len(mask)]


def shot_metrics(luma, detail, start, end, *, white=220, clear_ratio=.9):
    """Read one [start, end) shot from aligned 0–255 luma and detail traces."""
    if (not all(isinstance(n, Integral) and not isinstance(n, bool) for n in (start, end))
            or len(luma) != len(detail) or not 0 <= start < end <= len(luma)):
        raise ValueError("亮度与细节序列须等长，区间为有效的绝对整数帧 [start, end)")
    if not _bounded(white, 255) or not _bounded(clear_ratio, 1) or not clear_ratio:
        raise ValueError("white 应在 0–255，clear_ratio 应在 (0, 1]")
    start, end = int(start), int(end)
    y, d = luma[start:end], detail[start:end]
    if not all(_bounded(n, 255) for n in y) or not all(_bounded(n) for n in d):
        raise ValueError("每帧给一个有限亮度值 0–255 和一个非负细节值")
    y, d = list(map(float, y)), list(map(float, d))
    mid = len(y)//2
    center = slice(max(0, mid-2), mid+3)
    level = statistics.mean(y[center])
    baseline = statistics.median(d[center])
    threshold = baseline * float(clear_ratio) if baseline > 0 else None
    clear = ([] if threshold is None else
             list(_runs([n >= threshold for n in d], start)))
    whites = list(_runs([n > white for n in y], start))
    peaks = [max(range(a, b), key=lambda i: y[i-start]) for a, b in whites]
    return dict(start=start, end=end, center_luma=level,
                entry_delta=y[0]-level, exit_delta=y[-1]-level,
                peak_frame=start+y.index(max(y)), dark_frame=start+y.index(min(y)),
                white_peaks=peaks, white_ranges=whites, clear_threshold=threshold,
                clear_ranges=clear, first_clear=clear[0][0] if clear else None)


def compare_shots(versions, intervals, *, edge_gain=10, white=220, clear_ratio=.9):
    """Summarize the same reviewed shot windows across time-aligned versions."""
    intervals = list(intervals)
    if not versions or not intervals or not _bounded(edge_gain, 255):
        raise ValueError("需要版本序列、有序区间与 0–255 的 edge_gain")
    results = {}
    for name, (luma, detail) in versions.items():
        rows = [shot_metrics(luma, detail, a, b, white=white, clear_ratio=clear_ratio)
                for a, b in intervals]
        if any(a["end"] > b["start"] for a, b in zip(rows, rows[1:])):
            raise ValueError("跨版区间必须按时间排序且不能相互重叠")
        results[name] = dict(
            shots=rows, entry_median=statistics.median(r["entry_delta"] for r in rows),
            exit_median=statistics.median(r["exit_delta"] for r in rows),
            both_above=sum(min(r["entry_delta"], r["exit_delta"]) > edge_gain for r in rows))
    return results


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before", type=Path)
    cli.add_argument("after", type=Path)
    cli.add_argument("--bin-dir", type=Path, help="Directory containing ffprobe")
    cli.add_argument("--lock-audio", action="store_true", help="Require identical single AAC track and packet timing")
    cli.add_argument("--srt", type=Path, nargs=2, metavar=("BEFORE", "AFTER"), action="append",
                     default=[], help="Check byte identity of a pair of SRT files. Repeat per pair.")
    args = cli.parse_args()
    out = dict(before=str(args.before), after=str(args.after), ok=False, checks={})
    try:
        paths = [local(p) for p in (args.before, args.after)]
        if paths[0].samefile(paths[1]):
            raise ValueError("Choose two different video files")
        checks = out["checks"]
        checks["video_timing"] = compare(*(inspect(p, args.bin_dir, False) for p in paths))
        if args.lock_audio:
            checks["aac_packets"] = compare(*(inspect(p, args.bin_dir, True) for p in paths))
        for i, pair in enumerate(args.srt, 1):
            digests = [hashlib.sha256(local(p).read_bytes()).hexdigest() for p in pair]
            checks[f"srt_{i}"] = dict(equal=digests[0] == digests[1], sha256=digests, paths=list(map(str, pair)))
        out["ok"] = all(check["equal"] for check in checks.values())
    except (OSError, ValueError, TypeError, KeyError, ZeroDivisionError) as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(out, ensure_ascii=False))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
