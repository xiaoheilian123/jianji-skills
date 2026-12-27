"""Compatibility CLI for the local desktop asset service. Python standard library only."""
import argparse
import http.client
import json
from pathlib import Path
import sys
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from client import (CONFIG, PROJECT, ServiceError, capture, download, output_path, read_json,
                    request, require_library, restore, sync_vocabulary, write_new)


def parser():
    ap = argparse.ArgumentParser(description="帧库 HTTP 客户端", allow_abbrev=False,
        epilog="数据目录和 FFprobe 由服务端配置，使用 --port 选择本机服务。")
    commands = ap.add_subparsers(dest="command", required=True)

    def command(name, shared=False, *, only=None):
        cmd = commands.add_parser(name, allow_abbrev=False)
        cmd.add_argument("--port", type=int, help="帧库回环端口")
        if shared or only:
            cmd.add_argument("--profile", choices=(only,) if only else ("test", "live"),
                             required=bool(only) or name == "download")
        return cmd

    cmd = command("doctor", True)
    cmd.add_argument("--local", action="store_true")
    for name in ("search", "snapshot"):
        cmd = command(name, name == "search")
        query = cmd.add_mutually_exclusive_group()
        query.add_argument("--query", type=Path)
        query.add_argument("--query-json")
        for option in ("work", "text", "person", "resolution", "resolution-tier", "cue"):
            cmd.add_argument("--" + option)
        cmd.add_argument("--action", action="append")
        cmd.add_argument("--limit", type=int)
        if name == "snapshot":
            cmd.add_argument("--output", type=Path, required=True)
        else:
            cmd.add_argument("--with-person")
            cmd.add_argument("--interaction-tag")
            cmd.add_argument("--direction", choices=("directed", "mutual"))
            cmd.add_argument("--co-present", action="store_true")
    for name in ("show", "probe"):
        cmd = command(name, name == "show")
        cmd.add_argument("--code", required=True)
        cmd.add_argument("--version")
    cmd.add_argument("--frame", type=int)
    cmd = command("download", True)
    cmd.add_argument("--version", required=True)
    cmd.add_argument("--role", default="main")
    cmd.add_argument("--language", default="")
    cmd.add_argument("--ordinal", type=int, default=0)
    cmd.add_argument("--output", type=Path, required=True)
    for name in ("delivery", "intake"):
        cmd = command(name)
        cmd.add_argument("--device-id", required=True)
        cmd.add_argument("--batch-id", required=True)
    cmd.add_argument("--project-id", required=True)
    cmd.add_argument("--revision", required=True)
    cmd.add_argument("--code", required=True, action="append")
    stage = cmd.add_mutually_exclusive_group(required=True)
    stage.add_argument("--dry-run", dest="propose", action="store_false")
    stage.add_argument("--propose", action="store_true")
    stage.add_argument("--accepted", action="store_true", help="仅重放已有的全选回执")
    command("index")
    command("pending")
    command("events").add_argument("--version")
    command("history").add_argument("--event", required=True)
    command("tags").add_argument("--with-profiles", action="store_true", default=True,
                   help="使用当前正式词表及人物档案（默认开启）")
    cmd = command("inventory")
    cmd.add_argument("--verify-hashes", action="store_true")
    cmd.add_argument("--remaining", action="store_true")
    cmd = command("lock")
    cmd.add_argument("--project", type=Path, required=True)
    cmd.add_argument("--revision", required=True)
    cmd.add_argument("--output", type=Path)
    for name in ("restore", "project-refs", "sync"):
        scope = {"project-refs": "live", "sync": "test"}.get(name)
        cmd = command(name, only=scope)
        if name == "sync":
            cmd.add_argument("--device-id", required=True)
            cmd.add_argument("--batch-id", required=True)
        else:
            cmd.add_argument("--lock", type=Path, required=True)
            if name == "restore":
                cmd.add_argument("--target", type=Path, required=True)
            else:
                cmd.add_argument("--project-id", required=True)
        mode = cmd.add_mutually_exclusive_group()
        mode.add_argument("--apply", action="store_true")
        mode.add_argument("--dry-run", action="store_false", dest="apply")
        cmd.set_defaults(apply=False)
    command("reconcile", only="test")
    for name in ("evidence", "suggest"):
        cmd = command(name)
        cmd.add_argument("--code", required=True)
        cmd.add_argument("--with-profiles", action="store_true", default=True,
                   help="使用当前正式词表及人物档案（默认开启）")
        if name == "evidence":
            cmd.add_argument("--frame", type=int)
            cmd.add_argument("--output", type=Path, required=True)
        else:
            origin = cmd.add_mutually_exclusive_group(required=True)
            origin.add_argument("--evidence", type=Path)
            origin.add_argument("--capture-id")
            cmd.add_argument("--response", type=Path, required=True)
            cmd.add_argument("--submit", action="store_true")
    cmd = command("enqueue")
    cmd.add_argument("--manifest", type=Path, required=True)
    cmd.add_argument("--dry-run", action="store_true")
    command("recheck")
    for name in ("submit", "correct", "review"):
        cmd = command(name)
        if name != "review":
            cmd.add_argument("--code", required=True)
            cmd.add_argument("--candidate", type=Path, required=True)
        if name != "submit":
            cmd.add_argument("--event", required=True)
            cmd.add_argument("--revision", type=int, required=True)
        if name == "review":
            cmd.add_argument("--decision", choices=("confirm", "reject"), required=True)
    cmd = command("diff-taxonomy")
    cmd.add_argument("--old", type=Path, required=True)
    cmd.add_argument("--new", type=Path, required=True)
    return ap


def project_parts(path):
    # The server only accepts identifiers relative to its configured project collection.
    root = CONFIG["paths"]["projects"]
    if path.is_absolute():
        path = path.relative_to(root)
    elif not path.anchor and (PROJECT / path).is_relative_to(root):
        path = (PROJECT / path).relative_to(root)
    elif path.parts[:1] == ("项目",):
        path = Path(*path.parts[1:])
    if path.anchor or not path.parts or ".." in path.parts:
        raise ValueError("请指定项目目录下的子工程")
    return list(path.parts)


def invoke(args):
    require_library()
    data = vars(args).copy()
    command = data.pop("command")
    port = data.pop("port")
    profile = "live" if data.get("with_profiles") else data.get("profile")
    if port is None:
        port = CONFIG["library"][(profile or "local") + "_port"]
    if data.pop("local", False) and profile:
        raise ValueError("不能同时指定本地和共享库")
    if command == "download":
        return download(port, **data)
    if command == "delivery":
        parts = [data["device_id"], data["batch_id"]]
        if any(not v or v in (".", "..") or "/" in v or "\\" in v for v in parts):
            raise ValueError("设备或批次无效")
        return request(port, "deliveries/" + "/".join(quote(v, safe="") for v in parts))
    query = data.pop("query", None)
    if query is not None:
        data["query_json"] = query.read_text(encoding="utf-8-sig")
    if command == "evidence":
        target = data.pop("output")
        return capture(port, "pre", data, target)
    if command == "suggest":
        folder = data.pop("evidence")
        if folder is not None:
            ticket = read_json(folder / "capture.json")
            if ticket["phase"] != "pre":
                raise ValueError("请使用发布前证据")
            data["capture_id"] = ticket["capture_id"]
    if command == "lock":
        data["project"] = project_parts(data["project"])
    if command == "restore":
        return restore(port, read_json(data["lock"]), data["target"], data["apply"])
    for field in ("lock", "manifest", "candidate", "response", "old", "new"):
        if field in data:
            data[field] = read_json(data[field])
    output = data.pop("output", None)
    if output is not None:
        output_path(output)
        if command == "snapshot" and output.suffix.lower() != ".html":
            raise ValueError("速览需要 HTML 文件")
    route = command
    if command in ("submit", "correct", "review"):
        route = "labels/" + command
    elif command in ("sync", "reconcile"):
        route = "pilot/" + command
    elif command in ("enqueue", "recheck"):
        route = "queue/" + command
    elif command == "intake" and data.pop("accepted"):
        route = "queue/replay"
        data["propose"] = False
    result = request(port, "editor/" + route, data)
    if command == "tags":
        if result.get("scope") != "live" or not result.get("tags"):
            raise ServiceError(409, "未取得当前正式词表，请检查正式服务")
        sync_vocabulary(port, result)
    if command == "snapshot":
        result["output"] = write_new(output, result.pop("html"))
    if command == "lock" and output is not None:
        path = write_new(output, json.dumps(result, ensure_ascii=False, indent=2))
        return dict(output=path, complete=result["complete"], files=len(result["files"]),
                    issues=result["issues"], external=len(result["external_sources"]))
    return result


def main(argv):
    command = argv[0] if argv else ""
    try:
        result = invoke(parser().parse_args(argv))
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        if result.get("issue_count") or result.get("conflicts"):
            return 5
        return 4 if result.get("pending") else 0
    except ServiceError as exc:
        status, detail = exc.code, str(exc)
    except (FileNotFoundError, PermissionError):
        status, detail = 3, "找不到输入文件、取证回执或没有权限"
    except (OSError, http.client.HTTPException):
        status, detail = 5, "请检查帧库服务、端口和输出文件。写入中断时先核对原批次"
    except (ValueError, KeyError, TypeError):
        status, detail = 2, "请核对查询参数、文件校验信息或服务版本"
    print(json.dumps(dict(operation=command, error=detail), ensure_ascii=False))
    return status


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
