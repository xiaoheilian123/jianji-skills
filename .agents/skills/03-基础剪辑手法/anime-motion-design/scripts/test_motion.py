"""Run with python -I -B -X utf8 test_motion.py."""
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from motion import Motion, SpeedCurve


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.canvas = Image.new("RGBA", (10, 10), (240, 30, 20, 255))

    def test_default_and_single_key(self):
        self.assertEqual(Motion({}, 2).apply(self.canvas, 1), self.canvas)
        track = Motion({"keyframes": [{"time": 1, "opacity": 0.25}]}, 2)
        for t in (0, 1, 2):
            self.assertEqual(track.apply(self.canvas, t).getpixel((0, 0))[3], 64)
        self.assertEqual(self.canvas.getpixel((0, 0))[3], 255)

    def test_sparse_tracks_and_transparent_edges(self):
        track = Motion({"keyframes": [
            {"time": 0, "x": 0, "opacity": 0.5},
            {"time": 1, "y": 0.2},
            {"time": 2, "x": 0.6, "opacity": 1}
        ]}, 2)
        result = track.apply(self.canvas, 1)
        self.assertEqual(result.size, self.canvas.size)
        self.assertEqual(result.getbbox(), (3, 2, 10, 10))
        self.assertEqual(result.getpixel((3, 2))[3], 191)

    def test_rotation_and_scale_at_anchor(self):
        marker = Image.new("RGBA", self.canvas.size)
        marker.putpixel((7, 4), (255, 255, 255, 255))
        turn = Motion({"keyframes": [{"time": 0, "rotation": 90}]}, 1)
        self.assertEqual(turn.apply(marker, 0).getpixel((5, 7))[3], 255)
        small = Motion({"anchor": [1, 0], "keyframes": [{"time": 0, "scale": 0.5}]}, 1)
        self.assertEqual(small.apply(self.canvas, 0).getbbox(), (5, 0, 10, 5))

    def test_easing_presets_and_bezier_x(self):
        frames = [{"time": 0, "opacity": 0}, {"time": 1, "opacity": 1}]
        for easing, expected in (("linear", 0.25), ("ease_in", 0.0625),
                                 ("ease_out", 0.4375), ("ease_in_out", 0.15625),
                                 ([0.1, 0.1, 0.4, 0.4], 0.25)):
            with self.subTest(easing=easing):
                track = Motion({"easing": easing, "keyframes": frames}, 1)
                alpha = track.apply(self.canvas, 0.25).getpixel((0, 0))[3]
                self.assertAlmostEqual(alpha / 255, expected, delta=1/255)

    def test_invalid(self):
        frame = {"time": 0, "scale": 1}
        for spec in [None, {"foo": 1}, {"anchor": [0, 2]}, {"keyframes": []},
                     {"keyframes": [frame, frame]}, {"keyframes": [{"time": 0}]},
                     {"keyframes": [frame], "easing": [0, 0, 1, 4]},
                     {"keyframes": [frame], "easing": "misspelled"}]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                Motion(spec, 1)
        for invalid in ({"scale": 0}, {"opacity": 1.1}, {"x": True}, {"y": "1"},
                        {"rotation": float("nan")}, {"time": 2}, {"oops": 0}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                Motion({"keyframes": [frame | invalid]}, 1)


class SpeedTests(unittest.TestCase):
    def test_unretimed(self):
        curve = SpeedCurve(None, 1.4)
        self.assertEqual(curve.duration, 1.4)
        for t in (0, 0.5, 1.4):
            self.assertEqual(curve.source_time(t), t)

    def test_speed_ramp(self):
        curve = SpeedCurve([{"time": 0, "speed": 0.5}, {"time": 2, "speed": 1.5}], 2)
        self.assertEqual(curve.duration, 2)
        for t in (0, 0.5, 1, 1.5, 2):
            self.assertAlmostEqual(curve.source_time(t), 0.5*t + 0.25*t*t)

    def test_hold_and_acceleration(self):
        curve = SpeedCurve([{"time": 0, "speed": 2}, {"time": 1, "speed": 0},
                            {"time": 2, "speed": 0}, {"time": 3, "speed": 2}], 2)
        self.assertEqual(curve.duration, 3)
        offsets = [curve.source_time(i/2) for i in range(7)]
        self.assertEqual(offsets, [0, 0.75, 1, 1, 1, 1.25, 2])

    def test_invalid(self):
        start = {"time": 0, "speed": 1}
        end = {"time": 2, "speed": 1}
        for spec in ([], [start], [start, start], [end, start], [start, {"time": 1}],
                     [start, end | {"speed": -1}], [start, end | {"speed": 2}],
                     [start, end | {"other": 2}], [start, end | {"speed": float("inf")}]):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                SpeedCurve(spec, 2)


class ReadableMotionTests(unittest.TestCase):
    def test_phase(self):
        from motion import focus_progress
        p = [focus_progress(i, 33, 9, 8) for i in range(33)]
        self.assertEqual((p[0], p[-1]), (0, 1))
        self.assertLess(p[9], .1)
        self.assertGreater(p[24], .9)
        self.assertTrue(all(x <= y for x, y in zip(p, p[1:])))
        with self.assertRaises(ValueError):
            focus_progress(0, 10, 5, 4)

    def test_fit(self):
        from motion import cover_zoom
        self.assertEqual(cover_zoom([16, 9], (.5, .5), (0, 0), 0), 1)
        self.assertAlmostEqual(cover_zoom([16, 9], (.5, .5), (.1, 0), 0), 1.2)
        self.assertAlmostEqual(cover_zoom([16, 9], (.5, .5), (0, 0), 90), 16/9)

    def test_motion_or_unknown(self):
        from motion import measure_motion
        import numpy as np
        a = np.zeros((120, 180), np.uint8)
        self.assertIsNone(measure_motion(a, a))
        a[:] = np.random.default_rng(46).integers(0, 256, a.shape, np.uint8)
        m = measure_motion(a, np.roll(a, 3, axis=1))
        self.assertAlmostEqual(m["dx"], 3/180, delta=.002)
        self.assertAlmostEqual(m["zoom"], 1., delta=.005)


if __name__ == "__main__":
    unittest.main()
