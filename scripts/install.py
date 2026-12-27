# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///
"""Install or check the Windows toolchain without a PowerShell prerequisite."""
import argparse
import importlib.util
from importlib.metadata import version
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import tomllib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import install_project

PYTHON_FLAGS = ["-I", "-B", "-X", "utf8"]


def check_dependencies(root, vision):
    if sys.version_info[:2] != (3, 12) or Path(sys.prefix) != root / ".venv":
        raise ValueError("请使用工具目录下的 Python 3.12 虚拟环境")
    print("Python", sys.version.split()[0])
    lock = tomllib.loads((root / "uv.lock").read_text("utf-8"))
    pins = {(item["name"], item["version"]) for item in lock["package"]}
    project = tomllib.loads((root / "pyproject.toml").read_text("utf-8"))["project"]
    deps = list(project["dependencies"])
    if vision:
        deps.extend(project["optional-dependencies"]["vision"])
    modules = {"pillow": "PIL", "numpy": "numpy", "scipy": "scipy",
               "opencv-python": "cv2", "onnxruntime": "onnxruntime"}
    for spec in deps:
        name, expected = spec.lower().split("==")
        found = version(name)
        if (name, found) not in pins or found != expected:
            raise ValueError(f"{name} {found} 与项目依赖或 uv.lock 不一致")
        if name in modules:
            importlib.import_module(modules[name])
        print(name, found)
    if not vision:
        for module in ("cv2", "onnxruntime"):
            print(module, "已检测到" if importlib.util.find_spec(module) else "可选，未安装")


def check_media(detected):
    ff, probe = detected["ffmpeg"], detected["ffprobe"]
    if not ff or not probe:
        raise ValueError("未找到 FFmpeg 和 FFprobe，请检查 tools.ffmpeg_dir 或重新运行安装")
    print(f"FFmpeg  {ff}\nFFprobe {probe}", flush=True)
    print(subprocess.check_output([probe, "-version"]).splitlines()[0].decode("utf-8", "replace"))
    encoders = subprocess.check_output([ff, "-hide_banner", "-encoders"]).decode("utf-8", "replace").split()
    video = next((name for name in ("libx264", "libbytevc0", "h264_nvenc") if name in encoders), None)
    if not video or "aac" not in encoders:
        raise ValueError("需要支持 H.264 和 AAC 的 FFmpeg，建议使用带 libx264 的版本")
    subprocess.run([ff, "-v", "error", "-nostdin", "-f", "lavfi", "-i", "color=size=256x256:duration=0.08",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "0.08",
                    "-c:v", video, "-c:a", "aac", "-f", "null", "-"], check=True)
    print("编码测试通过", video, "/ AAC")
    if "qtrle" not in encoders:
        print("缺少 qtrle，透明字幕轨不可用。", file=sys.stderr)


def unpack_media(root):
    """Use only the local, checksum-verified wheel payload. Never invoke a downloader fallback."""
    from importlib.resources import files
    from portable_ffmpeg import get_ffmpeg
    from contextlib import redirect_stdout
    import io

    payload = files("portable_ffmpeg_full").joinpath("ffmpeg.tar.xz")
    if not payload.is_file():
        raise ValueError("缺少环境内的 FFmpeg 安装文件，请重新安装")
    wheel = install_project.plain(root / ".venv/Lib/site-packages/portable_ffmpeg")
    cache = install_project.plain(wheel / "binaries")
    for folder in cache.glob("windows-amd64-*"):
        install_project.plain(folder)
        for name in ("ffmpeg.exe", "ffprobe.exe"):
            exe = install_project.plain(folder / name)
            if not exe.is_file() or not exe.stat().st_size:
                raise ValueError("已有媒体工具不完整，未覆盖。请在新的工具目录安装")
    # The upstream library calls a local file copy "Downloading". Report the actual source.
    print("正在准备项目虚拟环境中的 FFmpeg 和 FFprobe（来自锁定安装包）", flush=True)
    with redirect_stdout(io.StringIO()):
        ff, probe = get_ffmpeg()
    if ff.parent != probe.parent or not ff.resolve().is_relative_to(cache) or not probe.resolve().is_relative_to(cache):
        raise ValueError("媒体工具必须来自当前项目的虚拟环境")


def check(root, vision, *, unpack=False):
    check_dependencies(root, vision)
    if unpack:
        unpack_media(root)
    sys.path.insert(0, str(root / ".agents/skills"))
    from jianji_config import describe
    from skill_paths import skill_dir

    settings = describe()
    detected = settings["detected"]
    print("帧库启用", settings["library"]["enabled"], "署名启用", settings["branding"]["enabled"])
    print("音效索引", detected["sfx_index"], "音色目录", detected["voice_dir"], "Blender", detected["blender"])
    if settings["branding"]["enabled"] and not detected["logo"]:
        print("已启用署名，请核对 branding.logo。", file=sys.stderr)
    check_media(detected)
    tags = skill_dir("anime-asset-library") / "scripts/local_tags.py"
    subprocess.run([sys.executable, *PYTHON_FLAGS, tags, "categories"], check=True)
    fonts = settings["tools"]["font_dir"]
    font = next((fonts / name for name in ("msyh.ttc", "simsun.ttc", "simhei.ttf", "msjh.ttc")
                 if (fonts / name).is_file()), None)
    print("可选中文字体", font or "未检测到，制作字幕前请指定可用的字体文件。")
    for path in (root / ".runtime/rvm/rvm_mobilenetv3_fp32.onnx",
                 skill_dir("anime-hyperframes") / "node_modules/hyperframes/bin/hyperframes.mjs"):
        print("文件存在", path.is_file(), path.relative_to(root))
    print("基础剪辑环境检查通过。扩展资源仅检查文件是否存在。")


def prepare(root, *, vision=False, check_only=False):
    for file in install_project.package.CONFIG:
        if not install_project.plain(root / file).is_file():
            raise ValueError(f"缺少 {file}，请检查项目是否完整")
    python = install_project.venv_python(root)
    uv = shutil.which("uv.exe")
    if not uv:
        raise ValueError("请先安装 uv 并重新打开终端")
    if check_only and Path(sys.executable) == python:
        subprocess.run([uv, "--version"], check=True)
        check(root, vision)
        return

    env = install_project.clean_env()
    if not check_only:
        env["UV_PROJECT_ENVIRONMENT"] = str(root / ".venv")
        command = [uv, "sync", "--project", root, "--locked", "--inexact", "--no-config"]
        if python.is_file():
            # Switching the uv cache location must not replace a working project environment.
            command += ["--python", python]
        else:
            command += ["--managed-python", "--python", "3.12"]
        if vision:
            command += ["--extra", "vision"]
        subprocess.run(command, cwd=root, env=env, check=True)
    if not install_project.venv_python(root).is_file():
        raise ValueError("未找到项目的 .venv，请先运行安装")
    verify = [python, *PYTHON_FLAGS, root / "scripts/install.py", "--check" if check_only else "--after-sync"]
    if vision:
        verify.append("--vision")
    subprocess.run(verify, cwd=root, env=env, check=True)
    if not check_only:
        subprocess.run([python, *PYTHON_FLAGS, root / "scripts/smoke_test.py"], cwd=root, env=env, check=True)


def main(argv=None):
    cli = argparse.ArgumentParser(description="安装剪辑环境。默认安装到工具目录，接入已有项目时指定 --project。")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--project", type=Path, help="已有项目的绝对路径")
    mode.add_argument("--check", action="store_true", help="只检查工具目录内已有的环境，不安装或试剪")
    mode.add_argument("--after-sync", action="store_true", help=argparse.SUPPRESS)
    cli.add_argument("--skills", choices=install_project.SKILL_ROOTS, help="已有项目的技能目录")
    cli.add_argument("--vision", action="store_true", help="同时安装或检查视觉扩展")
    args = cli.parse_args(argv)
    if args.skills and not args.project:
        cli.error("--skills 需要搭配 --project 使用")
    if sysconfig.get_platform() != "win-amd64" or sys.version_info[:2] != (3, 12):
        cli.error("当前支持 Windows x64 和 Python 3.12，请使用 README 中的 uv 命令")
    if args.after_sync:
        subprocess.run(["uv.exe", "--version"], check=True)
        check(ROOT, args.vision, unpack=True)
    elif args.project:
        install_project.install(args.project, args.skills or install_project.SKILL_ROOTS[0], vision=args.vision)
    else:
        prepare(ROOT, vision=args.vision, check_only=args.check)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, ImportError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"剪辑环境未通过，请检查上方输出。{error}")
