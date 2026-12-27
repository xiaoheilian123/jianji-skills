"""Use the local desktop API for approved, published masters only. No PG or S3 credentials."""
import argparse
import http.client
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from client import CONFIG, ServiceError, capture as fetch_capture, read_json, request, require_library, sync_vocabulary


def main(argv=None):
    parser = argparse.ArgumentParser(description="正式库 AI 补标，先取证，再预演，再提交待审")
    parser.add_argument("--port", type=int, default=CONFIG["library"]["live_port"])
    stages = parser.add_subparsers(dest="command", required=True)
    stages.add_parser("status")
    capture = stages.add_parser("capture")
    capture.add_argument("--code", required=True)
    capture.add_argument("--frame", type=int)
    capture.add_argument("--output", type=Path, help="下载已校验证据到新目录")
    for command in ("preview","apply"):
        stage = stages.add_parser(command)
        stage.add_argument("--code", required=True)
        stage.add_argument("--capture-id", required=True)
        stage.add_argument("--response", required=True, type=Path)
        if command == "apply":
            stage.add_argument("--preview-hash", required=True)
    args = parser.parse_args(argv)
    try:
        require_library()
        payload = None
        if args.command == "capture":
            payload = dict(code=args.code,frame=args.frame)
        elif args.command in ("preview","apply"):
            payload = read_json(args.response)
            if not isinstance(payload,dict) or set(payload) != {"task_key","candidates"}:
                raise ValueError("回答只允许 task_key 和 candidates")
            payload.update(code=args.code,capture_id=args.capture_id)
            if args.command == "apply":
                payload["preview_hash"] = args.preview_hash
        if args.command == "capture" and args.output is not None:
            result = fetch_capture(args.port, "post", payload, args.output)
        else:
            result = request(args.port, "shared/post-ai/" + args.command, payload)
            if args.command == "capture":
                sync_vocabulary(args.port, result)
        print(json.dumps(result,ensure_ascii=False))
    except (OSError,http.client.HTTPException,UnicodeError,json.JSONDecodeError):
        print("请核对本机正式服务及回答文件，网络中断后先用原回答重新预演",file=sys.stderr)
        return 1
    except (ValueError, ServiceError, KeyError, TypeError) as error:
        print(str(error),file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
