"""Check a batch of synthetic technique demos and optionally register local candidates."""
import argparse
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from client import CONFIG, PROJECT, _local, read_json, write_new

KEY = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
PRIVATE = re.compile(r"[/\\:\x00-\x1f]|(?:password|secret|token|签名|密码|密钥)\s*[=：]|bearer\s+", re.I)
FIELDS = {"id", "title", "kind", "description", "video", "sha256", "sources", "points"}


def _file(root, name, extension):
    if not isinstance(name, str) or any(
        not part or part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
        or re.search(r'[<>:"\\|?*\x00-\x1f]', part) for part in name.split("/")
    ):
        raise ValueError("请使用技能验证目录内的正斜线相对路径")
    path = _local(root / name)
    if path.suffix.lower() != extension or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("样片或报告应为未重定向的普通文件")
    return path


def _text(value, limit=300):
    return isinstance(value, str) and 0 < len(value.strip()) <= limit and not PRIVATE.search(value)


def _review(root, row, source):
    video = _file(root, row["video"], ".mp4")
    if source is None:
        source = (video.parent / "核验" / (video.stem + ".json")).relative_to(root).as_posix()
    report_path = _file(root, source, ".json")
    with video.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    report = read_json(report_path)
    check = report["decode_check"]
    if (not video.stat().st_size or row["sha256"] != digest or report.get("sha256", digest) != digest
            or any(PROJECT / name != video for name in (report["file"], check["file"]))
            or ("sha256" not in report and report_path.stat().st_mtime_ns < video.stat().st_mtime_ns)):
        raise ValueError("视频摘要、报告路径或审片版本不符")
    sw = check["software"]
    fps, duration, frames = report["fps"], report["duration"], sw["frames"]
    if (report["video"] != "h264" or report["ok"] is not True or report["decoded"] is not True
            or report.get("errors") or check["ok"] is not True or not check["checks"]
            or not re.fullmatch(r"[1-9]\d*x[1-9]\d*", report["size"]) or report["size"] != sw["dimensions"]
            or type(frames) is not int or frames < 1
            or not all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in (fps, duration))
            or abs(frames / fps - duration) > .001):
        raise ValueError("审片未通过或帧数、画幅、时长不一致")
    for backend, hw in check["checks"].items():
        if (backend not in {"d3d11va", "dxva2", "cuvid"} or hw["status"] != "match"
                or hw["frames"] != frames or hw["dimensions"] != sw["dimensions"]
                or hw["different_frames"] != 0 or hw.get("ranges")):
            raise ValueError("软硬解码结果不一致")
    report.update(file=video.relative_to(root.parent).as_posix(), sha256=digest)
    check.pop("file")
    return report


def _points(points, duration):
    if not isinstance(points, list) or not 1 <= len(points) <= 32:
        raise ValueError("每条样片需要 1 至 32 个看点")
    seen = set()
    for p in points:
        start, end = p["start_us"], p["end_us"]
        if (set(p) != {"id", "technique", "start_us", "end_us", "note"}
                or not KEY.fullmatch(p["id"]) or not KEY.fullmatch(p["technique"])
                or p["id"] in seen or not _text(p["note"], 240) or len(p["note"]) > 240
                or type(start) is not int or type(end) is not int or not 0 <= start < end <= duration):
            raise ValueError("看点编号、手法、提示或微秒区间不符")
        seen.add(p["id"])


def _json(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def archive(manifest, apply=False):
    root = _local(CONFIG["paths"]["projects"] / "技能验证")
    folder = _local(root / "样片归档")
    target = _local(folder / "清单.json")
    rows = read_json(manifest)
    old = read_json(target) if target.exists() else []
    if not isinstance(rows, list) or not rows or not isinstance(old, list):
        raise ValueError("请核对本批与归档清单格式")
    existing = {r["id"]: r for r in old}
    digests = {r["sha256"] for r in old}
    videos = {Path(r["video"]) for r in old}
    if len(existing) != len(old):
        raise ValueError("原清单存在重复编号")
    added, reused, reports, seen = [], [], {}, set()
    for row in rows:
        source = row.pop("review", None)
        key = row["id"]
        if (set(row) != FIELDS or not KEY.fullmatch(key) or key in seen
                or row["sources"] != [] or row["kind"] != "合成演示"
                or not all(_text(row[k]) for k in ("title", "description"))):
            raise ValueError("仅登记有独立编号、不附原镜的合成演示，请核对清单字段")
        seen.add(key)
        report = _review(root, row, source)
        _points(row["points"], round(report["duration"] * 1_000_000))
        path = _local(folder / "核验" / (key + ".json"))
        if path.exists() and read_json(path) != report:
            raise ValueError(f"{key} 已有不同的审片报告")
        if key in existing:
            if existing[key] != row or not path.exists():
                raise ValueError(f"{key} 已有不同的登记内容或缺少报告")
            reused.append(key)
            continue
        if row["sha256"] in digests or Path(row["video"]) in videos:
            raise ValueError(f"{key} 视频已登记，请复用原编号")
        digests.add(row["sha256"])
        videos.add(Path(row["video"]))
        added.append(row)
        if not path.exists():
            reports[path] = report
    content = _json(old + added)
    if len(content.encode("utf-8")) > 2 * 1024 * 1024:
        raise ValueError("归档清单超过帧库 2 MiB 限制")
    if apply and added:
        # Publish the manifest last. Unreferenced, identical reports can be reused after interruption.
        staged = _local(folder / "清单.待登记.json")
        if not staged.exists():
            write_new(staged, content)
        elif staged.stat().st_nlink != 1 or read_json(staged) != old + added:
            raise ValueError("另一批登记未完成，保留原清单并核对待登记文件")
        if (read_json(target) if target.exists() else []) != old:
            raise ValueError("清单已变动，请核对待登记文件")
        for path, report in reports.items():
            write_new(path, _json(report))
        staged.replace(target)
    return dict(added=[r["id"] for r in added], reused=reused, applied=bool(apply and added))


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--apply", action="store_true", help="登记至本机样片清单，默认仅预检")
    args = parser.parse_args(argv)
    try:
        result = archive(args.manifest, args.apply)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        detail = str(exc) if type(exc) is ValueError else "请检查视频、审片报告、清单及待登记文件"
        print(json.dumps(dict(error=detail), ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
