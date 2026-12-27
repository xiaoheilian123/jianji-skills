"""Check synchronous colour wipe, independent layers and deterministic letter highlights."""
from pathlib import Path
import sys
import unittest

from PIL import ImageFont
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lyric_sweep import sweep, sparkle


def local_font():
    for name in ("arialbd.ttf", "Arial.ttf", "DejaVuSans.ttf"):
        try:
            return str(ImageFont.truetype(name, 20).path)
        except OSError:
            continue
    raise RuntimeError("字幕测试需要本机 Arial 或 DejaVu Sans")


FONT = local_font()
SIZE = (1280,720)


def band(p):
    return sweep(SIZE, "WIDE RIVER", "Water follows the moon", p, font=FONT,
                 translation_font=FONT, white="#FFFFFF", accent="#FF0000")


class SweepTests(unittest.TestCase):
    def test_both_rows_recolour_from_left_without_relayout(self):
        before, mid, after = map(band, [0, .5, 1])
        self.assertEqual((mid.mode, mid.size), ("RGBA", (1280,90)))
        self.assertEqual(before.getchannel("A"), after.getchannel("A"))
        self.assertEqual(before.getchannel("A"), mid.getchannel("A"))
        base, red, half = map(np.asarray, [before, after, mid])
        ink = np.where(base[:,:,3].any(axis=1))[0]
        rows = np.split(ink, np.flatnonzero(np.diff(ink)>1)+1)
        self.assertEqual(len(rows), 2)
        for r in rows:
            left = np.s_[r, :635, :]
            right = np.s_[r,645:, :]
            self.assertTrue((base[left] != red[left]).any())
            self.assertTrue((base[right] != red[right]).any())
            np.testing.assert_array_equal(half[left], red[left])
            np.testing.assert_array_equal(half[right], base[right])
        self.assertEqual(before, band(0))

    def test_progress_is_relative_to_each_rows_width(self):
        init, full, part = map(lambda x: np.asarray(band(x)), [0, 1, .32])
        for region in (slice(0,48),slice(53,90)):
            diff = np.where((init[region] != full[region]).any(axis=(0,2)))[0]
            edge = np.where((init[region] != part[region]).any(axis=(0,2)))[0]
            self.assertAlmostEqual((edge[-1]-diff[0])/(diff[-1]-diff[0]),.32,delta=.055)

    def test_letters_change_brightness_independently_and_stars_are_optional(self):
        def frame(t,stars=False):
            return sparkle(SIZE, "OOOOOOOO", t,period=2,minimum=.4,stars=stars,font=FONT)
        first, next_ = frame(.5),frame(1.5)
        self.assertEqual(first, frame(2.5))
        self.assertNotEqual(first, next_)
        left = np.asarray(first)[:,:640,3].sum()
        right = np.asarray(first)[:,640:,3].sum()
        self.assertGreater(left,right)
        self.assertEqual(first.getbbox(),next_.getbbox())
        self.assertLess(frame(.5,True).getbbox()[0], first.getbbox()[0])
        self.assertGreater(frame(.5,True).getbbox()[2], first.getbbox()[2])

    def test_bad_timing_text_and_size(self):
        for p in (-.01, float("nan"), 1.1, True):
            with self.assertRaises(ValueError):
                band(p)
        for bad in (dict(t=-.1),dict(t=1,period=.03),dict(t=1,minimum=1.1)):
            with self.assertRaises(ValueError):
                sparkle(SIZE,"LAST",font=FONT,**bad)
        for text in (" ", "foo\nbar", "X"*201):
            with self.assertRaises(ValueError):
                sparkle(SIZE,text,.6,font=FONT)
        with self.assertRaises(ValueError):
            sparkle((10,1),"LAST",.6,font=FONT)


if __name__ == "__main__":
    unittest.main()
