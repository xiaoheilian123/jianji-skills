"""Test search, sample-accurate cue alignment, and file validation without the F drive."""
import hashlib
from io import StringIO
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sfx


class LibraryRootTests(unittest.TestCase):
    def test_configured_index_and_explicit_override(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            index = root / "音效索引.json"
            index.write_text(json.dumps(dict(version=1, sample_rate=sfx.RATE, sounds=[])), encoding="utf-8")
            for configured, args in [(root, []), (root / "missing", ["--root", str(root)])]:
                with self.subTest(configured=configured), patch.dict(sfx.CONFIG["audio"], sfx_dir=configured), \
                        patch.object(sys, "argv", ["sfx.py", *args, "search"]), \
                        patch.object(sys, "stdout", new_callable=StringIO) as result, \
                        patch.object(sys, "path", list(sys.path)):
                    runpy.run_path(sfx.__file__, run_name="__main__")
                    self.assertEqual(json.loads(result.getvalue()), [])


class SoundLibraryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        path = self.root / "04-人物动作/SFX0001.wav"
        path.parent.mkdir()
        with wave.open(str(path), "wb") as f:
            f.setparams((2, 2, sfx.RATE, 0, "NONE", "not compressed"))
            f.writeframes(b"\0" * 4 * 4800 + b"\x01\0\x01\0" * 9600)
        self.row = dict(id="SFX0001", name="走廊脚步", category=path.parent.name,
                        file=path.relative_to(self.root).as_posix(), mood="日常",
                        keywords=["木地板", "footstep"], license="CC0-1.0",
                        track="effects", anchor=4800, loudest=7000, frames=14400,
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest())

    def test_keywords_and_filters(self):
        rows = [dict(self.row, license="CC-BY-4.0"), self.row]
        self.assertEqual(sfx.lookup(rows, ["木地板 脚步"], "人物", .3), [self.row])
        self.assertEqual(sfx.lookup(rows, ["FOOTSTEP"], "", .29), [])
        self.assertEqual(sfx.lookup(rows, ["sfx0001"], "", None), [self.row])
        self.assertEqual(sfx.lookup(rows, ["脚步"], "转场", None), [])

    def test_align_and_crop(self):
        e = sfx.cue(self.root, self.row, .6, 1, -10, "auto")
        self.assertEqual((e["at"], e["start"], e["end"]), (.5, 0, .3))
        e = sfx.cue(self.root, self.row, .04, .1, -8, "auto")
        self.assertEqual((e["at"], e["start"], e["end"]), (0, .06, .16))
        self.assertLess(e["fade_out"], .06)
        e = sfx.cue(self.root, self.row, .5, 2, -8, "strongest")
        self.assertEqual(round(e["at"] * sfx.RATE) + 7000, 24000)
        e = sfx.cue(self.root, dict(self.row, track="ambience"), .5, 2, -8, "auto")
        self.assertEqual(e["at"], .5)

    def test_reject_bad_file_or_window(self):
        for changes in (dict(sha256="0"*64), dict(file="../test.wav"),
                        dict(file="/x.wav"), dict(frames=14000), dict(anchor=-1)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                sfx.cue(self.root, dict(self.row, **changes), 0, 2, -12, "auto")
        for target, end in ((1, 1), (2, 1), (-1, 2), (1, 601)):
            with self.assertRaises(ValueError):
                sfx.cue(self.root, self.row, target, end, -12, "auto")


if __name__ == "__main__":
    unittest.main()
