"""Publish verified clip rows and the offline action gallery together."""
import argparse
import base64
from collections import Counter
import csv
from hashlib import sha256
from html import escape
import io
import json
import math
import os
from pathlib import Path
import re
from string import Template
import subprocess
import sys
import tempfile
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from jianji_config import CONFIG, ROOT

SKILL = Path(__file__).resolve().parents[1]
LIBRARY = CONFIG["paths"]["assets"]
LOCAL_BIN = CONFIG["tools"]["ffmpeg_dir"] or ROOT / ".runtime/ffmpeg/bin"
INDEX = "角色动作索引.csv"
CATALOG = "角色动作片段.csv"
PAGE = "角色动作速览.html"


def read_rows(data, label):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""))
    rows = {}
    for row in reader:
        key = row["编号"]
        if not re.fullmatch(r"A[0-9]+", key or "") or key in rows or None in row or None in row.values():
            raise ValueError(f"{label} 第 {reader.line_num} 行编号重复或格式错误 {key}")
        rows[key] = row
    return reader.fieldnames, rows


def local_file(root, name):
    p = Path(name)
    if p.anchor or ".." in p.parts or ":" in name or "\\" in name:
        raise ValueError(f"请使用素材目录下的相对路径 {name}")
    f = root / p
    if f.resolve() != f or not f.is_file() or not f.stat().st_size:
        raise ValueError(f"文件缺失、为空或指向其他位置 {name}")
    return f


def thumbnail(ffmpeg, video, frame):
    # Decode from the start so a fractional first timestamp cannot shift the chosen frame.
    vf = rf"select=eq(n\,{frame}),format=yuv420p,scale=224:126:flags=area,format=rgb24"
    result = subprocess.run([
        ffmpeg, "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
        "-threads", "4", "-i", video, "-map", "0:V:0", "-vf", vf, "-frames:v", "1",
        "-c:v", "png", "-threads:v", "1", "-f", "image2pipe", "pipe:1"
    ], capture_output=True, timeout=120)
    if result.returncode or result.stderr.strip() or not result.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"{video.name} 第 {frame} 帧取图失败 {result.stderr.decode('utf-8', 'replace')[-400:]}")
    return base64.b64encode(result.stdout).decode("ascii")


def card(row, origin, image, key):
    def link(path, title):
        return f'<a href="{quote(path)}" target="_blank" rel="noopener">{title}</a>'

    ident = row["编号"]
    title = escape(row["作品"])
    role, action = escape(row["角色"]), escape(row["动作"])
    search = escape(" ".join(row[k] for k in ("编号", "作品", "集数", "角色", "动作", "同镜角色", "同镜动作", "编码", "分辨率")))
    width, height = map(int, row["分辨率"].split("×"))
    if min(width, height) < 1:
        raise ValueError(f"{ident} 分辨率异常")
    shape = f'class="shot wide" style="--ratio:{width}/{height}"' if width * 9 != height * 16 else 'class="shot"'
    badge = "4K" if width == 3840 else f"{height}p"
    if "HDR" in row["编码"]:
        badge = f'{"HDR Vivid" if "Vivid" in row["编码"] else "HDR"} · {float(row["帧率"]):g} fps'
    fields = [
        f'<article id="{ident}" data-title="{title}" data-search="{search}">',
        f'<a {shape} href="{quote(row["视频"])}" target="_blank" rel="noopener" title="{escape(origin["动作过程与方向"])}">',
        f'<img loading="lazy" alt="{role} {action.replace("|","、")}" data-key="{key}" src="data:image/png;base64,{image}">',
        f'<em>{badge}</em><time>{float(row["时长秒"]):.2f} s</time></a>',
        f'<div class="line"><code>{ident}</code>{title} · {escape(row["集数"])}</div>',
        f'<h2>{role}</h2><div class="action">{action.replace("|"," / ")}',
    ]
    if row["同镜角色"]:
        fields.append(f'<span class="other">同镜　{escape(row["同镜角色"])}　{escape(row["同镜动作"].replace("|"," / "))}</span>')
    if row["净尾版"]:
        fields.append('<br><span class="alt">' + link(row["净尾版"], "净尾版 ↗") + '</span>')
    fields.append(f'</div><footer><span>片内落点 {float(row["片内落点秒"]):.3f} s</span>')
    if row["外挂字幕"]:
        fields.append(link(row["外挂字幕"], "字幕"))
    fields.append(link(Path(row["视频"]).parent.as_posix() + "/", "目录"))
    fields.append(link(row["视频"], "MP4 ↗") + "</footer></article>")
    return "".join(fields)


def render(root, rows, origins, ffmpeg, previous, refresh):
    # Only reuse encoded image data, never HTML markup from the previous output.
    cache = dict(re.findall(r'data-key="([0-9a-f]{64})" src="data:image/png;base64,([A-Za-z0-9+/=]+)"', previous))
    cards, counts, generated = [], Counter(), 0
    for ident, row in rows.items():
        origin = origins.get(ident)
        if not origin or any(row[k] != origin[k] for k in ("作品", "集数", "角色", "动作", "同镜角色", "同镜动作", "显示PTS", "时间基", "原片路径", "原片入秒", "原片出秒不含", "落点秒")):
            raise ValueError(f"{ident} 片段清单和原片索引不一致")
        video = local_file(root, row["视频"])
        receipt = local_file(root, row["素材索引"])
        meta = json.loads(receipt.read_text(encoding="utf-8-sig"))
        if (Path(meta["file"]) != video or Path(meta["source"]) != Path(row["原片路径"])
                or meta["start"] != float(row["原片入秒"]) or meta["end"] != float(row["原片出秒不含"])):
            raise ValueError(f"{ident} 视频或来源区间与素材索引不符")
        for field in ("外挂字幕", "净尾版"):
            if row[field]:
                local_file(root, row[field])
        frame, duration = int(row["片内帧号从0起"]), float(row["时长秒"])
        if not (0 <= frame < int(row["帧数"]) and math.isfinite(duration) and 0 <= float(row["片内落点秒"]) < duration):
            raise ValueError(f"{ident} 片内落点越界")
        stat = video.stat()
        key = sha256(f'{row["视频"]}\0{stat.st_size}\0{stat.st_mtime_ns}\0{frame}'.encode()).hexdigest()
        if ident in refresh or key not in cache:
            cache[key] = thumbnail(ffmpeg, video, frame)
            generated += 1
        cards.append(card(row, origin, cache[key], key))
        counts[row["作品"]] += 1
    options = "\n".join(f'<option value="{escape(t)}">{escape(t)} · {n}</option>' for t, n in counts.items())
    template = Template((SKILL / "assets/gallery.html").read_text(encoding="utf-8"))
    html = template.substitute(works=len(counts), total=len(rows), options=options, cards="\n".join(cards))
    if re.findall(r'<article id="([^"]+)"', html) != list(rows) or html.count('src="data:image/png;base64,') != len(rows):
        raise ValueError("速览编号或缩略图数量异常")
    return html, generated


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
    os.replace(temp.name, path)


def publish(root, ffmpeg, merge=None, expect=()):
    root = root.resolve(strict=True)
    catalog, page = root / CATALOG, root / PAGE
    if page.resolve() != page:
        raise ValueError("速览页面不能是链接")
    before = local_file(root, CATALOG).read_bytes()
    fields, rows = read_rows(before, CATALOG)
    source = local_file(root, INDEX).read_bytes()
    _, origins = read_rows(source, INDEX)
    updated, incoming = before, {}
    if merge:
        names, incoming = read_rows(merge.read_bytes(), merge.name)
        if names != fields or not incoming:
            raise ValueError(f"请使用 {CATALOG} 的完整表头和本批已验收行")
        rows.update(incoming)
        buf = io.StringIO(newline="")
        writer = csv.DictWriter(buf, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows.values())
        updated = buf.getvalue().encode("utf-8-sig")
    missing = set(expect) - rows.keys()
    if not rows or missing:
        raise ValueError(f"片段清单为空或缺少本批编号 {sorted(missing)}")
    previous = page.read_bytes() if page.exists() else b""
    html, generated = render(root, rows, origins, ffmpeg, previous.decode("utf-8-sig"), incoming)
    output = html.encode("utf-8")
    if (catalog.read_bytes() != before or (root / INDEX).read_bytes() != source
            or (page.read_bytes() if page.exists() else b"") != previous):
        raise ValueError("生成期间清单或速览有其他写入，请合并后重试")
    if before != updated:
        replace(catalog, updated)
    try:
        if previous != output:
            replace(page, output)
    except OSError:
        if before != updated:
            replace(catalog, before)
        raise
    if page.read_bytes() != output or catalog.read_bytes() != updated:
        raise ValueError("速览或片段清单回读不符")
    return dict(page=str(page), total=len(rows), merged=list(incoming), thumbnails=generated)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, default=LIBRARY)
    parser.add_argument("--bin-dir", type=Path, default=CONFIG["tools"]["ffmpeg_dir"] or
                        (LOCAL_BIN if LOCAL_BIN.is_dir() else None))
    parser.add_argument("--merge", type=Path, help="本批已验收行，沿用角色动作片段.csv 表头")
    parser.add_argument("--expect", nargs="+", default=[], help="必须出现在速览中的动作编号")
    args = parser.parse_args()
    ffmpeg = args.bin_dir / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg") if args.bin_dir else "ffmpeg"
    try:
        result = publish(args.library, ffmpeg, args.merge, args.expect)
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, KeyError, csv.Error, subprocess.TimeoutExpired) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
