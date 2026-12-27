"""Regression checks for the independent YUV shot matcher."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reference_grade import chroma_lut, shot_grade


def gradient(low=56, high=199):
    return np.tile(np.linspace(low, high, 160, dtype=np.uint8), (90, 1))


class ReferenceGradeTests(unittest.TestCase):
    def test_levels_and_per_shot_stability(self):
        base = gradient()
        ref = gradient(20, 232)
        y = np.repeat(np.repeat(base, 2, 0), 2, 1)
        original = y.copy()
        table, gain, note = shot_grade([y, y, 255-y], ref, strength=1)
        np.testing.assert_array_equal(table, shot_grade(y, ref, strength=1)[0])
        np.testing.assert_array_equal(y, original)
        self.assertEqual(note["sample"], (160, 90))
        self.assertEqual(note["source"]["frames"], 3)
        self.assertEqual(table.shape, (256,))
        self.assertEqual(table.dtype, np.uint8)
        self.assertGreater(gain, 1)
        self.assertLess(table[64], 64)
        self.assertGreater(table[190], 190)
        json.dumps(note, allow_nan=False)

    def test_margin_and_matching_identity(self):
        pic = gradient()
        marked = pic.copy()
        marked[:11] = 255
        marked[73:] = 0
        table, gain, _ = shot_grade(pic, marked)
        np.testing.assert_array_equal(table, np.clip(np.arange(256), 16, 235))
        self.assertEqual(gain, 1)

    def test_protection_and_no_reference(self):
        pic = gradient()
        table, gain, _ = shot_grade(pic)
        for kwargs in [dict(portrait=True), dict(mist=True)]:
            small, sat, _ = shot_grade(pic, **kwargs)
            self.assertGreater(small[64], table[64])
            self.assertLess(small[190], table[190])
            self.assertLess(sat, gain)
        flat = np.full_like(pic, 200)
        for tab, sat, note in [shot_grade(pic, strength=0), shot_grade(pic, flat), shot_grade(flat)]:
            np.testing.assert_array_equal(tab, np.clip(np.arange(256), 16, 235))
            self.assertEqual(sat, 1.)
            self.assertIn(note["reason"], ("flat", "disabled"))

    def test_bounded_legal_curves(self):
        for y in (gradient(0, 60), gradient(80, 120), gradient(180, 255),
                  np.where(gradient() > 100, 220, 190).astype(np.uint8)):
            for ref in (None, gradient(0, 40), gradient(160, 250), gradient(16, 235)):
                table = shot_grade(y, ref, strength=1)[0]
                self.assertEqual((table[16], table[235]), (16, 235))
                self.assertGreaterEqual(np.diff(table.astype(int)).min(), 0)
                self.assertLessEqual(np.diff(table.astype(int)).max(), 3)
                self.assertLessEqual(np.max(abs(table-np.clip(np.arange(256), 16, 235))), 24)

    def test_chroma(self):
        y = gradient()
        uv = (np.full((45, 80), 119, np.uint8), np.full((45, 80), 150, np.uint8))
        vivid = (uv[0], np.full_like(uv[1], 213))
        _, sat, note = shot_grade([y, y], y, uv=[uv, uv], reference_uv=vivid, strength=1)
        self.assertAlmostEqual(sat, 1.27, places=6)
        json.dumps(note, allow_nan=False)
        self.assertLess(shot_grade(y, y, uv=vivid, reference_uv=uv)[1], 1)
        near_clip = (uv[0], np.full_like(uv[1], 239))
        self.assertEqual(shot_grade(y, uv=near_clip)[1], 1.)
        for gain in [0, .9, 1, sat, 1.5]:
            tab = chroma_lut(gain)
            self.assertEqual(tab[128], 128)
            self.assertGreaterEqual(np.diff(tab.astype(int)).min(), 0)
            self.assertGreaterEqual(tab.min(), 16)
            self.assertLessEqual(tab.max(), 240)
            np.testing.assert_array_equal(tab[16:241].astype(int) + tab[240:15:-1], 256)

    def test_invalid_inputs(self):
        y = gradient()
        for bad in (None, [], y.astype(float), y[:10], y[:, :, None]):
            with self.assertRaises(ValueError):
                shot_grade(bad)
        for kwargs in [dict(strength=float("nan")), dict(strength=True), dict(strength=2),
                       dict(mist="false"), dict(portrait=0), dict(reference=y[:, :60]),
                       dict(uv=(y, y[:60])), dict(reference_uv=(y, y)), dict(uv=[])]:
            with self.assertRaises(ValueError):
                shot_grade(y, **kwargs)
        for bad in (-1, 2., float("nan"), True):
            with self.assertRaises(ValueError):
                chroma_lut(bad)


if __name__ == "__main__":
    unittest.main()
