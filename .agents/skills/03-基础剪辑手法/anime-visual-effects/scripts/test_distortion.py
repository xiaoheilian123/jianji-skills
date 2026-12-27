"""Pixel and timing checks for localized memory transitions."""
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from composite import Mask, blend
from effects import Effects


def render(frame, **params):
    return Effects(params, 1, 20, 20, Path).renderer(lambda _: frame)


def grid():
    frame = Image.new("RGBA", (129, 129))
    frame.putdata([(min(255, 2*x), min(255, 2*y), 100, 255)
                   for y in range(129) for x in range(129)])
    return frame


class DistortionTests(unittest.TestCase):
    def test_local_twist_and_ramp(self):
        frame = grid()
        warp = dict(center=[.75, .5], radius=32/129, twist=180,
                    start=.1, end=.9, fade_in=.2, fade_out=.2)
        apply = render(frame, warp=warp)
        self.assertIs(apply(.1), frame)
        self.assertIs(apply(.9), frame)
        full = apply(.5)
        self.assertEqual(full.crop((0, 0, 65, 129)), frame.crop((0, 0, 65, 129)))
        # At half radius the falloff is 1/2. A point on the right moves down.
        self.assertEqual(full.getpixel((96, 80)), frame.getpixel((112, 64)))
        self.assertEqual(full.getpixel((96, 64)), frame.getpixel((96, 64)))
        self.assertEqual(apply(.2), apply(.8))
        self.assertGreater(apply(.2).getpixel((96, 80))[1], 128)
        self.assertLess(apply(.2).getpixel((96, 80))[1], 160)

    def test_stretch_and_wave_independent(self):
        frame = grid()
        stretch = render(frame, warp=dict(radius=32/129, stretch=.5))(.5)
        self.assertEqual(stretch.getpixel((80, 64)), frame.getpixel((76, 64)))
        wave = render(frame, warp=dict(radius=32/129, wave=8, wavelength=64))(.5)
        self.assertEqual(wave.getpixel((64, 80)), frame.getpixel((60, 80)))
        self.assertEqual(wave.getpixel((64, 48)), frame.getpixel((68, 48)))

    def test_channel_phase_and_opposite_offsets(self):
        frame = Image.new("RGBA", (15, 11), "black")
        frame.putpixel((7, 5), (255, 255, 255, 255))
        run = render(frame, rgb_split=dict(start=.1, distance=2, frequency=2))
        self.assertEqual(run(.1).getpixel((9, 5)), (255, 0, 0, 255))
        self.assertEqual(run(.1).getpixel((7, 5)), (0, 255, 0, 255))
        self.assertEqual(run(.1).getpixel((5, 5)), (0, 0, 255, 255))
        self.assertEqual(run(.35).getpixel((9, 5)), (0, 0, 255, 255))
        self.assertEqual(run(.6), run(.1))
        down = render(frame, rgb_split=dict(distance=2, angle=90))(.5)
        self.assertEqual(down.getpixel((7, 7)), (255, 0, 0, 255))

    def test_shake_is_local_time_and_repeatable(self):
        frame = grid()
        run = render(frame, shake=dict(x=3, y=2, frequency=2, start=.25, end=.85))
        self.assertIs(run(.2), frame)
        self.assertEqual(run(.25).getpixel((64, 64)), frame.getpixel((61, 64)))
        self.assertEqual(run(.375).getpixel((64, 64)), frame.getpixel((64, 62)))
        self.assertEqual(run(.75), run(.25))
        self.assertIs(run(.85), frame)

    def test_edge_extension_and_screen_mask(self):
        params = dict(warp=dict(twist=-160, stretch=-.5, wave=14, radius=1.1),
                      shake=dict(x=3.4, y=2.1), rgb_split=dict(distance=5, angle=-37))
        solid = Image.new("RGBA", (128, 72), "white")
        self.assertEqual(render(solid, **params)(.3), solid)
        frame = grid()
        layer = render(frame, **params)(.3)
        mask = Mask(dict(type="linear", center=[.4,.5], direction="left", feather=.04), 1)
        result = blend(frame, mask.apply(layer, .3), "normal")
        self.assertEqual(frame.crop((0, 0, 30, 129)), result.crop((0, 0, 30, 129)))
        self.assertNotEqual(result, frame)

    def test_transparency(self):
        frame = Image.new("RGBA", (64, 64), (0, 255, 255, 0))
        frame.paste("red", (16, 16, 48, 48))
        self.assertEqual(render(frame, rgb_split=dict(distance=3.25))(.1), frame)
        for fx in [dict(warp=dict(twist=80, stretch=.2)), dict(shake=dict(x=2.5, y=1))]:
            out = render(frame, **fx)(.2)
            self.assertTrue(any(0 < a < 255 for *_, a in out.get_flattened_data()))
            self.assertTrue(all((r,g,b) == (255,0,0)
                                for r,g,b,a in out.get_flattened_data() if a))

    def test_validation(self):
        for kind, cases in {
            "warp": [{}, {"radius":0, "wave":1}, {"center":[0,1.1], "twist":1},
                     {"wave":3, "wavelength":0}, {"stretch":1}, {"twist":float("nan")},
                     {"stretch":.1,"wavelength":128}],
            "rgb_split": [{"distance":True}, {"angle":361}, {"frequency":11}, {"extra":1}],
            "shake": [{"frequency":0}, {"frequency":10}, {"x":0,"y":0}, {"seed":1}],
        }.items():
            for params in cases:
                with self.subTest(kind=kind, params=params), self.assertRaisesRegex(ValueError, kind):
                    render(None, **{kind:params})


if __name__ == "__main__":
    unittest.main()
