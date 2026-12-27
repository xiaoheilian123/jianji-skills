"""Build a portable copy without installing into, or changing, the source tree."""
import argparse
from datetime import datetime
from hashlib import sha256
from pathlib import Path
import posixpath
import re
import tomllib
from urllib.parse import unquote
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ".agents/skills"
CONFIG = ("pyproject.toml", "uv.lock", ".python-version")
SCRIPTS = ("install.py", "test_install.py", "jianji.py", "test_jianji.py",
           "install.ps1", "check.ps1", "tools.ps1", "package.ps1", "package.py",
           "install-project.ps1", "install_project.py", "test_install_project.py",
           "smoke_test.py", "test_smoke_test.py")
MANIFESTS = {"environment.yml", "requirements.txt", "windows-cpu.lock"}
SUFFIXES = {".md", ".py", ".ps1", ".yaml", ".json", ".cpp", ".html", ".sculta", ".mjs"}
LINK = re.compile(r"\[([^\[\]\n]*)\]\(([^)\n]+)\)")
SECRET = re.compile(rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|(?:ghp_|github_pat_|sk-(?:proj-)?)[A-Za-z0-9_-]{30,}|https?://[^/\s:@]+:[^/\s@]+@")


def read(root, name):
    path = root / name
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"Unexpected redirected or missing input: {name}")
    return path.read_bytes()


def skill_files(folder):
    for p in sorted(folder.iterdir()):
        if p.name.startswith(".") or p.name in {"node_modules", "__pycache__", "Invoke-LinuxVm.ps1", "vendor"}:
            continue
        if p.is_symlink() or p.is_junction():
            raise ValueError(f"Refusing linked input: {p}")
        if p.is_dir():
            yield from skill_files(p)
        elif p.name == "LICENSE" or p.name in MANIFESTS or p.suffix.lower() in SUFFIXES:
            yield p


DOCUMENTS = ("AGENTS.md", "README.md", "INSTALL.md", "CONTRIBUTING.md", "THIRD_PARTY.md",
             "docs/skill-catalog.md", "docs/configuration.md", "docs/user-guide.md",
             "examples/first-cut.json",
             "integration/jianji/SKILL.md")


def collect(root):
    names = [*DOCUMENTS, "jianji.example.toml", ".gitignore", ".gitattributes", *CONFIG]
    names.extend("scripts/" + script for script in SCRIPTS)
    names.extend(name for name in ("LICENSE", "LICENSE.md") if (root / name).is_file())
    names.extend(p.relative_to(root).as_posix() for p in skill_files(root / SKILLS))
    files = {name: read(root, name) for name in names}
    validate(files)
    return files


def validate_links(files):
    targets = set(files) | {p.as_posix() for name in files for p in Path(name).parents}
    for name, data in files.items():
        if name.endswith(".py"):
            compile(data, name, "exec")
        if not name.endswith(".md"):
            continue
        for _, url in LINK.findall(data.decode("utf-8-sig")):
            if url.startswith(("https://", "http://", "#", "mailto:")):
                continue
            rel = unquote(url.split("#")[0])
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), rel))
            if target not in targets:
                raise ValueError(f"Missing file linked from {name}: {url}")


def validate(files):
    validate_links(files)
    for resource in ("assets/tags.json", "scripts/local_tags.py", "references/离线标签.md"):
        if f"{SKILLS}/02-素材管理/anime-asset-library/{resource}" not in files:
            raise ValueError(f"Missing offline tag resource: {resource}")
    project = tomllib.loads(files["pyproject.toml"].decode("utf-8-sig"))["project"]
    lock = tomllib.loads(files["uv.lock"].decode("utf-8-sig"))
    pinned = {p["name"].lower() + "==" + p["version"] for p in lock["package"]}
    for dep in project["dependencies"] + project["optional-dependencies"]["vision"]:
        if dep.lower() not in pinned:
            raise ValueError(f"Dependency absent from lock: {dep}")
    for name, data in files.items():
        if Path(name).name in {"jianji.local.toml", "jianji.samples.json", ".jianji-source.json"}:
            raise ValueError(f"Local settings in {name}")
        if SECRET.search(data):
            raise ValueError(f"Potential secret in {name}")
        if name.endswith((".md", ".py", ".ps1", ".toml", ".yml", ".json")) and re.search(
                rb"[A-Za-z]:[\\/](?:Anaconda_envs|project[\\/]jianji|Users[\\/]|[^\r\n]+?[\\/]JianyingPro[\\/])"
                + "|F:[/\\\\](?:原片|素材)".encode(), data, re.I):
            raise ValueError(f"Workstation path in {name}")
        if name.endswith(".md") and re.search(rb"127\.0\.0\.1:\d+/#samples/[a-f0-9-]{36}/", data):
            raise ValueError(f"Static sample URL in {name}")
        if name.endswith("/SKILL.md") and (name.count("/") == 4 or name == "integration/jianji/SKILL.md"):
            skill = name.split("/")[-2]
            if f"name: {skill}\n" not in data.decode().replace("\r\n", "\n"):
                raise ValueError(f"Unexpected skill identity: {name}")
            if any(name.encode() not in files[doc] for doc in ("README.md", "docs/skill-catalog.md", "AGENTS.md")):
                raise ValueError(f"Skill not in catalog: {name}")


def build(root, target):
    if target.suffix.lower() != ".zip":
        raise ValueError("Specify a new .zip file")
    files = collect(root)
    with ZipFile(target, "x", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name in sorted(files):
            archive.writestr(name, files[name])
    with ZipFile(target) as archive:
        if sorted(archive.namelist()) != sorted(files) or any(archive.read(n) != b for n, b in files.items()):
            raise ValueError("Archive verification failed")
    print(target, len(files), "files", sha256(target.read_bytes()).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", nargs="?", type=Path)
    cli.add_argument("--check", action="store_true", help="检查文件、链接和依赖，不写入 ZIP")
    args = cli.parse_args()
    if args.check:
        if args.output:
            cli.error("--check 不接受输出路径")
        print("检查通过", len(collect(ROOT)), "个文件")
    else:
        output = args.output or ROOT / datetime.now().strftime("jianji-skills-%Y%m%d-%H%M%S.zip")
        build(ROOT, output.absolute())
