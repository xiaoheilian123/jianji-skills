"""Full-frame checks of animated luma/alpha mattes and transparent output."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from track_matte import LOCAL_BIN, tool
from video_matte import apply_matte

BIN = None if all(shutil.which(t) for t in ("ffmpeg", "ffprobe")) else LOCAL_BIN
FF = [tool("ffmpeg", BIN), "-nostdin", "-v", "error", "-xerror", "-n"]
RATE = "30000/1001"


def movie(path, data, rate=RATE, filters=()):
    _, h, w, channels = data.shape
    fmt = "rgba" if channels == 4 else "rgb24"
    subprocess.run([*FF, "-f", "rawvideo", "-pixel_format", fmt, "-video_size", f"{w}x{h}",
                    "-framerate", rate, "-i", "pipe:0", *filters, "-c:v", "qtrle", "-pix_fmt",
                    "argb" if channels == 4 else fmt, path], input=data.tobytes(), check=True, timeout=30)
    return path


class VideoMatteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name) / "动态轨道"
        cls.folder.mkdir()
        n, y, x = np.indices((5, 48, 64))
        cls.pixels = np.stack((3*x+n, y+n, x+y, (x*7+y*3+n) % 256), axis=3).astype(np.uint8)
        cls.mask = ((x*3 + y + n*30) % 256).astype(np.uint8)
        cls.mask[0], cls.mask[-1] = 0, 255
        cls.source = movie(cls.folder / "画面.mov", cls.pixels)
        cls.opaque = movie(cls.folder / "不透明.mov", cls.pixels[..., :3])
        alpha = cls.pixels.copy()
        alpha[..., 3] = cls.mask
        cls.alpha = movie(cls.folder / "彩色透明.mov", alpha)
        cls.gray = movie(cls.folder / "灰度.mov", np.repeat(cls.mask[..., None], 3, axis=3))

    def check_layer(self, output, alpha):
        streams = json.loads(subprocess.check_output(
            [tool("ffprobe", BIN), "-v", "error", "-show_streams", "-of", "json", output]))["streams"]
        self.assertEqual(len(streams), 1)
        video = streams[0]
        self.assertEqual((video["codec_name"], video["pix_fmt"], video["avg_frame_rate"],
                          video["start_pts"]), ("qtrle", "argb", RATE, 0))
        raw = subprocess.check_output([*FF, "-i", output, "-pix_fmt", "rgba", "-f", "rawvideo", "pipe:1"])
        result = np.frombuffer(raw, np.uint8).reshape(self.pixels.shape)
        np.testing.assert_array_equal(result[..., :3], self.pixels[..., :3])
        np.testing.assert_array_equal(result[..., 3], alpha)

    def test_alpha_cli_preserves_source_alpha(self):
        out = self.folder / "透明层.mov"
        info = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-B", "-X", "utf8", HERE / "video_matte.py",
             self.source, self.alpha, out, "--channel", "alpha"], timeout=30))
        self.assertEqual((info["frames"], info["fps"]), (5, RATE))
        self.check_layer(out, np.rint(self.pixels[..., 3] * (self.mask / 255.)).astype(np.uint8))

    def test_invert_only_the_matte(self):
        out = self.folder / "反选.mov"
        apply_matte(self.source, self.alpha, out, channel="alpha", invert=True)
        self.check_layer(out, np.rint(self.pixels[..., 3] * (1-self.mask / 255.)).astype(np.uint8))

    def test_luma_opaque_source_including_black_and_white(self):
        out = self.folder / "明度层.mov"
        apply_matte(self.opaque, self.gray, out, channel="luma")
        self.check_layer(out, self.mask)

    def test_mismatch_rejected(self):
        out = self.folder / "错误.mov"
        bad = [
            movie(self.folder / "尺寸.mov", self.pixels[:, :, :-2]),
            movie(self.folder / "帧数.mov", self.pixels[:-1]),
            movie(self.folder / "帧率.mov", self.pixels, rate="30"),
            movie(self.folder / "变速.mov", self.pixels,
                  filters=("-vf", "setpts=PTS+gte(N\\,2)", "-fps_mode", "passthrough")),
            self.gray,
        ]
        for mask in bad:
            with self.subTest(mask=mask), self.assertRaises(ValueError):
                apply_matte(self.source, mask, out, channel="alpha")
            self.assertFalse(out.exists())

    def test_input_and_output_guards(self):
        out = self.folder / "保留.mov"
        out.write_bytes(b"unchanged")
        with self.assertRaises(ValueError):
            apply_matte(self.source, self.gray, out, channel="luma")
        self.assertEqual(out.read_bytes(), b"unchanged")
        for kwargs in (dict(channel="other"), dict(channel="luma", invert="true")):
            invalid = self.folder / "非法.mov"
            with self.assertRaises(ValueError):
                apply_matte(self.source, self.gray, invalid, **kwargs)
            self.assertFalse(invalid.exists())


if __name__ == "__main__":
    unittest.main()
