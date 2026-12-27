"""Install the complete toolchain next to a single, project-local agent entry."""
import argparse
import os
import re
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package

SKILL_ROOTS = (".agents/skills", ".claude/skills", ".github/skills", ".cursor/skills", ".codex/skills")
MARKER = ".jianji-installed"
IDENTITY = b"jianji-skills/project-v1\n"
CONFIG = '[paths]\nprojects = "../项目"\nassets = "../素材"\n'.encode("utf-8")


def plain(path):
    """Never follow a redirect when deciding where to write or which scripts to run."""
    if path.is_symlink() or path.is_junction() or path.resolve() != path:
        raise ValueError(f"路径包含链接或重定向，未安装 {path}")
    return path


def write_once(path, data):
    plain(path)
    if path.exists():
        if not path.is_file() or path.read_bytes() != data:
            raise ValueError(f"目标有不同内容，拒绝覆盖 {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        out.write(data)


def locations(project, skills):
    if (skills not in SKILL_ROOTS or not project.is_absolute() or project.drive.startswith("\\\\")
            or project.parent == project or not project.is_dir() or project == package.ROOT):
        raise ValueError("请选择独立于剪辑工具的已有本机项目目录")
    for part in (project, *project.parents):
        plain(part)
    runtime = plain(project / ".jianji")
    if package.ROOT.is_relative_to(runtime) or project.is_relative_to(package.ROOT):
        raise ValueError("请将安装源与目标运行目录分开")
    marker = plain(runtime / MARKER)
    if runtime.exists() and (not marker.is_file() or marker.read_bytes() != IDENTITY):
        raise ValueError(f"已有同名目录且无法确认由本工具创建，未覆盖 {runtime}")
    folder = project
    for item in (*Path(skills).parts, "jianji"):
        folder = plain(folder / item)
        if folder.exists() and not folder.is_dir():
            raise ValueError(f"技能目录不可用 {folder}")
    entry = plain(folder / "SKILL.md")
    if folder.exists():
        # A teammate's checkout may already have the entry, with Git's local line endings.
        template = package.read(package.ROOT, "integration/jianji/SKILL.md")
        if not entry.is_file() or entry.read_bytes().replace(b"\r\n", b"\n") != template.replace(b"\r\n", b"\n"):
            raise ValueError(f"已有其他同名技能，未覆盖 {folder}")
    return runtime, entry


def clean_env():
    env = os.environ.copy()
    for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PROJECT", "UV_WORKING_DIR"):
        env.pop(key, None)
    # Some Windows agent shells do not pass this to uv's platform marker check.
    if not env.get("PROCESSOR_ARCHITECTURE"):
        env["PROCESSOR_ARCHITECTURE"] = "AMD64"
    return env


def venv_python(root):
    venv = plain(root / ".venv")
    if venv.exists():
        cfg = plain(venv / "pyvenv.cfg")
        if not cfg.is_file() or not re.search(r"(?m)^version(?:_info)?\s*=\s*3\.12(?:\.|\s*$)",
                                             cfg.read_text("utf-8-sig")):
            raise ValueError(f"无法确认 {venv} 是独立的 Python 3.12 虚拟环境，未覆盖")
    return plain(venv / "Scripts/python.exe")


def install(project, skills, pwsh=None, install_tools=False, *, vision=False):
    # Legacy callers may still pass pwsh and install_tools. The installer uses Python only.
    runtime, entry = locations(project, skills)
    files = package.collect(package.ROOT)
    # This is a private runtime, not another checkout inside the host project's Git history.
    files[".gitignore"] = b"*\n"
    config = plain(runtime / "jianji.local.toml")
    venv_python(runtime)
    # Re-running the same version repairs a partial copy without replacing edited files.
    for name, data in files.items():
        dest = plain(runtime / name)
        if dest.exists() and (not dest.is_file() or dest.read_bytes() != data):
            raise ValueError(f"已有版本或内容不同，未覆盖 {dest}")
    write_once(runtime / MARKER, IDENTITY)
    write_once(runtime / ".gitignore", files[".gitignore"])
    for name, data in files.items():
        write_once(runtime / name, data)
    if not config.exists():
        write_once(config, CONFIG)
    command = [sys.executable, "-I", "-B", "-X", "utf8", runtime / "scripts/install.py"]
    if vision:
        command.append("--vision")
    env = clean_env()
    subprocess.run(command, cwd=runtime, check=True, env=env)
    python = venv_python(runtime)
    workflow = runtime / ".agents/skills/01-导演与策划/anime-edit-director/scripts/workflow.py"
    subprocess.run([python, "-I", "-B", "-X", "utf8", workflow, "edit", "--help"],
                   cwd=project, stdout=subprocess.DEVNULL, check=True, env=env)
    locations(project, skills)
    if not entry.exists():
        write_once(entry, files["integration/jianji/SKILL.md"])
    print(f"剪辑环境与分镜入口已验证。\n项目 {project}\n技能 {entry}\n运行目录 {runtime}")
    print("请在原项目中使用 jianji。如果客户端尚未发现新技能，可刷新后重试或直接读取上面的 SKILL.md。")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project", type=Path)
    cli.add_argument("--skills", choices=SKILL_ROOTS, default=SKILL_ROOTS[0])
    cli.add_argument("--pwsh", type=Path, help=argparse.SUPPRESS)
    cli.add_argument("--install-tools", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--vision", action="store_true")
    args = cli.parse_args()
    try:
        install(args.project, args.skills, vision=args.vision)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"安装未通过，{error}")
