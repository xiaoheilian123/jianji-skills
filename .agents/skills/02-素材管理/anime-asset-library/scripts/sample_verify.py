"""回查正式样片、导演看点和可选的媒体读回。只输出可复用的正式看点链接。"""
import argparse
from contextlib import closing
from hashlib import sha256
import http.client
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-edit-director") / "scripts"))
from sample_links import match_samples


class Mismatch(ValueError):
    """Only fixed diagnostics and validated IDs may appear in the CLI output."""


def index(rows):
    result = {}
    for row in rows:
        key = row["id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", key) or key in result:
            raise Mismatch("编号无效或重复")
        result[key] = row
    return result


def poster(port, route):
    with client.response(port, "samples/" + route + "/poster") as response:
        data = response.read(4 * 1024 * 1024 + 1)
        if not data.startswith(b"\xff\xd8") or len(data) > 4 * 1024 * 1024:
            raise Mismatch("封面缺失或格式错误")
        return sha256(data).hexdigest()


def readback(port, row, candidates):
    key, version, size = row["id"], row["version_id"], row["size"]
    if candidates.get(key, {}).get("sha256") != row["sha256"]:
        raise Mismatch(f"{key} 本机没有相同版本可对照封面")
    cover = poster(port, version)
    if poster(port, "local/" + key) != cover:
        raise Mismatch(f"{key} 封面摘要不一致")

    # The player obtains one signed URL per version. Never persist it, follow redirects
    # or include exception details from the transport in a diagnostic.
    url = urlsplit(client.request(port, f"samples/{version}/link", {})["url"])
    if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
            or not url.query or url.fragment or type(size) is not int or size < 1):
        raise Mismatch(f"{key} 播放地址或文件大小无效")
    connection = http.client.HTTPSConnection if url.scheme == "https" else http.client.HTTPConnection
    route = url.path + "?" + url.query
    n = min(size, 1024)
    with closing(connection(url.hostname, url.port, timeout=60)) as conn:
        conn.request("GET", route, headers={"Range": f"bytes=0-{n-1}"})
        with conn.getresponse() as part:
            if part.status != 206 or part.getheader("Content-Range") != f"bytes 0-{n-1}/{size}":
                raise Mismatch(f"{key} 不支持预期的分段播放")
            prefix = part.read(n + 1)
        conn.request("GET", route)
        with conn.getresponse() as full:
            if full.status != 200 or full.getheader("Content-Length") != str(size):
                raise Mismatch(f"{key} 视频大小不一致")
            if len(prefix) != n or full.read(n) != prefix:
                raise Mismatch(f"{key} 分段视频与完整视频不一致")
            digest = sha256(prefix)
            total = n
            while block := full.read(1024 * 1024):
                digest.update(block)
                total += len(block)
            if total != size or digest.hexdigest() != row["sha256"]:
                raise Mismatch(f"{key} 视频摘要或长度不一致")
    return dict(range_status=206, video_size=size, poster_sha256=cover)


def verify(manifest, port=None, receipt=None, media=False):
    if port is None:
        port = client.CONFIG["library"]["live_port"]
    if not isinstance(manifest, list) or not manifest:
        raise Mismatch("清单应为非空数组")
    expected = index(manifest)
    data = client.request(port, "samples")
    if data["profile"] != "live" or data.get("warning"):
        raise Mismatch("请核对正式服务和本机候选校验状态")
    live = index(row for row in data["items"] if row["current"] is True and row["local"] is False)
    if receipt is not None:
        if not isinstance(receipt["items"], list) or not receipt["items"]:
            raise Mismatch("发布回执应列出本批新增项")
        for key, item in index(receipt["items"]).items():
            if key not in expected or live.get(key, {}).get("version_id") != item["version_id"]:
                raise Mismatch(f"{key} 回执未对应本批正式版本")

    terms = index(data["catalog"])
    names = {}
    for row in manifest:
        for point in row["points"]:
            term = terms[point["technique"]]
            names[term["id"]] = [term["id"], term["name"], *term["aliases"]]
    queries = list(dict.fromkeys(q for group in names.values() for q in group))
    if not queries:
        raise Mismatch("缺少待核对的看点")
    results = match_samples(data, queries, port)["results"]
    # A shared name may match multiple techniques. Resolve by its stable ID.
    lookup = {(r["query"], t["id"]): t["points"] for r in results for t in r["techniques"]}
    items = []
    for key, ref in expected.items():
        row = live.get(key)
        if (not row or not re.fullmatch("[a-f0-9]{64}", ref["sha256"])
                or any(row[k] != ref[k] for k in ("sha256", "title", "kind"))):
            raise Mismatch(f"{key} 正式样片缺失或内容不一致")
        version = str(UUID(row["version_id"]))
        points = index(row["points"])
        planned = index(ref["points"])
        if not planned or points.keys() != planned.keys():
            raise Mismatch(f"{key} 看点清单不一致")
        links = []
        for pid, p in planned.items():
            saved, tech = points[pid], p["technique"]
            if (any(saved[k] != p[k] for k in ("technique", "start_us", "end_us", "note"))
                    or saved["name"] != terms[tech]["name"]):
                raise Mismatch(f"{key} 的看点 {pid} 关联、区间或说明不一致")
            link = dict(title=ref["title"], kind=ref["kind"], note=p["note"],
                        start_s=p["start_us"] / 1e6, end_s=p["end_us"] / 1e6,
                        url=f"http://127.0.0.1:{port}/#samples/{version}/{pid}")
            if any(link not in lookup.get((q, tech), []) for q in names[tech]):
                raise Mismatch(f"{key} 的看点 {pid} 未被导演正确匹配")
            links.append(dict(id=pid, technique=tech, name=saved["name"], **link))
        items.append(dict(id=key, version_id=version, sha256=row["sha256"], points=links))
    if media:
        candidates = index(data["candidates"])
        for item in items:
            item.update(readback(port, live[item["id"]], candidates))
    return dict(ok=True, samples=len(items), points=sum(len(i["points"]) for i in items),
                queries=len(queries), media_verified=media, items=items)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--port", type=int, default=client.CONFIG["library"]["live_port"])
    parser.add_argument("--receipt", type=Path, help="本次发布回执，可只含新增项")
    parser.add_argument("--media", action="store_true", help="完整回读视频、验证分段和封面")
    args = parser.parse_args(argv)
    try:
        client.require_library()
        receipt = client.read_json(args.receipt) if args.receipt else None
        if args.receipt and not isinstance(receipt, dict):
            raise Mismatch("请核对发布回执格式")
        result = verify(client.read_json(args.manifest), args.port, receipt, args.media)
    except (Mismatch, client.LibraryDisabled) as exc:
        result = dict(ok=False, error=str(exc))
    except (OSError, http.client.HTTPException, client.ServiceError):
        result = dict(ok=False, error="清单、帧库或媒体读取失败，请检查文件、服务及权限")
    except (AttributeError, KeyError, ValueError, TypeError, OverflowError):
        result = dict(ok=False, error="清单、回执或样片数据格式无效，请核对版本及手法编号")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 0 if result["ok"] else 5


if __name__ == "__main__":
    raise SystemExit(main())
