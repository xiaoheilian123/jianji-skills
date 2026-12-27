"""Pixel and timing checks for independently rotating strip masks."""
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parent))
import composite
from composite import Mask


def point(time=0, angle=0, width=.2):
    return dict(time=time, angle=angle, width=width)


def band(*keys, **params):
    return Mask(dict(type="band", keyframes=list(keys) or [point()], **params), 1)


class BandTests(unittest.TestCase):
    def test_unwrapped_interpolation_and_hold(self):
        keys = [point(), point(.5, -720, .4), point(.75, -675, .1)]
        self.assertEqual(composite.band_at(keys, 0), (0, .2))
        angle, width = composite.band_at(keys, .125)
        self.assertEqual(angle, -180)
        self.assertAlmostEqual(width, .25)
        self.assertEqual(composite.band_at(keys, .5), (-720, .4))
        self.assertEqual(composite.band_at(keys, .625), (-697.5, .25))
        self.assertEqual(composite.band_at(keys, 1), (-675, .1))
        self.assertEqual(composite.band_at([point()], .4), (0, .2))

    def test_full_width_in_pixels_and_fixed_crop(self):
        for w, h in ((200, 100), (100, 200)):
            src = Image.new("RGBA", (w, h), "blue")
            marker = (w//2 + 3, h//2 - 2)
            src.putpixel(marker, (64, 71, 234, 157))
            effect = band(point(), point(.5, -720, .52))
            for t, box in ((0, (0, h//2-10, w, h//2+10)),
                           (.0625, (w//2-12, 0, w//2+12, h)),
                           (.75, (0, h//2-26, w, h//2+26))):
                result = effect.apply(src, t)
                self.assertEqual(result.getchannel("A").getbbox(), box)
                self.assertEqual(result.getpixel(marker), src.getpixel(marker))

    def test_diagonal_in_physical_pixels(self):
        src = Image.new("RGBA", (240, 100), "black")
        for angle, y in ((45, 80), (-45, 19)):
            alpha = band(point(angle=angle)).apply(src, 0).getchannel("A")
            self.assertEqual(alpha.getpixel((150, y)), 255)
            self.assertEqual(alpha.getpixel((150, 50)), 0)
            self.assertEqual(alpha.getpixel((150, y-13)), 255)
            self.assertEqual(alpha.getpixel((150, y+15)), 0)
            self.assertTrue(0 < alpha.getpixel((150, y+14)) < 255)

    def test_center_inversion_and_feather(self):
        src = Image.new("RGBA", (200, 100), "black")
        opts = dict(center=[.25, .7], feather=.02)
        mask = band(point(angle=90), **opts)
        alpha = mask.apply(src, .7).getchannel("A")
        inverse = band(point(angle=90), invert=True, **opts).apply(src, .7)
        self.assertEqual(ImageChops.invert(alpha), inverse.getchannel("A"))
        self.assertEqual(alpha.getpixel((50, 0)), 255)
        self.assertGreater(alpha.getpixel((39, 0)), 0)
        self.assertLess(alpha.getpixel((40, 0)), 255)

    def test_both_edges_move_without_frame_outline(self):
        src = Image.new("RGBA", (200, 100), "black")
        mask = band(point(), point(.5, 90, .4),
                    edge=dict(color="#ff8020", width=2, glow=0))
        edge = (255, 128, 32, 255)
        for t, pixels in ((0, [(0, 39), (99, 40), (101, 59), (199, 60)]),
                          (.5, [(79, 0), (80, 49), (119, 50), (120, 99)])):
            result = mask.apply(src, t)
            for xy in pixels:
                self.assertEqual(result.getpixel(xy), edge)
            self.assertEqual(result.getpixel((0, 0))[3], 0)
            self.assertEqual(result.getpixel((0, 50) if t == 0 else (100, 0)), (0, 0, 0, 255))

    def test_glow_source_alpha_and_immutability(self):
        src = Image.new("RGBA", (200, 100), (0, 0, 0, 139))
        src.putpixel((99, 40), (1, 0, 2, 0))
        before = src.copy()
        mask = band(edge={})
        result = mask.apply(src, .75)
        self.assertEqual(result, band(edge=dict(width=2, glow=7, strength=.7,
                                                color="#FFFFFF")).apply(src, 0))
        self.assertEqual(src, before)
        self.assertEqual(result.getpixel((99, 40))[3], 0)
        self.assertEqual(result.getpixel((100, 40)), (255, 255, 255, 139))
        self.assertEqual(result.getchannel("A").getextrema(), (0, 139))
        self.assertTrue(0 < result.getpixel((100, 30))[3] < result.getpixel((100, 36))[3] < 139)
        self.assertGreater(result.getpixel((100, 43))[0], 0)
        dim = band(edge=dict(strength=.2)).apply(src, 0)
        self.assertLess(dim.getpixel((100, 36))[3], result.getpixel((100, 36))[3])
        self.assertEqual(band(edge=dict(strength=0)).apply(src, 0).getpixel((100, 36))[3], 0)
        self.assertEqual(mask.apply(Image.new("RGBA", src.size), 0).getbbox(), None)

    def test_invalid(self):
        for keys in (None, [], [None], [{"time": 0}], [point(.1)], [point(), point()],
                     [point(), point(.5), point(.3)], [point(), point(1.2)],
                     [point(angle=True)], [point(angle=float("nan"))], [point(angle=float("inf"))],
                     [point(width=0)], [point(width=1.1)], [dict(point(), center=[.5, .5])]):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                Mask(dict(type="band", keyframes=keys), 1)
        for edge in (None, [], {"x": 2}, {"color": "#FFF"}, {"color": 1},
                     {"strength": 1.1}, {"glow": -1}, {"width": float("inf")}, {"width": False}):
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                band(edge=edge)
        for extra in (dict(center=[0, 2]), dict(invert=1), dict(feather=-1), dict(rotation=45)):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                band(**extra)


if __name__ == "__main__":
    unittest.main()
