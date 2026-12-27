"""Check short word sequencing, styling and the actual qtrle title layer."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_titles import FF, WF
from title_styles import styled_glyph

FONT = "C:/Windows/Fonts/msyh.ttc"
SCRIPT = HERE / "flash_words.py"


def plan(**options):
    from flash_words import make_titles
    args = dict(width=320, height=160, fps=30, frames=240, first=10, stop=220,
                words=[f"旅途{i:02d}" for i in range(70)], font=FONT, size=26)
    return make_titles(**(args | options))


class FlashWordsTest(unittest.TestCase):
    def test_seventy_words_and_offset(self):
        spec = plan()
        self.assertEqual(spec["duration"], 8)
        self.assertEqual(len(spec["cues"]), 70)
        for i, c in enumerate(spec["cues"]):
            self.assertEqual((c["text"], c["x"], c["y"]), (f"旅途{i:02d}", 160, 80))
            self.assertEqual((c["start"], c["end"]), ((10+3*i)/30, (13+3*i)/30))
            self.assertNotIn("parts", c)

    def test_cumulative_rounding_and_weights(self):
        for weights, expected in [(None, [4, 7, 11, 14]), ([1, 2, 2], [4, 6, 10, 14])]:
            spec = plan(first=4, stop=14, fps=29.97, words=["向前", "向前", "出发"], weights=weights)
            cues = spec["cues"]
            self.assertEqual([c["text"] for c in cues], ["向前", "向前", "出发"])
            self.assertEqual([round(c["start"]*29.97) for c in cues], expected[:-1])
            self.assertEqual([round(c["end"]*29.97) for c in cues], expected[1:])

    def test_invalid_plans(self):
        for override in (dict(stop=79), dict(first=-1), dict(stop=241), dict(frames=240.1),
                         dict(fps=True), dict(words=[]), dict(words=["未\n完"]), dict(words=[" "]),
                         dict(words=["结束-->"]), dict(weights=[1]), dict(weights=[True]*70),
                         dict(weights=[0]*70), dict(weights=[float("nan")]*70),
                         dict(weights=[1, 1000], words=["一", "二"]), dict(size=0),
                         dict(spacing=-2), dict(glow=65), dict(color="white"),
                         dict(x=56, glow=12), dict(font="//bad/share.ttf")):
            with self.subTest(override=override), self.assertRaises(ValueError):
                plan(**override)

    def test_ink_spacing_and_halo(self):
        ft = ImageFont.truetype(FONT, 32)
        def glyph(**options):
            part = dict(text="向前走", x=160, y=80, color="#ff0000", **options)
            return styled_glyph(part, ft, ImageFont.truetype, FONT, (320, 160))
        narrow, _ = glyph(spacing=1)
        wide, _ = glyph(spacing=7)
        self.assertEqual(wide.width-narrow.width, 12)
        lit, (l,t,r,b) = glyph(spacing=7, glow=4)
        self.assertLessEqual(abs(l+r-320), 1)
        self.assertLessEqual(abs(t+b-160), 1)
        self.assertEqual((lit.width, lit.height), (wide.width+24, wide.height+24))
        self.assertIn((255, 0, 0, 255), lit.get_flattened_data())
        self.assertTrue(any(r == g == b == 255 and 0 < a < 255
                            for r,g,b,a in lit.get_flattened_data()))
        for bad in (dict(spacing=True), dict(glow=float("nan")), dict(glow=3, stripes={}),
                    dict(spacing=2, bilingual={"translation": "GO"})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                glyph(**bad)

    def test_cli_render_no_overwrite(self):
        with tempfile.TemporaryDirectory(prefix="flash_words_") as folder:
            root = Path(folder)
            words = root/"词表.txt"
            words.write_text("风起\n云涌\n日出\n", encoding="utf-8-sig")
            out = root/"字幕.json"
            cmd = [sys.executable, "-I", "-B", "-X", "utf8", SCRIPT, words, out,
                   "--width", "320", "--height", "160", "--fps", "30", "--frames", "12",
                   "--first", "2", "--stop", "10", "--font", FONT, "--size", "32",
                   "--spacing", "6", "--glow", "4", "--color", "#FF0000", "--weights", "1", "2", "1"]
            def run(*args):
                return subprocess.run(args, cwd=root, capture_output=True, encoding="utf8", timeout=45)
            p = run(*cmd)
            self.assertEqual(p.returncode, 0, p.stderr)
            orig = out.read_bytes()
            self.assertEqual(json.loads(orig)["cues"][1]["text"], "云涌")
            self.assertNotEqual(run(*cmd, "--size", "24").returncode, 0)
            self.assertEqual(out.read_bytes(), orig)
            p = run(*WF, "titles", out, "render", "--layer")
            self.assertEqual(p.returncode, 0, p.stderr)
            srt = (root/"render/titles.srt").read_text(encoding="utf-8-sig")
            self.assertEqual(srt.splitlines()[2::4], ["风起", "云涌", "日出"])
            raw = subprocess.check_output([*FF, "-i", root/"render/titles.mov",
                                           "-pix_fmt", "rgba", "-f", "rawvideo", "-"], timeout=45)
            stride = 320*160*4
            self.assertEqual(len(raw), 12*stride)
            frames = [raw[i:i+stride] for i in range(0, len(raw), stride)]
            self.assertEqual(len(set(frames)), 4)
            self.assertEqual([i for i in range(1,12) if frames[i-1] != frames[i]], [2,4,8,10])
            self.assertEqual(frames[0], bytes(stride))
            self.assertEqual(frames[10], frames[0])
            for i in (2,4,8):
                art = Image.frombytes("RGBA", (320,160), frames[i])
                self.assertTrue(any(r == g == b == 255 and 0 < a < 255
                                    for r,g,b,a in art.get_flattened_data()))


if __name__ == "__main__":
    unittest.main()
