"""Pixel-level checks for masks, blending and transitions."""
import sys
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from composite import Mask, blend, transition


def frame(color=(100, 50, 0, 255)):
    return Image.new("RGBA", (20, 10), color)


class MaskTests(unittest.TestCase):
    def test_rectangle_preserves_alpha_and_input(self):
        original = frame((20, 30, 40, 80))
        self.assertIs(Mask(None, 1).apply(original, 0), original)
        mask = Mask({"type": "rectangle", "size": [0.5, 0.6]}, 1)
        result = mask.apply(original, 0)
        self.assertEqual(result.getchannel("A").getbbox(), (5, 2, 15, 8))
        self.assertEqual(result.getpixel((8, 5)), (20, 30, 40, 80))
        self.assertEqual(original.getchannel("A").getextrema(), (80, 80))

    def test_ellipse_inversion_and_polygon(self):
        cut = Mask({"type": "ellipse", "invert": True}, 1).apply(frame(), 0)
        self.assertEqual(cut.getpixel((0, 0))[3], 255)
        self.assertEqual(cut.getpixel((10, 5))[3], 0)
        triangle = {"type": "polygon", "points": [[0, 0], [1, 0], [0, 1]]}
        matte = Mask(triangle, 1).apply(frame(), 0)
        self.assertEqual(matte.getpixel((1, 1))[3], 255)
        self.assertEqual(matte.getpixel((18, 8))[3], 0)

    def test_moving_edge(self):
        mask = Mask({"type": "linear", "keyframes": [
            {"time": 0, "center": [0, 0]}, {"time": 1, "center": [1, 0]}]}, 2)
        for t, width in [(0, 0), (0.25, 5), (1, 20), (1.5, 20), (0.5, 10)]:
            alpha = mask.apply(frame(), t).getchannel("A")
            self.assertEqual(alpha.histogram()[255], width * 10)
            self.assertEqual(alpha.getpixel((0, 3)), 255 if width else 0)
        implicit = Mask({"type": "linear", "direction": "up",
                         "keyframes": [{"time": 1, "center": [0, 0]}]}, 1)
        self.assertEqual(implicit.apply(frame(), 0.4).getbbox(), (0, 3, 20, 10))

    def test_feather(self):
        spec = {"type": "linear", "feather": 0.1}
        alpha = Mask(spec, 1).apply(frame(), 0).getchannel("A")
        self.assertGreater(alpha.getpixel((9, 5)), alpha.getpixel((10, 5)))
        self.assertGreater(alpha.getpixel((10, 5)), 0)
        self.assertLess(alpha.getpixel((9, 5)), 255)

    def test_invalid(self):
        invalid = [[], {}, {"type": "linear", "size": [1, 1]},
                   {"type": "polygon", "points": [[0, 0], [0, 1], [0, 0.5]]},
                   {"type": "polygon", "points": [[0, 0], [1, 1], [0, -1]]},
                   {"type": "rectangle", "size": [0, 1]},
                   {"type": "linear", "direction": "north"},
                   {"type": "linear", "feather": float("nan")},
                   {"type": "ellipse", "center": [1.1, 0]},
                   {"type": "ellipse", "invert": 1},
                   {"type": "ellipse", "keyframes": []},
                   {"type": "linear", "keyframes": [{"time": 2, "center": [0, 0]}]},
                   {"type": "linear", "keyframes": [{"time": 0, "center": [0, 0]}] * 2}]
        for spec in invalid:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                Mask(spec, 1)
        self.assertRaises(ValueError, Mask, None, float("inf"))
        self.assertRaises(ValueError, Mask(None, 1).apply, frame(), True)


class CompositingTests(unittest.TestCase):
    def test_blend_modes(self):
        base = frame((100, 0, 255, 255))
        layer = frame((255, 80, 0, 255))
        for mode, expected in [("normal", (255, 80, 0)), ("screen", (255, 80, 255)),
                               ("multiply", (100, 0, 0)), ("add", (255, 80, 255))]:
            with self.subTest(mode=mode):
                self.assertEqual(blend(base, layer, mode).getpixel((0, 0)), (*expected, 255))
                transparent = frame((255, 80, 0, 0))
                self.assertEqual(blend(base, transparent, mode), base)
                result = blend(base, frame((255, 80, 0, 128)), mode)
                for actual, x, y in zip(result.getpixel((0, 0)), (100, 0, 255, 255), (*expected, 255)):
                    self.assertAlmostEqual(actual, (x*127 + y*128)/255, delta=0.5)
        self.assertEqual(blend(frame((51, 51, 51, 255)), frame((100, 100, 100, 255)),
                               "screen").getpixel((0, 0)), (131, 131, 131, 255))

    def test_transitions(self):
        a, b = frame("red"), frame("blue")
        for kind in ("fade_black", "fade_white", "dissolve", "wipe_left", "wipe_right"):
            self.assertEqual(transition(a, b, kind, 0), a)
            self.assertEqual(transition(a, b, kind, 1), b)
        self.assertEqual(transition(a, b, "fade_black", 0.5), frame("black"))
        self.assertEqual(transition(a, b, "fade_white", 0.5), frame("white"))
        self.assertEqual(transition(a, b, "dissolve", 0.5), frame((127, 0, 127, 255)))
        for kind, x in [("wipe_left", 19), ("wipe_right", 0)]:
            mix = transition(a, b, kind, 0.25)
            self.assertEqual(mix.getpixel((x, 0)), (0, 0, 255, 255))
            self.assertEqual(mix.getchannel("B").histogram()[255], 50)

    def test_invalid_frames_and_modes(self):
        a = frame()
        self.assertRaises(ValueError, blend, a, a, [])
        self.assertRaises(ValueError, blend, a, a.convert("RGB"), "normal")
        self.assertRaises(ValueError, blend, a, a.resize((2, 2)), "normal")
        self.assertRaises(ValueError, transition, a, a, "bad", 0.5)
        self.assertRaises(ValueError, transition, a, a, "dissolve", float("nan"))
        self.assertRaises(ValueError, transition, a, frame((0, 0, 0, 0)), "dissolve", 0.5)


if __name__ == "__main__":
    unittest.main()
