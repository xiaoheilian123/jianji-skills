"""Check visual handoff, duration scaling, switches and audio events."""
from fractions import Fraction
import importlib.util
from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np
from PIL import Image

path = Path(__file__).resolve().parents[1]/'templates/x-reveal/template.py'
spec = importlib.util.spec_from_file_location('x_intro', path)
intro = importlib.util.module_from_spec(spec)
spec.loader.exec_module(intro)


class TestIntro(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.first = Path(temp.name)/'first.png'
        self.image = np.random.default_rng(437).integers(0, 164, (160, 240, 3), dtype='uint8')
        Image.fromarray(self.image).save(self.first)

    def scene(self, **params):
        return intro.Scene(params, {}, {'first': self.first}, (240, 160))

    def test_handoff(self):
        scene = self.scene()
        self.assertEqual(scene.seconds, Fraction(13, 5))
        self.assertFalse(scene.render(.1).any())
        self.assertTrue(scene.render(.36).any())
        self.assertGreater(scene.render(.756).mean(), scene.render(1.3).mean())
        for fps in (10, Fraction(24000, 1001), 30, 60):
            t = float((round(scene.seconds*fps)-1)/fps)
            np.testing.assert_array_equal(scene.render(t), self.image)
        self.assertFalse(np.array_equal(scene.render(1.1), self.scene(angle=0).render(1.1)))

    def test_clock(self):
        scene = self.scene(duration=3.9, center=[.6,.45])
        short = self.scene(center=[.6,.45])
        for t in (.25, .65, 1., 1.35, 2.45):
            np.testing.assert_allclose(scene.render(t*1.5), short.render(t), atol=1)
        target = self.first.with_suffix('.wav')
        events = scene.write_audio(target, 187200)
        self.assertIn(dict(kind="impact", sample=38160), events)
        with wave.open(str(target)) as wav:
            self.assertEqual((wav.getnchannels(), wav.getframerate(), wav.getnframes()), (2,48000,187200))

    def test_options(self):
        scene = self.scene(gain=0, angle=0, flash=0)
        self.assertEqual(scene.write_audio(self.first.with_suffix('.wav'), 124800), [])
        self.assertLess(scene.render(.756).mean(), self.scene().render(.756).mean())
        for bad in [dict(angle=181), dict(duration=False), dict(duration=float('nan')),
                    dict(center=[0, 1]), dict(flash=-1), dict(gain=2), dict(typo=1)]:
            with self.assertRaises(ValueError):
                self.scene(**bad)


if __name__ == '__main__':
    unittest.main()
