"""Publish only new, reviewed technique demos through the loopback samples API."""
import argparse
import http.client
import json
from pathlib import Path
import re
import sys
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client

FIELDS = ("id", "title", "kind", "description", "sha256")
POINT = ("id", "technique", "start_us", "end_us", "note")


def same_sample(row, remote):
    return (all(row[k] == remote[k] for k in FIELDS)
            and len(row["points"]) == len(remote["points"])
            and all(all(a[k] == b[k] for k in POINT) and not b["sources"]
                    for a, b in zip(row["points"], remote["points"])))


def select(rows, data, resume=()):
    """Do not replace a version. An interrupted batch retains its exact original selection."""
    if data["profile"] != "live" or data["warning"]:
        raise ValueError("正式库或本机候选未核实")
    if not isinstance(rows, list) or not rows or len({x["id"] for x in rows}) != len(rows):
        raise ValueError("清单应为非空数组，样片编号须唯一")
    if len({x["sha256"] for x in rows}) != len(rows):
        raise ValueError("同一视频请合并看点，只登记一条")
    catalog = {t["id"] for t in data["catalog"]}
    local = {r["id"]: r for r in data["candidates"]}
    current = {r["id"]: r for r in data["items"] if r["current"] and not r["local"]}
    covered = {p["technique"] for r in current.values() for p in r["points"]}
    todo, reused = [], []
    for row in rows:
        key = row["id"]
        points = row["points"]
        if row["kind"] != "合成演示" or row["sources"] != [] or not 1 <= len(points) <= 32:
            raise ValueError(f"{key} 仅处理本次合成演示，每条需 1–32 个看点")
        techniques = {p["technique"] for p in points}
        if not techniques <= catalog:
            raise ValueError(f"{key} 有手法 ID 未登记")
        old = current.get(key)
        if old and not same_sample(row, old):
            raise ValueError(f"{key} 与正式版冲突，不自动换版")
        if key not in resume and (old or techniques <= covered):
            reused.append(key)
            continue
        if any(r["id"] != key and r["sha256"] == row["sha256"] for r in data["items"]):
            raise ValueError(f"{key} 同视频已在其他版本，核对既有看点")
        candidate = local.get(key)
        if (not candidate or not candidate["local"] or not same_sample(row, candidate)
                or candidate["parent_id"] != (old["version_id"] if old else None)):
            raise ValueError(f"{key} 缺少同版本本机候选或看点不符")
        todo.append(dict(id=key, sha256=row["sha256"], parent_id=None,
                         points=[{k: p[k] for k in POINT} for p in points]))
    if len(todo) > 32:
        raise ValueError("每批最多 32 条新样片，请先拆分清单")
    return todo, reused


def save_once(path, value):
    if path.exists():
        if client.read_json(path) != value:
            raise ValueError(f"{path.name} 已对应其他内容")
    else:
        client.write_new(path, json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def execute(rows, port, mode, device, batch, directory):
    client.require_library(publish=mode in ("preview", "publish"))
    data = client.request(port, "samples")
    if mode == "plan":
        items, reused = select(rows, data)
        return dict(pending=[x["id"] for x in items], reused=reused)
    if not (device and re.fullmatch(r"samples-[a-z0-9][a-z0-9-]{0,63}", batch or "")
            and (device, batch) == (data["device_id"], data["batch_id"])):
        raise ValueError("请核对正式实例的授权设备和 samples- 批次")
    preview = directory / f"{batch}-preview.json"
    receipt = directory / f"{batch}-receipt.json"
    prior = client.read_json(preview) if preview.exists() else None
    if prior is None and mode == "publish":
        raise ValueError("该批次还没有预演记录")
    items, reused = select(rows, data, prior["selection"] if prior else ())
    if not items:
        if prior:
            raise ValueError("预演的选择已变化")
        return dict(pending=[], reused=reused)
    body = dict(device_id=device, batch_id=batch, items=items)
    ids = [x["id"] for x in items]
    if prior and (prior["request"] != body or prior["selection"] != ids):
        raise ValueError("预演与本批清单不符，请恢复原选择")
    if receipt.exists():
        raise ValueError("已存在发布回执，请直接核验")
    client.output_path(receipt)
    if mode == "preview":
        if not prior:
            client.output_path(preview)
        report = client.request(port, "samples/preview", body)
        candidates = {r["id"]: r for r in data["candidates"]}
        expected = [(i, candidates[i]["title"], candidates[i]["size"]) for i in ids]
        actual = [(x["id"], x["title"], x["size"]) for x in report["items"]]
        if expected != actual or not re.fullmatch("[a-f0-9]{64}", report["fingerprint"]):
            raise ValueError("预演结果与本机候选不符")
        if prior and prior["fingerprint"] != report["fingerprint"]:
            raise ValueError("预演摘要已变，不提交")
        if not prior:
            save_once(preview, dict(report, selection=ids, request=body))
        return dict(report, reused=reused, preview=str(preview))
    if mode != "publish":
        raise ValueError("未知操作")
    result = client.request(port, "samples/publish", dict(body, fingerprint=prior["fingerprint"]))
    versions = [str(UUID(x["version_id"])) for x in result["items"]]
    if [x["id"] for x in result["items"]] != ids or len(set(versions)) != len(ids):
        raise ValueError("回执不完整，先查正式版本及原批次")
    save_once(receipt, dict(result, batch=batch, fingerprint=prior["fingerprint"]))
    return dict(result, receipt=str(receipt), reused=reused)


def main():
    ap = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    ap.add_argument("mode", choices=("plan", "preview", "publish"))
    ap.add_argument("manifest", type=Path)
    ap.add_argument("--port", type=int, default=client.CONFIG["library"]["live_port"])
    ap.add_argument("--device-id")
    ap.add_argument("--batch-id")
    args = ap.parse_args()
    try:
        client.require_library(publish=args.mode in ("preview", "publish"))
        rows = client.read_json(args.manifest)
        directory = client.CONFIG["paths"]["projects"] / "技能验证/样片归档"
        result = execute(rows, args.port, args.mode, args.device_id, args.batch_id, directory)
    except (ValueError, KeyError, TypeError, client.ServiceError) as exc:
        print(f"样片操作失败，{exc}", file=sys.stderr)
        return 1
    except (OSError, http.client.HTTPException):
        print("连接或文件异常。先查正式结果，保留原批次和选择。", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
