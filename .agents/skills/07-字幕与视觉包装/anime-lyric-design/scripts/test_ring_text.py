"""Inspect alpha, tangential orientation, timing and invalid ring artwork."""
import math
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ring_text import RingText


def local_font():
    for name in ("arialbd.ttf", "DejaVuSans.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(name, 12).path
        except OSError:
            continue
    raise RuntimeError("环字测试需要 Arial 或 DejaVu Sans")


BASE = dict(font=local_font(), text="T", font_size=19, glow=0, radius=.3, speed=90)
SIZE = (360, 240)


class RingTests(unittest.TestCase):
    def test_clockwise_and_local_time(self):
        ring = RingText(BASE, SIZE)
        first = ring.render(0)
        self.assertEqual((first.mode, first.size), ("RGBA", SIZE))
        self.assertLess(first.getbbox()[3], 60)
        self.assertGreater(ring.render(1).getbbox()[0], 235)
        self.assertLess(RingText(dict(BASE, speed=-90), SIZE).render(1).getbbox()[2], 125)
        self.assertEqual(ring.render(4), first)
        self.assertEqual(ring.render(1.5), RingText(dict(BASE, angle=135), SIZE).render(0))
        self.assertEqual(ring.render(0), first)

    def test_equal_arc_glyphs_rotate_on_tangent(self):
        alpha = RingText(dict(BASE, text="TTTT"), SIZE).render(0).getchannel("A")
        top = alpha.crop((158, 26, 202, 70))
        right = alpha.crop((230, 98, 274, 142))
        self.assertIsNotNone(top.getbbox())
        self.assertEqual(right, top.transpose(Image.Transpose.ROTATE_270))
        self.assertEqual(alpha.getpixel((180, 120)), 0)

    def test_tracking_glow_and_stationary_ring(self):
        spec = dict(BASE, text="T T", spacing=4, speed=0, color="#F8A334")
        ring = RingText(spec, SIZE)
        dry = ring.render(0)
        self.assertEqual(dry, ring.render(5))
        self.assertLess(dry.getbbox()[3], 120)
        self.assertNotEqual(RingText(dict(spec, spacing=15), SIZE).render(0), dry)
        lit = RingText(dict(spec, glow=4), SIZE).render(0)
        self.assertGreater(lit.getchannel("A").getbbox()[2], dry.getbbox()[2])
        self.assertEqual(lit.getpixel((180, 43))[:3], (248, 163, 52))

    def test_reject_unsafe_layout_and_nonfinite_values(self):
        for change in (dict(text=" "), dict(text="a\nb"), dict(font=""), dict(radius=0),
                       dict(spacing=-1), dict(spacing=4000), dict(font_size=0), dict(glow=66),
                       dict(strength=True), dict(angle=math.nan), dict(speed=math.inf),
                       dict(text="W"*80), dict(center=[.99,.5]), dict(color="red"), dict(extra=1)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                RingText(dict(BASE, **change), SIZE)
        with self.assertRaises(ValueError):
            RingText(BASE, SIZE).render(-.1)


if __name__ == "__main__":
    unittest.main()
