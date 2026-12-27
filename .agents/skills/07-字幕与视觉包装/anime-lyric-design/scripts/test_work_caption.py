"""Pixel and timing checks for optional independent RGBA caption layers."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from work_caption import Typewriter, WorkBar


SIZE = 960, 720


class CaptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for name in ("msyhbd.ttc", "DejaVuSans.ttf", "Arial.ttf"):
            try:
                cls.font = str(ImageFont.truetype(name, 24).path)
                return
            except OSError:
                continue
        raise RuntimeError("需要微软雅黑、DejaVu Sans 或 Arial")

    def test_work_changes_do_not_tint_the_rest(self):
        for size in (SIZE, (720, 1280)):
            bar = WorkBar(size, self.font, "晨光", "Dawn", "#77AAFF")
            blue = bar.render()
            gold = WorkBar(size, self.font, "晨光", "Dawn", "#FFAA22").render()
            self.assertEqual((blue.mode, blue.size), ("RGBA", size))
            self.assertEqual(blue.getpixel((bar.left, bar.top)), (119, 170, 255, 255))
            self.assertEqual(gold.getpixel((bar.left, bar.top)), (255, 170, 34, 255))
            self.assertEqual(blue.getpixel((0, 0))[3], 0)
            self.assertEqual(blue.getchannel("A"), gold.getchannel("A"))
            self.assertNotEqual(blue, WorkBar(size, self.font, "夜", "Night", "#77AAFF").render())

    def test_sample_levels_and_direction(self):
        bar = WorkBar(SIZE, self.font, "晨光", "Dawn", "#77AAFF")
        dry = bar.render()
        self.assertEqual(dry, bar.render(np.zeros(320)))
        first = bar.render([1., -1., 0., 0.])
        second = bar.render([0., 0., .5, -.5])
        box = (0, 0, SIZE[0], bar.wave_y)
        self.assertEqual(first.crop(box), dry.crop(box))
        self.assertEqual(second.crop(box), dry.crop(box))
        box = (0, bar.wave_y, SIZE[0], SIZE[1])
        l, t, r, b = first.crop(box).getbbox()
        self.assertTrue(l > 0 and r < SIZE[0]//2)
        self.assertEqual((t, b), (0, bar.depth))
        left, top, _, bottom = second.crop(box).getbbox()
        self.assertGreater(left, SIZE[0]//2)
        self.assertEqual((top, bottom), (0, round(.5*bar.depth)))
        self.assertEqual(bar.render(), dry)

    def test_seek_and_independent_stop(self):
        bar = WorkBar(SIZE, self.font, "晨光", "Dawn", "#77AAFF")
        line = Typewriter(SIZE, self.font, "Hello", [3, 6, 7, 8, 8], 15, bottom=bar.top-8)
        self.assertIsNone(line.render(2).getbbox())
        self.assertIsNone(line.render(15).getbbox())
        a, b = line.render(3), line.render(8)
        self.assertEqual(a.getbbox(), b.getbbox())
        self.assertEqual(a.getbbox()[3], bar.top-8)
        self.assertEqual(a.getpixel((line.left, line.top)), (0, 0, 0, 255))
        self.assertEqual(a, line.render(5))
        self.assertNotEqual(a, line.render(6))
        self.assertEqual(b, line.render(14))
        self.assertEqual(line.render(3), a)

    def test_cursor_disappears_on_last_character(self):
        line = Typewriter(SIZE, self.font, "AA", [0, 4], 8, pixels=40)
        x = line.origin[0] + round(line.font.getlength("A"))
        y = line.top + line.height - line.pad
        self.assertEqual(line.render(0).getpixel((x+8, y)), (255,)*4)
        self.assertEqual(line.render(4).getpixel((x+8, y)), (0, 0, 0, 255))
        plain = Typewriter(SIZE, self.font, "AA", [0, 4], 8, cursor=False, pixels=40)
        self.assertEqual(plain.width, line.width-20)

    def test_invalid_inputs(self):
        for starts in ([1], [-1, 3], [4, 1], [2, 5], [1, True]):
            with self.subTest(starts=starts), self.assertRaises(ValueError):
                Typewriter(SIZE, self.font, "aa", starts, 5)
        for font, title, color in ((self.font, "W"*120, "#FFFFFF"),
                                   (self.font, "a\nb", "#FFFFFF"),
                                   ("//host/font.ttf", "a", "#FFFFFF"),
                                   (self.font, "b", "blue")):
            with self.assertRaises(ValueError):
                WorkBar(SIZE, font, "title", title, color)
        bar = WorkBar(SIZE, self.font, "A", "B", "#FFEEAA")
        for samples in ([], [1, 0], [float("nan")], [[.1], [.2]]):
            with self.assertRaises(ValueError):
                bar.render(samples)
        with self.assertRaises(ValueError):
            Typewriter(SIZE, self.font, "abc", [0, 1, 2], 6, bottom=2)


if __name__ == "__main__":
    unittest.main()
