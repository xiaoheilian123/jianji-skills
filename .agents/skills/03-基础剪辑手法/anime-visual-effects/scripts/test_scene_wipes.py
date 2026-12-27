"""Pixel checks for standalone wipes; no media or encoder is required."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_wipes import FrostWipe, TearWipe, close_light


class SceneWipesTest(unittest.TestCase):
    def test_endpoints_and_random_access(self):
        for cls in (FrostWipe, TearWipe):
            for size, mode in [((128, 73), "RGB"), ((73, 128), "RGBA")]:
                fx = cls(size, 12, seed=45)
                a, b = (Image.new(mode, size, c) for c in ("black", "red"))
                middle = fx.render(a, b, 6)
                self.assertEqual(fx.render(a, b, 0).tobytes(), a.tobytes())
                self.assertEqual(fx.render(a, b, 11).tobytes(), b.tobytes())
                self.assertEqual(middle.tobytes(), fx.render(a, b, 6).tobytes())
                self.assertEqual(middle.mode, mode)
                self.assertNotEqual(middle.tobytes(), cls(size, 12, seed=46).render(a, b, 6).tobytes())

    def test_frost_moves_forward_and_fades(self):
        size = (160, 100)
        a, b = (Image.new("RGB", size, c) for c in ("black", "red"))
        dry = FrostWipe(size, 25, ice=0)
        red = [np.asarray(dry.render(a, b, i))[:, :, 0] for i in range(25)]
        self.assertTrue(all((f <= g).all() for f, g in zip(red, red[1:])))
        self.assertEqual(red[12][0].min(), 255)
        self.assertEqual(red[12][-1].max(), 0)
        lit = np.asarray(FrostWipe(size, 25).render(a, b, 12))
        self.assertEqual(lit[0, :, 2].max(), 0)
        self.assertGreater(lit[:, :, 2].max(), 0)

    def test_tear_swaps_at_peak_and_clamps_edges(self):
        size = (128, 120)
        a, b = (Image.new("RGB", size, c) for c in ("red", "blue"))
        wipe = TearWipe(size, 7, shift=0)
        self.assertEqual(wipe.render(a, b, 2).getpixel((0, 0)), (255, 0, 0))
        peak = wipe.render(a, b, 3)
        self.assertEqual(peak.getpixel((0, 0)), (0, 0, 255))
        self.assertEqual(peak.getpixel((64, 0)), (255, 255, 255))
        ramp = Image.fromarray(np.tile(np.arange(128, dtype=np.uint8), (120, 1))).convert("RGB")
        shifted = np.asarray(TearWipe(size, 7, flash=0).render(a, ramp, 3))
        self.assertGreater(np.ptp(shifted[:, 64, 0]), 0)
        self.assertLessEqual(shifted[:, 0, 0].max(), 6)
        self.assertGreaterEqual(shifted[:, -1, 0].min(), 121)

    def test_close_rectangle_then_horizontal_streak(self):
        render = close_light((160, 90), 18, 5)
        self.assertEqual(render(0).getchannel("R").getextrema(), (255, 255))
        frame = render(2).getchannel("R")
        self.assertEqual(frame.getpixel((80, 45)), 255)
        self.assertEqual(frame.getpixel((0, 45)), 0)
        self.assertEqual(frame.getpixel((80, 0)), 0)
        peak = render(5).getchannel("R")
        self.assertGreater(peak.getpixel((100, 45)), peak.getpixel((80, 65)))
        self.assertEqual(render(17).getchannel("R").getextrema(), (0, 0))

    def test_invalid_inputs(self):
        for cls in (TearWipe, FrostWipe):
            with self.assertRaises(ValueError):
                cls((80, 50), 2)
            fx = cls((80, 50), 7)
            a = Image.new("RGB", (80, 50))
            with self.assertRaises(ValueError):
                fx.render(a, a, -1)
            with self.assertRaises(ValueError):
                fx.render(a, a.convert("RGBA"), 0)
        with self.assertRaises(ValueError):
            close_light((80, 50), 9, 8)


if __name__ == "__main__":
    unittest.main()
