"""Pixel checks for linked flare ghosts, source motion and straight alpha."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from effects import Effects
from lens_flare import LensFlare


def ghost(position, color="#FF0000", radius=.04, strength=1):
    return dict(position=position, radius=radius, color=color, strength=strength)


class LensFlareTests(unittest.TestCase):
    def test_moving_source_and_ghosts_cross_center(self):
        frame = Image.new("RGBA", (201, 101), "black")
        flare = LensFlare(dict(center=[.2, .1], axis_center=[.45, .4], halo=0, intensity=1,
                               ghosts=[ghost(.4), ghost(1.6, "#00FF00")],
                               keyframes=[dict(time=1, center=[.6, .3])]), 2)
        for t, red, green in [(0, (60, 22), (120, 58)), (1, (108, 34), (72, 46)),
                              (.5, (84, 28), (96, 52))]:
            result = np.asarray(flare.apply(frame, 1, t))
            for channel, (x, y) in enumerate((red, green)):
                peak = result[..., channel].max()
                self.assertEqual(result[y, x, channel], peak)
                self.assertGreater(peak, 200)
                self.assertEqual(result[y, x, 1-channel], 0)
            self.assertFalse(result[..., 2].any())

    def test_brightness_and_hold(self):
        frame = Image.new("RGBA", (101, 101), "black")
        flare = LensFlare(dict(center=[.2, .2], halo=0, intensity=.5, ghosts=[ghost(0)],
                               keyframes=[dict(time=0, intensity=1),
                                          dict(time=.5, center=[.6, .6]),
                                          dict(time=1, intensity=0)]), 2)
        peak = flare.apply(frame, 1, 0).getpixel((20, 20))[0]
        self.assertGreater(peak, 200)
        self.assertAlmostEqual(flare.apply(frame, .5, .5).getpixel((60, 60))[0], peak/4, delta=1)
        self.assertAlmostEqual(flare.apply(frame, 1, .75).getpixel((60, 60))[0], peak/4, delta=1)
        self.assertEqual(flare.apply(frame, 1, 1.5), frame)

    def test_directional_halo_and_degenerate_axis(self):
        frame = Image.new("RGBA", (201, 201), "black")
        opts = dict(center=[.5, .5], axis_center=[.9, .5], ghosts=[], radius=.3)
        first = LensFlare(opts, 1).apply(frame, 1, 0)
        self.assertGreater(first.getpixel((145, 100))[0], first.getpixel((55, 100))[0])
        symmetric = LensFlare(dict(opts, axis_center=[.5, .5]), 1).apply(frame, 1, 0)
        self.assertEqual(symmetric.getpixel((100, 70)), symmetric.getpixel((130, 100)))

    def test_framing_no_wrap_no_seams(self):
        for size in ((161, 321), (321, 161)):
            frame = Image.new("RGBA", size, "black")
            center = [80/(size[0]-1), 96/(size[1]-1)]
            flare = LensFlare(dict(center=center, ghosts=[ghost(0, radius=.2)], halo=0), 2)
            out = np.asarray(flare.apply(frame, 1, .5))
            for delta in (1, 8, 24, 31):
                self.assertEqual(out[96-delta, 80, 0], out[96, 80+delta, 0])
            clip = LensFlare(dict(center=[0, 0], halo=0, ghosts=[ghost(0), ghost(3)]), 1)
            clipped = clip.apply(frame, 1, 0)
            self.assertGreater(clipped.getpixel((0, 0))[0], 0)
            self.assertEqual(clipped.getpixel((-1, -1)), (0, 0, 0, 255))

    def test_alpha_identity_and_replay(self):
        frame = Image.new("RGBA", (17, 17), (13, 64, 96, 80))
        frame.putpixel((8, 8), (5, 4, 3, 0))
        before = frame.copy()
        fx = LensFlare(dict(center=[.5, .5]), 1)
        out = fx.apply(frame, 1, .4)
        self.assertEqual(out.getchannel("A"), before.getchannel("A"))
        self.assertEqual(out.getpixel((8, 8)), before.getpixel((8, 8)))
        self.assertGreater(out.getpixel((8, 7))[0], 13)
        self.assertEqual(fx.apply(frame, 1, .4), out)
        self.assertIs(fx.apply(frame, 0, .4), frame)
        self.assertEqual(LensFlare(dict(halo=0, ghosts=[]), 1).apply(frame, 1, 0), frame)
        self.assertEqual(frame, before)

    def test_local_clock_and_fade(self):
        frame = Image.new("RGBA", (201, 101), "black")
        opts = dict(center=[.25, .5], intensity=1, halo=0, ghosts=[ghost(0)],
                    keyframes=[dict(time=.5, center=[.75, .5])])
        spec = dict(lens_flare=dict(opts, start=.5, end=1.5, fade_in=.5, fade_out=.5))
        render = Effects(spec, 2, 24, 48, Path).renderer(lambda t: frame)
        for t in (.25, .5, 1.5, 1.75):
            self.assertIs(render(t), frame)
        direct = LensFlare(opts, 1)
        for t, amount in ((.75, .5), (1, 1), (1.25, .5)):
            self.assertEqual(render(t), direct.apply(frame, amount, t-.5))
        spec["lens_flare"]["keyframes"] = [dict(time=1.25, intensity=0)]
        with self.assertRaisesRegex(ValueError, "lens_flare"):
            Effects(spec, 2, 24, 48, Path)

    def test_validation(self):
        k = dict(time=.3, center=[.2, .1])
        for bad in [None, dict(extra=1), dict(color="#ccc"), dict(radius=0), dict(halo=True),
                    dict(center=[.1]), dict(center=[1.1, .2]), dict(axis_center=[0, -1]),
                    dict(intensity=float("inf")), dict(keyframes=[]), dict(ghosts=None),
                    *[dict(keyframes=keys) for keys in (
                        [k, k], [k, dict(k, time=.1)], [dict(time=0)], [dict(k, time=2)],
                        [dict(k, time=float("nan"))], [dict(k, other=1)])],
                    *[dict(ghosts=[g]) for g in (None, {}, ghost(0, "blue"), ghost(2, radius=0),
                                                  ghost(True), ghost(.3, strength=-1), dict(ghost(.4), x=1))]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                LensFlare(bad, 1)
        fx = LensFlare({}, 1)
        self.assertRaises(ValueError, fx.apply, Image.new("RGB", (1, 1)), 1, 0)
        self.assertRaises(ValueError, fx.apply, Image.new("RGBA", (1, 1)), -1, 0)


if __name__ == "__main__":
    unittest.main()
