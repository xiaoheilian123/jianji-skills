"""Exercise merge_layer with synthetic, transparent QTRLE clips only."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(skill_dir("anime-edit-director") / "scripts"))
import workflow

BIN = None if all(shutil.which(p) for p in ("ffmpeg", "ffprobe")) else str(workflow.LOCAL_BIN)
FF = [shutil.which("ffmpeg", path=BIN), "-nostdin", "-v", "error", "-n", "-xerror"]
SIZE = (64, 48)


def glyph(i):
    frame = Image.new("RGBA", SIZE, (0, i, 0, 0))
    frame.paste((250, 40, i, 255), (0, 0, 16, 48))
    frame.paste((255, 0, 0, 128), (16, 0, 32, 48))
    return frame


class MergeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="hyperframes_")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.base = [glyph(i) for i in range(7)]
        self.effect = [Image.new("RGBA", SIZE, (0, i, 255, 128)) for i in (12, 48, 75)]
        self.encode("原字轨.mov", self.base)
        self.encode("水波.mov", self.effect)

    def encode(self, name, images, fps="60"):
        w, h = images[0].size
        subprocess.run([*FF, "-f", "rawvideo", "-pix_fmt", "rgba", "-video_size", f"{w}x{h}",
                        "-framerate", fps, "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", name],
                       input=b"".join(image.tobytes() for image in images), check=True, cwd=self.folder)

    def merge(self, start, *opts, effect="水波.mov", target="新字轨.mov", error=None):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", HERE / "merge_layer.py",
               "原字轨.mov", effect, target, "--start-frame", str(start), *opts]
        if BIN:
            cmd += ["--bin-dir", BIN]
        p = subprocess.run(cmd, cwd=self.folder, capture_output=True, encoding="utf8", timeout=30)
        if error:
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(error, p.stderr)
            return
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def read(self, filename="新字轨.mov"):
        raw = subprocess.check_output([*FF, "-i", filename, "-pix_fmt", "rgba", "-f", "rawvideo", "-"],
                                      cwd=self.folder)
        size = 4 * SIZE[0] * SIZE[1]
        self.assertEqual(len(raw), len(self.base) * size)
        return [Image.frombytes("RGBA", SIZE, raw[i:i+size]) for i in range(0, len(raw), size)]

    def test_under_and_preservation(self):
        old = [(self.folder / name, (self.folder / name).read_bytes()) for name in ("原字轨.mov", "水波.mov")]
        report = self.merge(2)
        self.assertEqual((report["frames"], report["changed_frames"], report["unchanged_outside"]), (7, 3, 4))
        frames = self.read()
        for i, result in enumerate(frames):
            if i not in range(2, 5):
                self.assertEqual(result.tobytes(), self.base[i].tobytes())
            else:
                expected = Image.alpha_composite(self.effect[i-2], self.base[i])
                for x in (8, 24, 40):
                    a, b = result.getpixel((x, 10)), expected.getpixel((x, 10))
                    self.assertLessEqual(max(abs(c-d) for c, d in zip(a, b)), 1, (a, b))
        for path, data in old:
            self.assertEqual(path.read_bytes(), data)

    def test_replace_tail_and_single_frame(self):
        self.merge(4, "--mode", "replace")
        self.assertEqual([p.tobytes() for p in self.read()], [p.tobytes() for p in self.base[:4]+self.effect])
        self.encode("一帧.mov", self.effect[:1])
        self.merge(0, effect="一帧.mov", target="从头.mov")
        self.assertEqual(self.read("从头.mov")[0].getpixel((40, 10)), (0, 12, 255, 128))

    def test_rejects_size_rate_range_and_overwrite(self):
        self.encode("异尺寸.mov", [Image.new("RGBA", (32, 32))])
        self.encode("异帧率.mov", self.effect, "24000/1001")
        for name in ("异尺寸.mov", "异帧率.mov"):
            self.merge(0, effect=name, error="size or frame rate")
        for start in (-1, 5):
            self.merge(start, error="outside")
        self.assertFalse((self.folder / "新字轨.mov").exists())
        old = (self.folder / "原字轨.mov").read_bytes()
        self.merge(0, target="原字轨.mov", error="new .mov output")
        self.assertEqual((self.folder / "原字轨.mov").read_bytes(), old)


if __name__ == "__main__":
    unittest.main()
