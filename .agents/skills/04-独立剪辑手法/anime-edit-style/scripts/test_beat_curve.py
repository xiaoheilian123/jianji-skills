"""Exercise the three example curves against the storyboard speed integrator."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from beat_curve import fit_curve
from motion import SpeedCurve


class BeatCurveTests(unittest.TestCase):
    def test_push_two_clear_sections(self):
        curve = fit_curve("push", [10, 11.2], [3.52, 3.94, 4.36])
        fitted = SpeedCurve(curve, 1.2)
        self.assertAlmostEqual(fitted.duration, 0.84)
        self.assertEqual([i for i, p in enumerate(curve) if p["time"] == 0.42], [4])
        speeds = fitted.speeds
        self.assertGreater(speeds[0], speeds[2])
        self.assertGreater(speeds[4], speeds[3])
        self.assertGreater(speeds[5], speeds[-1])
        self.assertAlmostEqual(fitted.distances[-1], 1.2)

    def test_turn_unequal_beats(self):
        fitted = SpeedCurve(fit_curve("turn", [2, 2.8], [4.36, 4.78, 5.21]), 0.8)
        self.assertAlmostEqual(fitted.duration, 0.85)
        self.assertAlmostEqual(fitted.source_time(0.42), 0.8 * 0.42 / 0.85)
        self.assertGreater(fitted.speeds[3], fitted.speeds[2])
        self.assertGreater(fitted.speeds[3], fitted.speeds[4])
        self.assertGreater(fitted.speeds[-1], fitted.speeds[-2])

    def test_single_beat_cli(self):
        command = [sys.executable, "-I", "-B", "-X", "utf8", Path(__file__).with_name("beat_curve.py"),
                   "turn", "--source", "2", "2.4", "--beats", "4.36", "4.78"]
        result = json.loads(subprocess.check_output(command))
        self.assertEqual(set(result), {"speed_curve"})
        fitted = SpeedCurve(result["speed_curve"], 0.4)
        self.assertAlmostEqual(fitted.duration, 0.42)
        self.assertAlmostEqual(fitted.source_time(0.21), 0.2)
        self.assertGreater(fitted.speeds[0], fitted.speeds[1])
        self.assertGreater(fitted.speeds[-1], fitted.speeds[-2])

    def test_reject_invalid_intervals(self):
        for mode, src, beats in [
            ("push", [0, 1], [0, 1]), ("turn", [0, 1], [0, 1, 2, 3]),
            ("turn", [1, 1], [0, 1]), ("turn", [0, 1], [0, 0.5, 0.4]),
            ("turn", [0, 1], [-1, 0]), ("turn", [0, float("inf")], [0, 1]),
            ("turn", [0, 1], [0, float("nan")]),
        ]:
            with self.subTest(mode=mode, src=src, beats=beats), self.assertRaises(ValueError):
                fit_curve(mode, src, beats)


if __name__ == "__main__":
    unittest.main()
