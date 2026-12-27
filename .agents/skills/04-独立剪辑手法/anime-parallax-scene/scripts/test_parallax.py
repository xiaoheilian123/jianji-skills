"""Frame boundaries, depth order, transparency, focus handover and CLI safety."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(Path(__file__).resolve().parent))
from parallax import append_scenes
sys.path[:0] = [str(skill_dir(name) / "scripts") for name in ("anime-motion-design","anime-visual-effects")]
from motion import Motion
from effects import Effects


def sequence():
    return {"end_frame": 84, "exit_frames": 5, "focus_frames": 4, "radius": .04, "scenes": [
        {"at": 6, "settle": 26, "drift": [-.1, 0], "layers": [
            {"source": "远山.png", "from": [0, .6], "depth": .2},
            {"source": "人物.png", "from": [.4, 0], "delay": 4, "fade": 6}]},
        {"at": 36, "settle": 48, "layers": [{"source": "枝叶.png", "from": [0, 1]}]}]}


class SceneTests(unittest.TestCase):
    def test_preserve_and_target(self):
        for fps in (24, 24000/1001, 30, 60):
            plan = dict(fps=fps, clips=[dict(source="base.mov")], audio="mix.wav", layers=[{"note":"原有"}])
            spec = sequence()
            before = deepcopy(spec)
            back, front, leaves = append_scenes(plan, spec)
            self.assertEqual(spec, before)
            self.assertEqual(plan["layers"], [{"note":"原有"}, back, front, leaves])
            self.assertEqual(plan["audio"], "mix.wav")
            self.assertEqual(plan["clips"], [dict(source="base.mov")])
            for layer, start, ready in ((back,6,26), (front,10,26), (leaves,36,48)):
                self.assertEqual(round(fps*layer["at"]), start)
                self.assertEqual(round(fps*(layer["at"] + layer["end"])),84)
                motion = Motion(layer["motion"], layer["end"])
                self.assertAlmostEqual(motion._value("x", (ready-start)/fps), 0)
                self.assertAlmostEqual(motion._value("y", (ready-start)/fps), 0)
                self.assertEqual(motion._value("opacity", (ready-start)/fps), 1)
            self.assertAlmostEqual(back["motion"]["keyframes"][-1]["x"], -.02)
            self.assertAlmostEqual(front["motion"]["keyframes"][-1]["x"], -.1)
            self.assertEqual(front["motion"]["keyframes"][0]["opacity"], 0)

    def test_focus(self):
        layers = append_scenes({"fps":30, "clips":[{}]}, sequence())
        plate = Image.new("RGBA", (96, 64))
        plate.paste("red", (0, 0, 48, 64))
        def alpha(item, frame):
            start = round(item["at"]*30)
            render = Effects(item["effects"], item["end"], 30, 84-start, Path).renderer(lambda t: plate)
            return render((frame-start)/30).getpixel((49,32))[3]
        for item in layers[:2]:
            self.assertEqual(alpha(item,36), 0)
            self.assertGreater(alpha(item,40), alpha(item,38))
            self.assertEqual(alpha(item,40), alpha(item,83))
        self.assertEqual(alpha(layers[2],79),0)
        self.assertGreater(alpha(layers[2],83),0)

    def test_no_partial_append(self):
        for change in ({"end_frame":48}, {"radius":0}, {"exit_frames":True}, {"focus_frames":15},
                       {"scenes":[sequence()["scenes"][0], {"at":35,"settle":42,"layers":[
                        {"source":"人.png","from":[0,1],"delay":7}]}]}):
            plan = dict(clips=[{}])
            with self.subTest(change=change), self.assertRaises(ValueError):
                append_scenes(plan, dict(sequence(), **change))
            self.assertNotIn("layers", plan)

    def test_cli_preserves_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"base.json").write_text('{"clips":[{}],"fps":30}',encoding="utf-8")
            (root/"seq.json").write_text(json.dumps(sequence()),encoding="utf-8")
            for file in ["远山.png","人物.png","枝叶.png"]:
                Image.new("RGBA",(32,18),"red").save(root/file)
            argv = [sys.executable,"-I","-B","-X","utf8",str(Path(__file__).with_name("parallax.py").resolve()),
                    "base.json","seq.json","out.json"]
            subprocess.run(argv,cwd=root,check=True,capture_output=True)
            data = (root/"out.json").read_bytes()
            self.assertEqual(len(json.loads(data)["layers"]),3)
            self.assertNotEqual(subprocess.run(argv,cwd=root,capture_output=True).returncode,0)
            self.assertEqual((root/"out.json").read_bytes(),data)


if __name__ == "__main__":
    unittest.main()
