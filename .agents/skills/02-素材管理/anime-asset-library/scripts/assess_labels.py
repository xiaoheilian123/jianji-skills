"""Send only the supplied evaluation documents to the local asset service."""
import argparse
import http.client
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from client import CONFIG, LibraryDisabled, ServiceError, read_json, request, require_library


def main(argv=None):
    parser = argparse.ArgumentParser(description="通过帧库评估两轮独立盲测")
    parser.add_argument("--port", type=int, default=CONFIG["library"]["local_port"])
    for name in ("development", "blind", "vocabulary"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = vars(parser.parse_args(argv))
    port = args.pop("port")
    try:
        require_library()
        data = {name: read_json(path) for name, path in args.items()}
        report = request(port, "editor/assess-labels", data)
        print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    except LibraryDisabled as error:
        print(str(error), file=sys.stderr)
        return 2
    except (OSError, http.client.HTTPException, ValueError, ServiceError):
        print("请核对本机帧库服务、评估输入和词表快照", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
