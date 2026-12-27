"""Verify page geometry, sampling and synchronization without video I/O."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from page_curl import PageCurl


class PageCurlTest(unittest.TestCase):
    def test_endpoints_and_random_access(self):
        for size, mode in [((191, 95), "RGBA"), ((101, 175), "RGB")]:
            fx = PageCurl(size, 27)
            a, b = (Image.new(mode, size, c) for c in ("blue", "red"))
            center = fx.render(a, b, 12)
            self.assertEqual(center.mode, mode)
            self.assertEqual(center.size, size)
            self.assertEqual(fx.render(a, b, 0).tobytes(), a.tobytes())
            self.assertEqual(fx.render(a, b, 26).tobytes(), b.tobytes())
            self.assertEqual(fx.render(a, b, 12).tobytes(), center.tobytes())
            self.assertGreater(center.getpixel((24, 24))[0], 0)
            self.assertGreater(center.getpixel((size[0]-1, size[1]-1))[2], 0)

    def test_fold_reverses_print_and_moves_right(self):
        size = (300, 128)
        a = Image.new("RGB", size, "black")
        ramp = np.tile(np.linspace(20, 250, size[0], dtype=np.uint8), (size[1], 1))
        b = Image.fromarray(ramp).convert("RGB")
        fx = PageCurl(size, 21, tilt=0, inset=0, shadow=0)
        widths = []
        for i in range(21):
            row = np.asarray(fx.render(a, b, i))[64, :, 0]
            widths.append(np.count_nonzero(row))
            if i == 8:
                # Distinct rising and falling portions, not merely a crop.
                self.assertGreater(int(row[60]), int(row[10]))
                fold = np.diff(row.astype(int))[114:162]
                self.assertTrue(np.all(fold <= 0))
                self.assertLess(fold.sum(), -40)
        self.assertEqual(widths, sorted(widths))

    def test_lighting_and_shadow(self):
        size = (240, 140)
        plain = Image.new("RGB", size, (128, 128, 128))
        fx = PageCurl(size, 21, tilt=0, shadow=.6)
        row = np.asarray(fx.render(plain, plain, 8))[70, :, 0]
        self.assertGreater(row.max(), 128)
        self.assertLess(row[135:147].min(), row[-1])
        self.assertEqual(row[35], 128)

    def test_slanted_curl_and_frame_local_input(self):
        size = (120, 180)
        fx = PageCurl(size, 21, inset=0)
        a, b = (Image.new("RGB", size, c) for c in ("blue", "red"))
        out = np.asarray(fx.render(a, b, 8))
        self.assertGreater(np.count_nonzero(out[28, :, 0]), np.count_nonzero(out[150, :, 0]))
        green = Image.new("RGB", size, "lime")
        self.assertEqual(fx.render(a, green, 8).getpixel((20, 25)), (0, 255, 0))

    def test_transparency_and_extreme_size(self):
        size = (2, 17)
        fx = PageCurl(size, 3, radius=.25, tilt=75, inset=.22, shadow=0)
        a = Image.new("RGBA", size, (20, 80, 255, 91))
        b = Image.new("RGBA", size, (25, 70, 140, 0))
        self.assertEqual(fx.render(a, b, 1).tobytes(), a.tobytes())

    def test_invalid_inputs(self):
        for kwargs in (dict(radius=0), dict(shadow=1.1), dict(tilt=90), dict(inset=-.1)):
            with self.assertRaises(ValueError):
                PageCurl((10, 12), 24, **kwargs)
        with self.assertRaises(ValueError):
            PageCurl((10, 12), 2)
        fx = PageCurl((10, 12), 15)
        a = Image.new("RGB", (10, 12))
        with self.assertRaises(ValueError):
            fx.render(a, a, 15)
        with self.assertRaises(ValueError):
            fx.render(a, a.convert("RGBA"), 7)


if __name__ == "__main__":
    unittest.main()
