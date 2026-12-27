"""Pixel checks for independent scale, orthographic and perspective card turns."""
import math
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from motion import Motion


def pose(**values):
    return {"time": 0, **values}


class FlipTests(unittest.TestCase):
    def setUp(self):
        self.card = Image.new("RGBA", (200, 160), "white")
        ImageDraw.Draw(self.card).rectangle((20, 20, 59, 59), fill="red")

    def render(self, perspective=0, **values):
        return Motion({"keyframes": [pose(**values)], "perspective": perspective},
                      1).apply(self.card, 0)

    def test_independent_scale_and_opacity(self):
        squeezed = self.render(scale=.5, scale_x=.5, scale_y=2, opacity=.4)
        self.assertEqual(squeezed.getbbox(), (75, 0, 125, 160))
        self.assertEqual(squeezed.getpixel((85, 40)), (255, 0, 0, 102))
        self.assertEqual(self.render(scale_y=.5).getbbox(), (0, 40, 200, 120))

    def test_orthographic_rotation_keeps_other_axis(self):
        self.assertEqual(self.render(rotation_y=60).getbbox(), (50, 0, 150, 160))
        self.assertEqual(self.render(rotation_x=-60).getbbox(), (0, 40, 200, 120))

    def test_edge_and_back(self):
        for values in (dict(scale_x=0), dict(scale_y=0), dict(rotation_y=-90),
                       dict(rotation_x=270), dict(rotation_x=90, rotation_y=45)):
            with self.subTest(values=values):
                self.assertIsNone(self.render(.25, **values).getbbox())
        for axis, flip in (("rotation_y", Image.Transpose.FLIP_LEFT_RIGHT),
                           ("rotation_x", Image.Transpose.FLIP_TOP_BOTTOM)):
            with self.subTest(axis=axis):
                back = self.render(.25, **{axis: 180})
                self.assertEqual(back, self.card.transpose(flip))

    def test_crossing_uses_one_empty_frame_and_keeps_source(self):
        original = self.card.copy()
        turn = Motion({"perspective": .25, "keyframes": [
            pose(rotation_y=0), {"time": 1, "rotation_y": 180}]}, 1)
        frames = [turn.apply(self.card, n/30) for n in range(31)]
        self.assertEqual([i for i, f in enumerate(frames) if not f.getbbox()], [15])
        self.assertEqual(frames[0], original)
        self.assertEqual(self.card, original)

    def test_perspective_direction(self):
        for sign in (-1, 1):
            turned = self.render(.8, rotation_y=sign*45, scale=.65)
            a = turned.crop((70, 0, 71, 160)).getbbox()
            b = turned.crop((130, 0, 131, 160)).getbbox()
            self.assertGreater(sign * (b[1]-a[1]), 5)
            self.assertGreater(sign * (a[3]-b[3]), 5)

    def test_projected_marker_matches_forward_model(self):
        canvas = Image.new("RGBA", self.card.size)
        ImageDraw.Draw(canvas).rectangle((128, 103, 132, 107), fill="white")
        model = Motion({"anchor": [.4, .25], "perspective": .7, "keyframes": [
            pose(scale_x=.8, scale_y=1.1, rotation_x=35, rotation_y=-40,
                 rotation=20, x=.1, y=.05)]}, 1)
        a, b, c = map(math.radians, (35, -40, 20))
        x, y = (130.5-80)*.8, (105.5-40)*1.1
        y, z = math.cos(a)*y, math.sin(a)*y
        x, z = math.cos(b)*x+math.sin(b)*z, -math.sin(b)*x+math.cos(b)*z
        x, y = math.cos(c)*x-math.sin(c)*y, math.sin(c)*x+math.cos(c)*y
        l, t, r, bot = model.apply(canvas, 0).getbbox()
        self.assertAlmostEqual((l+r)/2, 100+x/(1-.7*z/200), delta=1)
        self.assertAlmostEqual((t+bot)/2, 48+y/(1-.7*z/200), delta=1)

    def test_vanishing_point_at_canvas_origin(self):
        # tan(y) = -2 puts the inverse projection's horizon at x = 0.
        angle = math.degrees(math.atan(-2))
        frame = self.render(1, rotation_y=angle)
        self.assertEqual(frame.getpixel((100, 80))[3], 255)
        self.assertEqual(frame.getpixel((0, 80))[3], 0)
        self.assertGreater(frame.getbbox()[2]-100, 100-frame.getbbox()[0])

    def test_invalid(self):
        for value in (True, -.1, 1.1, float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.render(value, rotation_y=45)
        for values in (dict(scale_x=-1), dict(scale_y=True), dict(rotation_x="90"),
                       dict(rotation_y=float("nan")), dict(scale_y=1e-320),
                       dict(scale=0), dict(scale=4, rotation_y=60)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.render(1, **values)


if __name__ == "__main__":
    unittest.main()
