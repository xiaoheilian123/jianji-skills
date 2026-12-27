"""Run with python -I -B -X utf8 test_card_draw.py."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np
from PIL import Image

TEMPLATE = Path(__file__).resolve().parents[1]/'templates/card-draw/template.py'
loader = importlib.util.spec_from_file_location('card_draw', TEMPLATE)
cards = importlib.util.module_from_spec(loader)
loader.loader.exec_module(cards)


class IntroPathTests(unittest.TestCase):
    def test_isolated_template_list(self):
        entry = Path(__file__).resolve().with_name("intro.py")
        with tempfile.TemporaryDirectory() as folder:
            output = subprocess.check_output(
                [sys.executable, "-I", "-B", "-X", "utf8", entry, "list"],
                cwd=folder, encoding="utf8",
            )
        self.assertTrue({"card-draw", "codex-desktop"}.issubset(output.splitlines()))


class CardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.first = Path(folder.name)/'first.png'
        self.wav = self.first.with_suffix('.wav')
        self.image = np.random.default_rng(5).integers(0, 256, (320, 180, 3), dtype='uint8')
        Image.fromarray(self.image).save(self.first)

    def scene(self, size=(180, 320), **params):
        return cards.Scene(params, {}, {'first': self.first}, size)

    def test_first(self):
        scene = self.scene(seconds=2.049, count=5, turns=-1)
        frames = [scene.render(t) for t in scene.review_times]
        self.assertTrue(all(a.shape == (320, 180, 3) and a.dtype == np.uint8 for a in frames))
        self.assertFalse(np.array_equal(frames[0], frames[2]))
        self.assertFalse(np.array_equal(frames[2], frames[3]))
        self.assertGreater(frames[3][84:94, 84:96, 0].max(), 220)
        np.testing.assert_array_equal(frames[2], scene.render(scene.review_times[2]))
        np.testing.assert_array_equal(self.image, scene.render(1.9))

    def test_back(self):
        scene = self.scene((320, 180), seconds=3.766667, ending='back')
        self.assertEqual(113, round(30*scene.seconds))
        end = scene.render(112/30)
        self.assertEqual((180, 320, 3), end.shape)
        self.assertGreater(end[88:92, 158:162].mean(), 110)
        np.testing.assert_array_equal(end, scene.render(111/30))

    def test_audio(self):
        for volume in (0, .65):
            scene = self.scene(volume=volume)
            events = scene.write_audio(self.wav, 96000)
            self.assertEqual(bool(events), bool(volume))
            with wave.open(str(self.wav)) as stream:
                self.assertEqual(stream.getparams()[:4], (2, 2, 48000, 96000))
                pcm = np.frombuffer(stream.readframes(96000), '<i2')
            self.assertEqual(bool(pcm.any()), bool(volume))
            self.assertLess(np.max(np.abs(pcm.astype('int32'))), 32767)
            self.assertEqual(0, pcm[-1])

    def test_invalid(self):
        for cfg in [dict(seconds=float('nan')), dict(seconds=1.9), dict(count=True),
                    dict(turns=0), dict(turns=2.2), dict(count=17), dict(ending='invalid'),
                    dict(volume=-1), dict(unknown=1)]:
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                self.scene(**cfg)


if __name__ == '__main__':
    unittest.main()
