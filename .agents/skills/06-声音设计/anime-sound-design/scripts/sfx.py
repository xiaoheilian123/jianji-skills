"""Find local CC0 effects and emit a single event for the existing 48 kHz mixer."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from jianji_config import CONFIG

RATE = 48000
LIBRARY = CONFIG["audio"]["sfx_dir"]


def lookup(rows, words, category, max_seconds):
    words = [w.casefold() for term in words for w in term.split()]
    hits = []
    for r in rows:
        if r["license"] != "CC0-1.0" or category not in r["category"]:
            continue
        if max_seconds is not None and r["frames"] > round(max_seconds * RATE):
            continue
        title = (r["id"] + " " + r["name"]).casefold()
        tags = " ".join([r["category"], r["mood"], *r["keywords"]]).casefold()
        if all(w in title or w in tags for w in words):
            hits.append((sum(w in title for w in words), r))
    return [r for _, r in sorted(hits, key=lambda h: (-h[0], h[1]["id"]))]


def local_path(path):
    # Checking each component also works on read-only Windows volumes where
    # GetFinalPathNameByHandle is denied despite normal file reads working.
    path = Path(os.path.abspath(path))
    if path.as_posix().startswith("//") or ":" in str(path)[len(path.drive):]:
        raise ValueError("只接受本机路径")
    for part in [*reversed(path.parents), path]:
        info = part.lstat()
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("音效库路径不能包含链接或重解析点")
    return path


def source_file(root, row):
    rel = Path(row["file"])
    if (rel.anchor or ".." in rel.parts or len(rel.parts) != 2 or ":" in str(rel)
            or rel.suffix.lower() != ".wav" or rel.parent.name != row["category"]):
        raise ValueError("音效必须位于库内分类目录")
    path = local_path(root / rel)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("无效的库内音效路径")
    return path


def seconds(value):
    if not math.isfinite(value) or value < 0:
        raise ValueError("无效的秒数")
    return round(value * RATE)


def cue(root, row, at, until, gain, align):
    path = source_file(root, row)
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != row["sha256"]:
            raise ValueError(f"音效文件与索引不一致 {path}")
    with wave.open(str(path), "rb") as f:
        if (f.getframerate(), f.getnchannels(), f.getsampwidth(), f.getnframes()) != (
                RATE, 2, 2, row["frames"]):
            raise ValueError("WAV 规格或样本数与索引不一致")
    n, track = row["frames"], row["track"]
    if track not in ("effects", "ambience") or not math.isfinite(gain) or gain > 60:
        raise ValueError("无效的分轨或增益")
    if align == "auto":
        align = "start" if track == "ambience" else "onset"
    offset = {"start": 0, "onset": row["anchor"], "strongest": row["loudest"]}[align]
    if type(offset) is not int or not 0 <= offset < n:
        raise ValueError("无效的锚点")
    target = seconds(at)
    position, start = max(0, target - offset), max(0, offset - target)
    last = seconds(until)
    if last > 600 * RATE or last <= target:
        raise ValueError("结束上限必须晚于落点，且不超过 600 秒")
    end = min(n, start + last - position)
    event = dict(track=track, source=str(path), start=start/RATE, end=end/RATE,
                 at=position/RATE, gain_db=gain)
    if end < n:
        event["fade_out"] = min(0.03, (end-offset)/RATE/2)
    return event


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=LIBRARY)
    sub = ap.add_subparsers(dest="action", required=True)
    search = sub.add_parser("search", help="按关键词、分类或时长查找")
    search.add_argument("words", nargs="*")
    search.add_argument("--category", default="")
    search.add_argument("--max-duration", type=float)
    search.add_argument("--limit", type=int, default=8)
    event = sub.add_parser("cue", help="输出单个 mix 事件，时间单位为成片秒")
    event.add_argument("id")
    event.add_argument("--at", type=float, required=True)
    event.add_argument("--until", type=float, required=True)
    event.add_argument("--gain-db", type=float, required=True)
    event.add_argument("--align", choices=["auto", "start", "onset", "strongest"], default="auto")
    a = ap.parse_args()
    root = local_path(a.root)
    index = local_path(root / "音效索引.json")
    manifest = json.loads(index.read_text(encoding="utf-8-sig"))
    if manifest["version"] != 1 or manifest["sample_rate"] != RATE:
        ap.error("音效索引版本或采样率不匹配")
    rows = manifest["sounds"]
    if a.action == "search":
        if a.limit < 1 or (a.max_duration is not None and seconds(a.max_duration) < 1):
            ap.error("返回数量与时长必须为正")
        result = []
        for r in lookup(rows, a.words, a.category, a.max_duration)[:a.limit]:
            entry = {k: r[k] for k in ("id", "name", "category", "track", "duration",
                                        "peak_db", "keywords", "license", "page")}
            entry.update(source=str(source_file(root, r)), onset=r["anchor"]/RATE,
                         strongest=r["loudest"]/RATE)
            result.append(entry)
    else:
        hits = [r for r in rows if r["id"] == a.id.upper() and r["license"] == "CC0-1.0"]
        if len(hits) != 1 or not re.fullmatch("SFX[0-9]{4}", a.id.upper()):
            ap.error("找不到唯一的 CC0 音效编号")
        result = cue(root, hits[0], a.at, a.until, a.gain_db, a.align)
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, TypeError, OSError, wave.Error, EOFError) as exc:
        sys.exit(f"sfx: {exc}")
