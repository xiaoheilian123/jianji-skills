"""Standard-library transport for the desktop editor. Never follow redirects."""
from contextlib import contextmanager
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path, PureWindowsPath
import re
import sys
import tempfile
from urllib.parse import quote, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import PROJECT
from jianji_config import CONFIG


class ServiceError(Exception):
    def __init__(self, status, detail):
        self.code = {403: 3, 404: 3, 409: 5, 503: 5}.get(status, 2)
        super().__init__(detail)


class LibraryDisabled(ServiceError):
    """A local policy check failed before connecting to the library."""


def require_library(*, publish=False):
    if not CONFIG["library"]["enabled"]:
        raise LibraryDisabled(503, "帧库未启用。直接供材可离线剪辑。需查库时请在 jianji.local.toml 设置 library.enabled = true")
    if publish and not CONFIG["library"]["auto_publish_samples"]:
        raise LibraryDisabled(403, "样片共享未启用。请核对授权和 library.auto_publish_samples，保留本地清单")


@contextmanager
def response(port, route, payload=None):
    require_library(publish=route in ("samples/preview", "samples/publish"))
    if not 1 <= port <= 65535:
        raise ValueError("端口无效")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=600)
    try:
        data = None if payload is None else json.dumps(
            payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        connection.request("GET" if data is None else "POST", "/v1/" + route, body=data,
                           headers={"Content-Type": "application/json", "X-Jianji": "1"})
        result = connection.getresponse()
        if result.status != 200:
            detail = "请核对帧库服务、端口和接口版本"
            if result.getheader("Content-Type", "").startswith("application/json"):
                message = json.load(result).get("detail")
                if isinstance(message, str) and message != "Not Found":
                    detail = message
            raise ServiceError(result.status, detail)
        yield result
    finally:
        connection.close()


def request(port, route, payload=None):
    with response(port, route, payload) as result:
        return json.load(result)


def _local(path):
    path = Path(path).absolute()
    if (path.drive.startswith("\\\\") or ".." in path.parts or path.resolve() != path
            or any(p.is_symlink() or getattr(p, "is_junction", lambda: False)()
                   for p in (path, *path.parents))):
        raise ValueError("请使用本机普通目录，不支持路径重定向")
    return path


def read_json(path):
    return json.loads(_local(path).read_text(encoding="utf-8-sig"))


def output_path(path, *, empty=False):
    path = _local(path)
    roots = {CONFIG["paths"]["assets"], PROJECT / "素材",
             Path(os.environ.get("JIANJI_HOME", PROJECT)).resolve() / "素材"}
    if any(path.is_relative_to(root) or path in root.parents for root in roots):
        raise ValueError("输出目录不能与素材目录重叠")
    if path.exists() and not (empty and path.is_dir() and not any(path.iterdir())):
        raise FileExistsError("目标已存在或非空")
    return path


def write_new(path, text):
    target = output_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as stream:
        stream.write(text)
    return str(path)


def _receive(port, route, target, *, version=None, ref=None):
    with response(port, route) as result:
        size = int(result.getheader("Content-Length", "0"))
        expected = result.getheader("X-Content-SHA256", "")
        if (size <= 0 or not re.fullmatch("[0-9a-f]{64}", expected)
                or version is not None and result.getheader("X-Version-Id") != version
                or ref is not None and (ref["size"] != size or ref["sha256"] != expected)):
            raise ValueError("下载版本或校验信息不符")
        digest = sha256()
        with target.open("xb") as stream:
            while block := result.read(1024 * 1024):
                stream.write(block)
                digest.update(block)
        if target.stat().st_size != size or digest.hexdigest() != expected:
            raise ValueError("下载长度或 SHA-256 不符")
        return dict(size=size, sha256=expected)


def download(port, version, output, **slot):
    target = output_path(output)
    route = "editor/files/" + quote(version, safe="") + "?" + urlencode(slot)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        part = Path(folder) / "part"
        result = _receive(port, route, part, version=version)
        os.link(part, target)
    return dict(result, path=str(target), version_id=version)


def sync_vocabulary(port, result):
    """Ask the server to save only the verified release that supplied this task."""
    target = result.get("release_id")
    revision = result.get("head_revision", result.get("taxonomy_revision"))
    if not target or not isinstance(target, str) or type(revision) is not int or revision < 1:
        raise ServiceError(409, "缺少正式词表版本或修订号，请检查正式服务")
    receipt = request(port, "shared/taxonomy/cache",
                      dict(target=target, expected_revision=revision))
    if not receipt.get("saved_at"):
        raise ServiceError(409, "未取得正式词表同步回执，请核对本机快照")


def capture(port, phase, payload, output):
    target = output_path(output)
    route = "editor/evidence" if phase == "pre" else "shared/post-ai/capture"
    result = request(port, route, payload)
    key, pack = result["capture_id"], result["evidence"]
    if not re.fullmatch("[0-9a-f]{32}", key) or not pack["frames"]:
        raise ValueError("取证清单无效")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        staged = Path(temp) / "evidence"
        staged.mkdir()
        for frame in pack["frames"]:
            index = frame["frame_index"]
            if type(index) is not int or index < 0 or frame["path"] != f"frame-{index:06d}.png":
                raise ValueError("取证帧序不符")
            _receive(port, f"editor/evidence/{phase}/{key}/{index}", staged / frame["path"], ref=frame)
        write_new(staged / "evidence.json", json.dumps(pack, ensure_ascii=False, indent=2))
        write_new(staged / "capture.json", json.dumps(dict(phase=phase, capture_id=key)))
        if phase == "post" or payload.get("with_profiles"):
            sync_vocabulary(port, result)
        staged.rename(output_path(target))
    return dict(result, output=str(output))


def _relative(name):
    # Lock documents are supplied by the caller. Never extract outside the new tree.
    if not isinstance(name, str) or any(
            not p or p.endswith((".", " ")) or PureWindowsPath(p).is_reserved()
            or re.search(r'[<>:"\\|?*\x00-\x1f]', p) for p in name.split("/")):
        raise ValueError("工程锁含不安全的文件名")
    return Path(name)


def restore(port, lock, target, apply):
    target = output_path(target, empty=True)
    rows = lock["files"]
    paths = {r["path"]: str(target / "素材" / _relative(r["path"])) for r in rows}
    if not paths or len({name.casefold() for name in paths}) != len(rows):
        raise ValueError("锁定文件缺失或重复")
    report = request(port, "editor/restore", dict(lock=lock, apply=apply))
    if not apply:
        return report
    key = report.pop("restore_id")
    if not re.fullmatch("[0-9a-f]{32}", key) or report["count"] != len(rows):
        raise ValueError("恢复清单不匹配")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        staged = Path(temp) / "restore"
        for index, row in enumerate(rows):
            file = staged / "素材" / row["path"]
            file.parent.mkdir(parents=True, exist_ok=True)
            _receive(port, f"editor/restore/{key}/{index}", file, ref=row)
        write_new(staged / "paths.json", json.dumps(paths, ensure_ascii=False, indent=2))
        output_path(target, empty=True)
        if target.exists():
            (staged / "素材").rename(target / "素材")
            (staged / "paths.json").rename(target / "paths.json")
        else:
            staged.rename(target)
    return dict(report, restored=len(rows))
