"""Probe a local feature and export exact, display-oriented full frames."""
from fractions import Fraction
import json
import subprocess

from PIL import Image


def inspect_body(body, ffprobe):
    if not body.is_file():
        raise FileNotFoundError(body)
    args = [ffprobe, "-v", "error", "-protocol_whitelist", "file",
            "-show_streams", "-of", "json", body]
    data = json.loads(subprocess.check_output(args))
    streams = data["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    if len(video) != 1 or video[0].get("disposition", {}).get("attached_pic"):
        raise ValueError("请提供只有一条视频流的正片，不含独立封面流")
    v = video[0]
    if v.get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
        raise ValueError("请先按实际显示尺寸转换为方形像素")
    if (v.get("color_transfer") in ("smpte2084", "arib-std-b67")
            or v.get("color_primaries") == "bt2020"
            or v.get("color_space", "").startswith("bt2020")):
        raise ValueError("请先将 HDR 或 BT.2020 视频转换为 SDR BT.709")
    rotation = next((s["rotation"] for s in v.get("side_data_list", [])
                     if "rotation" in s), v.get("tags", {}).get("rotate", 0))
    rotation = float(rotation) % 360
    if rotation % 90:
        raise ValueError("仅支持 90 度整数倍的显示旋转")
    rotation = int(rotation)
    w, h = v["width"], v["height"]
    if rotation in (90, 270):
        w, h = h, w
    rates = {Fraction(v[k]) for k in ("avg_frame_rate", "r_frame_rate")
             if v.get(k) not in (None, "N/A", "0/0", "0/1")}
    if len(rates) != 1 or min(rates) <= 0:
        raise ValueError("正片帧率未知或疑似可变帧率，请先核实并提供恒定帧率文件")
    fps = rates.pop()
    frames = int(v["nb_frames"]) if "nb_frames" in v else None
    if not frames:
        # Containers such as Matroska can omit nb_frames. Count actual frames
        # instead of estimating from a potentially longer audio track.
        count = subprocess.check_output([ffprobe, "-v", "error", "-protocol_whitelist",
            "file", "-select_streams", "v:0", "-count_frames", "-show_entries",
            "stream=nb_read_frames", "-of", "json", body])
        frames = int(json.loads(count)["streams"][0].get("nb_read_frames", 0))
    if frames < 1:
        raise ValueError("正片没有可读视频帧")
    duration = float(v.get("duration") or frames / fps)
    if duration <= 0 or abs(duration * fps - frames) > 1:
        raise ValueError("视频时长、帧数与帧率不一致，请检查正片时间戳")
    return dict(width=w, height=h, rotation=rotation, frames=frames,
                fps=f"{fps.numerator}/{fps.denominator}", duration=duration,
                audio=any(s["codec_type"] == "audio" for s in streams),
                color_space=v.get("color_space"))


def extract(body, info, ffmpeg, folder, thumb_frames=None):
    count = info["frames"]
    if thumb_frames is None:
        thumb_frames = [count * i // 8 for i in (1, 3, 5, 7)]
    if not isinstance(thumb_frames, (list, tuple)) or len(thumb_frames) != 4 or any(
            type(i) is not int or not 0 <= i < count for i in thumb_frames):
        raise ValueError(f"thumb_frames 需要 4 个从 0 到 {count-1} 的整数帧号")

    # Decode once in presentation order. Select before RGB conversion and
    # never let the output frame scheduler interpolate skipped frames.
    wanted = sorted({0, *thumb_frames})
    select = "+".join(f"eq(n,{i})" for i in wanted)
    matrix = "in_color_matrix=bt709:" if info["color_space"] == "bt709" else ""
    vf = f"select='{select}',scale={matrix}out_range=pc,format=rgb24"
    folder.mkdir()
    subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-n", "-xerror",
        "-protocol_whitelist", "file", "-i", body, "-map", "0:v:0",
        "-vf", vf, "-frames:v", str(len(wanted)), "-fps_mode", "passthrough",
        "-start_number", "0", "still%02d.png"], cwd=folder, check=True)
    files = {n: folder / f"still{i:02d}.png" for i, n in enumerate(wanted)}
    for n, path in files.items():
        if not path.is_file():
            raise ValueError(f"无法从正片解码第 {n} 帧，请核实实际帧数")
        with Image.open(path) as frame:
            if frame.size != (info["width"], info["height"]):
                raise ValueError(f"第 {n} 帧与正片显示尺寸不一致")
            frame.verify()
    return dict(first=files[0], thumbs=[files[n] for n in thumb_frames],
                thumb_frames=list(thumb_frames))
