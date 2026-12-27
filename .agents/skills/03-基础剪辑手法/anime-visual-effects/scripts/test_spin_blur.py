"""Geometry, coverage and dispatcher checks for angular trails."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from effects import Effects
from spin_blur import SpinBlur


def point():
    image = Image.new("RGBA", (201, 201), "black")
    image.putpixel((180, 100), (255, 255, 255, 255))
    return image


class SpinTests(unittest.TestCase):
    def test_orientation_radius_and_shortening(self):
        image = point()
        for angle in (-90, 90):
            fx = SpinBlur(dict(angle=angle))
            for amount in (1, .5):
                red = np.asarray(fx.apply(image, amount))[..., 0]
                y, x = np.nonzero(red)
                np.testing.assert_allclose(np.hypot(y-100, x-100), 80, atol=1.01)
                arc = np.degrees(np.arctan2(y-100, x-100)) * np.sign(angle)
                self.assertAlmostEqual(arc.max(), 90 * amount, delta=1)
                self.assertGreaterEqual(arc.min(), -1)
                # No holes between the start point and the end of the trail.
                self.assertLess(np.diff(np.sort(arc)).max(), 1)
        self.assertEqual(image, point())

    def test_zero_degree_crossing_and_highlights(self):
        image = Image.new("RGBA", (201, 201), "black")
        image.putpixel((164, 52), (255, 255, 255, 255))
        base, bright = [SpinBlur(dict(angle=60, highlights=v)).apply(image, 1)
                        for v in (0, .7)]
        self.assertGreater(base.getpixel((180, 100))[0], 0)
        self.assertGreater(bright.getpixel((180, 100))[0], base.getpixel((180, 100))[0])

    def test_center_and_annulus_boundary(self):
        source = Image.new("RGBA", (501, 401), "black")
        source.putpixel((130, 100), (255, 0, 0, 255))
        # The first block runs from floor(401*.1) to 232 (exclusive).
        source.putpixel((357, 100), (255, 255, 255, 255))
        fx = SpinBlur(dict(center=[.25, .25], protect=.1, angle=90))
        image = np.asarray(fx.apply(source, 1))
        np.testing.assert_array_equal(image[80:120, 105:145],
                                      np.asarray(source)[80:120, 105:145])
        self.assertGreater(image[332, 125, 0], 0)
        self.assertGreater(image[331, 140, 0], 0)
        # A protected center cannot pull its own lines into the moving region.
        self.assertEqual(np.count_nonzero(image[..., 0] != image[..., 1]), 1)

    def test_coverage_at_edges_and_hidden_colors(self):
        solid = Image.new("RGBA", (136, 219), (24, 74, 165, 170))
        self.assertEqual(SpinBlur(dict(center=[0, 0], angle=-180)).apply(solid, 1), solid)
        source = Image.new("RGBA", (201, 201), (0, 255, 255, 0))
        source.putpixel((180, 100), (240, 0, 0, 192))
        result = np.asarray(SpinBlur({}).apply(source, 1))
        visible = result[result[..., 3] > 0]
        self.assertGreater(len(visible), 30)
        self.assertTrue(np.all(visible[:, :3] == (240, 0, 0)))
        self.assertLess(visible[:, 3].max(), 192)

    def test_dispatcher_timing(self):
        image = point()
        cfg = dict(angle=-35, start=.5, end=1.5, fade_in=.25, fade_out=.5)
        render = Effects({"spin_blur": cfg}, 2, 24, 48, None).renderer(lambda t: image)
        fx = SpinBlur(dict(angle=-35))
        for t in (0, .5, 1.5, 1.75):
            self.assertIs(render(t), image)
        self.assertEqual(render(.75), fx.apply(image, 1))
        self.assertEqual(render(.625), fx.apply(image, .5))
        self.assertEqual(render(1.25), fx.apply(image, .5))
        self.assertIs(fx.apply(image, 0), image)

    def test_invalid(self):
        for cfg in [dict(angle=0), dict(angle=-181), dict(angle=True), dict(center=.5),
                    dict(center=[0]), dict(center=[.5, 1.1]), dict(protect=-.01),
                    dict(feather=1.1), dict(highlights=float("nan")), dict(unknown=1)]:
            with self.assertRaisesRegex(ValueError, "effects.spin_blur"):
                Effects({"spin_blur": cfg}, 1, 30, 30, None)
        with self.assertRaises(ValueError):
            SpinBlur({}).apply(point(), 1.1)


if __name__ == "__main__":
    unittest.main()
