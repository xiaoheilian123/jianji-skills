"""Pixel geometry, local timing and validation of editable reveals."""

from pathlib import Path
import sys
import unittest

from PIL import Image, ImageChops

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(skill_dir("anime-visual-effects") / "scripts")]
from composite import Mask
from reveal import build
from effects import Window
from roughcut import number


def plan(shape, cuts=(0, 5, 10, 15, 20), **opts):
    return build(dict(shape=shape, source="new.mp4", cuts=list(cuts), **opts), 30, 30, 320, 180)


def matte(layer):
    return Mask(layer.get("mask"), 1).apply(Image.new("RGBA", (320, 180), "white"), 0).getchannel("A")


class Reveals(unittest.TestCase):
    def test_pulse_end_matches_editor_time_base(self):
        for fps in (24, 30, 60, 24000/1001, 30000/1001, 29.97):
            for step in (3, 5, 7, 10):
                for start in (0, .1, 1.5, 20.433, 133.261):
                    cuts = [i * step for i in range(5)]
                    spec = dict(source="clip.mp4", start=start, shape="columns", cuts=cuts, flash=.3)
                    layer = build(spec, cuts[-1], fps, 64, 36)[-1]
                    duration = float(number(layer["end"]) - number(layer["start"]))
                    window = Window(layer["effects"]["grade"], duration, fps, step)
                    self.assertEqual(window.weight(0), 1)
                    self.assertEqual(window.weight(duration), 0)

    def test_order_and_clock(self):
        for fps in (24, 30, 60):
            pts = [0, 3, 7, 11, 16]
            layers = build(
                dict(
                    source="a.mp4", start=2, shape="grid", cuts=pts, order="cw", flash=[0.4, 0, 0.3, 0.7]
                ),
                21,
                fps,
                320,
                180,
            )
            self.assertEqual(len(layers), 5)
            for l, i in zip(layers, pts):
                self.assertAlmostEqual(l["start"], 2 + i / fps)
                self.assertAlmostEqual(l["at"], i / fps)
                self.assertAlmostEqual(l["end"], 2 + (21 if i == 16 else 16) / fps)
            self.assertEqual(
                [l["mask"]["center"] for l in layers[:-1]],
                [[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]],
            )
            self.assertNotIn("effects", layers[1])
            self.assertNotIn("mask", layers[-1])
            self.assertAlmostEqual(layers[2]["effects"]["grade"]["brightness"], 0.3)

    def test_nonuniform_and_gapped(self):
        strips = plan("rows", [0, 4, 11, 16], gap=0.05, inset=[0.7, 0.8], order="reverse")
        self.assertTrue(matte(strips[0]).getpixel((158, 140)))
        self.assertFalse(any(matte(l).getpixel((158, 65)) for l in strips[:-1]))
        self.assertFalse(any(matte(l).getpixel((12, 40)) for l in strips[:-1]))
        self.assertEqual(matte(strips[-1]).getextrema(), (255, 255))
        self.assertEqual(
            matte(plan("columns", [0, 5, 11], limits=[0, 0.7, 1])[0]).getbbox(), (0, 0, 224, 180)
        )
        self.assertEqual(plan("grid", order="ccw", limits=[0.6, 0.4])[1]["mask"]["center"], [0.3, 0.7])

    def test_rings_do_not_reflash(self):
        for shape in ("circle", "rect", "diamond"):
            for direction in ("out", "in"):
                layers = plan(shape, direction=direction, fill=True, flash=0.4)
                masks = [matte(l) for l in layers[:-1]]
                union = Image.new("L", (320, 180))
                for m in masks:
                    self.assertIsNotNone(m.getbbox())
                    self.assertIsNone(ImageChops.darker(union, m).getbbox())
                    union = ImageChops.lighter(union, m)
                self.assertEqual(union.getextrema(), (255, 255))
                self.assertEqual(masks[0].getpixel((160, 90)), 255 if direction == "out" else 0)
                self.assertEqual(masks[0].getpixel((0, 0)), 255 if direction == "in" else 0)

    def test_variants(self):
        for shape in ("tiles", "triangles", "fan", "slant"):
            layers = plan(shape, order=[3, 1, 0, 2])
            self.assertTrue(all(matte(l).getbbox() for l in layers))
        items = plan(
            "custom",
            [0, 3, 6],
            regions=[
                dict(type="rectangle", center=[0.5, 0.5], size=[0.8, 0.5]),
                dict(type="ellipse", center=[0.5, 0.5], size=[0.5, 0.9]),
            ],
            stroke={"width": 0.005},
        )
        self.assertIn("inner_stroke", items[0]["mask"])
        self.assertIsNone(ImageChops.darker(matte(items[0]), matte(items[1])).getbbox())
        layer = plan("circle", [0, 3], sizes=[0.5], center=[0.45, 0.5])[0]
        self.assertEqual(matte(layer).getbbox(), (99, 45, 189, 135))
        still = build(dict(source="a.png", shape="columns", cuts=[0, 1, 3]), 3, 24, 320, 180)
        self.assertEqual(still[1]["start"], 0)
        self.assertAlmostEqual(still[1]["end"], 2 / 24)

    def test_reject_ambiguous_or_empty(self):
        for spec in (
            dict(order=[0, 0, 2, 3]),
            dict(order="cw"),
            dict(flash=[0.4]),
            dict(gap=0.4),
            dict(limits=[0, 0.2, 0.5, 0.7, 0.6]),
            dict(peak=True),
            dict(flash=1.5),
            dict(unknown=2),
        ):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                plan("rows", **spec)
        for params in (
            dict(direction="side"),
            dict(sizes=[0.2, 0.1, 0.4, 0.7]),
            dict(order="reverse"),
            dict(center=[2, 0]),
            dict(fill=True, sizes=[0.3, 0.5, 0.8, 1]),
        ):
            with self.subTest(params=params), self.assertRaises(ValueError):
                plan("circle", **params)
        for cuts in ([1, 4], [0, 5, 5], [0, 31], [0, False], [0]):
            with self.assertRaises(ValueError):
                plan("columns", cuts)
        with self.assertRaises(ValueError):
            plan("custom", [0, 3, 6], regions=[dict(type="rectangle", size=[0.5, 0.5])] * 2)


if __name__ == "__main__":
    unittest.main()
