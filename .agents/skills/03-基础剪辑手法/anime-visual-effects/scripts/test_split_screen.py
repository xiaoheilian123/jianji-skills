"""Checks for independent timing, centered crops, local flashes and edit round trips."""
from copy import deepcopy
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
sys.path[:0] = [str(HERE), str(skill_dir("anime-edit-director") / "scripts")]
import workflow
from split_screen import build
from visual_edit import Mask, Motion


def pair(layout="columns"):
    return dict(layout=layout, tracks=[[{"source": "A.mkv"}], [{"source": "B.mkv"}]])


class SplitTests(unittest.TestCase):
    def test_local_times_and_sparse_motion(self):
        spec = pair()
        spec["tracks"][0][0].update(start=1.75, motion={"keyframes": [
            {"time": 0, "scale": 1.1}, {"time": .1, "x": .05}, {"time": .2, "x": .15}]})
        spec["tracks"][1] = [dict(first=6, source="B.mkv", start=.25),
                             dict(first=16, source="hold.png")]
        saved = deepcopy(spec)
        fps = 30000/1001
        a, b, still = build(spec, 30, fps, 1280, 720)
        self.assertEqual(spec, saved)
        self.assertEqual(a["source"], "A.mkv")
        self.assertAlmostEqual(a["end"], 1.75 + 30/fps)
        self.assertEqual(a["motion"]["keyframes"], [
            {"time": 0, "scale": 1.1}, {"time": .1, "x": -.2}, {"time": .2, "x": -.1}])
        self.assertEqual(b["at"], 6/fps)
        self.assertAlmostEqual(b["end"], .25 + 10/fps)
        self.assertEqual(still["at"], 16/fps)
        self.assertAlmostEqual(still["end"], 14/fps)
        self.assertNotIn("effects", a)

    def test_exact_seam_and_centered_crops(self):
        for layout, axis in (("columns", 0), ("rows", 1)):
            layers = build(pair(layout), 30, 30, 160, 96)
            composite = Image.new("RGBA", (160, 96))
            for layer, color in zip(layers, ("red", "blue")):
                src = Image.new("RGBA", composite.size, color)
                src.putpixel((80, 48), (255, 255, 255, 255))
                moved = Motion(layer["motion"], 1).apply(src, 0)
                composite.alpha_composite(Mask(layer["mask"], 1).apply(moved, 0))
            self.assertEqual(composite.getchannel("A").getextrema(), (255, 255))
            for i, color in ((-1, (255, 0, 0, 255)), (1, (0, 0, 255, 255))):
                point = [80, 48]
                point[axis] += i * composite.size[axis] // 4
                self.assertEqual(composite.getpixel(tuple(point)), (255, 255, 255, 255))
                point[axis] = composite.size[axis] // 2 - int(i < 0)
                self.assertEqual(composite.getpixel(tuple(point)), color)

    def test_invalid_input(self):
        spec = pair()
        for bad in (None, {}, pair("grid"), dict(spec, layers=[]), dict(spec, tracks=[]),
                    dict(spec, tracks=[[], []]), dict(spec, tracks=[[{}], [None]])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                build(bad, 20, 20, 160, 96)
        for args in ((0, 20, 160, 96), (True, 20, 160, 96), (1, 0, 160, 96),
                     (1, 241, 160, 96), (1, 20, 161, 96), (1, 20, 160, 0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                build(spec, *args)
        for change in (dict(source=" "), dict(first=True), dict(first=-1), dict(first=20),
                       dict(note=42), dict(at=1), dict(start=-1), dict(start=float("nan")),
                       dict(source="still.png", start=1), dict(motion={"keyframes":[]}),
                       dict(flash=None), dict(flash={"frames":2}), dict(flash={"frames":21}),
                       dict(flash={"frames":3, "brightness":1.1}), dict(flash={"frames":True})):
            bad = pair()
            bad["tracks"][0][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                build(bad, 20, 20, 160, 96)
        for first in (0, 3):
            bad = pair()
            bad["tracks"][0].append(dict(first=first, source="C.mkv"))
            bad["tracks"][0][0]["flash"] = dict(frames=4)
            with self.assertRaises(ValueError):
                build(bad, 20, 20, 160, 96)

    def test_two_moving_sources_and_single_window_flash(self):
        ff = [shutil.which("ffmpeg") or str(workflow.LOCAL_BIN / "ffmpeg.exe"),
              "-nostdin", "-v", "error", "-xerror", "-n"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, channel in (("A", 0), ("B", 2), ("base", 1)):
                raw = bytearray()
                for i in range(20):
                    rgb = [0, 0, 0]
                    rgb[channel] = 55 + i*10
                    raw.extend(bytes(rgb) * 160 * 96)
                subprocess.run([*ff, "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size",
                                "160x96", "-framerate", "20", "-i", "pipe:0", "-c:v", "ffv1",
                                name+".mkv"], input=raw, check=True, cwd=root)
            Image.new("RGB", (160, 96), "yellow").save(root/"hold.png")
            spec = pair("rows")
            spec["tracks"][1] = [dict(source="B.mkv", first=2, start=.2,
                                      flash=dict(frames=5, brightness=1)),
                                 dict(source="hold.png", first=12)]
            plan = dict(width=160, height=96, fps=20,
                        clips=[dict(source="base.mkv", start=0, end=1)],
                        layers=build(spec, 20, 20, 160, 96))
            (root/"plan.json").write_text(json.dumps(plan), encoding="utf8")
            cmd = [sys.executable, "-I", "-B", "-X", "utf8", workflow.__file__, "edit", "plan.json"]
            for action in ("--check", "result.mp4"):
                info = json.loads(subprocess.check_output([*cmd, action], cwd=root))
                self.assertEqual(info["layer_frames"], [[0, 20], [2, 12], [12, 20]])
            data = subprocess.check_output([*ff, "-i", "result.mp4", "-pix_fmt", "rgb24",
                                            "-f", "rawvideo", "-"], cwd=root)
            self.assertEqual(len(data), 160*96*3*20)
            for n in range(20):
                expected = ((0, 55 + 10*n, 0) if n < 2 else (0, 0, 75 + 10*n) if n < 12
                            else (255, 255, 0))
                if n == 4:
                    expected = (255, 255, 255)
                for y, rgb in ((24, (55 + 10*n, 0, 0)), (72, expected)):
                    if y == 72 and n in (3, 5):
                        # The editor fades between the original RGB and the fully graded white.
                        rgb = tuple((value + 255) // 2 for value in expected)
                    offset = ((n*96 + y)*160 + 80)*3
                    actual = data[offset:offset+3]
                    self.assertLess(max(abs(a-b) for a,b in zip(actual, rgb)), 15, (n,y,actual,rgb))


if __name__ == "__main__":
    unittest.main()
