"""Check music card coverage, local time, type and optional ornament."""
import math
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from music_player import MusicPlayer


class PlayerTests(unittest.TestCase):
    def test_full_size_and_transparent_margin(self):
        for size in [(640, 360), (360, 640), (320, 180), (180, 320)]:
            with self.subTest(size=size):
                img = MusicPlayer({}, size).render(0)
                self.assertEqual((img.mode, img.size), ("RGBA", size))
                left, top, right, bottom = img.getbbox()
                self.assertEqual((left, top), (round(.04*min(size)),)*2)
                self.assertLess(right, size[0]*.75)
                self.assertLess(bottom, size[1]*.4)
                self.assertEqual(img.getpixel((left, top))[3], 0)
                alpha = img.getpixel((right-10, (top+bottom)//2))[3]
                self.assertTrue(0 < alpha < 255)
                base = Image.new("RGBA", size, "white")
                merged = Image.alpha_composite(base, img)
                self.assertEqual(merged.getpixel((0, 0)), (255,)*4)
                self.assertEqual(merged.getpixel((right, bottom)), (255,)*4)

    def test_position_rotation_and_time_seek(self):
        opts = dict(text="Blue Hour", center=[.5, .5], width=.5, speed=90, bars=False)
        size = (800, 450)
        player = MusicPlayer(opts, size)
        a, b = player.render(0), player.render(1)
        self.assertEqual(a.getbbox(), (200, 155, 600, 295))
        self.assertNotEqual(a.crop((200, 155, 340, 295)), b.crop((200, 155, 340, 295)))
        self.assertEqual(a.crop((340, 155, 600, 295)), b.crop((340, 155, 600, 295)))
        self.assertEqual(player.render(4), a)
        self.assertEqual(MusicPlayer(dict(opts, angle=90), size).render(0), b)
        self.assertEqual(MusicPlayer(dict(opts, speed=-90), size).render(3), b)
        self.assertEqual(player.render(0), a)

    def test_decorative_bars_are_optional(self):
        size = (640, 360)
        card = MusicPlayer(dict(speed=0), size)
        self.assertNotEqual(card.render(0), card.render(.15))
        still = MusicPlayer(dict(speed=0, bars=False), size)
        self.assertEqual(still.render(0), still.render(.15))
        self.assertNotEqual(still.render(0), card.render(0))

    def test_local_font(self):
        for name in ("arialbd.ttf", "DejaVuSans.ttf", "Arial.ttf"):
            try:
                font = ImageFont.truetype(name, 12).path
                break
            except OSError:
                continue
        else:
            self.fail("本机缺少 Arial 或 DejaVu Sans")
        opts = dict(font=font, text="A")
        a = MusicPlayer(opts, (640, 360)).render(0)
        b = MusicPlayer(dict(opts, text="B"), (640, 360)).render(0)
        self.assertNotEqual(a, b)

    def test_invalid_input(self):
        for change in (dict(center=[.01,.5]), dict(center=[.4]), dict(center=[math.nan,.5]),
                       dict(width=0), dict(width=2), dict(width=.01), dict(width=True),
                       dict(text="   "), dict(text="a\nb"), dict(text="W"*30),
                       dict(text="晴天"), dict(font=""), dict(font="//host/font.ttf"),
                       dict(font=None), dict(speed=math.inf), dict(angle=False),
                       dict(bars=0), dict(extra=0)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                MusicPlayer(change, (640, 360))
        player = MusicPlayer({}, (640, 360))
        for t in (-.01, math.nan, math.inf, True):
            with self.subTest(t=t), self.assertRaises(ValueError):
                player.render(t)


if __name__ == "__main__":
    unittest.main()
