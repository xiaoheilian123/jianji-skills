"""Regression checks for card order, landmark fitting and short local flashes."""
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from collage import align_points, build
from effects import Window
from reveal import build as reveal
from visual_edit import Mask, Motion, blend


class Collage(unittest.TestCase):
    def test_independent_clocks_and_priority(self):
        cards = [dict(source="a.mp4", start=3, center=[.35,.5], size=[.5,.5]),
                 dict(source="b.png", stop=14, center=[.65,.5], size=[.5,.5])]
        a, b = build(dict(cuts=[1,7], cards=cards), 24, 30, 320, 180)
        self.assertEqual([a["at"], b["at"]], [1/30, 7/30])
        self.assertAlmostEqual(a["end"], 3+23/30)
        self.assertAlmostEqual(b["end"], 7/30)
        result = Image.new("RGBA", (320,180), "green")
        for item, color in zip([a,b], ["red","blue"]):
            card = Mask(item["mask"], 1).apply(Image.new("RGBA", result.size, color), 0)
            result = blend(result, card, "normal")
        self.assertEqual(result.getpixel((90,70)), (255,0,0,255))
        self.assertEqual(result.getpixel((160,70)), (0,0,255,255))
        self.assertEqual(result.getpixel((5,70)), (0,128,0,255))

    def test_two_landmarks_on_non_square_canvas(self):
        for w,h in [(480,240), (240,480)]:
            points = {"from":[[.4,.4],[.5,.6]], "to":[[.5,.35],[.5,.65]]}
            marks = Image.new("RGBA", (w,h))
            for (x,y), color in zip(points["from"], ["red","blue"]):
                x,y = x*w,y*h
                ImageDraw.Draw(marks).ellipse((x-5,y-5,x+5,y+5), fill=color)
            item, = build(dict(cards=[dict(source="a.png", align=points)]), 6, 30, w, h)
            fitted = Motion(item["motion"], .2).apply(marks, 0)
            for (x,y), color in zip(points["to"], [(255,0,0,255),(0,0,255,255)]):
                self.assertEqual(fitted.getpixel((round(x*w),round(y*h))), color)

    def test_per_card_overrides_and_frames(self):
        for fps in (24, 30, 60, 30000/1001):
            spec = dict(flash=.6, flash_frames=2, cards=[
                dict(source="a.mp4",start=.1), dict(source="a.png",first=7,flash=0),
                dict(source="c.png",first=10,flash_frames=4,peak=2)])
            a, b, c = build(spec, 15, fps, 320, 180)
            self.assertNotIn("effects", b)
            w = Window(a["effects"]["grade"], 15/fps, fps, 15)
            self.assertEqual([w.weight(i/fps) for i in range(4)], [1,.5,0,0])
            w = Window(c["effects"]["grade"], 5/fps, fps, 5)
            self.assertEqual(w.weight(2/fps), 1)
            self.assertEqual(w.weight(4/fps), 0)

    def test_two_frame_flash_independent_of_step(self):
        base = dict(source="moving.mp4", shape="rows", cuts=[0,5,8], flash=.3, order="reverse")
        old = reveal(base, 13, 30, 320, 180)
        short = reveal(dict(base,flash_frames=2), 13, 30, 320, 180)
        self.assertEqual(old[0]["effects"]["grade"]["end"], 5/30)
        self.assertEqual(short[0]["effects"]["grade"]["end"], 2/30)
        self.assertEqual(short[1]["effects"]["grade"]["end"], 2/30)
        self.assertEqual(short[-1], old[-1])
        self.assertNotIn("effects", short[-1])
        for extra in [dict(flash_frames=4),dict(flash_frames=2,peak=2),dict(flash_frames=True)]:
            with self.assertRaises(ValueError):
                reveal(dict(base,**extra), 13, 30, 320, 180)

    def test_invalid_cards(self):
        good = dict(source="a.png")
        for spec in [dict(cards=[]),dict(cards=[good], cuts=[0,2]),dict(cards=[good], cuts=None),
                     dict(cards=[dict(good,first=0)],cuts=[2]),dict(cards=[good], cuts=[True]),
                     dict(cards=[good,good],cuts=[2,1])]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                build(spec, 15, 30, 320, 180)
        for extra in [dict(first=-1),dict(stop=16),dict(first=4,stop=4),dict(start=.1),
                      dict(align={},motion={}),dict(flash=.2,flash_frames=16),
                      dict(flash=-.1),dict(first=True),dict(size=[0,.2]),dict(center=[1.1,0]),
                      dict(size=[.00001,.2]),dict(flsh=1),dict(note=3)]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                build(dict(cards=[dict(good,**extra)]), 15, 30, 320, 180)
        with self.assertRaises(ValueError):
            align_points({"from":[[.2,.3],[.2,.3]],"to":[[0,0],[1,1]]}, 320,180)


if __name__ == "__main__":
    unittest.main()
