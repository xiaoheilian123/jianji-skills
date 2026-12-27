import sys
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from photo_inset import PhotoInset


class Insets(unittest.TestCase):
    size = (160, 100)

    def pic(self, red):
        return Image.new("RGB", self.size, (red, 30, 50))

    def test_edges_and_foot(self):
        p = PhotoInset(self.size, 5, angle=0, scale=.5, border=.04, foot=.12, color="white")
        old, new = self.pic(70), self.pic(120)
        self.assertEqual(p.render(old, new, 0), old)
        frame = p.render(old, new, 4)
        self.assertEqual(frame.getpixel((80, 50))[0], 70)
        for y in (24, 78):
            self.assertEqual(frame.getpixel((80, y)), (255,)*3)
        for y in (20, 85):
            self.assertEqual(frame.getpixel((80, y))[0], 120)
        self.assertEqual(frame, p.render(old, new, 9))
        self.assertEqual((old, new), (self.pic(70), self.pic(120)))

    def test_nested_clocks(self):
        p = PhotoInset(self.size, 4, angle=0, scale=.5, border=0)
        a = p.bind(self.pic, lambda i: self.pic(50+i), at=4)
        b = p.bind(a, lambda i: self.pic(100+i), at=9)
        self.assertEqual(b(3), self.pic(3))
        self.assertEqual(b(9), a(9))
        frame = b(12)
        self.assertEqual([frame.getpixel((x, 50))[0] for x in (80, 48, 10)], [4, 55, 103])
        live = p.bind(self.pic, self.pic, at=4, freeze=False)
        self.assertEqual(live(11).getpixel((80, 50))[0], 11)

    def test_tilt_and_validation(self):
        p = PhotoInset(self.size, 6, center=(.25,.4), angle=8, tilt=25, scale=.32)
        im = p.render(self.pic(200), self.pic(0), 5)
        self.assertEqual(im.getpixel((40,40))[0], 200)
        self.assertEqual(im.getpixel((99,40))[0], 0)
        for kwargs in (dict(scale=0), dict(border=-1), dict(center=(0,2)), dict(angle=float("nan"))):
            with self.assertRaises(ValueError):
                PhotoInset(self.size, 5, **kwargs)
        with self.assertRaises(ValueError):
            p.render(self.pic(0), Image.new("RGB",(10,10)), 3)
        with self.assertRaises(ValueError):
            p.bind(self.pic, self.pic, at=-1)


if __name__ == "__main__":
    unittest.main()
