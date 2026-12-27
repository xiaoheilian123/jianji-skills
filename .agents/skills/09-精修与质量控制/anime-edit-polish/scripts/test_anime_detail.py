"""Use the optical tracking environment and a local pair of verified Anime4K shaders."""
import argparse
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anime_detail import Anime4K, detail_check, intermediate, interpolation_check


WEIGHT_DIR = Path(".runtime/anime4k")


def drawing():
    frame = np.zeros((196, 214, 3), np.uint8)
    cv.rectangle(frame, (60, 50), (140, 140), (110, 180, 220), -1)
    cv.line(frame, (30, 10), (190, 150), (255, 210, 110), 2)
    cv.line(frame, (10, 190), (190, 20), (25, 140, 55), 1)
    return frame


class DetailTests(unittest.TestCase):
    def test_detail_check(self):
        rgb = drawing()
        linear = cv.resize(rgb, (428, 392), interpolation=cv.INTER_LINEAR)
        bicubic = cv.resize(rgb, (428, 392), interpolation=cv.INTER_CUBIC)
        up = Anime4K(WEIGHT_DIR, .35)(rgb)
        report = detail_check(rgb, bicubic, up)
        self.assertEqual(report["source_size"], [214, 196])
        self.assertEqual(report["output_size"], [428, 392])
        self.assertGreater(report["candidate"]["edge"], 0)
        json.dumps(report, allow_nan=False)
        self.assertEqual(detail_check(rgb, linear, linear)["reason"], "no_gain")
        self.assertEqual(detail_check(rgb, linear, up, protected=True)["reason"], "protected")
        self.assertEqual(detail_check(rgb, linear, 255-linear)["reason"], "drift")
        blurred = cv.GaussianBlur(bicubic, (9, 9), 2.)
        self.assertEqual(detail_check(rgb, bicubic, blurred)["reason"], "softer")
        blank = np.full_like(rgb, 3)
        self.assertEqual(detail_check(blank, blank, blank-2)["reason"], "clipping")
        noise = np.full_like(rgb, 100)
        noise[::2, ::2] += 6
        base = np.full_like(rgb, 100)
        self.assertEqual(detail_check(base, base, noise)["reason"], "overshoot")
        with self.assertRaises(ValueError):
            detail_check(rgb, linear, rgb)
        with self.assertRaises(ValueError):
            detail_check(rgb, linear[1:], linear[1:])

    def test_hold_out_real_pose(self):
        rgb = drawing()
        right = np.roll(rgb, 4, axis=1)
        known = np.roll(rgb, 2, axis=1)
        trial = interpolation_check(rgb, known, right, .5, eligible=True)
        self.assertEqual(trial["reason"], "candidate")
        self.assertLess(trial["trial_mae"], trial["nearest_mae"])
        json.dumps(trial, allow_nan=False)
        hold = interpolation_check(rgb, rgb, right, .5, eligible=True)
        self.assertEqual(hold["reason"], "no_gain")
        protected = interpolation_check(rgb, known, right, .5, eligible=False)
        self.assertEqual(protected["reason"], "protected")
        self.assertNotIn("trial_mae", protected)
        with self.assertRaises(ValueError):
            interpolation_check(rgb, known[1:], right, .5, eligible=True)

    def test_rgb_edges_against_original_network(self):
        # Reference values from the original network with FP16 weights under ONNX Runtime CPU.
        rgb = np.full((128, 176, 3), (186, 111, 41), dtype=np.uint8)
        cv.rectangle(rgb, (32, 28), (96, 96), (30, 201, 190), -1)
        cv.line(rgb, (16, 25), (139, 99), (244, 88, 16), 2)
        up = Anime4K(WEIGHT_DIR, .81)(rgb)
        self.assertEqual(up.shape, (256, 352, 3))
        self.assertEqual(up.dtype, np.uint8)
        np.testing.assert_allclose(up[55:58, 122], [[173,136,76], [57,191,167], [0,213,208]], atol=1)
        np.testing.assert_allclose(up[64:67, 64], [[0,201,183], [57,154,120], [229,75,10]], atol=1)
        np.testing.assert_allclose(up[160, 191:194], [[20,209,200], [3,216,207], [62,196,171]], atol=1)

    def test_tile_seams_and_strength(self):
        rgb = np.roll(drawing(), (106, 118), axis=(0, 1))
        engine = Anime4K(WEIGHT_DIR, .81)
        result = engine(rgb)
        np.testing.assert_allclose(result, engine._tile(rgb), atol=1)
        self.assertFalse(np.array_equal(result, Anime4K(WEIGHT_DIR, 0)(rgb)))
        self.assertFalse(np.array_equal(result, cv.resize(rgb, (428, 392))))

    def test_invalid_weights_and_inputs(self):
        with patch.object(Path, "read_bytes", return_value=b"unverified"):
            with self.assertRaisesRegex(ValueError, "权重校验失败"):
                Anime4K(WEIGHT_DIR, .81)
        for value in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                Anime4K(WEIGHT_DIR, value)
            with self.assertRaises(ValueError):
                intermediate(drawing(), drawing(), value, eligible=True)
        with self.assertRaises(ValueError):
            intermediate(drawing(), drawing()[:-1], .5, eligible=True)
        with self.assertRaises(ValueError):
            intermediate(drawing(), drawing(), .5, eligible="false")
        with self.assertRaises(ValueError):
            intermediate(drawing().astype(float), drawing(), .5, eligible=True)

    def test_protected_static_and_unstable(self):
        left = drawing()
        moved = np.roll(left, 4, axis=1)
        for right, phase, eligible, reason in [
            (moved, 0, True, "protected"), (moved, 1, True, "protected"),
            (moved, .5, False, "protected"), (left, .5, True, "static_or_jump"),
            (255 - left, .5, True, "static_or_jump"), (left[::-1], .5, True, "unstable"),
        ]:
            candidate, stats = intermediate(left, right, phase, eligible=eligible)
            self.assertIsNone(candidate)
            self.assertEqual(stats["reason"], reason)

    def test_bidirectional_translation(self):
        left = drawing()
        right = np.roll(left, 4, axis=1)
        for offset in (1, 2, 3):
            result, stats = intermediate(left, right, offset / 4, eligible=True)
            self.assertEqual(stats["reason"], "candidate")
            self.assertEqual(result.shape, left.shape)
            self.assertEqual(result.dtype, left.dtype)
            expected = np.roll(left, offset, axis=1)
            self.assertLess(float(cv.absdiff(result, expected).mean()), .3)
        np.testing.assert_array_equal(left, drawing())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--weights", type=Path, default=WEIGHT_DIR)
    args, other = parser.parse_known_args()
    WEIGHT_DIR = args.weights
    unittest.main(argv=[sys.argv[0], *other])
