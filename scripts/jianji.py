"""Run local editing, offline tags and configuration from any shell."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/skills"))
from jianji_config import describe
from skill_paths import skill_dir


def task_paths(settings, name):
    if not re.fullmatch(r"[\w-][\w. -]*", name) or name.endswith((" ", ".")) or Path(name).is_reserved():
        raise ValueError("请给出单层任务名称，不能带路径分隔符或使用设备名")
    temp = settings["paths"]["temp"] / name
    cache = settings["paths"]["cache"]
    for folder in (temp, cache):
        if folder.resolve() != folder or any(p.is_symlink() or p.is_junction() for p in (folder, *folder.parents)):
            raise ValueError(f"任务或缓存目录不能重定向 {folder}")
    for folder in (temp, cache):
        folder.mkdir(parents=True, exist_ok=True)
    return temp, cache


def main(argv):
    cli = argparse.ArgumentParser(description="查看 env 配置、用 tags 管理本地标签，或运行 shots、edit、review 等剪辑命令。")
    cli.add_argument("--task", help="本次剪辑任务的临时目录名")
    cli.add_argument("command", help="env / tags / workflow / 任一工作流子命令")
    cli.add_argument("args", nargs=argparse.REMAINDER)
    args = cli.parse_args(argv)
    settings = describe()
    env = os.environ.copy()
    if args.task:
        temp, cache = task_paths(settings, args.task)
        settings["task"] = {"temp": temp, "cache": cache}
        env.update(TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    if args.command == "env":
        if args.args:
            cli.error("env 不接受子命令")
        print(json.dumps(settings, ensure_ascii=False, default=str, indent=2))
        return 0
    if args.command == "tags":
        script = skill_dir("anime-asset-library") / "scripts/local_tags.py"
    else:
        script = skill_dir("anime-edit-director") / "scripts/workflow.py"
        if args.command != "workflow":
            args.args.insert(0, args.command)
        folder = settings["tools"]["ffmpeg_dir"]
        explicit = any(arg == "--bin-dir" or arg.startswith("--bin-dir=") for arg in args.args)
        if folder and not explicit:
            if not all(settings["detected"][tool] for tool in ("ffmpeg", "ffprobe")):
                raise ValueError("媒体工具不完整，请核对 tools.ffmpeg_dir 或重新安装")
            env["PATH"] = os.pathsep.join((str(folder), env.get("PATH", "")))
    return subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", script, *args.args], env=env).returncode


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError) as exc:
        sys.exit(f"运行失败，{exc}")
