import sys
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from center_stack import CenterStack


class Stacks(unittest.TestCase):
    def setUp(self):
        self.base, *self.photos = [Image.new("RGB", (120,80), c)
                                  for c in ("black","red","blue","red")]

    def test_irregular_cuts_repeat_and_clean_tail(self):
        stack = CenterStack([0,2,5,11], initial=.4, travel=3, blur=0)
        for i, center, corner in [(0,0,-1),(1,0,0),(2,1,0),(4,1,1),(5,2,1),(7,2,2),(10,2,2)]:
            out = stack.render(self.base, self.photos.__getitem__, i)
            self.assertEqual(out.getpixel((60,40)), self.photos[center].getpixel((0,0)))
            back = self.photos[corner] if corner >= 0 else self.base
            self.assertEqual(out.getpixel((2,2)), back.getpixel((2,2)))

    def test_streak_and_anchor(self):
        photo = self.photos[0]
        ImageDraw.Draw(photo).rectangle((60,0,66,79), "white")
        a = CenterStack([0,5], center=(.25,.5), initial=.5)
        b = CenterStack([0,5], center=(.25,.5), initial=.5, blur=0)
        def render(stack, i):
            return stack.render(self.base, self.photos.__getitem__, i)
        self.assertNotEqual(render(a,0),render(b,0))
        self.assertEqual(render(a,0).getpixel((30,40)), (255,0,0))
        self.assertEqual(render(a,2),photo)
        self.assertEqual(render(a,4),photo)

    def test_validation(self):
        for cuts in ([0], [1,3], [0,3,3], [0,3,4], [0,2.5]):
            with self.assertRaises(ValueError):
                CenterStack(cuts)
        stack = CenterStack([0,2])
        for i in (-1,2,False):
            with self.assertRaises(ValueError):
                stack.render(self.base, self.photos.__getitem__, i)
        with self.assertRaises(ValueError):
            stack.render(self.base, lambda k: Image.new("RGB",(30,20)), 0)


if __name__ == "__main__":
    unittest.main()
