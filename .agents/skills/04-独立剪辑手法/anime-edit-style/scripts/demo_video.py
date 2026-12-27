"""Stream the actual technique's RGB frames to a local demo and return a manifest row."""
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
from jianji_config import CONFIG

sys.path[:0] = [str(skill_dir(s) / "scripts") for s in
                ("anime-storyboard-edit", "anime-asset-library")]
from roughcut import encoder, local_file, tool
from sample_archive import KEY, _points, _text

ROOT = CONFIG["paths"]["projects"] / "技能验证"


def render_demo(folder, bin_dir, key, title, description, render, count, fps, points, *, audio=None):
    """points contains (point_id, technique_id, first_frame, exclusive_end, note)."""
    folder = Path(folder).absolute()
    rate = Fraction(str(fps))
    if (type(count) is not int or count < 2 or rate <= 0 or not KEY.fullmatch(key)
            or not _text(title) or not _text(description)
            or not folder.is_relative_to(ROOT) or folder.resolve() != folder):
        raise ValueError("检查技能验证子目录、样片 ID、说明、帧数和帧率")
    target = folder / f"{key}.mp4"
    report = folder / "核验" / f"{key}.json"
    if any(p.exists() or p.resolve() != p for p in (target, report)):
        raise FileExistsError("请使用未占用的本地样片和审片路径")
    duration = count / rate
    cues = []
    for pid, technique, start, stop, note in points:
        if not (type(start) is type(stop) is int and 0 <= start < stop <= count):
            raise ValueError("看点使用局部整数帧，含起不含止")
        cues.append(dict(id=pid, technique=technique, note=note,
                         start_us=round(start * 1_000_000 / rate),
                         end_us=round(stop * 1_000_000 / rate)))
    _points(cues, round(duration * 1_000_000))
    ff = tool("ffmpeg", bin_dir)
    first = render(0)
    w, h = first.size
    if first.mode != "RGB" or min(w, h) < 2 or w % 2 or h % 2:
        raise ValueError("需偶数宽高的 RGB 帧")
    cmd = [ff, "-v", "error", "-nostdin", "-xerror", "-n", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-framerate", str(rate), "-i", "pipe:0"]
    if audio is not None:
        wav = local_file(str(audio), Path.cwd())
        cmd += ["-protocol_whitelist", "file", "-i", wav, "-map", "0:v:0", "-map", "1:a:0",
                "-af", f"atrim=duration={float(duration):.9f},asetpts=PTS-STARTPTS",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    cmd += ["-map_metadata", "-1", "-map_chapters", "-1", "-vf",
            "scale=out_color_matrix=bt709,format=yuv420p", "-colorspace", "bt709",
            "-color_primaries", "bt709", "-color_trc", "bt709", *encoder(ff),
            "-bf", "0", "-g", str(max(1, round(rate))), "-movflags", "+faststart", target]
    report.parent.mkdir(parents=True, exist_ok=True)
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for i in range(count):
            frame = first if i == 0 else render(i)
            if frame.mode != "RGB" or frame.size != (w, h):
                raise ValueError(f"第 {i} 帧格式或画幅改变")
            if proc.stdin.write(frame.tobytes()) != w*h*3:
                raise OSError(f"第 {i} 帧写入不完整")
    if proc.returncode:
        raise subprocess.CalledProcessError(proc.returncode, cmd)
    review = skill_dir("anime-edit-review") / "scripts/review.py"
    command = [sys.executable, "-I", "-B", "-X", "utf8", review, target, "--bin-dir", bin_dir,
               "--duration", str(float(duration)), "--fps", str(rate), "--size", f"{w}x{h}"]
    if audio is None:
        command.append("--allow-silent")
    result = subprocess.run(command, stdout=subprocess.PIPE)
    data = json.loads(result.stdout)
    with target.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    data["sha256"] = digest
    with report.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    result.check_returncode()
    if (not data["ok"] or not data["decode_check"]["ok"]
            or data["decode_check"]["software"]["frames"] != count):
        raise ValueError(f"检查样片审片记录 {report}")
    return dict(id=key, title=title, description=description, video=target.relative_to(ROOT).as_posix(),
                kind="合成演示", sha256=digest, sources=[], points=cues)
