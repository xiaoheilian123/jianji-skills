import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from x_reveal import XReveal


class TestXReveal(unittest.TestCase):
    def test_sweep_and_coverage(self):
        reveal = XReveal()
        for size in ((320, 180), (180, 320), (192, 192)):
            src = Image.new("RGBA", size, (8, 34, 77, 155))
            self.assertIsNone(reveal.apply(src, 0).getbbox())
            alpha = lambda p: np.asarray(reveal.apply(src, p))[:, :, 3]
            left = alpha(.16)
            self.assertTrue(left[:, :size[0]//2].any())
            self.assertFalse(left[:, size[0]//2:].any())
            pair = alpha(.54)
            self.assertTrue(pair[:size[1]//2, size[0]//2:].any())
            self.assertTrue(pair[size[1]//2:, :size[0]//2].any())
            self.assertEqual(pair[0, 0], 0)
            self.assertEqual(pair[-1, -1], 0)
            self.assertEqual(pair.max(), 155)
            self.assertGreater(alpha(.94).sum(), pair.sum())
            self.assertEqual(reveal.apply(src, 1), src)

    def test_off_axis_hole_and_validation(self):
        src = Image.new("RGBA", (180, 320), "red")
        src.putpixel((72, 160), (20, 30, 40, 0))
        effect = XReveal([.4, .5])
        mid = effect.apply(src, .67)
        self.assertEqual(mid.getpixel((72, 160))[3], 0)
        self.assertEqual(mid.getpixel((71, 160))[3], 255)
        for bad in ([.4], [-.1, .4], [True, .4], [float('nan'), .5]):
            with self.assertRaises(ValueError):
                XReveal(bad)
        with self.assertRaises(ValueError):
            effect.apply(src, 1.01)
        with self.assertRaises(ValueError):
            effect.apply(src.convert('RGB'), .2)


if __name__ == "__main__":
    unittest.main()
