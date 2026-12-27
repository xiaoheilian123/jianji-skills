"""Exercise independent image, band, foreground and title clocks on the real compositor."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(skill_dir("anime-edit-director") / "scripts")]
from workflow import LOCAL_BIN

FF = [shutil.which("ffmpeg") or str(LOCAL_BIN / "ffmpeg.exe"), "-nostdin", "-v", "error", "-n"]
SCRIPT = HERE / "band_flash.py"


class BandFlashTests(unittest.TestCase):
    def test_inputs_only_no_sample_content_or_curve(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            subprocess.run([*FF, "-f", "lavfi", "-i", "color=black:s=320x180:r=30:d=1",
                            "-c:v", "ffv1", path / "base.mkv"], check=True)
            spec = dict(base="base.mkv", step=4, images=[{"solid":"black"}, {"solid":"white"}],
                        titles={"font":"C:/Windows/Fonts/msyh.ttc", "size":18,
                                "words":["A","B"], "weights":[1,3]})
            (path / "spec.json").write_text(json.dumps(spec), encoding="utf8")
            (path / "list.txt").write_text("C\nD\nE", encoding="utf8")
            def build(name, *flags):
                subprocess.check_output([sys.executable, "-I", "-B", "-X", "utf8", SCRIPT,
                                         "spec.json", name, *flags], cwd=path, timeout=60)
                return json.loads((path / name / "plan.json").read_text(encoding="utf8"))
            original = build("one")
            self.assertEqual(len(original["layers"]), 2)
            self.assertTrue(all("mask" not in item for item in original["layers"]))
            for version, options in [("two", ["--words","list.txt"]), ("three", ["--no-words"])]:
                revised = build(version, *options)
                self.assertEqual(revised["clips"], original["clips"])
                for layer, ref in zip(revised["layers"], original["layers"], strict=True):
                    self.assertEqual(Path(layer.pop("source")).name, Path(ref["source"]).name)
                    self.assertEqual(layer, {k:v for k,v in ref.items() if k != "source"})
            cues = json.loads((path / "two/titles.json").read_text(encoding="utf8"))["cues"]
            self.assertEqual([p["text"] for p in cues], ["C","D","E"])
            self.assertEqual([round(p["end"]*30) for p in cues], [3,5,8])
            self.assertFalse((path / "three/titles.json").exists())

    def test_cuts(self):
        self.assertTrue(SCRIPT.is_file(), "缺少批量图片入口")
        from band_flash import cuts
        self.assertEqual(cuts({"first": 3, "step": 3}, 70, 213), list(range(3, 214, 3)))
        self.assertEqual(cuts({"cuts": [2, 4, 9]}, 2, 10), [2, 4, 9])
        for spec in ({"first": -1, "step": 2}, {"step": 0}, {"step": 6},
                     {"cuts": [0, 1]}, {"cuts": [0, 1, 1]}, {"cuts": [0, 3, 8], "step": 3}):
            with self.assertRaises(ValueError):
                cuts(spec, 2, 10)

    def test_interpolation_survives_image_changes(self):
        self.assertTrue(SCRIPT.is_file(), "缺少跨图蒙版")
        from band_flash import masks
        band = {"keyframes": [{"time": 0, "angle": 0, "width": .1},
                             {"time": .25, "angle": -450, "width": .4},
                             {"time": .6, "angle": -900, "width": .2}]}
        a, b, c = masks(band, [10, 12, 14, 16], 10)
        self.assertEqual(len(b["keyframes"]), 3)
        self.assertAlmostEqual(b["keyframes"][0]["angle"], -360)
        self.assertAlmostEqual(b["keyframes"][1]["time"], .05)
        self.assertAlmostEqual(b["keyframes"][0]["width"], .34)
        self.assertEqual(a["keyframes"][-1]["angle"], b["keyframes"][0]["angle"])
        self.assertEqual(b["keyframes"][-1]["angle"], c["keyframes"][0]["angle"])
        self.assertEqual(c["keyframes"][-1]["angle"], -900)

    def test_render_and_no_overwrite(self):
        self.assertTrue(SCRIPT.is_file(), "缺少开场组合入口")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            def run(cmd):
                p = subprocess.run(cmd, cwd=path, capture_output=True, timeout=90)
                self.assertEqual(p.returncode, 0, p.stderr.decode("utf8", "replace"))
                return p.stdout

            run([*FF, "-f", "lavfi", "-i", "color=0x303030:s=320x180:r=30:d=1",
                 "-f", "lavfi", "-i", "sine=d=1", "-c:v", "ffv1", "-c:a", "pcm_s16le", "in.mkv"])
            Image.new("RGB", (160, 150), "#999999").save(path / "pic.jpg")
            fg = Image.new("RGBA", (320, 180))
            fg.paste("#CCCCCC", (140, 65, 180, 125))
            fg.save(path / "fg.png")
            request = dict(base="in.mkv", first=3, step=3, foreground="fg.png",
                           images=["pic.jpg", {"solid":"black"}, {"solid":"white"}],
                           band={"keyframes":[{"time":0,"angle":0,"width":.4}]},
                           titles={"font":"C:/Windows/Fonts/msyh.ttc", "size":18, "glow":2,
                                   "words":["远","近"], "weights":[1,2], "first":4, "stop":10})
            (path / "spec.json").write_text(json.dumps(request), encoding="utf8")
            cmd = [sys.executable, "-I", "-B", "-X", "utf8", SCRIPT, "spec.json", "out", "--render"]
            result = json.loads(run(cmd))
            self.assertEqual(result["frames"], 30)
            self.assertEqual(result["layer_frames"], [[3,6],[6,9],[9,12],[3,12]])
            title = json.loads((path / "out/titles.json").read_text(encoding="utf8"))
            self.assertEqual([(round(c["start"]*30), round(c["end"]*30)) for c in title["cues"]],
                             [(4,6), (6,10)])
            self.assertTrue((path / "out/text/preview.mp4").is_file())
            out = path / "out/picture.mp4"
            data = run([*FF, "-i", out, "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"])
            frames = np.frombuffer(data, np.uint8).reshape(30,180,320)
            np.testing.assert_allclose(frames[:,90,80], [48]*3+[153]*3+[0]*3+[255]*3+[48]*18, atol=8)
            np.testing.assert_allclose(frames[3:12,90,160], 204, atol=8)
            np.testing.assert_allclose(frames[:,16,80], 48, atol=8)
            raw = out.read_bytes()
            self.assertNotEqual(subprocess.run(cmd, cwd=path, capture_output=True).returncode, 0)
            self.assertEqual(out.read_bytes(), raw)

    def test_switch_subject_without_retiming(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)

            def run(cmd):
                return subprocess.check_output(cmd, cwd=path, timeout=90)

            run([*FF, "-f", "lavfi", "-i", "color=0x303030:s=320x180:r=30:d=1",
                 "-c:v", "ffv1", "base.mkv"])
            # Taller than the background, shorter than the shot and a different rate.
            run([*FF, "-f", "lavfi", "-i",
                 "color=black@0:s=90x240:d=0.64:r=25,format=rgba,drawbox=x=25:y=80:w=40:h=80:color=white:t=fill:replace=1",
                 "-c:v", "qtrle", "-pix_fmt", "argb", "other.mov"])
            fg = Image.new("RGBA", (60, 120))
            fg.paste("#808080", (15, 35, 45, 85))
            fg.save(path / "role.png")
            spec = dict(base="base.mkv", cuts=[9,13,17,21], images=[{"solid":"black"}]*3,
                        band={"keyframes":[{"time":0,"angle":0,"width":.4}]},
                        foreground={"source":"role.png", "first":8, "stop":23,
                                    "motion":{"keyframes":[{"time":0,"x":.2}]}})
            (path / "spec.json").write_text(json.dumps(spec), encoding="utf8")
            prev = None
            for version, options, color in (("A", [], 128), ("B", ["--foreground","other.mov"], 255),
                                            ("C", ["--no-foreground"], 0)):
                cmd = [sys.executable, "-I", "-B", "-X", "utf8", SCRIPT, "spec.json", version, "--render"]
                run([*cmd, *options])
                plan = json.loads((path / version / "plan.json").read_text(encoding="utf8"))
                common = [{k:v for k,v in layer.items() if k != "source"} for layer in plan["layers"][:3]]
                if prev is not None:
                    self.assertEqual(prev, common)
                prev = common
                if version != "C":
                    self.assertEqual(plan["layers"][-1]["at"], 8/30)
                    self.assertEqual(plan["layers"][-1]["start"], 0)
                data = run([*FF, "-i", version+"/picture.mp4", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"])
                frames = np.frombuffer(data, np.uint8).reshape(30,180,320)
                np.testing.assert_allclose(frames[9:21,90,224], color, atol=8)
                np.testing.assert_allclose(frames[9:21,90,160], 0, atol=8)
                np.testing.assert_allclose(frames[[7,23],90,224], 48, atol=8)


if __name__ == "__main__":
    unittest.main()
