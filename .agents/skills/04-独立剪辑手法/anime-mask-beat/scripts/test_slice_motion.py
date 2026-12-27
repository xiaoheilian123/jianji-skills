"""Regressions for frame boundaries, transparency and motion of single-source strips."""
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from slice_motion import SliceMotion, build


def make(**changes):
    spec = dict(cuts=[0, 1], travel=4, easing="linear")
    spec.update(changes)
    return SliceMotion(spec, 30, 10)


class Slices(unittest.TestCase):
    def test_opposite_vertical_motion(self):
        stage = make()
        image = Image.new("RGBA", (8, 8), "white")
        image.putpixel((3, 4), (20, 40, 90, 127))
        self.assertIsNone(stage.apply(image, 1, 0).getbbox())
        out = stage.apply(image, 1, 2/30)
        self.assertEqual(out.crop((0, 0, 4, 8)).getbbox(), (0, 0, 4, 4))
        self.assertEqual(out.crop((4, 0, 8, 8)).getbbox(), (0, 6, 4, 8))
        self.assertEqual(out.getpixel((3, 0)), image.getpixel((3, 4)))
        self.assertEqual(image.getpixel((3, 0)), (255, 255, 255, 255))

    def test_spatial_order_and_unequal_travel(self):
        image = Image.new("RGBA", (8, 8), "blue")
        stage = make(axis="rows", cuts=[2, 0], travel=[2, 4],
                     limits=[0, .375, 1], direction=["left", "right"])
        out = stage.apply(image, 1, 2/30)
        self.assertEqual(out.getbbox(), (0, 3, 4, 8))
        out = stage.apply(image, 1, 3/30)
        self.assertEqual(out.crop((0, 0, 8, 3)).getbbox(), (4, 0, 8, 3))
        self.assertEqual(out.crop((0, 3, 8, 8)).getbbox(), (0, 0, 6, 5))

    def test_subpixel_alpha_and_partial_weight(self):
        image = Image.new("RGBA", (7, 7), "red")
        stage = make(cuts=[0], travel=2)
        for out in (stage.apply(image, 1, 1/30), stage.apply(image, .5, 0)):
            r, g, b, a = out.getpixel((3, 3))
            self.assertIn(a, (127, 128))
            self.assertEqual((r, g, b), (255, 0, 0))
            self.assertEqual(out.getpixel((3, 4))[3], 0)
        self.assertIs(stage.apply(image, 0, 0), image)

    def test_curves_and_no_seams(self):
        image = Image.new("RGBA", (9, 8), "orange")
        out = make(cuts=[0, 0], direction="down", easing=["linear", "ease_out"]).apply(image, 1, 2/30)
        self.assertEqual(out.crop((0, 0, 4, 8)).getbbox(), (0, 0, 4, 4))
        self.assertEqual(out.crop((4, 0, 9, 8)).getbbox(), (0, 0, 5, 6))
        stage = make(cuts=[0, 0, 0], travel=2, direction="down", easing=[0, 0, 1, 1])
        self.assertEqual(list(stage.apply(image, 1, 1/30).getchannel("A").getextrema()), [0, 255])
        self.assertEqual(stage.apply(image, 1, 1/30).crop((0, 0, 9, 4)).tobytes(),
                         image.crop((0, 0, 9, 4)).tobytes())

    def test_settlement_and_hold_use_current_frame(self):
        for fps in (24, 30, 60, 24000/1001):
            stage = SliceMotion(dict(cuts=[0, 3, 1], travel=4), fps, 10)
            for index in (7, 8, 9):
                frame = Image.new("RGBA", (17, 5), (10*index, 20, 90, 111))
                self.assertEqual(stage.apply(frame, 1, index/fps).tobytes(), frame.tobytes())

    def test_builder_preserves_source_clock_and_options(self):
        spec = dict(source="a.mp4", start=1.2, cuts=[0, 3], travel=5,
                    effects={"grade": {"exposure": .1}})
        layer, = build(spec, 12, 24, 32, 18)
        self.assertEqual((layer["at"], layer["start"], layer["end"]), (0, 1.2, 1.7))
        self.assertEqual(layer["effects"]["slices"], dict(cuts=[0, 3], travel=5))
        self.assertEqual(layer["effects"]["grade"], {"exposure": .1})
        self.assertNotIn("slices", spec["effects"])

    def test_invalid(self):
        for changes in (dict(cuts=[]), dict(cuts=[True]), dict(cuts=[-1]),
                        dict(cuts=[0, 6]), dict(travel=[2]), dict(travel=0),
                        dict(travel=1.5), dict(direction="left"), dict(axis="z"),
                        dict(limits=[0, .01, 1]), dict(limits=[0, 1, .5]),
                        dict(easing=["ease_in", "invalid"]), dict(source="a.PNG", start=1),
                        dict(effects={"slices": {}}), dict(unknown=3)):
            cfg = dict(source="a.mp4", cuts=[0, 1], travel=4)
            cfg.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                build(cfg, 10, 30, 10, 10)


if __name__ == "__main__":
    unittest.main()
