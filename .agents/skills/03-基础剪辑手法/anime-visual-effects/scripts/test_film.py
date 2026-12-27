"""Local timing, independent texture controls, and straight-alpha invariants."""
from pathlib import Path
from fractions import Fraction
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from film import Film


class FilmTest(unittest.TestCase):
    def setUp(self):
        self.frame = Image.new("RGBA", (320, 180), (120, 100, 90, 255))

    def test_seed_time_and_seek(self):
        params = dict(grain=4, scratches=2, flicker=.03, seed=0)
        effect = Film(params, 30)
        first = effect.apply(self.frame, 1, .2)
        other = effect.apply(self.frame, 1, 7/30)
        self.assertNotEqual(first, other)
        self.assertEqual(first, effect.apply(self.frame, 1, .2))
        self.assertEqual(first, Film(params, 30).apply(self.frame, 1, 6/30))
        self.assertNotEqual(first, Film(dict(params, seed=1), 30).apply(self.frame, 1, .2))

    def test_neutral_grain_and_envelope(self):
        effect = Film(dict(grain=6), 30)
        for weight in (.5, 1):
            delta = np.asarray(effect.apply(self.frame, weight, 0), dtype=int) - np.asarray(self.frame)
            self.assertAlmostEqual(delta[..., 0].std(), 6*weight, delta=.15)
            np.testing.assert_array_equal(delta[..., 0], delta[..., 2])

    def test_subframe_start(self):
        fps = Fraction(30000, 1001)
        effect = Film(dict(grain=4), fps)
        for i in range(5):
            self.assertEqual(effect.apply(self.frame, 1, float(i / fps)),
                             effect.apply(self.frame, 1, (i + .5) / float(fps)))

    def test_independent_scratch_and_flicker(self):
        scratch = Film(dict(scratches=1), 30).apply(self.frame, 1, 0)
        changed = np.asarray(scratch)[..., 0] != 120
        self.assertTrue(changed.any(axis=1).all())
        self.assertLess(changed.sum(), 6 * self.frame.height)
        effect = Film(dict(flicker=.05), 30)
        values = []
        for i in range(20):
            frame = effect.apply(self.frame, 1, i/30)
            low, high = frame.getextrema()[0]
            self.assertEqual(low, high)
            self.assertLessEqual(abs(low - 120), 6)
            values.append(low)
        self.assertGreater(len(set(values)), 1)

    def test_identity_and_hidden_pixels(self):
        effect = Film(dict(grain=5, flicker=.1, scratches=3), 24)
        image = Image.new("RGBA", (77, 193), (120, 90, 100, 70))
        image.paste((22, 33, 44, 0), (0, 90, 77, 145))
        copy = image.copy()
        self.assertEqual(image, effect.apply(image, 0, .3))
        self.assertEqual(image, Film({}, 24).apply(image, 1, .3))
        result = effect.apply(image, 1, .3)
        self.assertEqual(image, copy)
        self.assertEqual(image.getchannel("A"), result.getchannel("A"))
        self.assertEqual(image.crop((0, 90, 77, 145)), result.crop((0, 90, 77, 145)))

    def test_invalid(self):
        for spec in [dict(grain=-1), dict(grain=float("nan")), dict(scratches=1.2),
                     dict(flicker=.21), dict(seed=True), dict(other=1)]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                Film(spec, 30)


if __name__ == "__main__":
    unittest.main()
