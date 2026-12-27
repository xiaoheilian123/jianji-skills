"""Run without Node. CLI and browser integration are exercised by the local pilot."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_layer as hf


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.cue = dict(text="水纹", start=25.75, end=1636/60, parts=[
            dict(text="水", x=207, y=406), dict(text="纹", x=190, y=585, start=1585/60)])
        self.plan = dict(width=1920, height=1080, fps=60, duration=30, cues=[self.cue])

    def test_timing_and_offsets(self):
        cfg = hf.settings(self.plan, 1, dx=-3, dy=4, life=53)
        self.assertEqual((cfg["start"], cfg["end"], cfg["frames"]), (1545, 1636, 91))
        self.assertEqual(cfg["anchors"], [dict(frame=0,x=204,y=410,life=53),
                                          dict(frame=40,x=187,y=589,life=51)])
        self.cue["start"] = 1544.5/60
        self.assertEqual(hf.settings(self.plan, 1)["start"], round(self.cue["start"]*60))

    def test_invalid_input(self):
        for kw in [dict(radius=-5), dict(strength=float("nan")), dict(dx=-200),
                   dict(color='"></script>'), dict(life=1), dict(effect="thread"),
                   dict(seed=-1), dict(snap_frame=1550), dict(effect="thread",snap_frame=1636)]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                hf.settings(self.plan, 1, **kw)
        for n in (0, 2):
            with self.assertRaises(ValueError):
                hf.settings(self.plan, n)
        self.cue["parts"][1]["start"] = self.cue["end"]
        with self.assertRaises(ValueError):
            hf.settings(self.plan, 1)

    def test_data_only_and_local_timing(self):
        self.cue["text"] = self.cue["parts"][0]["text"] = "</script><script>alert(1)"
        with self.assertRaises(ValueError):
            hf.settings(self.plan, 1)
        self.cue["text"] += "纹"
        cfg = hf.settings(self.plan, 1, effect="thread", snap_frame=1585)
        self.assertEqual(cfg["snap"],40)
        page = hf.html(cfg)
        self.assertNotIn("alert(1)", page)
        self.assertNotIn("@@", page)
        self.assertEqual(hf.html(hf.settings(self.plan,1,effect="lights",seed=88)),
                         hf.html(hf.settings(self.plan,1,effect="lights",seed=88)))

    def test_reuse_and_protection(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            plan, previous, out = root/"计划.json", root/"settings.json", root/"新版本"
            hf.save(plan,self.plan)
            hf.save(previous,dict(plan_sha256=hf.digest(plan), cue=1, options=dict(radius=100,life=42)))
            argv = ["render_layer", str(plan), str(out), "--reuse", str(previous), "--strength", ".45"]
            with patch.object(sys, "argv", argv), patch.object(hf, "run_cli", return_value='{"renderReady":false}'):
                with self.assertRaisesRegex(ValueError, "rendering unavailable"):
                    hf.main()
                with self.assertRaisesRegex(ValueError, "new version"):
                    hf.main()
                plan.write_text(json.dumps(self.plan,ensure_ascii=False), encoding="utf-8")
                argv[2] = str(root/"下一版")
                with self.assertRaisesRegex(ValueError,"plan changed"):
                    hf.main()

    def test_sequence_checks(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/"frames").mkdir()
            cfg = dict(width=8,height=8,frames=2)
            with self.assertRaisesRegex(ValueError,"misnumbered"):
                hf.encode(root,cfg,{})
            for alpha in (255,0):
                for i in (1,2):
                    Image.new("RGBA",(8,8),(10,20,30,alpha)).save(root/f"frames/frame_{i:06}.png")
                with self.assertRaisesRegex(ValueError,"Opaque|Blank"):
                    hf.encode(root,cfg,{})


if __name__ == "__main__":
    unittest.main()
