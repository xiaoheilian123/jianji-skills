"""Check panel placement, source clocks, clipping, stroke and full-screen handoff."""
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dynamic_windows import build
from visual_edit import Mask, Motion, blend


def panel(*keys, **opts):
    card = dict(source="shot.mp4", keys=list(keys), **opts)
    layer, = build(dict(cards=[card]), 12, 30, 160, 100)
    return Mask(layer["mask"], .4)


SMALL = dict(frame=0, size=[.5, .5], center=[.3, .3])
FULL = dict(frame=8, size=[1, 1])


class DynamicWindowsTests(unittest.TestCase):
    def test_animated_frame_and_transparent_handoff(self):
        for mode in ("cover", "crop"):
            clip = panel(SMALL, FULL, mode=mode, outer_stroke=dict(width=.02, color="#00FF00"))
            src = Image.new("RGBA", (160, 100), "red")
            src.putpixel((70, 42), (210, 170, 10, 127))
            # Test random access too. A previously cached rim must not stick.
            for f, box in [(0, (6, 3, 90, 57)), (4, (2, 1, 126, 80)), (0, (6, 3, 90, 57))]:
                # For fractional edges the mask rounds once, then grows outwards.
                result = clip.apply(src, f/30)
                self.assertEqual(result.getbbox(), box)
                x, y = box[:2]
                self.assertEqual(result.getpixel((x, y+8)), (0, 255, 0, 255))
                self.assertEqual(result.getpixel((x+2, y+8)), (255, 0, 0, 255))
            for f in (8, 11):
                self.assertEqual(clip.apply(src, f/30), src)

    def test_cover_keeps_central_landmark_and_crop_keeps_screen_position(self):
        src = Image.new("RGBA", (160, 100), "red")
        ImageDraw.Draw(src).rectangle((69, 39, 91, 61), fill="blue")
        cover = panel(SMALL, mode="cover")
        crop = panel(SMALL)
        self.assertEqual(cover.apply(src, 0).getpixel((48, 30)), (0, 0, 255, 255))
        self.assertEqual(crop.apply(src, 0).getpixel((48, 30)), (255, 0, 0, 255))
        self.assertEqual(crop.apply(src, 0).getpixel((80, 50)), (0, 0, 255, 255))
        for mode in ("cover", "crop"):
            stripe = panel(dict(SMALL, size=[1, .1], center=[.5, .5]), FULL, mode=mode)
            for i in range(9):
                img = stripe.apply(src, i/30)
                self.assertEqual(img.getpixel((0, 50))[3], 255)
                self.assertEqual(img.getpixel((159, 50))[3], 255)
                self.assertEqual(img.getpixel((80, 50)), (0, 0, 255, 255))

    def test_clip_beyond_edge_and_segment_window(self):
        edge = panel(dict(frame=0, size=[1/160, 1/100], center=[1, 1]))
        self.assertEqual(edge.apply(Image.new("RGBA", (160, 100), "white"), 0).getbbox(),
                         (159, 99, 160, 100))
        layer, = build(dict(mode="cover", outer_stroke={}, cards=[
            dict(source="frame.png", keys=[dict(SMALL, center=[0, .5])])]), 8, 30, 160, 100)
        clip = Mask(dict(layer["mask"], window=dict(type="linear", direction="down")), .3)
        img = clip.apply(Image.new("RGBA", (160, 100), "yellow"), 0)
        self.assertEqual(img.getbbox(), (0, 24, 41, 50))
        self.assertEqual(img.getpixel((0, 26)), (255, 255, 0, 255))
        self.assertEqual(img.getpixel((40, 26)), (0, 0, 0, 255))
        self.assertIsNone(clip.apply(Image.new("RGBA", (160, 100)), 0).getbbox())

    def test_local_time_and_layer_order(self):
        for rate in (24, 30, 60, 30000/1001):
            a, b = build(dict(cuts=[2, 7], mode="cover", outer_stroke={}, cards=[
                dict(source="a.mp4", start=3, keys=[SMALL, FULL], flash=.5,
                     effects={"defocus": dict(radius=.01)}),
                dict(source="b.png", stop=12, mode="crop", outer_stroke=False,
                     motion=dict(keyframes=[dict(time=0, opacity=.5)]), keys=[SMALL])]),
                16, rate, 160, 100)
            self.assertEqual((a["at"], b["at"]), (2/rate, 7/rate))
            self.assertAlmostEqual(a["end"], 3+14/rate)
            self.assertAlmostEqual(b["end"], 5/rate)
            self.assertEqual(a["mask"]["keyframes"][1]["time"], 8/rate)
            self.assertEqual(set(a["effects"]), {"grade", "defocus"})
            self.assertNotIn("outer_stroke", b["mask"])
            back = Image.new("RGBA", (160, 100), "red")
            top = Motion(b["motion"], 1).apply(Image.new("RGBA", back.size, "blue"), 0)
            img = blend(back, Mask(b["mask"], 1).apply(top, 0), "normal")
            self.assertEqual(img.getpixel((48, 30)), (127, 0, 128, 255))
            self.assertEqual(img.getpixel((110, 30)), (255, 0, 0, 255))

    def test_invalid_keys_and_conflicts(self):
        for keys in ([], [FULL], [SMALL, SMALL], [SMALL, FULL, dict(FULL, frame=3)],
                     [SMALL, dict(FULL, frame=12)], [dict(SMALL, frame=False)],
                     [dict(SMALL, size=[0, 1])], [dict(SMALL, size=[.5, .0001])],
                     [dict(SMALL, center=[-.1, .3])], [dict(SMALL, x=3)]):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                panel(*keys)
        for opts in (dict(mode="bad"), dict(effects=None), dict(outer_stroke=None),
                     dict(first=8, stop=11), dict(flash=1, effects={"grade":{}})):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                panel(SMALL, FULL, **opts)


if __name__ == "__main__":
    unittest.main()
