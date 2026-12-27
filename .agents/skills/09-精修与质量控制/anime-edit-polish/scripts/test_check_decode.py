"""Run without a GPU. Test the exact frame comparisons and failure handling."""
from contextlib import redirect_stdout
from fractions import Fraction
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_decode as check


def hashes(n, tick=1):
    header = f"#hash: MD5\n#tb 0: 1/{tick * 24}\n#dimensions 0: 4x2\n"
    return header + "".join(f"0, {i*tick}, {i*tick}, {tick}, 12, {i:032x}\n" for i in range(n))


class DecodeTests(unittest.TestCase):
    def test_equivalent_times(self):
        data = check.parse_hashes(hashes(5))
        self.assertEqual(check.compare(data, check.parse_hashes(hashes(5, 512)))["status"], "match")

    def test_spans(self):
        base = check.parse_hashes(hashes(6))
        test = check.parse_hashes(hashes(6))
        for i in (1, 2, 5):
            test[1][i] = (*test[1][i][:2], "f" * 32)
        result = check.compare(base, test)
        self.assertEqual(result["different_frames"], 3)
        self.assertEqual(result["ranges"], [
            dict(first=1, last=2, start_s=0.041667, end_exclusive_s=0.125),
            dict(first=5, last=5, start_s=0.208333, end_exclusive_s=0.25)])

    def test_frame_count_time_size(self):
        base = check.parse_hashes(hashes(5))
        for other in [check.parse_hashes(hashes(4)), ("2x4", base[1])]:
            self.assertEqual(check.compare(base, other)["status"], "mismatch")
        test = check.parse_hashes(hashes(5))
        test[1][4] = (Fraction(5, 24), *test[1][4][1:])
        self.assertEqual(check.compare(base, test)["index"], 4)

    def test_invalid_frames(self):
        for text in [hashes(0), hashes(1).replace("12,", "6,"), hashes(1)[:-5], hashes(1) * 2]:
            with self.assertRaises(ValueError):
                check.parse_hashes(text)

    def test_hardware_is_mandatory(self):
        for backend in check.HW:
            with patch.object(check.subprocess, "run") as run:
                run.return_value.returncode = 1
                run.return_value.stderr = "[error] No device available for decoder"
                with self.assertRaises(check.Unsupported):
                    check.decode("ffmpeg", "file.mp4", backend)
                command = run.call_args.args[0]
                if backend == "cuvid":
                    self.assertIn("h264_cuvid", command)
                else:
                    self.assertIn("-hwaccel_output_format", command)
                    self.assertIn("hwdownload,format=nv12,format=yuv420p", command)

    def test_nonzero_exit_and_multiple_backends(self):
        data = check.parse_hashes(hashes(2))
        for issue, expected, status in [(check.parse_hashes(hashes(1)), 1, "mismatch"),
                                        (check.Unsupported("no GPU"), 2, "unsupported"),
                                        (ValueError("bad frame"), 2, "error")]:
            args = ["check_decode", __file__, "--backend", "cuvid", "--backend", "dxva2"]
            with patch.object(sys, "argv", args), patch.object(check, "decode", side_effect=[data, issue, data]):
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(check.main(), expected)
                report = json.loads(output.getvalue())
                self.assertFalse(report["ok"])
                self.assertEqual(report["checks"]["cuvid"]["status"], status)
                self.assertEqual(report["checks"]["dxva2"]["status"], "match")


if __name__ == "__main__":
    unittest.main()
