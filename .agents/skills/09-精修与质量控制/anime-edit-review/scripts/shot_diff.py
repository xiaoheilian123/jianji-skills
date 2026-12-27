"""只读核对两版的映射、压前 SHA-256 与锁定项。帧号从 0 起，区间含入不含出。"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_versions as av


def _local(path):
    path = Path(path)
    if path.as_posix().startswith("//") or ":" in str(path)[len(path.drive):]:
        raise ValueError("仅支持本机文件")
    return av.local(path)


def _json(path):
    return json.loads(_local(path).read_text("utf-8-sig"))


def _read(plan, mapping, digest):
    config = _json(plan)
    rate = config.get("fps") if isinstance(config, dict) else None
    if type(rate) not in (int, float) or not math.isfinite(rate) or rate <= 0:
        raise ValueError(f"{plan} 需要有效 fps")
    rows, images = [], []
    with mapping.open(encoding="utf-8-sig", newline="") as frames, \
            digest.open(encoding="utf-8-sig", newline="") as summary:
        table, hashes = csv.DictReader(frames, strict=True), csv.reader(summary, strict=True)
        fields = table.fieldnames or []
        if not {"帧", "镜号"} <= set(fields) or len(set(fields)) != len(fields):
            raise ValueError(f"{mapping} 需要唯一列名，含帧、镜号")
        for i, row in enumerate(table):
            shot = row["镜号"]
            if (None in row or None in row.values() or row["帧"] != str(i) or not shot.strip()):
                raise ValueError(f"{mapping} 第 {i} 帧不连续或列不完整")
            if "成片秒" in row:
                time = float(row["成片秒"])
                if not math.isfinite(time) or abs(time - i / rate) > 1e-6:
                    raise ValueError(f"{mapping} 第 {i} 帧与 {rate} fps 不符")
            item = next(hashes, [])
            if (len(item) != 3 or item[:2] != [str(i), shot]
                    or not re.fullmatch("[0-9a-fA-F]{64}", item[2])):
                raise ValueError(f"{digest} 第 {i} 帧缺失、镜号错位或摘要无效")
            rows.append(row)
            images.append(item[2].lower())
        if not rows or next(hashes, None) is not None:
            raise ValueError("帧映射为空或压前摘要多出帧")
    return rate, rows, images


def _mask(intervals, count):
    mask = bytearray(count)
    if intervals is None:
        return mask
    if not isinstance(intervals, list):
        raise ValueError("区间须为数组")
    for pair in intervals:
        if (not isinstance(pair, (list, tuple)) or len(pair) != 2
                or not all(type(n) is int for n in pair) or not 0 <= pair[0] < pair[1] <= count):
            raise ValueError(f"区间超界或格式错误 {pair}")
        a, b = pair
        mask[a:b] = b"\x01" * (b-a)
    return mask


def _media(films, bin_dir, lock_audio, srt, frames, fps):
    checks = {}
    if films is not None:
        paths = list(map(_local, films))
        if len(paths) != 2 or paths[0].samefile(paths[1]):
            raise ValueError("需要两版不同成片")
        streams = [av.inspect(p, bin_dir, False) for p in paths]
        checks["video_timing"] = av.compare(*streams)
        # Equal files of the wrong length or cadence would not verify this timeline.
        for path, (_, rows) in zip(paths, streams):
            if len(rows) != frames or any(abs(float(w["pts"] - rows[0]["pts"]) - i/fps) > .001
                                          for i, w in enumerate(rows)):
                raise ValueError(f"{path.name} 与帧映射的帧数或时间不符")
        if lock_audio:
            checks["aac_packets"] = av.compare(*(av.inspect(p, bin_dir, True) for p in paths))
    elif lock_audio:
        raise ValueError("--lock-audio 需要 --films")
    for i, pair in enumerate(srt, 1):
        a, b = pair
        hashes = [hashlib.sha256(_local(p).read_bytes()).hexdigest() for p in (a, b)]
        checks[f"srt_{i}"] = dict(equal=hashes[0] == hashes[1], sha256=hashes)
    return checks


def compare(before, after, *, expected=None, locked=None, maps=None, digests=None, plans=None,
            films=None, bin_dir=None, lock_audio=False, srt=()):
    """Compare aligned projects. Supplied path pairs are relative to the working directory."""
    roots = [Path(before), Path(after)]
    if not all(p.is_dir() for p in roots) or roots[0].samefile(roots[1]):
        raise ValueError("需要两版不同的工程目录")

    def paths(pair, default):
        if pair is None:
            pair = [p / default for p in roots]
        a, b = map(_local, pair)
        return a, b

    plan = paths(plans, "剪法设计.json")
    mapping = paths(maps, "剪辑分轨/画面/帧映射.csv")
    digest = paths(digests, "剪辑分轨/画面/核查/压前摘要.csv")
    if digest[0].samefile(digest[1]):
        raise ValueError("需分别提供两版压前摘要")
    left, right = [_read(*inputs) for inputs in zip(plan, mapping, digest)]
    fps, count = left[0], len(left[1])
    if fps != right[0] or count != len(right[1]):
        raise ValueError("两版帧数或帧率不同，需重新对齐时间线后再比")
    unknown = []
    if isinstance(expected, dict):
        if expected.get("frames", count) != count or expected.get("fps", fps) != fps:
            raise ValueError("影响范围与工程时间线不符")
        unknown = expected.get("unknown", [])
        if "locked_ranges" in expected:
            locked = expected["locked_ranges"] + ([] if locked is None else locked)
        expected = expected["ranges"]
        if not isinstance(unknown, list) or expected is None:
            raise ValueError("影响报告缺少有效范围或未知项列表")
    planned, protected = _mask(expected, count), _mask(locked, count)
    moved = [x != y for x, y in zip(left[1], right[1])]
    changed = [x != y for x, y in zip(left[2], right[2])]

    def spans(fn):
        return list(av._runs([fn(i) for i in range(count)], 0))

    result = dict(before=str(before), after=str(after), fps=fps, frames=count,
                  evidence="preencode_sha256", picture=list(av._runs(changed, 0)),
                  mapping_only=spans(lambda i: moved[i] and not changed[i]),
                  picture_only=spans(lambda i: changed[i] and not moved[i]),
                  both=spans(lambda i: moved[i] and changed[i]),
                  expected_checked=expected is not None, unknown=unknown,
                  expected_unchanged=spans(lambda i: planned[i] and not changed[i]),
                  unexpected=spans(lambda i: expected is not None and changed[i] and not planned[i]),
                  locked_changes=spans(lambda i: protected[i] and (changed[i] or moved[i])))
    checks = _media(films, bin_dir, lock_audio, srt, count, fps)
    result["checks"] = checks
    result["ok"] = (not result["unexpected"] and not result["locked_changes"] and not unknown
                    and all(check["equal"] for check in checks.values()))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--expected", type=Path, help="shot-impact 输出的 JSON 或帧区间数组")
    parser.add_argument("--locked", type=Path, help="锁定画面和映射的帧区间 JSON 数组")
    for name, desc in (("maps", "帧映射 CSV"), ("digests", "无表头的帧号,镜号,SHA256"),
                       ("plans", "含 fps 的剪法设计 JSON"), ("films", "另核成片的实际时序")):
        parser.add_argument("--" + name, type=Path, nargs=2, metavar=("BEFORE", "AFTER"), help=desc)
    parser.add_argument("--bin-dir", type=Path, help="ffprobe 所在目录")
    parser.add_argument("--lock-audio", action="store_true", help="配合 --films 核对 AAC 包和时序")
    parser.add_argument("--srt", type=Path, nargs=2, action="append", default=[], help="逐字节核对两版 SRT，可重复")
    args = parser.parse_args()
    try:
        for flag in ("locked", "expected"):
            path = getattr(args, flag)
            if path is not None:
                data = _json(path)
                if data is None:
                    raise ValueError(f"--{flag} 缺少区间")
                setattr(args, flag, data)
        result = compare(**vars(args))
    except (OSError, ValueError, csv.Error, TypeError, KeyError, ZeroDivisionError, OverflowError) as error:
        result = dict(ok=False, error=str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
