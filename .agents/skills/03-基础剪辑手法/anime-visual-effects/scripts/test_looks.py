"""Pixel checks for grading, local LUTs, bloom and radial lighting."""
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from looks import Look


def frame(rgb=(128, 128, 128), alpha=255):
    return Image.new("RGBA", (41, 41), (*rgb, alpha))


def grade(rgb, **params):
    return Look("grade", params, Path).apply(frame(rgb), 1).getpixel((0, 0))[:3]


class Looks(unittest.TestCase):
    def test_exposure_contrast_and_warmth(self):
        gray = (128, 128, 128)
        self.assertEqual(grade(gray), gray)
        self.assertAlmostEqual(grade(gray, exposure=1)[0], 176, delta=1)
        self.assertLess(grade(gray, exposure=-1)[0], 100)
        r, g, b = grade(gray, temperature=0.5)
        self.assertGreater(r, g)
        self.assertGreater(g, b)
        self.assertEqual(grade(gray, temperature=-0.5), (b, g, r))
        self.assertGreater(grade((180, 180, 180), contrast=1.5)[0], 180)

    def test_hsl(self):
        self.assertEqual(grade((255, 0, 0), hue=120), (0, 255, 0))
        self.assertEqual(grade((255, 0, 0), hue=-120), (0, 0, 255))
        desaturated = grade((255, 0, 0), saturation=0)
        self.assertEqual(len(set(desaturated)), 1)
        self.assertAlmostEqual(desaturated[0], 128, delta=1)
        self.assertAlmostEqual(grade((0, 0, 0), brightness=0.25)[0], 64, delta=1)

    def test_lut_interpolation_order_and_strength(self):
        # Three output channels are deliberately permuted, not an identity cube.
        data = 'TITLE "shuffle"\nLUT_3D_SIZE 2\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n'
        data += "".join(f"{b} {r} {g}\n" for b in range(2) for g in range(2) for r in range(2))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "调色表.CUBE"
            path.write_text(data, encoding="utf-8-sig")
            color = (20, 90, 170)
            self.assertEqual(grade(color, lut=str(path)), (170, 20, 90))
            self.assertEqual(grade(color, lut=str(path), lut_strength=0.5), (95, 55, 130))
            self.assertEqual(grade((255, 0, 0), hue=120, lut=str(path)), (0, 0, 255))

    def test_bad_lut(self):
        header = 'LUT_3D_SIZE 2\n'
        rows = "0 0 0\n" * 8
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.cube"
            for data in [rows, "LUT_3D_SIZE 66\n", header + header + rows, header + rows[:-6],
                         header + rows * 2, header + "DOMAIN_MAX 1 2 1\n" + rows,
                         header + rows.replace("0 0 0", "nan 0 0"), header + "2 0 0\n" + rows,
                         header + rows + "TITLE extra\n", "LUT_1D_SIZE 2\n" + rows]:
                path.write_text(data, encoding="utf-8")
                with self.subTest(data=data), self.assertRaises(ValueError):
                    Look("grade", {"lut": str(path)}, Path)

    def test_glow(self):
        source = frame((12, 12, 12))
        effect = Look("glow", {"intensity": 0.8, "radius": 0.05}, Path)
        self.assertEqual(effect.apply(source, 1), source)
        source.paste((255, 255, 255, 0), (17, 17, 24, 24))
        self.assertEqual(effect.apply(source, 1), source)
        source.paste((255, 255, 255, 255), (17, 17, 24, 24))
        output = effect.apply(source, 1)
        self.assertGreater(output.getpixel((24, 20))[0], 28)
        self.assertEqual(output.getpixel((0, 0)), source.getpixel((0, 0)))
        self.assertEqual(output.getpixel((20, 20)), (255, 255, 255, 255))

    def test_radial(self):
        source = frame()
        vignette = Look("vignette", {"radius": 0.5, "intensity": 1}, Path)
        output = vignette.apply(source, 1)
        self.assertEqual(output.getpixel((20, 20)), (128, 128, 128, 255))
        self.assertEqual(output.getpixel((0, 0)), (0, 0, 0, 255))
        leak = Look("light_leak", {"center": [1, 0], "color": "#FF0000", "intensity": 1}, Path)
        result = leak.apply(source, 0.5)
        self.assertEqual(result.getpixel((40, 0)), (191, 128, 128, 255))
        self.assertEqual(result.getpixel((0, 40)), (128, 128, 128, 255))
        self.assertEqual(leak.apply(source.resize((21, 21)), 1).size, (21, 21))

    def test_alpha_amount_and_immutability(self):
        source = frame((240, 255, 245), 110)
        source.putpixel((0, 0), (49, 50, 51, 0))
        before = source.copy()
        for kind in ("grade", "glow", "light_leak", "vignette"):
            effect = Look(kind, {"brightness": -0.5} if kind == "grade" else {}, Path)
            self.assertEqual(effect.apply(source, 0), before)
            result = effect.apply(source, 0.8)
            self.assertEqual(result.getchannel("A"), before.getchannel("A"))
            self.assertEqual(result.getpixel((0, 0)), (49, 50, 51, 0))
            self.assertEqual(source, before)

    def test_invalid(self):
        for name, params in [
            ("grade", None), ("grade", {"lut_strength": 0.3}), ("grade", {"lut": None}),
            ("grade", {"exposure": True}), ("grade", {"saturation": float("inf")}),
            ("grade", {"brightness": 1.1}), ("grade", {"temperature": "cold"}),
            ("glow", {"radius": 0}), ("glow", {"threshold": float("nan")}),
            ("light_leak", {"color": "red"}), ("light_leak", {"center": [0, 2]}),
            ("vignette", {"center": None}), ("vignette", {"intensity": -0.2}),
            ("glow", {"other": 0}), ("unknown", {}), ([], {})]:
            with self.subTest(name=name, params=params), self.assertRaises(ValueError):
                Look(name, params, Path)
        effect = Look("glow", {}, Path)
        self.assertRaises(ValueError, effect.apply, frame(), float("nan"))
        self.assertRaises(ValueError, effect.apply, frame().convert("RGB"), 1)


if __name__ == "__main__":
    unittest.main()
