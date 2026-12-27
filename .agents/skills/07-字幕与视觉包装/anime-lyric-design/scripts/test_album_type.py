"""Verify local title geometry, held labels and distance-based paper motion."""
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from album_type import FanLabels, Motion, StickerPath, bind, paper


def local_font():
    for name in ("arialbd.ttf", "DejaVuSans.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, 16).path
        except OSError:
            continue
    raise RuntimeError("手账测试需要 Arial 或 DejaVu Sans")


FONT = local_font()
SIZE = (480, 300)


class AlbumTests(unittest.TestCase):
    def test_photo_and_animated_title_share_transform(self):
        photo = Image.new("RGB", (100, 60), "#523967")
        ink = Image.new("RGBA", (30, 12), "#CCFF33")
        card = paper("photo", ink, None, 16, photo=photo)
        self.assertEqual(card.getpixel((10, 10)), (82, 57, 103, 255))
        self.assertEqual(card.getpixel((card.width//2, card.height-14)), (204, 255, 51, 255))
        blank = paper("photo", Image.new("RGBA", ink.size), None, 16, photo=photo)
        self.assertEqual(card.size, blank.size)
        motion = Motion(dict(perspective=.48, keyframes=[
            dict(time=0, rotation_y=0, rotation=0), dict(time=1, rotation_y=35, rotation=-20)
        ]), 1)
        first = bind(SIZE, card, motion, 0)
        last = bind(SIZE, card, motion, 1)
        self.assertNotEqual(first, last)
        self.assertEqual(last, motion.apply(first, 1))
        self.assertEqual(last.getchannel("A"), bind(SIZE, blank, motion, 1).getchannel("A"))

    def test_bubble_reverses_tail_only_and_tag_has_hole(self):
        left, right = [paper("bubble", "OK", FONT, 20, tail=side) for side in ("left", "right")]
        self.assertLess(left.crop((0, left.height-8, left.width, left.height)).getbbox()[2],
                        left.width//2)
        self.assertEqual(right.getchannel("A"),
                         left.getchannel("A").transpose(Image.Transpose.FLIP_LEFT_RIGHT))
        self.assertEqual(left.crop((20,20,left.width-20,left.height-40)),
                         right.crop((20,20,right.width-20,right.height-40)))
        tag = paper("tag", "POST", FONT, 20)
        self.assertEqual(tag.getpixel((tag.width-20,tag.height//2))[3], 0)
        self.assertEqual(tag.getpixel((8,tag.height//2))[3], 255)

    def test_each_bank_holds_before_blur(self):
        fan = FanLabels(SIZE, FONT, list("ABCDEF"), [2,3,4,8,9,10], travel=3, defocus=(14,18))
        self.assertIsNone(fan.render(1).getbbox())
        self.assertLess(fan.render(2).getbbox()[2], fan.render(4).getbbox()[2])
        self.assertLess(fan.render(7).getbbox()[2], 200)
        clear = fan.render(12)
        self.assertEqual(clear, fan.render(14))
        self.assertGreater(clear.getbbox()[2], 300)
        self.assertIsNone(clear.crop((195,0,285,300)).getbbox())
        self.assertNotEqual(clear.getchannel("A"), fan.render(18).getchannel("A"))
        self.assertEqual(fan.render(20), fan.render(18))
        self.assertEqual(fan.render(12), clear)

    def test_unequal_segments_and_turn(self):
        sprite = Image.new("RGBA", (15,5), "orange")
        points = [(.1,.2), (.7,.2), (.7,.5)]
        path = StickerPath((101,101), points, sprite, dash=0)
        first, mid, last = [path.render(t).getbbox() for t in (0,.5,1)]
        self.assertEqual((first[2]-first[0],last[2]-last[0]), (15,5))
        self.assertEqual(mid[0]-first[0], 45)
        self.assertAlmostEqual((last[1]+last[3])/2, 50, delta=.5)
        trail = StickerPath((101,101), points, sprite, dash=7, width=1)
        self.assertEqual(trail.render(1).getpixel((11,20))[3], 255)
        self.assertEqual(trail.render(1).getpixel((21,20))[3], 0)
        # First dash after the bend starts in the previous segment at distance 56.
        self.assertEqual(trail.render(0).getpixel((70,22))[3], 255)
        self.assertEqual(trail.render(0).getpixel((70,25))[3], 0)

    def test_invalid_artwork_and_timings(self):
        im = Image.new("RGBA", (24, 22), "white")
        for call in (
            lambda: paper("photo", "long line", FONT, 18, photo=im),
            lambda: paper("bubble", "a\nb", FONT, 18),
            lambda: paper("tag", "abc", FONT, 18, photo=im),
            lambda: bind((10,10), im, Motion({}, 1), 0),
            lambda: FanLabels(SIZE, FONT, ["A"], [0]),
            lambda: FanLabels(SIZE, FONT, ["A","B"], [0,5], defocus=(4,8)),
            lambda: FanLabels(SIZE, FONT, ["A"*30,"B"], [0,1], pixels=24),
            lambda: StickerPath(SIZE, [(0,0),(0,0)], im),
            lambda: StickerPath(SIZE, [(0,0),(1,0)], im).render(float("nan")),
        ):
            with self.assertRaises(ValueError):
                call()


if __name__ == "__main__":
    unittest.main()
