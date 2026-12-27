"""Apply a synchronized alpha or grayscale video to a locked straight-alpha source."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from track_matte import inspect_video, layer_streams, local_file, pipe


def apply_matte(source, matte, output, *, channel, invert=False, bin_dir=None):
    if channel not in ("alpha", "luma") or type(invert) is not bool:
        raise ValueError("channel 须为 alpha 或 luma，invert 须为布尔值")
    mask = local_file(str(matte), Path.cwd())
    with layer_streams(source, output, bin_dir, rgba=True) as (src, dst, ff, probe, info):
        w, h, rate, count = inspect_video(probe, mask)
        if (w, h, str(rate), count) != (info["width"], info["height"], info["fps"], info["frames"]):
            raise ValueError("遮罩与画面必须同尺寸、同帧率、同帧数")
        cmd = [*ff, "-protocol_whitelist", "file", "-i", str(mask), "-map", "0:v:0", "-an"]
        if channel == "alpha":
            # Auto conversion to RGBA could invent an opaque channel on a plain RGB input.
            cmd.extend(["-noauto_conversion_filters", "-vf", "alphaextract"])
        cmd.extend(["-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"])
        rgba = np.empty((h*w, 4), dtype=np.uint8)
        with pipe(cmd) as masks:
            for i in range(count):
                raw = src.read(h*w*4)
                if len(raw) != h*w*4:
                    raise ValueError(f"第 {i} 帧原画解码不完整")
                rgba[:] = np.frombuffer(raw, np.uint8).reshape(h*w, 4)
                samples = np.frombuffer(masks.read(h*w), np.uint8)
                if samples.size != h*w:
                    raise ValueError(f"第 {i} 帧遮罩解码不完整，请核对 {channel} 通道及位深")
                if invert:
                    samples = 255 - samples
                weighted = np.multiply(samples, rgba[:, 3], dtype=np.uint16)
                rgba[:, 3] = (weighted + 127) // 255
                dst.write(rgba)
            if masks.read(1):
                raise ValueError("遮罩解码超出预期帧数")
    return dict(info, channel=channel, invert=invert)


def main():
    cli = argparse.ArgumentParser(description="用同帧动态遮罩裁切原画，输出无声透明 MOV")
    cli.add_argument("source", type=Path, help="锁画视频或带直通 Alpha 的原画")
    cli.add_argument("matte", type=Path, help="与原画逐帧对齐的透明或灰度视频")
    cli.add_argument("output", type=Path, help="未占用的 MOV 文件名")
    cli.add_argument("--channel", choices=("alpha", "luma"), required=True, help="取透明度或灰度值")
    cli.add_argument("--invert", action="store_true", help="仅反相遮罩")
    cli.add_argument("--bin-dir", type=Path, help="含 FFmpeg 与 FFprobe 的目录")
    args = cli.parse_args()
    try:
        print(json.dumps(apply_matte(**vars(args)), ensure_ascii=False))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
