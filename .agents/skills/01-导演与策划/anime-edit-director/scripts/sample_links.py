"""按手法或版本看点查找样片。关闭帧库时只读本地映射。"""
import argparse
from collections import defaultdict
import http.client
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import PROJECT, skill_dir
from jianji_config import CONFIG

sys.path.insert(0, str(skill_dir("anime-asset-library") / "scripts"))
from client import ServiceError, request


def reference(value):
    version, _, point = value.partition("/")
    if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", point)
            or str(UUID(version)) != version):
        raise ValueError("需要标准 UUID/看点编号")
    return value


def mapped_sample(query, mapping):
    """Do not fetch remote URLs or accept paths outside the checkout."""
    entry = dict(query=query, status="missing")
    if query not in mapping:
        return entry
    value = mapping[query]
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError("样片映射需要非空字符串")
    url = urlsplit(value)
    if (url.scheme == "https" and url.hostname and url.username is None
            and "\\" not in value and not any(c.isspace() for c in value)):
        return dict(query=query, status="unverified", url=value)
    path = Path(value)
    if url.scheme or path.anchor or ".." in path.parts or ":" in value:
        raise ValueError("请使用项目内相对路径或无凭据的 HTTPS 地址")
    target = PROJECT / path
    if target.resolve() != target:
        raise ValueError("样片不能指向重定向路径")
    if target.is_file():
        entry.update(status="local", url=target.as_uri())
    return entry


def offline(terms, references):
    file = PROJECT / "jianji.samples.json"
    if file.resolve() != file:
        raise ValueError("样片映射不能重定向")
    mapping = json.loads(file.read_text(encoding="utf-8-sig")) if file.exists() else {}
    if not isinstance(mapping, dict):
        raise ValueError("样片映射应为 JSON 对象")
    report = dict(source="jianji.samples.json", library_enabled=False)
    if not terms and not references:
        report["keys"] = sorted(mapping)
    if terms:
        report["results"] = [mapped_sample(term, mapping) for term in terms]
    if references:
        report["references"] = [mapped_sample(ref, mapping) for ref in references]
    return report


def match_samples(data, queries, port):
    if data["profile"] != "live":
        raise ServiceError(409, "当前端口未连接正式样片库")
    catalog = data["catalog"]
    if not queries:
        return {"catalog": catalog}

    points = defaultdict(list)
    for row in data["items"]:
        if row["current"] is not True or row["local"] is not False:
            continue
        version = str(UUID(row["version_id"]))
        for point in row["points"]:
            pid = point["id"]
            start, end = point["start_us"], point["end_us"]
            if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", pid)
                    or not 0 <= start < end <= row["duration_us"]):
                raise ValueError("看点编号或时间区间无效")
            points[point["technique"]].append(dict(
                title=row["title"], kind=row["kind"], note=point["note"],
                start_s=start / 1e6, end_s=end / 1e6,
                url=f"http://127.0.0.1:{port}/#samples/{version}/{pid}"))

    results = []
    for query in queries:
        key = query.strip().casefold()
        # An explicit ID disambiguates a shared name, e.g. 旋转抽卡.
        terms = [t for t in catalog if t["id"] == key]
        if not terms:
            terms = [t for t in catalog if any(
                text.casefold() == key for text in (t["name"], *t["aliases"]))]
        options = [dict(id=t["id"], name=t["name"], category=t["category"],
                        points=points[t["id"]]) for t in terms]
        if not terms:
            status = "unknown"
        elif len(terms) > 1:
            status = "ambiguous"
        else:
            status = "matched" if options[0]["points"] else "missing"
        results.append(dict(query=query, status=status, techniques=options))
    return {"results": results}


def local_asset(code, port):
    """Only link a known local version after the service verifies its main file."""
    row = request(port, "editor/show", {"code": code})
    version = str(UUID(row["version_id"]))
    route = f"/v1/media/{version}/main"
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    try:
        conn.request("HEAD", route)
        result = conn.getresponse()
        if result.status != 200 or not result.getheader("Content-Type", "").startswith("video/"):
            raise ServiceError(result.status, "本机素材未通过播放入口校验")
    finally:
        conn.close()
    return dict(code=code, work=row["work"], version_id=version,
                url=f"http://127.0.0.1:{port}{route}")


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("terms", nargs="*", help="手法 ID、名称或别名，可列多项，省略时列目录")
    parser.add_argument("--port", type=int, default=CONFIG["library"]["live_port"], help="本机正式帧库端口")
    parser.add_argument("--reference", action="append", default=[], metavar="UUID/POINT",
                        help="解析指定样片版本和看点，可重复。仅生成链接，不验证播放")
    parser.add_argument("--code", action="append", default=[], help="已选本机素材编号，可重复")
    args = parser.parse_args(argv)
    try:
        references = [reference(value) for value in args.reference]
        if not 1 <= args.port <= 65535:
            raise ValueError
    except ValueError:
        print("请核对样片版本 UUID、看点编号及端口", file=sys.stderr)
        return 2
    if not CONFIG["library"]["enabled"]:
        if args.code:
            print("帧库未启用，无法核对素材编号", file=sys.stderr)
            return 5
        try:
            report = offline(args.terms, references)
        except (OSError, ValueError) as exc:
            print(f"请检查 jianji.samples.json，{exc}", file=sys.stderr)
            return 2
        print(json.dumps(report, ensure_ascii=False))
        return 0
    report = {}
    if references:
        report["references"] = [dict(query=ref, status="unverified",
                                     url=f"http://127.0.0.1:{args.port}/#samples/{ref}")
                                for ref in references]
        if not args.terms and not args.code:
            print(json.dumps(report, ensure_ascii=False))
            return 0
    try:
        data = request(args.port, "samples")
        report.update(match_samples(data, args.terms, args.port))
        if data.get("warning"):
            report["warning"] = data["warning"]
    except ServiceError as exc:
        print(f"帧库样片查询失败，{exc}", file=sys.stderr)
        return exc.code
    except (OSError, http.client.HTTPException):
        print("帧库样片查询失败，请核对本机服务和端口", file=sys.stderr)
        return 5
    except (KeyError, TypeError, ValueError, AttributeError):
        print("帧库端口或样片数据无效，请核对接口版本和看点区间", file=sys.stderr)
        return 2

    assets = []
    for code in dict.fromkeys(args.code):
        try:
            assets.append(local_asset(code, args.port))
        except (ServiceError, OSError, http.client.HTTPException, KeyError, TypeError, ValueError):
            assets.append(dict(code=code, error="本机素材未核实，请检查编号、版本和文件"))
    if assets:
        report["local_assets"] = assets
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    return 3 if any("error" in asset for asset in assets) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
