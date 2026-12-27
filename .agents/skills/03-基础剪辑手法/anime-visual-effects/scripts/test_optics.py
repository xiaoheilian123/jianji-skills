"""Optical stages checked on isolated points, transparency and aperture seams."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from optics import Optical


def point(size=(101, 101), x=86, y=50):
    frame = Image.new("RGBA", size, "black")
    frame.putpixel((x, y), (255, 255, 255, 255))
    return frame


class OpticalTests(unittest.TestCase):
    def test_zoom_streaks_only_along_ray(self):
        frame = point()
        fx = Optical("radial_blur", dict(distance=.2, samples=9))
        full = np.asarray(fx.apply(frame, 1))
        half = np.asarray(fx.apply(frame, .5))
        self.assertTrue(np.all(full[50, 86:96, 0] > 0))
        # Last tap samples (86, 49.2), giving the adjacent row 20% bilinear coverage.
        self.assertEqual(full[49, 95, 0], round(255 * .2 / 9))
        np.testing.assert_array_equal(full[49], full[51])
        self.assertFalse(full[:49, :, :3].any())
        self.assertFalse(full[52:, :, :3].any())
        self.assertEqual(half[50, 95, 0], 0)
        centered = Optical("radial_blur", dict(center=[.86, .5]))
        self.assertEqual(centered.apply(frame, 1).getpixel((86, 50)), (255, 255, 255, 255))

    def test_split_respects_center_sign_and_alpha(self):
        frame = point()
        pos = Optical("radial_split", dict(distance=.1)).apply(frame, 1)
        neg = Optical("radial_split", dict(distance=-.1)).apply(frame, 1)
        self.assertEqual(pos.getpixel((90, 50)), (255, 0, 0, 255))
        self.assertEqual(pos.getpixel((86, 50)), (0, 255, 0, 255))
        self.assertGreater(pos.getpixel((83, 50))[2], 160)
        self.assertEqual(pos.getchannel("R"), neg.getchannel("B"))
        self.assertEqual(pos.getchannel("A"), frame.getchannel("A"))
        centered = Optical("radial_split", dict(center=[.86, .5], distance=.1))
        self.assertEqual(centered.apply(frame, 1).getpixel((86, 50)), (255, 255, 255, 255))

    def test_hexagon_footprint_rotates(self):
        source = point(size=(161, 161), x=80, y=80)
        params = dict(radius=20/161, blades=6, boost=5)
        out = np.asarray(Optical("bokeh", params).apply(source, 1))
        rotated = np.asarray(Optical("bokeh", dict(params, rotation=30)).apply(source, 1))
        self.assertGreater(out[80, 99, 0], 0)
        self.assertEqual(out[99, 80, 0], 0)
        self.assertGreater(rotated[99, 80, 0], 0)
        self.assertEqual(rotated[80, 99, 0], 0)
        self.assertEqual(out[80, 95, 0], out[80, 80, 0])
        self.assertEqual(out[80, 101, 0], 0)
        dim = Optical("bokeh", dict(params, boost=0)).apply(source, 1)
        self.assertGreater(out[80, 80, 0], dim.getpixel((80, 80))[0])

    def test_no_fft_tile_seam_or_edge_wrap(self):
        params = dict(radius=.12, blades=5, rotation=83)
        fx = Optical("bokeh", params)
        strip = point((1121, 101), x=520)
        centered = point((101, 101), x=50)
        expected = np.asarray(fx.apply(centered, 1))
        actual = np.asarray(fx.apply(strip, 1))
        np.testing.assert_allclose(actual[:, 470:571, :], expected, atol=1)
        self.assertFalse(actual[:, :400, :3].any())
        edge = fx.apply(point(x=0), 1)
        self.assertFalse(np.asarray(edge)[:, -15:, :3].any())

    def test_hidden_rgb_and_partial_alpha(self):
        src = Image.new("RGBA", (122, 87), (0, 255, 255, 0))
        src.paste((255, 0, 0, 158), (20, 20, 81, 76))
        for name in ("radial_split", "radial_blur", "bokeh"):
            with self.subTest(name=name):
                out = np.asarray(Optical(name, {}).apply(src, 1))
                visible = out[..., 3] > 0
                self.assertTrue(np.all(out[visible, :3] == (255, 0, 0)))
                if name == "radial_split":
                    np.testing.assert_array_equal(out[..., 3], np.asarray(src)[..., 3])
                else:
                    self.assertTrue(np.any(visible & (out[..., 3] < 158)))

    def test_combination_and_disabled_identity(self):
        solid = Image.new("RGBA", (133, 93), (123, 89, 233, 210))
        frame = point()
        for name in ("radial_blur", "radial_split", "bokeh"):
            fx = Optical(name, {})
            self.assertIs(fx.apply(frame, 0), frame)
            self.assertEqual(fx.apply(solid, .8), solid)
            before = frame
            frame = fx.apply(frame, 1)
            self.assertNotEqual(frame, before)
        self.assertEqual(frame.size, (101, 101))
        self.assertEqual(frame.mode, "RGBA")

    def test_invalid_config(self):
        for kind, params in (
                ("bokeh", {"blades": True}), ("bokeh", {"radius": 0}),
                ("bokeh", {"boost": 9}), ("bokeh", {"blades": 2}),
                ("radial_blur", {"samples": 2.5}), ("radial_blur", {"distance": -.1}),
                ("radial_split", {"distance": 0}), ("radial_split", {"center": [0]}),
                ("radial_split", {"center": [1, float("nan")]}),
                ("radial_split", {"samples": 4}), ("unknown", {})):
            with self.subTest(kind=kind, params=params), self.assertRaises(ValueError):
                Optical(kind, params)


class FocusYuvTests(unittest.TestCase):
    def test_tiny_lamp_and_independent_exposure(self):
        from optics import focus_yuv
        y = np.full((480, 640), 22, np.uint8)
        uv = np.full((240, 320), 128, np.uint8)
        y[240, 320] = 235
        p = (y, uv, uv)
        self.assertIs(focus_yuv(p, 0)[0], y)
        self.assertEqual(focus_yuv(p, 0, veil=1)[0].min(), 235)
        bright, u, v = focus_yuv(p, 1, radius=.04, boost=4)
        normal = focus_yuv(p, 1, radius=.04, boost=0)[0]
        self.assertGreater(int(bright[245, 322]), int(normal[245, 322])+20)
        self.assertEqual(bright[10, 10], 22)
        np.testing.assert_array_equal(u, uv)
        np.testing.assert_array_equal(v, uv)
        with self.assertRaises(ValueError):
            focus_yuv((y, u, y), .8)
        with self.assertRaises(ValueError):
            focus_yuv(p, .2, veil=1.1)


if __name__ == "__main__":
    unittest.main()
