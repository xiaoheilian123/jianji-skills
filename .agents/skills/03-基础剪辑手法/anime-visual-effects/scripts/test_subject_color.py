"""Pixel checks for the same-frame color reveal and its foreground-only focus."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from subject_color import SubjectColor


class SubjectColorTests(unittest.TestCase):
    def setUp(self):
        self.rgb = Image.new("RGB", (96, 64), "teal")
        self.rgb.paste("red", (16, 8, 80, 56))
        self.matte = Image.new("L", self.rgb.size)
        self.matte.paste(255, (16, 8, 80, 56))

    def test_hold_fade_and_full_color(self):
        fx = SubjectColor(12, start_frame=2, color_frame=8)
        out = [fx.render(self.rgb, self.matte, n) for n in range(12)]
        self.assertEqual(out[0], out[2])
        self.assertEqual(len(set(out[0].getpixel((40, 16)))), 1)
        self.assertEqual(out[5].getpixel((40, 16)),
                         Image.blend(out[2], self.rgb, .5).getpixel((40, 16)))
        for frame in out:
            self.assertEqual(frame.getpixel((4, 5)), (0, 128, 128))
        for frame in out[8:]:
            self.assertEqual(frame, self.rgb)
        self.assertEqual(self.rgb.getpixel((40, 16)), (255, 0, 0))

    def test_sweep_direction(self):
        for direction, point, opposite in [
            ("right", (20, 30), (70, 30)), ("left", (70, 30), (20, 30)),
            ("up", (45, 45), (45, 15)), ("down", (45, 15), (45, 45)),
        ]:
            fx = SubjectColor(8, color_frame=6, direction=direction, feather=.02)
            out = fx.render(self.rgb, self.matte, 3)
            self.assertEqual(out.getpixel(point), self.rgb.getpixel(point))
            self.assertEqual(len(set(out.getpixel(opposite))), 1)
            self.assertEqual(fx.render(self.rgb, self.matte, 6), self.rgb)

    def test_moving_alpha_once_and_occlusion(self):
        fx = SubjectColor(10, start_frame=4, color_frame=8)
        gray = fx.render(self.rgb, self.matte, 0)
        alpha = Image.new("L", self.rgb.size)
        alpha.paste(128, (48, 8, 80, 56))
        rgba = Image.new("RGBA", self.rgb.size, "lime")
        rgba.putalpha(alpha)
        self.assertEqual(fx.render(self.rgb, rgba, 2), Image.composite(gray, self.rgb, alpha))
        self.assertEqual(fx.render(self.rgb, Image.new("L", self.rgb.size), 3), self.rgb)
        self.assertEqual(fx.render(self.rgb, self.matte, 4), gray)

    def test_focus_has_no_background_leak(self):
        self.rgb.putpixel((48, 32), (255, 255, 255))
        self.matte.paste(0, (23, 20, 26, 30))
        orig = np.asarray(self.rgb).copy()
        alt = Image.composite(self.rgb, Image.new("RGB", self.rgb.size, "yellow"), self.matte)
        fx = SubjectColor(10, color_frame=8, focus_frame=4, bokeh={"radius": .08})
        plain = SubjectColor(10, color_frame=8)
        blurred = fx.render(self.rgb, self.matte, 0)
        self.assertLess(blurred.getpixel((48, 32))[0], 255)
        region = np.asarray(self.matte) != 0
        other = fx.render(alt, self.matte, 0)
        np.testing.assert_array_equal(np.asarray(blurred)[region], np.asarray(other)[region])
        for n in range(10):
            out = fx.render(self.rgb, self.matte, n)
            np.testing.assert_array_equal(np.asarray(out)[~region], orig[~region])
            if n >= 4:
                self.assertEqual(out, plain.render(self.rgb, self.matte, n))
        np.testing.assert_array_equal(np.asarray(self.rgb), orig)

    def test_invalid_settings(self):
        for change in ({"start_frame": 5}, {"color_frame": 0}, {"color_frame": 10},
                       {"focus_frame": True}, {"focus_frame": 10}, {"direction": "side"},
                       {"bokeh": {}}, {"focus_frame": 4, "bokeh": {"radius": -1}}):
            with self.assertRaises(ValueError):
                SubjectColor(10, **dict({"color_frame": 5}, **change))
        fx = SubjectColor(10, color_frame=5)
        for matte in (self.rgb, Image.new("L", (95, 64))):
            with self.assertRaises(ValueError):
                fx.render(self.rgb, matte, 0)
        with self.assertRaises(ValueError):
            fx.render(self.rgb, self.matte, 10)


if __name__ == "__main__":
    unittest.main()
