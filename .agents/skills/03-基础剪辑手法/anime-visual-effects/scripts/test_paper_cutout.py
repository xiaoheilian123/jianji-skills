"""Pixel and command-line tests for manual paper figures."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paper_cutout import cutout

BODY = [[0.2, 0], [0.8, 0], [0.8, 1], [0.2, 1]]
FACE = [[0.3, 0.1], [0.7, 0.1], [0.7, 0.4], [0.3, 0.4]]


class PaperTests(unittest.TestCase):
    def test_face_fill_and_reduction_preserve_original_alpha(self):
        source = Image.new("RGBA", (21, 21), (63, 89, 255, 150))
        source.putpixel((10, 6), (0, 0, 0, 0))
        out = cutout(source, dict(points=BODY, bits=3,
                                   faces=[dict(points=FACE, color="#ffbc87")]))
        self.assertEqual(out.mode, "RGBA")
        self.assertEqual(out.size, source.size)
        self.assertEqual(out.getpixel((10, 4)), (255, 188, 135, 150))
        self.assertEqual(out.getpixel((10, 6)), (0, 0, 0, 0))
        self.assertEqual(out.getpixel((10, 16)), (32, 64, 224, 150))
        self.assertEqual(out.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertEqual(source.getpixel((10, 4)), (63, 89, 255, 150))

    def test_feather_softens_edge_without_darkening_rgb(self):
        image = Image.new("RGB", (101, 51), "white")
        out = cutout(image, dict(points=BODY, feather=0.02))
        outer, inner = (out.getpixel((x, 25)) for x in (19, 20))
        self.assertTrue(0 < outer[3] < inner[3] < 255)
        self.assertEqual(outer[:3], (255, 255, 255))
        self.assertEqual(out.getpixel((50, 25)), (255, 255, 255, 255))

    def test_bad_geometry_or_options(self):
        image = Image.new("RGB", (21, 21))
        for spec in ({}, {"points": BODY, "mask": "x.png"}, {"points": [[0, 0]]},
                     {"points": BODY, "unknown": 1}, {"points": BODY, "bits": True},
                     {"points": BODY, "feather": float("nan")},
                     {"points": BODY, "faces": [{"points": FACE, "color": "blue"}]},
                     {"points": BODY, "faces": [{"points": [[0, 0], [0.1, 0], [0, 1]], "color": "#000000"}]}):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                cutout(image, spec)
        with self.assertRaises(ValueError):
            cutout(Image.new("RGBA", (21, 21)), {"points": BODY})

    def test_only_full_size_grayscale(self):
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            for mode, size in [("L", (8, 8)), ("RGB", (9, 9)), ("LA", (9, 9))]:
                Image.new(mode, size, "white").save(base / "x.png")
                with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "同尺寸"):
                    cutout(Image.new("RGB", (9, 9)), {"mask": "x.png"}, base)

    def test_cli_relative_paths_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / "素材"
            folder.mkdir()
            Image.new("RGBA", (8, 5), (10, 20, 30, 128)).save(folder / "图.png")
            mask = Image.new("L", (8, 5), 0)
            mask.paste(128, (2, 1, 4, 3))
            mask.save(folder / "遮罩.png")
            plan = folder / "计划.json"
            plan.write_text(json.dumps(dict(source="图.png", mask="遮罩.png")), encoding="utf-8")
            out = Path(td) / "人物.png"
            cmd = [sys.executable, "-I", "-B", "-X", "utf8", HERE / "paper_cutout.py", plan, out]
            first = subprocess.run(cmd, check=True, capture_output=True, timeout=20)
            self.assertEqual(json.loads(first.stdout)["bbox"], [2, 1, 4, 3])
            with Image.open(out) as image:
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.getpixel((2, 1)), (10, 20, 30, 64))
                self.assertEqual(image.getpixel((0, 0)), (0, 0, 0, 0))
            before = out.read_bytes()
            second = subprocess.run(cmd, capture_output=True, timeout=20)
            self.assertNotEqual(second.returncode, 0)
            self.assertEqual(before, out.read_bytes())


if __name__ == "__main__":
    unittest.main()
