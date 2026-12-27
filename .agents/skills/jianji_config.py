"""Per-checkout, offline-first settings. Reading configuration never contacts a service."""
import json
import os
from pathlib import Path
import shutil
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[2]
DEFAULTS = {
    "paths": dict(sources=[], external_assets=[], assets="素材", projects="项目", temp="temp", cache="cache"),
    "tools": dict(python="", vision_python="", grade_python="", ffmpeg_dir="", font_dir="", blender=""),
    "library": dict(enabled=False, local_port=17865, test_port=17866, live_port=17868,
                    auto_query_samples=False, auto_publish_samples=False),
    "audio": dict(bgm_dir="", sfx_dir="", voice_dir=""),
    "branding": dict(enabled=False, name="", logo="", position="top_right"),
    "publishing": dict(hashtags=[]),
}


def _path(root, value):
    p = Path(value)
    if (not value.strip() or value.startswith(("//", "\\\\")) or "\x00" in value
            or ":" in value[len(p.drive):] or (p.anchor and not p.is_absolute())):
        raise ValueError(f"需要本机绝对路径或相对路径 {value!r}")
    return Path(os.path.abspath(root / p))


def load_config(root=ROOT):
    """Merge only jianji.local.toml. Example files and environment do not enable a library."""
    file = root / "jianji.local.toml"
    try:
        raw = tomllib.loads(file.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raw = {}
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{file} 格式错误，{error}") from error
    cfg = {section: values.copy() for section, values in DEFAULTS.items()}
    for section, values in raw.items():
        if section not in cfg or not isinstance(values, dict):
            raise ValueError(f"{file} 未知配置分组 {section}")
        for key, value in values.items():
            if key not in cfg[section] or type(value) is not type(cfg[section][key]):
                raise ValueError(f"{file} 未知配置或类型错误 {section}.{key}")
            if isinstance(value, list) and not all(isinstance(x, str) and x.strip() for x in value):
                raise ValueError(f"{section}.{key} 需要非空字符串组成的列表")
            cfg[section][key] = value
    paths = cfg["paths"]
    for key, value in paths.items():
        paths[key] = [_path(root, p) for p in value] if isinstance(value, list) else _path(root, value)

    library = cfg["library"]
    for key in ("local_port", "test_port", "live_port"):
        if not 1 <= library[key] <= 65535:
            raise ValueError(f"library.{key} 超出端口范围")
    if not library["enabled"]:
        library.update(auto_query_samples=False, auto_publish_samples=False)
    elif (paths["assets"].name != "素材" or paths["projects"].name != "项目"
          or paths["assets"].parent != paths["projects"].parent):
        raise ValueError("启用帧库时，素材与项目须分别为同一数据根下的 素材/ 和 项目/，请核对服务端 JIANJI_HOME")

    tools = cfg["tools"]
    for key, value in tools.items():
        tools[key] = _path(root, value) if value else None
    tools["python"] = tools["python"] or Path(sys.executable)
    tools["vision_python"] = tools["vision_python"] or tools["python"]
    tools["grade_python"] = tools["grade_python"] or tools["vision_python"]
    # Read only. Only the installer may unpack the locked Windows payload.
    if not tools["ffmpeg_dir"]:
        wheel = root / ".venv/Lib/site-packages/portable_ffmpeg"
        if wheel.is_dir():
            bins = list((wheel / "binaries").glob("windows-amd64-*"))
            if len(bins) > 1:
                raise ValueError("检测到多套环境内媒体工具，请用 tools.ffmpeg_dir 指定一套")
            # An incomplete installation must not silently borrow system tools.
            tools["ffmpeg_dir"] = bins[0] if bins else wheel / "binaries"
    tools["font_dir"] = tools["font_dir"] or Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    tools["blender"] = tools["blender"] or root / ".runtime/blender/blender-4.5.18-windows-x64"
    audio = cfg["audio"]
    for key, folder in (("bgm_dir", "BGM"), ("voice_dir", "音色"), ("sfx_dir", "音效库")):
        audio[key] = _path(root, audio[key]) if audio[key] else paths["assets"] / folder
    brand = cfg["branding"]
    brand["logo"] = _path(root, brand["logo"]) if brand["logo"] else None
    if brand["enabled"] and not brand["logo"]:
        raise ValueError("启用署名请填写 branding.logo")
    if brand["position"] not in ("top_right", "top_left", "bottom_left", "bottom_right"):
        raise ValueError("branding.position 需要指定四角之一")
    tags = cfg["publishing"]["hashtags"]
    if any("#" in tag or len(tag.split()) != 1 or tag.strip() != tag for tag in tags):
        raise ValueError("publishing.hashtags 请分别填写不含井号或空格的话题")
    cfg["publishing"]["hashtags"] = list(dict.fromkeys(tags))
    return cfg


CONFIG = load_config()


def describe():
    """Inspect configured files only. No network probes or output directory creation."""
    tools = CONFIG["tools"]
    folder = tools["ffmpeg_dir"]
    names = ("ffmpeg", "ffprobe")
    if folder:
        found = {name: str(folder / (name + ".exe")) if (folder / (name + ".exe")).is_file() else None
                 for name in names}
    else:
        # Older checkouts can still supply the pair without a wheel.
        found = {name: shutil.which(name) for name in names}
        if not all(found.values()) or len({Path(p).parent for p in found.values()}) != 1:
            found = {name: shutil.which(name, path=str(ROOT / ".runtime/ffmpeg/bin")) for name in names}
    paths = CONFIG["paths"]
    return dict(**CONFIG, detected=dict(
        **found, config=(ROOT / "jianji.local.toml").is_file(),
        sources=[p for p in paths["sources"] if p.is_dir()],
        external_assets=[p for p in paths["external_assets"] if p.is_dir()],
        sfx_index=(CONFIG["audio"]["sfx_dir"] / "音效索引.json").is_file(),
        voice_dir=CONFIG["audio"]["voice_dir"].is_dir(),
        logo=bool(CONFIG["branding"]["logo"] and CONFIG["branding"]["logo"].is_file()),
        blender=(tools["blender"] / "blender.exe").is_file()))


if __name__ == "__main__":
    print(json.dumps(describe(), default=str, ensure_ascii=False, indent=2))
