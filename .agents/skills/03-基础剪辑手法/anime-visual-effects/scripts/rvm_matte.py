"""Run verified RVM MobileNetV3 FP32 locally on one continuous locked shot."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import onnxruntime as ort

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import PROJECT

HERE = Path(__file__).resolve().parent
MODEL = PROJECT / ".runtime/rvm/rvm_mobilenetv3_fp32.onnx"
DIGEST = "88d4531297118f595bf2fd60f6f566aec2e559393802d1f436c380f0cbbd2828"


class Rvm:
    """One state per shot. Frame zero starts a fresh recurrent sequence."""

    def __init__(self, ratio=None):
        if ratio is not None and (type(ratio) not in (float, int) or not 0 < ratio <= 1):
            raise ValueError("ratio 须在 (0,1] 内")
        if not MODEL.is_file() or MODEL.stat().st_size != 14975696:
            raise ValueError(f"需要官方 RVM MobileNetV3 FP32 权重，请核对 {MODEL}")
        data = MODEL.read_bytes()
        if hashlib.sha256(data).hexdigest() != DIGEST:
            raise ValueError("本地 RVM 权重校验失败")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        self.session = ort.InferenceSession(data, opts, providers=["CPUExecutionProvider"])
        self.ratio = ratio
        self.next_index = 0

    def __call__(self, index, rgb):
        if index == 0:
            self.shape = rgb.shape
            self.state = [np.zeros((1, 1, 1, 1), np.float32) for _ in range(4)]
            self.scale = self.ratio or min(1, 768 / max(rgb.shape[:2]))
        elif index != self.next_index or rgb.shape != self.shape:
            raise ValueError("请按原尺寸从 0 帧连续处理，切镜后重置")
        src = np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], dtype=np.float32)
        src /= 255
        inputs = {f"r{i}i": v for i, v in enumerate(self.state, 1)}
        inputs.update(src=src, downsample_ratio=np.array([self.scale], np.float32))
        alpha, *self.state = self.session.run(["pha", "r1o", "r2o", "r3o", "r4o"], inputs)
        if not np.isfinite(alpha).all() or alpha.shape != (1, 1, *rgb.shape[:2]):
            raise ValueError(f"第 {index} 帧 Alpha 无效")
        self.next_index = index + 1
        return np.rint(np.clip(alpha[0, 0], 0, 1) * 255).astype(np.uint8)


def main():
    sys.path.insert(0, str(HERE))
    from track_matte import render
    import cv2
    cli = argparse.ArgumentParser(description="单个连续镜头自动人像抠像，保留原片 RGB 和帧时序")
    cli.add_argument("source", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--ratio", type=float, help="内部降采样比例，默认按长边 768 像素")
    cli.add_argument("--bin-dir", type=Path)
    args = cli.parse_args()
    try:
        model = Rvm(args.ratio)
        result = render(args.source, args.output, model, args.bin_dir)
        print(json.dumps(dict(result, model=MODEL.name, ratio=model.scale), ensure_ascii=False))
    except (OSError, ValueError, subprocess.SubprocessError, cv2.error) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
