"""Use the real effects reader. Optional --library checks the compiled BGR processor."""

from pathlib import Path
import argparse
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))
from skill_paths import skill_dir
from sky_grade import Look, cube, profiles, write_cube

sys.path.insert(0, str(skill_dir("anime-visual-effects") / "scripts"))
from looks import Look as Effect

LIBRARY = None


class PaletteTests(unittest.TestCase):
    def test_all_curves(self):
        self.assertEqual(len(profiles), 26)
        for name in profiles:
            with self.subTest(name=name):
                table = cube(Look(name))
                self.assertEqual(table.shape, (33, 33, 33, 4))
                self.assertTrue(np.isfinite(table).all())
                self.assertGreaterEqual(table.min(), 0)
                self.assertLessEqual(table[..., :3].max(), 255)
                self.assertLessEqual(table[..., 3].max(), 1)

    def test_skin_protection(self):
        a = cube(Look("霞光", skin=0))
        b = cube(Look("霞光", skin=1))
        self.assertLess(b[28, 22, 19, 3], a[28, 22, 19, 3])
        np.testing.assert_array_equal(a[5, 10, 24], b[5, 10, 24])

    def test_invalid_controls(self):
        for kwargs in (
            dict(name="unknown"),
            dict(name="雨幕", skin=1.01),
            dict(name="雪灯", saturation=float("nan")),
            dict(name="霞光", gold=True),
        ):
            with self.assertRaises(ValueError):
                Look(**kwargs)

    def test_standard_cube_and_alpha(self):
        look = Look("初晴", skin=0.9, saturation=1.2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "初晴.cube"
            write_cube(look, path)
            with self.assertRaises(FileExistsError):
                write_cube(look, path)
            lut = Effect("grade", {"lut": str(path)}, Path)
            for r, g, b in [(0, 32, 0), (32, 0, 32), (5, 13, 26), (28, 22, 19)]:
                rgb = tuple(round(x * 255 / 32) for x in (r, g, b))
                image = Image.new("RGBA", (1, 1), (*rgb, 177))
                value = lut.apply(image, 1).getpixel((0, 0))
                self.assertEqual(value[3], 177)
                expected = cube(look, standard=True)[r, g, b, 2::-1]
                np.testing.assert_allclose(value[:3], expected, atol=2)


class SpatialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if LIBRARY is None:
            raise unittest.SkipTest("提供 --library 运行完整处理测试")
        from sky_spatial import SkyGrade

        cls.grade = SkyGrade(LIBRARY)
        cls.src = np.random.default_rng(42).integers(0, 256, size=(65, 43, 3), dtype=np.uint8)

    def test_mask_and_protected_region(self):
        original = self.src.copy()
        look = Look("重逢")
        zone = self.src[4:-4, 3:-3]
        mask = np.zeros(zone.shape[:2], dtype=np.uint8)
        mask[:, 8:18] = 255
        mask[:, 18] = 128
        full = self.grade.apply(zone, look)
        masked = self.grade.apply(zone, look, mask=mask)
        np.testing.assert_array_equal(masked[mask == 0], zone[mask == 0])
        np.testing.assert_array_equal(masked[mask == 255], full[mask == 255])
        # Widen both uint8 operands before weighting, then round to the nearest code value.
        expected = (zone[:, 18].astype(int) * 127 + full[:, 18].astype(int) * 128 + 127) // 255
        np.testing.assert_array_equal(masked[:, 18], expected)
        self.assertFalse(np.array_equal(zone, full))
        np.testing.assert_array_equal(self.src, original)

    def test_dissolve_and_stability(self):
        a, b = Look("天台"), Look("云柱")
        first, last = self.grade.apply(self.src, a), self.grade.apply(self.src, b)
        blend = lambda t: self.grade.apply(self.src, a, towards=b, t=t)
        np.testing.assert_array_equal(blend(0), first)
        np.testing.assert_array_equal(blend(1), last)
        mid = blend(0.5)
        self.assertFalse(np.array_equal(first, mid))
        self.assertFalse(np.array_equal(last, mid))
        np.testing.assert_array_equal(blend(0.5), mid)
        np.testing.assert_array_equal(self.grade.apply(self.src, a, strength=0), self.src)

    def test_reject_bad_inputs(self):
        for frame, kwargs in (
            (self.src.astype(float), {}),
            (self.src, dict(mask=self.src)),
            (self.src, dict(t=0.1)),
            (self.src, dict(strength=-1)),
        ):
            with self.assertRaises(ValueError):
                self.grade.apply(frame, Look("云海"), **kwargs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", type=Path)
    opt, rest = parser.parse_known_args()
    LIBRARY = opt.library
    unittest.main(argv=[sys.argv[0], *rest])
