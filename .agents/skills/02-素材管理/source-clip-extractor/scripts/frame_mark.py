"""Read exact display timestamps near visually selected moments. No media output."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess


def probe(binary, source, *options):
    cmd = [binary, "-v", "error", "-protocol_whitelist", "file",
           "-select_streams", "V:0", *options, "-of", "json", source]
    result = subprocess.run(cmd, capture_output=True, timeout=120)
    if result.returncode or result.stderr.strip():
        raise ValueError(result.stderr.decode("utf-8", "replace")[-1000:] or "无法读取视频")
    return json.loads(result.stdout)


def locate(source, seconds, binary="ffprobe", read_from=None):
    source = Path(source).resolve(strict=True)
    if not source.is_file():
        raise ValueError("需要本地视频文件")
    info = probe(binary, source, "-show_entries", "stream=index,time_base:format=start_time,duration")
    if not info.get("streams"):
        raise ValueError("没有可用视频流")
    stream = info["streams"][0]
    base = Fraction(stream["time_base"])
    origin = Fraction(info["format"]["start_time"])
    duration = Fraction(info["format"]["duration"])
    for value in seconds:
        target = Fraction(str(value))
        if not 0 <= target < duration:
            raise ValueError(f"原片时间越界 {value}")
        # Seek before the second, and decode past it to include reordered frames.
        start = max(0, int(target) - 1) if read_from is None else read_from
        if not 0 <= start <= int(target):
            raise ValueError("预读起点须在原片开头与落点所在整秒之间")
        left = origin + start
        right = origin + int(target) + 3
        data = probe(binary, source, "-threads", "4", "-read_intervals",
                     f"{float(left):.6f}%{float(right):.6f}", "-show_frames",
                     "-show_entries", "frame=pts")
        stamps = [int(f["pts"]) for f in data["frames"]]
        times = [pts * base - origin for pts in stamps]
        if not times or any(b <= a for a, b in zip(times, times[1:])):
            raise ValueError(f"帧时间缺失或不递增，需人工复查 {value}")
        idx = min(range(len(times)), key=lambda i: abs(times[i] - target))
        t = times[idx]
        if t < 0 or abs(t - target) > Fraction(1, 10) or (int(t) > 0 and times[0] > int(t)):
            raise ValueError(f"落点或秒内顺序不确定，需人工复查 {value}")
        yield {"落点秒": round(float(t), 6), "秒内第几帧": sum(int(t) <= v <= t for v in times),
               "视频流": stream["index"], "显示PTS": stamps[idx], "时间基": str(base),
               "文件起始秒": float(origin)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("seconds", nargs="+")
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--read-from", type=int, help="从更早的原片整秒开始解码，用于复核局部定位告警")
    args = parser.parse_args()
    ffprobe = args.bin_dir.resolve() / "ffprobe.exe" if args.bin_dir else "ffprobe"
    print(json.dumps(list(locate(args.source, args.seconds, ffprobe, args.read_from)), ensure_ascii=False))
