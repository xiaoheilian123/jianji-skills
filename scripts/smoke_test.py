"""Exercise the shipped timeline, render and decoder using only synthetic media."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".agents/skills"))
from jianji_config import describe
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-storyboard-edit") / "scripts"))
from roughcut import encoder
sys.path.insert(0, str(skill_dir("anime-edit-polish") / "scripts"))
from check_decode import HW

WORKFLOW = skill_dir("anime-edit-director") / "scripts/workflow.py"
SIZE = "1280x720"
FRAMES = 120


def verify_review(report, code):
    """Keep the original review outcome. Unsupported hardware is a separate, pending check."""
    decode = report["decode_check"]
    checks = decode["checks"]
    if (report["scope"] != "technical" or report["decoded"] is not True
            or report["video"] != "h264" or report["audio"] != "aac"
            or report["size"] != SIZE or report["fps"] != 30
            or not 3.999 <= report["duration"] <= 4.001
            or not -60 < report.get("peak_dbfs", -100) < 0
            or decode["software"] != {"dimensions": SIZE, "frames": FRAMES}
            or set(checks) != set(HW)):
        raise ValueError("成片格式、音轨电平、软解帧数或解码检查项不符合预期")
    pending = []
    for name, check in checks.items():
        if check["status"] == "unsupported" and check.get("error"):
            pending.append(name)
        elif (check["status"] != "match" or check["dimensions"] != SIZE
              or check["frames"] != FRAMES or check["different_frames"] != 0 or check["ranges"]):
            raise ValueError(f"{name} 解码失败或帧不一致，请查看 review.json")
    expected = [f"{name}: unsupported. See decode_check.checks.{name}" for name in pending]
    complete = not pending
    if (code != int(bool(pending)) or report["ok"] is not complete
            or decode["ok"] is not complete or report["errors"] != expected):
        raise ValueError(f"技术复核异常，退出码 {code}，错误 {report['errors']}")
    return pending


def verify_wipe(pixels):
    # Three RGB thumbnails, decoded into memory at 0.5, 2 and 3.5 seconds.
    if len(pixels) != 3 * 8 * 4 * 3:
        raise ValueError("不能读取转场检查帧")
    for i, red in enumerate(((False, False), (False, True), (True, True))):
        for x, expect_red in zip((1, 6), red):
            pos = (i * 32 + 2 * 8 + x) * 3
            r, g, b = pixels[pos:pos + 3]
            if g > 80 or (r - b if expect_red else b - r) < 140:
                raise ValueError(f"第 {(15, 60, 105)[i]} 帧的颜色或擦入方向不符合预期")


def trial(folder, ffmpeg):
    source, plan, video = (folder / name for name in ("input.mp4", "first-cut.json", "preview.mp4"))
    command = [sys.executable, "-I", "-B", "-X", "utf8", WORKFLOW]
    # Do not consume local edits to an example plan or resolve user media during install.
    spec = {"width": 1280, "height": 720, "fps": 30, "clips": [
        {"source": source.name, "start": 0, "end": 2.2,
         "transition_out": {"type": "wipe_left", "duration": 0.4}},
        {"source": source.name, "start": 3, "end": 5.2},
    ]}
    plan.write_text(json.dumps(spec, indent=2), encoding="utf-8")
    ff = [ffmpeg, "-nostdin", "-n", "-v", "error", "-xerror"]
    colors = ("color=blue:s=640x360:r=30:d=3[b];color=red:s=640x360:r=30:d=3[r];"
              "[b][r]concat=n=2:v=1:a=0")
    subprocess.run([*ff, "-f", "lavfi", "-i", colors, "-f", "lavfi", "-i",
                    "sine=frequency=440:sample_rate=48000:duration=6", *encoder(ffmpeg),
                    "-pix_fmt", "yuv420p", "-c:a", "aac", source], cwd=folder, check=True)
    check = json.loads(subprocess.check_output([*command, "edit", plan, "--check", "--clip-frames"], cwd=folder))
    if check["frames"] != FRAMES or check["clip_frames"] != [[0, 66], [54, 120]]:
        raise ValueError(f"分镜帧界异常 {check}")
    subprocess.run([*command, "edit", plan, video], cwd=folder, check=True, stdout=subprocess.DEVNULL)
    review = subprocess.run([*command, "review", video, "--duration", "4", "--fps", "30", "--size", SIZE],
                            cwd=folder, stdout=subprocess.PIPE)
    (folder / "review.json").write_bytes(review.stdout)
    report = json.loads(review.stdout)
    pending = verify_review(report, review.returncode)
    with video.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != report["film_sha256"]:
            raise ValueError("复核后文件发生变化")
    pixels = subprocess.check_output([*ff, "-i", video, "-vf",
                                      r"select=eq(n\,15)+eq(n\,60)+eq(n\,105),scale=8:4",
                                      "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"],
                                     cwd=folder)
    verify_wipe(pixels)
    result = {"preview": video.name, "review_exit_code": review.returncode, "pending_hardware": pending,
              "frames": FRAMES, "clip_frames": check["clip_frames"], "wipe_left": True}
    (folder / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"基础试剪通过 · 4 秒 · {SIZE} · 30 fps · {FRAMES} 帧 · H.264/AAC · 向左擦入\n预览 {video}")
    if pending:
        print("硬件解码未验证（当前环境不支持） " + ", ".join(pending) + "，详见 review.json")
    else:
        print("软件与全部硬件解码逐帧一致。")


def main():
    settings = describe()
    ffmpeg = settings["detected"]["ffmpeg"]
    if not ffmpeg or not settings["detected"]["ffprobe"]:
        raise ValueError("未找到 FFmpeg 或 FFprobe")
    base = settings["paths"]["temp"]
    if base.resolve() != base or base.is_junction() or base.is_symlink():
        raise ValueError(f"试剪目录不能是重定向路径 {base}")
    base.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=base, prefix="install-check-"))
    for key in ("TEMP", "TMP", "TMPDIR"):
        os.environ[key] = str(folder)
    print(f"正在自动试剪，检查目录 {folder}", flush=True)
    trial(folder, ffmpeg)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"试剪未通过，请检查上方目录的文件和错误信息。{exc}")
