"""Exercise the version checker on short local FFmpeg fixtures."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(skill_dir("anime-edit-director") / "scripts"))
from workflow import LOCAL_BIN
sys.path.insert(0, str(HERE))
from compare_versions import compare_shots, shot_metrics


class ShotMetrics(unittest.TestCase):
    def test_absolute_half_open_ranges_and_plateaus(self):
        y = [255, 220, 230, 249, 249, 100, 80, 50, 225, 255]
        d = [10, 0, 10, 10, 4, 10, 10, 8, 9, 10]
        m = shot_metrics(y, d, 1, 9)
        self.assertEqual(m["center_luma"], (249+249+100+80+50)/5)
        self.assertEqual(m["entry_delta"], 220-m["center_luma"])
        self.assertEqual(m["exit_delta"], 225-m["center_luma"])
        self.assertEqual(m["white_ranges"], [[2, 5], [8, 9]])
        self.assertEqual(m["white_peaks"], [3, 8])
        self.assertEqual((m["dark_frame"], m["peak_frame"]), (7, 3))
        self.assertEqual(m["clear_ranges"], [[2, 4], [5, 7], [8, 9]])
        self.assertEqual(m["first_clear"], 2)

    def test_flat_center_does_not_prove_focus(self):
        m = shot_metrics([40, 0, 90], [8, 0, 9], 1, 2)
        self.assertIsNone(m["first_clear"])
        self.assertIsNone(m["clear_threshold"])
        self.assertEqual(m["clear_ranges"], [])
        self.assertEqual(m["entry_delta"], 0)

    def test_versions_share_the_same_windows(self):
        a = [130] + [100]*5 + [120]
        b = [110] + [100]*5 + [140]
        v = {"reference": (a+b, [2]*14), "plain": ([101]*14, [1]*14)}
        result = compare_shots(v, [(0, 7), (7, 14)], white=125)
        self.assertEqual(result["reference"]["both_above"], 1)
        self.assertEqual(result["reference"]["entry_median"], 20)
        self.assertEqual(result["reference"]["exit_median"], 30)
        self.assertEqual(result["reference"]["shots"][1]["white_peaks"], [13])
        self.assertEqual(result["plain"]["both_above"], 0)
        with self.assertRaises(ValueError):
            compare_shots(v, [(0, 7), (6, 14)])

    def test_reject_bad_measurements(self):
        for args in (([256], [1], 0, 1), ([0], [float("nan")], 0, 1),
                     ([0], [1, 2], 0, 1), ([1], [1], False, 1), ([1], [1], 1, 1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                shot_metrics(*args)
        for options in (dict(white=256), dict(clear_ratio=0), dict(clear_ratio=1.1)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                shot_metrics([1], [1], 0, 1, **options)


class CompareVersions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ff = shutil.which("ffmpeg") or shutil.which(str(LOCAL_BIN / "ffmpeg"))
        if not ff:
            raise FileNotFoundError("FFmpeg required")
        cls.bin_dir = Path(ff).parent
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name)

        def generate(name, *args):
            subprocess.run([ff, "-nostdin", "-v", "error", "-n", *args, cls.root / name], check=True)

        def clip(name, frames=10, tone=440, scale=10000, color="red"):
            generate(name, "-f", "lavfi", "-i", f"color={color}:s=64x48:r=10:d={frames / 10}",
                     "-f", "lavfi", "-i", f"sine=f={tone}:r=48000:d=1", "-c:v", "mpeg4",
                     "-video_track_timescale", str(scale), "-c:a", "aac")

        clip("base.mp4")
        clip("grade.mp4", scale=90000, color="blue")
        clip("short.mp4", frames=9)
        clip("other.mp4", tone=880)
        base = cls.root / "base.mp4"
        generate("shift.mp4", "-i", base, "-itsoffset", "0.125", "-i", base,
                 "-map", "0:v:0", "-map", "1:a:0", "-c", "copy")
        generate("silent.mp4", "-i", base, "-an", "-c", "copy")
        for label in ("a", "b"):
            (cls.root / f"{label}.srt").write_text(f"1\n00:00:00,000 --> 00:00:00,500\n{label}\n", "utf8")

    def check_clip(self, target, expected, *extra):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", HERE / "compare_versions.py",
               self.root / "base.mp4", self.root / target, "--bin-dir", self.bin_dir, "--lock-audio", *extra]
        p = subprocess.run(cmd, capture_output=True)
        self.assertEqual(p.returncode, 0 if expected else 1, (p.stdout, p.stderr))
        data = json.loads(p.stdout)
        self.assertIs(data["ok"], expected)
        return data

    def test_equivalent_timebases_and_different_pixels(self):
        data = self.check_clip("grade.mp4", True)
        self.assertEqual(data["checks"]["video_timing"]["counts"], [10, 10])

    def test_one_missing_frame(self):
        data = self.check_clip("short.mp4", False)
        self.assertEqual(data["checks"]["video_timing"]["counts"], [10, 9])

    def test_audio_moved_without_reencoding(self):
        data = self.check_clip("shift.mp4", False)
        fields = data["checks"]["aac_packets"]["first_difference"]["fields"]
        self.assertIn("pts", fields)
        self.assertNotIn("sha256", fields)

    def test_audio_replaced(self):
        data = self.check_clip("other.mp4", False)
        self.assertIn("sha256", data["checks"]["aac_packets"]["first_difference"]["fields"])

    def test_missing_locked_track(self):
        self.assertIn("audio stream", self.check_clip("silent.mp4", False)["error"])

    def test_changed_srt(self):
        data = self.check_clip("grade.mp4", False, "--srt", self.root / "a.srt", self.root / "b.srt")
        self.assertFalse(data["checks"]["srt_1"]["equal"])

    def test_refuse_same_file(self):
        self.assertIn("different video files", self.check_clip("base.mp4", False)["error"])


if __name__ == "__main__":
    unittest.main()
