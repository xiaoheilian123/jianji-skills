"""Regression checks for the installation verdict. No media or GPU required."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import smoke_test as smoke


class TrialTests(unittest.TestCase):
    def setUp(self):
        reference = {"frames": 120, "dimensions": "1280x720"}
        checks = {name: dict(reference, status="match", different_frames=0, ranges=[]) for name in smoke.HW}
        self.report = dict(scope="technical", decoded=True, video="h264", audio="aac", fps=30,
                           size="1280x720", duration=4, peak_dbfs=-20, ok=True, errors=[],
                           decode_check=dict(software=reference, checks=checks, ok=True))
        self.checks = checks

    def test_full_match(self):
        self.assertEqual(smoke.verify_review(self.report, 0), [])

    def test_unsupported_is_pending_and_cannot_hide_other_errors(self):
        self.checks["cuvid"] = dict(status="unsupported", error="No device available")
        self.report["ok"] = self.report["decode_check"]["ok"] = False
        self.report["errors"] = ["cuvid: unsupported. See decode_check.checks.cuvid"]
        self.assertEqual(smoke.verify_review(self.report, 1), ["cuvid"])
        self.assertFalse(self.report["ok"])
        with self.assertRaises(ValueError):
            smoke.verify_review(self.report, 0)
        self.report["errors"].append("Video changed during review")
        with self.assertRaises(ValueError):
            smoke.verify_review(self.report, 1)

    def test_missing_or_bad_decode_must_stop(self):
        for status in ("mismatch", "error"):
            with self.subTest(status=status), self.assertRaises(ValueError):
                self.checks["cuvid"] = dict(status=status)
                smoke.verify_review(self.report, 1)
        del self.checks["cuvid"]
        with self.assertRaises(ValueError):
            smoke.verify_review(self.report, 0)

    def test_wrong_specs_and_silent_audio_must_stop(self):
        for key, bad in (("peak_dbfs", -91), ("fps", 24), ("duration", 3.9), ("audio", None)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                smoke.verify_review(dict(self.report, **{key: bad}), 0)
        self.report["decode_check"]["software"]["frames"] = 119
        with self.assertRaises(ValueError):
            smoke.verify_review(self.report, 0)

    def test_wipe_must_move_from_right_to_left(self):
        blue, red = bytes((0, 0, 255)) * 4, bytes((255, 0, 0)) * 4
        def sample(left, right):
            return blue * 8 + (left + right) * 4 + red * 8
        smoke.verify_wipe(sample(blue, red))
        for pixels in (sample(red, blue), sample(blue, blue), sample(red, red), b""):
            with self.assertRaises(ValueError):
                smoke.verify_wipe(pixels)


if __name__ == "__main__":
    unittest.main()
