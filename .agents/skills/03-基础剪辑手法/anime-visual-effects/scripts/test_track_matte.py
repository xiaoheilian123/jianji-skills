"""Optical-flow matte tests on a deforming, textured target and a hard cut."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from track_matte import LOCAL_BIN, render, tool, track

BIN = None if all(shutil.which(t) for t in ("ffmpeg", "ffprobe")) else LOCAL_BIN
FF = [tool("ffmpeg", BIN), "-nostdin", "-v", "error", "-xerror", "-n"]
W, H = 192, 112


def moving_subject():
    # A textured subject with a swaying lower half. At frame 7 the source cuts.
    y, x = np.indices((H, W))
    texture = np.random.default_rng(42).integers(110, 256, (H, W, 3), dtype=np.uint8)
    for i in range(14):
        t = i % 7
        dx = 2*t + (80 if i >= 7 else 0) + (np.maximum(0, y-54) * t // 24)
        u, v = x-dx, y-t
        visible = ((u-38)**2 + (v-29)**2 < 15**2) | ((v > 38) & (v < 87) & (abs(u-38) <= 20))
        rgb = np.full((H, W, 3), [12, 26, 33], np.uint8)
        rgb[visible] = texture[v[visible], u[visible]]
        yield rgb, visible.astype(np.uint8)*255


class TrackingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name) / "素材"
        cls.folder.mkdir()
        cls.frames, cls.masks = map(np.stack, zip(*moving_subject()))
        cls.video = cls.folder / "原片.mov"
        cls.command = [*FF, "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                       "-framerate", "30000/1001", "-i", "pipe:0", "-an", "-c:v", "qtrle"]
        subprocess.run([*cls.command, cls.video], input=cls.frames.tobytes(), check=True, timeout=30)
        Image.fromarray(cls.masks[0]).save(cls.folder / "起点.png")
        correction = Image.new("RGBA", (W, H), "red")
        correction.putalpha(Image.fromarray(cls.masks[7]))
        correction.save(cls.folder / "修正.png")

    def plan(self, keys):
        path = self.folder / "计划.json"
        spec = dict(source=self.video.name, keyframes=[dict(frame=n, mask=m) for n, m in keys])
        path.write_text(json.dumps(spec), encoding="utf-8")
        return path

    def test_motion_correction_and_original_pixels(self):
        plan = self.plan([(0, "起点.png"), (7, "修正.png")])
        out = self.folder / "前景.mov"
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", HERE / "track_matte.py",
                               plan, out], check=True, stdout=subprocess.PIPE, timeout=60)
        info = json.loads(proc.stdout)
        self.assertEqual((info["fps"], info["frames"], info["width"], info["height"]),
                         ("30000/1001", 14, W, H))
        raw = subprocess.check_output([*FF, "-i", out, "-pix_fmt", "rgba", "-f", "rawvideo", "pipe:1"])
        result = np.frombuffer(raw, np.uint8).reshape(14, H, W, 4)
        np.testing.assert_array_equal(result[:, :, :, :3], self.frames)
        for i in (0, 7):
            np.testing.assert_array_equal(result[i, :, :, 3], self.masks[i])
        for i, (alpha, reference) in enumerate(zip(result[:, :, :, 3], self.masks)):
            visible, expected = alpha >= 128, reference >= 128
            iou = (visible & expected).sum() / (visible | expected).sum()
            self.assertGreater(iou, .90, f"frame {i}")

    def test_cut_requires_correction_and_does_not_publish(self):
        out = self.folder / "丢失.mov"
        with self.assertRaisesRegex(ValueError, "第 7 帧"):
            track(self.plan([(0, "起点.png")]), out)
        self.assertFalse(out.exists())

    def test_bad_keyframes(self):
        for times in ([], [1], [False], [0, 0], [0, 7, 2], [0, 3.5], [0, 14], [0, -1]):
            path = self.plan([(n, "起点.png") for n in times])
            out = self.folder / "非法.mov"
            with self.subTest(times=times), self.assertRaises(ValueError):
                track(path, out)
            self.assertFalse(out.exists())

    def test_bad_matte(self):
        path = self.plan([(0, "坏图.png")])
        out = self.folder / "坏图.mov"
        for mode, width, fill in [("L", W+1, 0), ("RGB", W, 0), ("L", W, 0), ("RGBA", W, "white")]:
            Image.new(mode, (width, H), fill).save(self.folder / "坏图.png")
            with self.subTest(mode=mode, width=width, fill=fill), self.assertRaises(ValueError):
                track(path, out)
            self.assertFalse(out.exists())

    def test_shared_callback_rejects_wrong_shape_and_type(self):
        out = self.folder / "不完整.mov"
        for invalid in (np.zeros((W, H), np.uint8), np.ones((H, W), np.float32), None):
            with self.assertRaises(ValueError):
                render(self.video, out, lambda n, rgb: invalid if n else self.masks[0])
            self.assertFalse(out.exists())

    def test_variable_timing(self):
        source = self.folder / "不均匀.mov"
        subprocess.run([*self.command, "-vf", "setpts=PTS+gte(N\\,5)", "-fps_mode", "passthrough",
                        source], input=self.frames.tobytes(), check=True, timeout=30)
        out = self.folder / "错时.mov"
        with self.assertRaisesRegex(ValueError, "恒定帧率"):
            render(source, out, lambda n, rgb: self.masks[n])
        self.assertFalse(out.exists())

    def test_existing_file(self):
        out = self.folder / "已有.mov"
        out.write_bytes(b"previous")
        with self.assertRaises(ValueError):
            track(self.plan([(0, "起点.png")]), out)
        self.assertEqual(out.read_bytes(), b"previous")


if __name__ == "__main__":
    unittest.main()
