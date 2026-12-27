"""Verify the default review command and legacy Python callers without a GPU."""
from argparse import Namespace
from contextlib import redirect_stdout
from fractions import Fraction
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review


class ReviewDecode(unittest.TestCase):
    def setUp(self):
        video = dict(index=0, codec_type="video", codec_name="h264", width=160, height=96,
                     avg_frame_rate="24/1", duration="1")
        probe = Namespace(stdout=json.dumps(dict(streams=[video], format={})))
        self.enterContext(patch.object(review, "run", side_effect=[probe, Namespace(stderr="")]))
        self.enterContext(patch.object(review, "executable", return_value="ffmpeg"))
        self.decode = self.enterContext(patch.object(review.check_decode, "decode"))
        self.frame = ("160x96", [(Fraction(i, 24), Fraction(1, 24), "a"*32) for i in range(24)])
        self.decode.return_value = self.frame

    def command(self, *extra):
        args = ["review.py", __file__, "--allow-silent", *extra]
        with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()) as out:
            code = review.main()
        return code, json.loads(out.getvalue())

    def test_default_review_includes_hardware(self):
        code, data = self.command()
        self.assertEqual(code, 0)
        self.assertTrue(data["ok"] and data["decoded"] and data["decode_check"]["ok"])
        expected = ["d3d11va", "dxva2", "cuvid"] if sys.platform == "win32" else ["cuvid"]
        self.assertEqual([c.args[2] for c in self.decode.call_args_list], [None, *expected])

    def test_mismatch_blocks_even_when_media_decodes(self):
        bad = self.frame[1].copy()
        bad[12] = (*bad[12][:2], "b"*32)
        self.decode.side_effect = [self.frame, ("160x96", bad), self.frame]
        code, data = self.command("--backend", "d3d11va", "--backend", "dxva2")
        self.assertEqual(code, 1)
        self.assertTrue(data["decoded"])
        self.assertFalse(data["ok"])
        rows = data["decode_check"]["checks"]
        self.assertEqual(rows["d3d11va"]["ranges"][0]["start_s"], 0.5)
        self.assertEqual(rows["dxva2"]["status"], "match")

    def test_no_gpu_is_unverified(self):
        self.decode.side_effect = [self.frame, review.check_decode.Unsupported("no device")]
        code, data = self.command("--backend", "cuvid")
        self.assertEqual(code, 1)
        self.assertFalse(data["ok"])
        self.assertEqual(data["decode_check"]["checks"]["cuvid"]["status"], "unsupported")

    def test_missing_reference_is_not_a_pass(self):
        self.decode.side_effect = review.check_decode.Unsupported("other format")
        code, data = self.command()
        self.assertEqual(code, 1)
        self.assertEqual(data["decode_check"]["software"]["status"], "unsupported")
        self.assertFalse(data["ok"])

    def test_existing_checks_still_apply(self):
        code, data = self.command("--size", "3840x2160")
        self.assertTrue(data["decode_check"]["ok"])
        self.assertIn("Expected size 3840x2160", data["errors"])
        self.assertEqual(code, 1)

    def test_project_namespace(self):
        args = Namespace(film=Path(__file__), srt=[], bin_dir=None, fps="24", size=None,
                         duration=1, allow_silent=True, allow_overlap=False)
        result = dict(errors=[], warnings=[])
        review.review(args, result)
        self.assertFalse(result["errors"])
        self.assertTrue(result["decode_check"]["checks"])


if __name__ == "__main__":
    unittest.main()
