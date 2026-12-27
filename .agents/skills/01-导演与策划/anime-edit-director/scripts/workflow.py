"""Local entry point for the editing skills. Production and read-only status are separate."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import PROJECT, skill_dir
from jianji_config import load_config

sys.path.insert(0, str(Path(__file__).resolve().parent))
import creative
import shot_versions

TOOLS = {
    "shots": ("story-shot-finder", "shots.py"),
    "cut": ("source-clip-extractor", "clips.py"),
    "mix": ("anime-sound-design", "mix.py"),
    "edit": ("anime-storyboard-edit", "roughcut.py"),
    "titles": ("anime-lyric-design", "titles.py"),
    "review": ("anime-edit-review", "review.py"),
}
STAGES = ("brief", *TOOLS)
# The catalog is an independent command, never a render stage.
TOOLS["library"] = ("anime-asset-library", "assetctl.py")
TOOLS["samples"] = ("anime-edit-director", "sample_links.py")
TOOLS["delivery"] = ("source-clip-extractor", "delivery.py")
TOOLS["shot-diff"] = ("anime-edit-review", "shot_diff.py")
PORTABLE = (PROJECT / "pyproject.toml").is_file() and (PROJECT / "uv.lock").is_file()
SETTINGS = load_config(PROJECT)
CONFIG_BIN = SETTINGS["tools"]["ffmpeg_dir"]
LOCAL_BIN = CONFIG_BIN or PROJECT / ".runtime" / "ffmpeg" / "bin"


def launch(name, args):
    skill, filename = TOOLS[name]
    script = skill_dir(skill) / "scripts" / filename
    if not script.is_file():
        raise ValueError(f"Missing skill script {script}")
    have_tools = all(shutil.which(x) for x in ("ffmpeg", "ffprobe"))
    explicit = any(x == "--bin-dir" or x.startswith("--bin-dir=") for x in args)
    if name in STAGES and not explicit and (CONFIG_BIN or (not have_tools and LOCAL_BIN.is_dir())):
        args += ["--bin-dir", str(LOCAL_BIN)]
    return subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", script, *args]).returncode


def require_local(p):
    if p.as_posix().startswith("//") or ":" in str(p)[len(p.drive):] or p.is_reserved():
        raise ValueError("Invalid local checkpoint path")
    return p


def resolve_local(path):
    require_local(path)
    return require_local(path.resolve(strict=True))


def snapshot(file, project, *, sign=False):
    p = resolve_local(file)
    if not p.is_file() or not p.stat().st_size:
        raise ValueError(f"Missing or empty file {p}")
    st = p.stat()
    path = p.relative_to(project).as_posix() if PORTABLE and p.is_relative_to(project) else str(p)
    item = dict(path=path, size=st.st_size, mtime_ns=st.st_mtime_ns)
    if sign:
        item["sha256"] = creative.digest(p)
    return item


def checkpoint_path(value, project):
    p = require_local(Path(value))
    if ".." in p.parts:
        raise ValueError("Invalid local checkpoint path")
    if p.is_absolute():
        return p
    if not PORTABLE or p.anchor or not p.parts:
        raise ValueError("Invalid relative checkpoint path")
    target = (project / p).resolve()
    if not target.is_relative_to(project):
        raise ValueError("Checkpoint escapes project")
    return target


def summarize(records, project):
    state = {}
    # Older callers enumerate every stage. Only signed projects get a final stage.
    for stage in (*STAGES, "final") if "final" in records else STAGES:
        r = records.get(stage)
        if r is None:
            state[stage] = {"state": "unrecorded"}
            continue
        problems = []
        if stage == "final" and (project / shot_versions.HEAD).is_file():
            active = creative.document(shot_versions.safe(project, shot_versions.HEAD))["revision"]
            if active != r.get("creative", {}).get("shot_revision"):
                problems.append("shot_revision")
        for dep, revision in r["depends"].items():
            if (dep not in records or records[dep]["id"] != revision
                    or state.get(dep, {}).get("state") != "current"):
                problems.append(dep)
        for f in r["inputs"] + r["outputs"]:
            p = checkpoint_path(f["path"], project)
            if (not p.is_file() or p.stat().st_size != f["size"] or p.stat().st_mtime_ns != f["mtime_ns"]
                    or ("sha256" in f and creative.digest(p) != f["sha256"])):
                problems.append(str(p))
        state[stage] = dict(state="recheck" if problems else "current",
                            changed=problems, outputs=[f["path"] for f in r["outputs"]])
    return state


def main():
    if sys.argv[1:2] and sys.argv[1] in TOOLS:
        return launch(sys.argv[1], sys.argv[2:])
    cli = argparse.ArgumentParser(description=__doc__, epilog="Tools: " + ", ".join(TOOLS) + " (append --help)")
    subs = cli.add_subparsers(dest="action", required=True)
    shot_versions.commands(subs)
    for name in ("status", "record"):
        command = subs.add_parser(name)
        command.add_argument("project", type=Path)
    command.add_argument("stage", choices=STAGES)
    command.add_argument("--input", action="append", type=Path, default=[])
    command.add_argument("--output", action="append", type=Path, required=True)
    command.add_argument("--after", choices=STAGES, action="append", default=[])
    check = subs.add_parser("creative-check", help="核对逐段设计和全部主轨交接，不登记交付")
    check.add_argument("--project", type=Path, help="核对镜头版本、图层事件与选用方案")
    final = subs.add_parser("finalize", help="核验技术报告、独立审片和逐处对照后登记正式成片")
    final.add_argument("project", type=Path)
    for parser in (check, final):
        parser.add_argument("--plan", type=Path, required=True, help="剪法设计 JSON")
        parser.add_argument("--timeline", type=Path, required=True, help="含 clip_frames 的预检 JSON 或帧映射 CSV")
    for name in ("film", "technical", "craft", "audience"):
        final.add_argument("--" + name, type=Path, required=True)
    args = cli.parse_args()
    if args.action == "creative-check":
        plan, info = creative.check_plan(resolve_local(args.plan), resolve_local(args.timeline))
        if args.project:
            shot_versions.verify(resolve_local(args.project), plan, args.timeline, info)
        elif "shot_revision" in plan:
            raise ValueError("版本化剪法设计需要 --project")
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    project = resolve_local(args.project)
    if not project.is_dir():
        raise ValueError("Select the project directory")
    if args.action.startswith("shot-"):
        if hasattr(args, "bin_dir") and not args.bin_dir and (CONFIG_BIN or (not shutil.which("ffprobe") and LOCAL_BIN.is_dir())):
            args.bin_dir = LOCAL_BIN
        print(json.dumps(shot_versions.run(args, project), ensure_ascii=False, indent=2, allow_nan=False))
        return 0
    folder = project / "创作记录"
    log = folder / "流程.jsonl"
    if folder.resolve() != folder or log.resolve() != log:
        raise ValueError("Refusing a redirected project log")
    records = {}
    if log.exists():
        for line in log.read_text(encoding="utf-8").splitlines():
            entry = json.loads(line)
            records[entry["stage"]] = entry
    status = summarize(records, project)
    if args.action in ("record", "finalize"):
        sign = args.action == "finalize"
        if sign:
            for name in ("film", "technical", "plan", "timeline", "craft", "audience"):
                setattr(args, name, resolve_local(getattr(args, name)))
            files, info = creative.validate(args)
            files.extend(shot_versions.verify(project, creative.document(args.plan), args.timeline, info, args.craft))
            args.stage = "final"
            args.input = [args.technical, args.plan, args.timeline, args.craft, args.audience, *files]
            args.output = [args.film]
            args.after = [s for s in STAGES if status[s]["state"] == "current"]
        else:
            for dep in args.after:
                if STAGES.index(dep) >= STAGES.index(args.stage) or status[dep]["state"] != "current":
                    raise ValueError(f"Need a current earlier stage: {dep}")
        entry = dict(stage=args.stage, id=uuid.uuid4().hex, time=datetime.now(timezone.utc).isoformat(),
                     inputs=[snapshot(p, project, sign=sign) for p in args.input],
                     outputs=[snapshot(p, project, sign=sign) for p in args.output],
                     depends={s: records[s]["id"] for s in args.after})
        if sign:
            entry["creative"] = info
            if entry["outputs"][0]["sha256"] != info["film_sha256"]:
                raise ValueError("成片在核验过程中发生变化")
            if "shot_revision" in info and shot_versions.load(project)["revision"] != info["shot_revision"]:
                raise ValueError("选用方案在核验过程中发生变化")
        folder.mkdir(exist_ok=True)
        with log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        records[args.stage] = entry
        status = summarize(records, project)
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
        sys.exit(f"workflow: {exc}")
