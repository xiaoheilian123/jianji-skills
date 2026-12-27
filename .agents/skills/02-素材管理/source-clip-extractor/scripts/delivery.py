"""只读核对剪辑和单独取材共用的验收批次，输出中文交付摘要。"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
from jianji_config import CONFIG

CONTROLLER = skill_dir("anime-asset-library") / "scripts/assetctl.py"
STATES = {"undecided":"待决定", "skipped":"跳过", "not_queued":"未入队", "unverified":"待核对",
          "pending":"待上传", "busy":"处理中", "retry":"可重试", "conflict":"冲突",
          "unconfirmed":"待核回执", "ready":"新发布", "reused":"复用", "invalid":"异常"}


def code(value):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", value):
        raise argparse.ArgumentTypeError("请使用本次片段清单中的编号")
    return value


def summarize(report):
    counts = report["primary_counts"]
    tags = report["tag_counts"]
    print(f'{report["project_id"]} · 修订 {report["revision"]} · 设备 {report["device_id"]} · 批次 {report["batch_id"]}')
    print(f'共 {report["proposed"]} 个版本 · 待决定 {counts["undecided"]} · 跳过 {counts["skipped"]} · '
          f'已选 {report["selected"]} · 新发布 {counts["ready"]} · 复用 {counts["reused"]} · '
          f'已选未交付 {report["selected"]-report["delivered"]}')
    for row in report["items"]:
        files = sum(file["role"] != "main" for file in row["files"])
        print(f'{row["code"]} {row["purpose"]} · {STATES[row["status"]]} · 附件 {files}')
    print(f'本机标签 · 待复核 {tags["pending"]} · 已确认 {tags["confirmed"]} · '
          f'已驳回 {tags["rejected"]} · 冲突 {tags["conflict"]}')
    print(f'清单所列工程引用 {report["project_references"]} · 跨批重复版本 {report["duplicate_versions"]} · '
          f'未列入本次选择的队列或回执记录 {report["unlisted"]}')
    print(report["scope"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--port", type=int, help="帧库回环端口")
    parser.add_argument("--project-id", help="核对验收时的项目标识")
    parser.add_argument("--revision", help="核对交付修订")
    parser.add_argument("--expect", type=code, nargs="+", help="本批应送验的新增或重裁编号")
    args = parser.parse_args()
    if not CONFIG["library"]["enabled"]:
        print("帧库未启用，无法对账。直接供材无需对账。", file=sys.stderr)
        return 5
    cmd = [sys.executable,"-I","-B","-X","utf8",CONTROLLER,"delivery",
           "--device-id",args.device_id,"--batch-id",args.batch_id]
    if args.port is not None:
        cmd.extend(["--port", str(args.port)])
    result = subprocess.run(cmd, capture_output=True, encoding="utf-8")
    if result.returncode:
        message = "未找到该设备与批次的可读验收清单" if result.returncode == 3 else "无法核对交付记录，请检查清单和标识"
        print(message, file=sys.stderr)
        return result.returncode
    report = json.loads(result.stdout)
    if args.project_id is not None and report["project_id"] != args.project_id:
        print("项目与指定批次不一致", file=sys.stderr)
        return 5
    if args.revision is not None and report["revision"] != args.revision:
        print("修订与指定批次不一致", file=sys.stderr)
        return 5
    summarize(report)
    if args.expect:
        missing = set(args.expect) - {row["code"] for row in report["items"]}
        if missing:
            print("应送验但未列出的编号 " + "、".join(sorted(missing)), file=sys.stderr)
            return 5
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
