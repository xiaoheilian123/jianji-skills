"""Pixel and timing checks for the click-to-expand wipe."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from elastic_popup import ElasticPopup


class ElasticPopupTest(unittest.TestCase):
    def test_endpoints_and_seek(self):
        for size, mode in (((129, 80), "RGB"), ((80, 129), "RGBA")):
            a, b = (Image.new(mode, size, c) for c in ("navy", "pink"))
            fx = ElasticPopup(size, 30)
            self.assertEqual(fx.click, 16)
            middle = fx.render(a, b, 18)
            self.assertEqual(middle.mode, mode)
            self.assertEqual(middle.size, size)
            self.assertEqual(fx.render(a, b, 0).tobytes(), a.tobytes())
            self.assertEqual(fx.render(a, b, 29).tobytes(), b.tobytes())
            self.assertEqual(fx.render(a, b, 18).tobytes(), middle.tobytes())

    def test_reveal_then_press_and_fill(self):
        size = (200, 240)
        a = Image.new("RGB", size, "black")
        b = Image.new("RGB", size, "red")
        b.paste("blue", (0, 0, 200, 120))
        fx = ElasticPopup(size, 31, click=16, cursor=False, glow=0)
        first = np.asarray(fx.render(a, b, 1))
        self.assertEqual(first[..., 2].max(), 0)
        self.assertTrue(first[180:, :, 0].any())
        waiting = np.asarray(fx.render(a, b, 12))
        self.assertEqual(waiting[80, 100, 2], 255)
        self.assertEqual(waiting[160, 100, 0], 255)
        self.assertEqual(waiting[66, 55].max(), 0)
        areas = [np.max(np.asarray(fx.render(a, b, i)), axis=2).sum()
                 for i in (12, 16, 19, 26)]
        self.assertLess(areas[1], areas[0])
        self.assertGreater(areas[2], areas[0])
        self.assertGreater(areas[3], areas[2])

    def test_four_edges_and_texture_bend_together(self):
        size = (240, 240)
        a = Image.new("RGB", size)
        b = Image.fromarray(np.tile(np.arange(16, 256, dtype=np.uint8), (240, 1))).convert("RGB")

        def frame(pinch):
            fx = ElasticPopup(size, 31, click=16, cursor=False, glow=0, pinch=pinch)
            return np.asarray(fx.render(a, b, 18))[..., 0]

        bent, flat = frame(.30), frame(0)
        for view in (bent, bent.T):
            corner, middle = (np.flatnonzero(view[j]) for j in (70, 120))
            self.assertGreater(middle[0], corner[0])
            self.assertLess(middle[-1], corner[-1])
        self.assertEqual(flat[120, 148], flat[80, 148])
        self.assertGreater(bent[120, 148], bent[80, 148])
        self.assertGreater(bent[120, 148], flat[120, 148])

    def test_cursor_click_light_and_dimming(self):
        size = (192, 128)
        a, b = (Image.new("RGB", size, c) for c in ("#6496c8", "red"))
        fx = ElasticPopup(size, 30, click=14)
        plain = ElasticPopup(size, 30, click=14, cursor=False)
        for i in (2, 20):
            self.assertEqual(fx.render(a, b, i).tobytes(), plain.render(a, b, i).tobytes())
        self.assertNotEqual(fx.render(a, b, 11).tobytes(), plain.render(a, b, 11).tobytes())
        peak = plain.render(a, b, 14)
        self.assertLess(peak.getpixel((0, 0))[0], 100)
        self.assertGreater(peak.getpixel((96, 64))[1], 150)
        self.assertEqual(plain.render(a, b, 22).getpixel((96, 64)), (255, 0, 0))

    def test_boundaries(self):
        size = (64, 32)
        for bad in (dict(frames=14), dict(frames=20, click=7), dict(frames=20, click=14),
                    dict(frames=20, cursor=0), dict(frames=20, pinch=.5),
                    dict(frames=20, glow=-.1), dict(frames=20, scale=1), dict(frames=20, dim=2)):
            with self.assertRaises(ValueError):
                ElasticPopup(size, **bad)
        fx = ElasticPopup(size, 15)
        a = Image.new("RGB", size)
        with self.assertRaises(ValueError):
            fx.render(a, a, 15)
        with self.assertRaises(ValueError):
            fx.render(a, a.convert("RGBA"), 2)


if __name__ == "__main__":
    unittest.main()
