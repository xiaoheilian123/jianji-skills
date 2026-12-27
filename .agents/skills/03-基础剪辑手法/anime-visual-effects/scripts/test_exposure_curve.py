"""Pixel tests for a shot-local high-exposure reveal."""
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from effects import Effects


def render(image, curve, **other):
    return Effects(dict(exposure_curve=curve, **other), 1, 30, 30, Path).renderer(lambda _: image)


class ExposureCurveTests(unittest.TestCase):
    def test_white_cut_and_clean_return(self):
        image = Image.new("RGBA", (3, 1))
        image.putdata([(0, 0, 0, 255), (40, 110, 230, 64), (21, 97, 8, 0)])
        before = image.tobytes()
        run = render(image, dict(easing="ease_in_out", keyframes=[
            dict(time=0, exposure=10.67, offset=1), dict(time=.2, exposure=0),
            dict(time=.5, offset=0)]))
        self.assertEqual(run(0).getpixel((0, 0)), (255, 255, 255, 255))
        self.assertEqual(run(0).getpixel((1, 0)), (255, 255, 255, 64))
        for n in range(30):
            out = run(n / 30)
            self.assertEqual(out.getchannel("A"), image.getchannel("A"))
            self.assertEqual(out.getpixel((2, 0)), (21, 97, 8, 0))
            if n >= 15:
                self.assertEqual(out, image)
        self.assertEqual(image.tobytes(), before)

    def test_sparse_curves_in_linear_light(self):
        image = Image.new("RGBA", (1, 1), (0, 64, 128, 255))
        run = render(image, dict(keyframes=[
            dict(time=0, exposure=2, offset=0), dict(time=.25, offset=.5),
            dict(time=.5, exposure=0), dict(time=.75, offset=0)]))
        # At .25s exposure is +1 stop, at .5s offset is +.25.
        self.assertEqual(run(.25).getpixel((0, 0)), (188, 204, 247, 255))
        self.assertEqual(run(.5).getpixel((0, 0)), (137, 149, 182, 255))
        self.assertEqual(run(.75), image)

    def test_relative_window_and_easing(self):
        source = Image.new("RGBA", (1, 1), "black")
        curve = dict(start=.25, end=.75, easing="ease_in", keyframes=[
            dict(time=0, offset=1), dict(time=.5, offset=0)])
        run = render(source, curve)
        self.assertIs(run(.2), source)
        self.assertEqual(run(.25).getpixel((0, 0))[0], 255)
        self.assertEqual(run(.5).getpixel((0, 0))[0], 225)
        self.assertIs(run(.75), source)
        linear = render(source, dict(curve, easing=[0, 0, 1, 1]))
        self.assertEqual(linear(.5).getpixel((0, 0))[0], 188)

    def test_last_before_mask_and_fade(self):
        image = Image.new("RGBA", (4, 4), "red")
        run = render(image, dict(fade_in=.5, keyframes=[dict(time=0, offset=1)]),
                     grade=dict(brightness=-1), vignette=dict(intensity=1))
        self.assertEqual(run(0).getpixel((0, 0)), (0, 0, 0, 255))
        self.assertAlmostEqual(run(.25).getpixel((0, 0))[0], 128, delta=1)
        self.assertEqual(run(.5), Image.new("RGBA", (4, 4), "white"))

    def test_exposure_limits_and_shadow_clip(self):
        image = Image.new("RGBA", (1, 1), (0, 1, 255, 255))
        run = render(image, dict(keyframes=[dict(time=0, exposure=16),
                                            dict(time=.5, exposure=-16)]))
        self.assertEqual(run(0).getpixel((0, 0)), (0, 255, 255, 255))
        self.assertEqual(run(.5).getpixel((0, 0)), (0, 0, 0, 255))
        cut = render(image, dict(keyframes=[dict(time=0, offset=-1)]))
        self.assertEqual(cut(0).getpixel((0, 0)), (0, 0, 0, 255))

    def test_bad_parameters(self):
        first = dict(time=.1, offset=0)
        for bad in ({}, {"keyframes": [first], "easing": "bad"},
                    {"keyframes": [first], "gamma": 1},
                    {"keyframes": [first], "start": .95},
                    {"keyframes": [first, first]},
                    {"keyframes": [first, dict(time=0, offset=.2)]},
                    *[dict(keyframes=k) for k in (
                        [], None, [None], [{}], [dict(time=0)], [dict(offset=1)],
                        [dict(first, offset=True)], [dict(first, gamma=3)],
                        [dict(first, time=-.01)], [dict(first, time=float("nan"))],
                        [dict(first, exposure=float("inf"))], [dict(first, exposure=16.01)],
                        [dict(first, offset=-1.1)])]):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "exposure_curve"):
                render(None, bad)


if __name__ == "__main__":
    unittest.main()
