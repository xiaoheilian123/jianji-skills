"""Run a trusted Blender job without changing the calling shell or user profile."""
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from jianji_config import CONFIG


def main():
    if len(sys.argv) < 2:
        raise SystemExit("run.py preview INPUT.glb NEW_DIR [options] | run.py JOB.py [args...]")
    install = CONFIG["tools"]["blender"]
    exe = install / "blender.exe"
    if not exe.is_file() or not (install / "portable").is_dir():
        raise SystemExit(f"Check portable Blender installation: {install}")
    job = (Path(__file__).with_name("preview.py") if sys.argv[1] == "preview"
           else Path(sys.argv[1]).resolve())
    if not job.is_file() or job.suffix.lower() != ".py":
        raise SystemExit(f"Expected an existing .py file: {job}")

    root = CONFIG["paths"]["temp"]
    task = Path(os.environ.get("TMPDIR", ""))
    temp = (task if task.is_relative_to(root) and ".." not in task.parts else root) / "blender"
    temp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    args = [str(exe), "--background", "--factory-startup", "--disable-autoexec",
            "--offline-mode", "--python-exit-code", "1", "--python", str(job),
            "--", *sys.argv[2:]]
    return subprocess.run(args, env=env).returncode


if __name__ == "__main__":
    sys.exit(main())
