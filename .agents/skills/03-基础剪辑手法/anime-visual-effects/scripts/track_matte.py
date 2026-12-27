"""Propagate hand-drawn subject mattes over a locked CFR shot and emit a straight-alpha layer."""
import argparse
from contextlib import contextmanager
from fractions import Fraction
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(name) / "scripts") for name in
                ("anime-edit-director", "anime-storyboard-edit")]
from workflow import LOCAL_BIN
from roughcut import local_file, run, tool
from visual_edit import pipe


def inspect_video(probe, source, *, layer=False):
    """Check display frames, not just the container's declared average rate."""
    fields = ("stream=width,height,time_base,avg_frame_rate,nb_frames,codec_name,pix_fmt,"
              "sample_aspect_ratio:stream_side_data=rotation:frame=pts,width,height,duration,pkt_duration")
    info = json.loads(run([probe, "-v", "error", "-protocol_whitelist", "file", "-select_streams",
                           "v:0", "-show_frames", "-show_entries", fields, "-of", "json", str(source)]))
    frames = info.get("frames", [])
    if not info.get("streams") or not frames:
        raise ValueError(f"没有可用的视频帧 {source}")
    video = info["streams"][0]
    if (any(side.get("rotation") for side in video.get("side_data_list", [])) or
            video.get("sample_aspect_ratio", "1:1") not in {"1:1", "0:1", "N/A"}):
        raise ValueError("请先锁画为正向、方形像素的视频")
    try:
        rate = Fraction(video["avg_frame_rate"])
        tick = Fraction(video["time_base"])
        step = 1 / (rate*tick)
        origin = frames[0]["pts"]
    except (KeyError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("无法确定视频帧率或首帧时间") from exc

    w, h = video["width"], video["height"]
    if (rate <= 0 or tick <= 0 or step < 1 or
            int(video.get("nb_frames", len(frames))) != len(frames)):
        raise ValueError("视频帧数或时基异常，请先导出恒定帧率版本")
    for i, frame in enumerate(frames):
        if (frame["width"], frame["height"]) != (w, h):
            raise ValueError(f"第 {i} 帧画幅发生变化")
        length = frame.get("duration", frame.get("pkt_duration", step))
        if ("pts" not in frame or (i and frame["pts"] <= frames[i-1]["pts"]) or
                abs(frame["pts"] - origin - i*step) >= 1 or abs(length-step) >= 1):
            raise ValueError(f"第 {i} 帧时间不连续，请先导出恒定帧率版本")

    if layer and (video["codec_name"] != "qtrle" or video["pix_fmt"] != "argb" or origin):
        raise ValueError("输出需要从零开始的 QTRLE ARGB 透明层")
    return w, h, rate, len(frames)


@contextmanager
def layer_streams(source, output, bin_dir=None, *, rgba=False):
    """Publish only after all decoders and the shared straight-alpha writer succeed."""
    path = local_file(str(source), Path.cwd())
    target = Path(output).absolute()
    if (target.suffix.lower() != ".mov" or not target.parent.is_dir() or os.path.lexists(target)
            or target.is_reserved() or target.as_posix().startswith("//")
            or ":" in str(target)[len(target.drive):]):
        raise ValueError("输出须为已有本地目录内未占用的 MOV 文件")
    if bin_dir is None and not all(shutil.which(n) for n in ("ffmpeg", "ffprobe")):
        bin_dir = LOCAL_BIN
    probe = tool("ffprobe", bin_dir)
    spec = inspect_video(probe, path)
    w, h, rate, count = spec
    info = dict(output=target.as_posix(), width=w, height=h, fps=str(rate), frames=count)
    ff = [tool("ffmpeg", bin_dir), "-nostdin", "-v", "error", "-xerror", "-n"]
    decode = [*ff, "-protocol_whitelist", "file", "-i", str(path), "-map", "0:v:0", "-an",
              "-fps_mode", "passthrough", "-pix_fmt", "rgba" if rgba else "rgb24",
              "-f", "rawvideo", "pipe:1"]
    # Keep failed runs private. Publishing by hard link also refuses a racing writer.
    with tempfile.TemporaryDirectory(dir=target.parent) as directory:
        tmp = Path(directory) / "matte.mov"
        encode = [*ff, "-f", "rawvideo", "-pixel_format", "rgba", "-video_size", f"{w}x{h}",
                  "-framerate", str(rate), "-i", "pipe:0", "-an", "-c:v", "qtrle",
                  "-pix_fmt", "argb", str(tmp)]
        with pipe(decode) as src, pipe(encode, writing=True) as dst:
            yield src, dst, ff, probe, info
            if src.read(1):
                raise ValueError("解码超出原片帧数")
        if inspect_video(probe, tmp, layer=True) != spec:
            raise ValueError("输出画幅、帧率或帧数与锁画视频不符")
        os.link(tmp, target)


def render(source, output, predict, bin_dir=None, *, last_keyframe=0):
    """predict(zero_based_frame, uint8 RGB) returns a full-frame uint8 alpha plane."""
    with layer_streams(source, output, bin_dir) as (src, dst, _, _, info):
        w, h, count = info["width"], info["height"], info["frames"]
        if last_keyframe >= count:
            raise ValueError(f"校正帧 {last_keyframe} 越界，末帧为 {count-1}")
        rgba = np.empty((h, w, 4), dtype=np.uint8)
        for i in range(count):
            raw = src.read(w*h*3)
            if len(raw) != w*h*3:
                raise ValueError(f"第 {i} 帧解码不完整")
            rgb = np.frombuffer(raw, np.uint8).reshape(h, w, 3)
            alpha = predict(i, rgb)
            if (not isinstance(alpha, np.ndarray) or alpha.shape != (h, w)
                    or alpha.dtype != np.uint8 or alpha.max() == alpha.min()):
                raise ValueError(f"第 {i} 帧需要同尺寸、能区分主体和背景的 8 位遮罩")
            rgba[:, :, :3] = rgb
            rgba[:, :, 3] = alpha
            dst.write(rgba)
    return info


def read_mask(path, size):
    with Image.open(path, formats=["PNG"]) as image:
        if (image.size != size or image.mode not in ("L", "RGBA") or image.is_animated
                or "transparency" in image.info or image.getexif().get(274, 1) != 1):
            raise ValueError(f"需要同尺寸正向单帧灰度或 RGBA PNG，核对 {path.name}")
        return np.asarray(image.getchannel("A") if image.mode == "RGBA" else image)


class Tracker:
    """Accumulate inverse flow to sample a clean keyframe alpha only once per frame."""

    def __init__(self, keys):
        import cv2

        self.keys = keys
        self.forward = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.reverse = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
        self.forward.setFinestScale(0)
        self.reverse.setFinestScale(0)

    def __call__(self, i, rgb):
        import cv2

        h, w = rgb.shape[:2]
        if i == 0:
            scale = min(1, 960 / max(w, h))
            self.size = sw, sh = round(w*scale), round(h*scale)
            if min(sw, sh) < 16:
                raise ValueError("光流跟踪需要足够大的画幅")
            self.xy = np.indices((sh, sw), dtype=np.float32)[::-1].transpose(1, 2, 0).copy()
            self.pixels = np.indices((h, w), dtype=np.float32)[::-1].transpose(1, 2, 0).copy()

        current = cv2.cvtColor(cv2.resize(rgb, self.size, interpolation=cv2.INTER_AREA),
                               cv2.COLOR_RGB2GRAY)
        if i in self.keys:
            self.anchor = read_mask(self.keys[i], (w, h))
            self.delta = np.zeros_like(self.xy)
            self.start_area = self.area = self.anchor.sum(dtype=float)
            alpha = self.anchor
        else:
            back = self.reverse.calc(current, self.previous, None)
            forth = self.forward.calc(self.previous, current, None)
            prev_xy = self.xy + back
            self.delta = back + cv2.remap(self.delta, prev_xy, None, cv2.INTER_LINEAR,
                                          borderMode=cv2.BORDER_REPLICATE)
            displacement = cv2.resize(self.delta, (w, h), interpolation=cv2.INTER_LINEAR)
            displacement *= (w / self.size[0], h / self.size[1])
            alpha = cv2.remap(self.anchor, self.pixels + displacement, None, cv2.INTER_LINEAR)

            # Catch abrupt cuts, missing subjects and implausible growth or shrinkage.
            residual = back + cv2.remap(forth, prev_xy, None, cv2.INTER_LINEAR)
            error = cv2.absdiff(current, cv2.remap(self.previous, prev_xy, None, cv2.INTER_LINEAR))
            region = cv2.resize(alpha, self.size, interpolation=cv2.INTER_AREA) >= 64
            stable = (np.sum(residual**2, axis=2) <= 3**2) & (error <= 48)
            area = alpha.sum(dtype=float)
            if (not region.any() or stable[region].mean() < .55 or
                    not .5*self.area <= area <= 2*self.area or
                    not .3*self.start_area <= area <= 3*self.start_area):
                raise ValueError(f"第 {i} 帧疑似跟踪丢失，请检查当前及前几帧并补校正遮罩")
            self.area = area
        self.previous = current
        return alpha


def track(plan, output, bin_dir=None):
    path = local_file(str(plan), Path.cwd())
    spec = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(spec, dict) or spec.keys() != {"source", "keyframes"}:
        raise ValueError("计划需要 source 和 keyframes")
    source = local_file(spec["source"], path.parent)
    if not isinstance(spec["keyframes"], list) or not spec["keyframes"]:
        raise ValueError("keyframes 需要非空数组")
    keys = {}
    previous = -1
    for key in spec["keyframes"]:
        if not isinstance(key, dict) or key.keys() != {"frame", "mask"}:
            raise ValueError("每个关键帧需要 frame 和 mask")
        i = key["frame"]
        if type(i) is not int or i <= previous or (not keys and i != 0):
            raise ValueError("frame 须从 0 开始并按严格递增的整数帧号填写")
        keys[i] = local_file(key["mask"], path.parent)
        previous = i
    return render(source, output, Tracker(keys), bin_dir, last_keyframe=previous)


def main():
    import cv2

    cli = argparse.ArgumentParser(description="按首帧及可选校正遮罩跟踪人物，输出无声原位透明层")
    cli.add_argument("plan", help="含 source 和 keyframes 的本地 JSON 计划")
    cli.add_argument("output", type=Path, help="未占用的 MOV 文件名")
    cli.add_argument("--bin-dir", type=Path, help="含 FFmpeg 与 FFprobe 的目录")
    args = cli.parse_args()
    try:
        print(json.dumps(track(args.plan, args.output, args.bin_dir), ensure_ascii=False))
    except (OSError, ValueError, cv2.error, subprocess.SubprocessError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
