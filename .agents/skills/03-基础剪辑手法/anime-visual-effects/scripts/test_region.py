"""Static exclusion geometry and inner/outer edge regression tests."""
import sys
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from composite import Mask
from effects import Effects


RECT = dict(type="rectangle", size=[.8, .8])
OVAL = dict(type="ellipse", size=[.5, .5])
TRI = dict(type="polygon", points=[[0, 0], [1, 0], [0, 1]])


def alpha(spec, size=(40, 20)):
    return Mask(spec, 1).apply(Image.new("RGBA", size, "white"), 0).getchannel("A")


class RegionTests(unittest.TestCase):
    def test_subtract_union_once_then_feather(self):
        outer = alpha(RECT)
        holes = ImageChops.lighter(alpha(OVAL), alpha(TRI))
        expected = ImageChops.subtract(outer, holes)
        region = dict(RECT, exclude=[OVAL, TRI, OVAL])
        self.assertEqual(alpha(region), expected)
        self.assertEqual(alpha(dict(region, feather=.05)),
                         expected.filter(ImageFilter.GaussianBlur(1)))
        self.assertEqual(alpha(dict(TRI, exclude=[TRI])).getbbox(), None)

    def test_inner_and_outer_inversion_precede_subtraction(self):
        # For outside-in reveals, the new ring is outside the smaller ellipse
        # minus the area already visible outside the larger ellipse.
        big = dict(type="ellipse", size=[.8, .8])
        ring = dict(OVAL, invert=True, exclude=[dict(big, invert=True)])
        expected = ImageChops.subtract(alpha(big), alpha(OVAL))
        self.assertEqual(alpha(ring), expected)
        self.assertEqual(alpha(dict(big, exclude=[OVAL])), expected)
        self.assertEqual(alpha(dict(TRI, exclude=[dict(RECT, invert=True)])),
                         ImageChops.darker(alpha(TRI), alpha(RECT)))

    def test_exclusion_preserves_source_alpha_and_resizes(self):
        region = dict(RECT, exclude=[dict(type="rectangle", size=[.2, .2])])
        mask = Mask(region, 1)
        for size in ((40, 20), (20, 40), (40, 20)):
            source = Image.new("RGBA", size, (10, 20, 30, 99))
            before = source.copy()
            result = mask.apply(source, .1)
            self.assertEqual(result.getpixel((size[0]//2, size[1]//2))[3], 0)
            self.assertEqual(result.getpixel((size[0]//4, size[1]//2)), (10, 20, 30, 99))
            self.assertEqual(source, before)

    def test_stroke_fades_inside_both_boundaries_without_changing_alpha(self):
        source = Image.new("RGBA", (40, 20), (0, 0, 0, 99))
        source.putpixel((4, 11), (2, 3, 4, 0))
        before = source.copy()
        region = dict(RECT, exclude=[dict(type="rectangle", size=[.4, .4])])
        plain = Mask(region, 1).apply(source, 0)
        edge = dict(width=.05, color="#FF0000", opacity=1, duration=.2)
        mask = Mask(dict(region, inner_stroke=edge), 1)
        for time, red in ((0, 255), (.1, 128), (.2, 0), (.8, 0), (0, 255)):
            result = mask.apply(source, time)
            self.assertEqual(result.getchannel("A"), plain.getchannel("A"))
            for point in ((4, 10), (11, 10)):
                self.assertEqual(result.getpixel(point), (red, 0, 0, 99))
            for point in ((3, 10), (4, 11), (5, 10), (10, 10), (12, 10)):
                self.assertEqual(result.getpixel(point), plain.getpixel(point))
        self.assertEqual(source, before)

    def test_stroke_without_exclusion_has_no_frame_outline(self):
        frame = Image.new("RGBA", (40, 20), "black")
        mask = Mask(dict(RECT, size=[1, 1], inner_stroke={}), .05)
        self.assertEqual(mask.apply(frame, 0), frame)
        shape = dict(RECT, invert=True, feather=.05)
        plain = Mask(shape, .05).apply(frame, 0)
        inverse = Mask(dict(shape, inner_stroke={}), .05)
        first = inverse.apply(frame, 0)
        self.assertEqual(first.getchannel("A"), plain.getchannel("A"))
        self.assertGreater(first.getpixel((3, 10))[0], 0)
        self.assertEqual(first.getpixel((4, 10))[0], 0)
        self.assertEqual(inverse.apply(frame, .05), plain)

    def test_reject_nonstatic_and_nested_masks(self):
        keys = [dict(time=0, center=[.25, .25])]
        for entries in (None, [], RECT, [None], [{}], [dict(type="linear")],
                        [dict(OVAL, keyframes=keys)], [dict(OVAL, feather=0)],
                        [dict(TRI, inner_stroke={})], [dict(OVAL, exclude=[RECT])],
                        [dict(OVAL, invert=1)], [dict(TRI, points=[])], [dict(OVAL, unknown=1)]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                Mask(dict(RECT, exclude=entries), 1)
        for base in (dict(type="linear"), dict(OVAL, keyframes=keys),
                     dict(type="band", keyframes=[dict(time=0, angle=0, width=.5)])):
            for option in (dict(exclude=[RECT]), dict(inner_stroke={})):
                with self.subTest(base=base, option=option), self.assertRaises(ValueError):
                    Mask(dict(base, **option), 1)

    def test_reject_invalid_inner_stroke(self):
        for edge in (None, [], dict(other=1), dict(color="#FFF"), dict(width=0),
                     dict(width=1.1), dict(width=True), dict(opacity=-.1),
                     dict(opacity=float("nan")), dict(duration=0), dict(duration=2)):
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                Mask(dict(RECT, inner_stroke=edge), 1)

    def test_outer_stroke_follows_window_and_preserves_flash(self):
        source = Image.new("RGBA", (40, 20), "red")
        original = source.copy()
        render = Effects({"grade": dict(brightness=1, end=2/30)}, 1, 30, 30, Path).renderer(
            lambda _: source)
        mask = Mask(dict(RECT, outer_stroke={}, window=dict(type="linear")), 1)
        for i, fill in enumerate(("white", "white", "red")):
            result = mask.apply(render(i/30), i/30)
            self.assertEqual(result.getpixel((4, 10)), Image.new("RGBA", (1, 1), fill).getpixel((0, 0)))
            self.assertEqual(result.getpixel((3, 10)), (0, 0, 0, 255))
            for xy in ((2, 10), (20, 10), (36, 10)):
                self.assertEqual(result.getpixel(xy)[3], 0)
        self.assertEqual(source, original)

    def test_outer_stroke_feather_and_source_alpha(self):
        edge = dict(width=.05, feather=.02, color="#204060", opacity=.5)
        mask = Mask(dict(RECT, outer_stroke=edge), 1)
        frame = Image.new("RGBA", (200, 100), (255, 255, 255, 0))
        self.assertIsNone(mask.apply(frame, 0).getbbox())
        frame.paste((240, 160, 80, 128), (20, 10, 180, 90))
        result = mask.apply(frame, .5)
        self.assertEqual(result.getpixel((20, 50)), (240, 160, 80, 128))
        self.assertEqual(result.getpixel((19, 50))[:3], (32, 64, 96))
        a, b, c = [result.getpixel((x, 50))[3] for x in (19, 15, 12)]
        self.assertTrue(64 >= a > b > c > 0)
        self.assertEqual(result.getpixel((0, 50))[3], 0)
        self.assertEqual(mask.apply(Image.new("RGBA", (40, 20), "white"), 1).size, (40, 20))

    def test_outer_stroke_outside_exclusions_inverse_and_inner_stroke(self):
        frame = Image.new("RGBA", (40, 20), "red")
        edge = dict(width=.05)
        shape = dict(RECT, exclude=[OVAL], inner_stroke=dict(opacity=1), outer_stroke=edge)
        result = Mask(shape, 1).apply(frame, 0)
        self.assertEqual(result.getpixel((10, 10)), (0, 0, 0, 255))
        self.assertEqual(result.getpixel((9, 10)), (255, 255, 255, 255))
        self.assertEqual(result.getpixel((20, 10))[3], 0)
        inverse = Mask(dict(RECT, invert=True, outer_stroke=edge), 1).apply(frame, 0)
        self.assertEqual(inverse.getpixel((3, 10)), (255, 0, 0, 255))
        self.assertEqual(inverse.getpixel((4, 10)), (0, 0, 0, 255))
        self.assertIsNone(alpha(dict(TRI, exclude=[TRI], outer_stroke=edge)).getbbox())
        self.assertEqual(alpha(dict(OVAL, outer_stroke=dict(opacity=0))), alpha(OVAL))

    def test_reject_invalid_outer_stroke(self):
        for edge in (None, [], dict(duration=.1), dict(color="#FFF"), dict(width=0),
                     dict(width=True), dict(opacity=-.1), dict(feather=float("nan")), dict(feather=2)):
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                Mask(dict(RECT, outer_stroke=edge), 1)
        for shape in (dict(type="linear"), dict(RECT, keyframes=[dict(time=0, center=[.2, .2])])):
            with self.subTest(shape=shape), self.assertRaises(ValueError):
                Mask(dict(shape, outer_stroke={}), 1)


if __name__ == "__main__":
    unittest.main()
