"""Numerical checks on small synthetic frames, including the production dispatcher."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from effects import Effects
from iris import Iris


class TestIris(unittest.TestCase):
    def test_takeover_and_reverse(self):
        for size in [(80, 150), (160, 90)]:
            frame = Image.new("RGBA", size, (18, 20, 34, 160))
            obj = Iris(dict(mode="reveal", rings=3, center=[.9, .2]), 1, 1/30)
            a = [np.asarray(obj.apply(frame, 1, i/30))[..., 3] for i in range(30)]
            self.assertFalse(a[0].any())
            self.assertTrue(all(np.all(x <= y) for x, y in zip(a, a[1:])))
            self.assertEqual(a[-1].min(), 160)
            self.assertTrue(np.array_equal(obj.apply(frame, 1, 29/30), frame))
        stage = Iris(dict(keyframes=[dict(time=0, progress=1), dict(time=.6, progress=0)],
                          easing="ease_in"), 1, 1/30)
        self.assertEqual(stage.progress(.3), .75)
        self.assertEqual(stage.progress(.8), 0)

    def test_no_hidden_color(self):
        a = np.zeros((51, 101, 4), np.uint8)
        a[..., 0] = 255
        a[:, :52, :] = [0, 0, 200, 123]
        stage = Iris(dict(glow=0, shadow=0, center=[.18, .5], width=.12), 1, .04)
        b = np.asarray(stage.apply(Image.fromarray(a), 1, .4))
        np.testing.assert_array_equal(a[..., 3], b[..., 3])
        self.assertFalse(b[:, :52, 0].any())
        np.testing.assert_array_equal(a[:, 52:], b[:, 52:])

    def test_multiple_circular_ridges(self):
        frame = Image.new("RGBA", (201, 101), "black")
        obj = Iris(dict(rings=3, spacing=.15, glow=1, shadow=0, blur=0, magnify=0), 1, .04)
        a = np.asarray(obj.apply(frame, 1, .25))[:, :, 0]
        np.testing.assert_array_equal(a[50, 100:151], a[50:101, 100])
        peaks = a[50, 100:] > 100
        self.assertEqual(np.count_nonzero(peaks[1:] & ~peaks[:-1]), 3)

    def test_local_refraction(self):
        a = np.zeros((101, 101, 4), np.uint8)
        a[..., 3] = 255
        a[..., 1] = np.arange(101)*2
        stage = Iris(dict(glow=0, shadow=0, width=.07, blur=0, magnify=.9), 1, .04)
        b = np.asarray(stage.apply(Image.fromarray(a), 1, .29))
        self.assertGreater(b[50, 75, 1], a[50, 75, 1])
        self.assertLess(b[50, 84, 1], a[50, 84, 1])
        np.testing.assert_array_equal(b[50, 50], a[50, 50])

    def test_effect_clock_and_focus(self):
        a = Image.new("RGBA", (121, 121), "black")
        for x in (69, 111):
            a.putpixel((x,60), (255,255,255,255))
        fx = Effects({"iris":dict(start=.5, end=1.5, blur=.3, glow=0, shadow=0, magnify=0)},
                     2, 30, 60, None).renderer(lambda t: a)
        self.assertIs(fx(.4), a)
        self.assertIs(fx(1.5), a)
        self.assertEqual(fx(.85).getpixel((69,60))[0], 255)
        self.assertLess(fx(.85).getpixel((111,60))[0], 120)
        self.assertIs(fx(1.5-1/30), a)

    def test_invalid(self):
        for cfg in [dict(mode="other"), dict(mode="reveal",blur=.2), dict(center=[1.1,0]),
                    dict(width=0), dict(rings=True), dict(keyframes=[]), dict(foo=1),
                    dict(keyframes=[dict(time=0,progress=0)]*2), dict(glow=float('nan'))]:
            with self.assertRaisesRegex(ValueError, "effects.iris"):
                Effects({"iris": cfg}, 1, 30, 30, None)


if __name__ == "__main__":
    unittest.main()
