"""Synthetic, deterministic frame checks. No footage or video export required."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from album_fx import CloudWipe, Drift, EdgeDrops, ShapeDust, rainbow


class AlbumFXTests(unittest.TestCase):
    def test_shape_region_and_reversible_samples(self):
        mask = Image.new("L", (200, 128))
        draw = ImageDraw.Draw(mask)
        draw.rectangle((68, 24, 75, 95), fill=255)
        draw.rectangle((68, 80, 121, 95), fill=255)
        dust = ShapeDust(mask, 31, seed=21, color="#90D8FF", spread=.55)
        back = [dust.render(i) for i in (30, 15, 0)]
        self.assertIsNone(back[0].getbbox())
        ink = np.asarray(back[-1])
        self.assertGreater(ink[24:96, 68:76, 3].mean(), 120)
        self.assertEqual(ink[32:65, 90:115, 3].max(), 0)
        self.assertEqual(ink[:, :45, 3].max(), 0)
        self.assertGreater(np.asarray(back[1])[:, :45, 3].max(), 0)
        self.assertEqual(back[-1].getpixel((70, 30))[:3], (144, 216, 255))
        for i, frame in zip((0, 15, 30), reversed(back)):
            self.assertEqual(dust.render(i).tobytes(), frame.tobytes())

    def test_drift_seed_and_motion(self):
        a = Drift((70, 100), 23, seed=10)
        b = Drift((70, 100), 23, seed=11)
        middle = a.render(11)
        self.assertNotEqual(a.render(10), middle)
        self.assertNotEqual(middle, b.render(11))
        self.assertEqual(a.render(11), middle)
        self.assertEqual(a.render(22).mode, "RGBA")
        self.assertGreater(middle.getchannel("A").getextrema()[1], 0)

    def test_preserved_silhouette_color_and_protection(self):
        person = Image.new("RGBA", (192, 144), (0, 255, 0, 0))
        ImageDraw.Draw(person).rectangle((58, 22, 125, 112), fill="#E15D38")
        keep = Image.new("L", person.size)
        ImageDraw.Draw(keep).rectangle((0, 0, 191, 65), fill=255)
        original = person.copy()
        fx = EdgeDrops(person, 29, protect=keep, seed=7, reach=.19, radius=.026)
        a = fx.render(7)
        self.assertEqual(a.crop((0, 0, 192, 66)).tobytes(), original.crop((0, 0, 192, 66)).tobytes())
        self.assertEqual(a.crop((58, 22, 126, 113)), person.crop((58, 22, 126, 113)))
        alpha = np.asarray(a)[..., 3]
        self.assertGreater(np.count_nonzero(alpha[113:]), 0)
        self.assertGreater(np.count_nonzero(alpha[:, :58]), 0)
        self.assertLess(np.asarray(a)[alpha > 127, 1].max(), 100)
        self.assertNotEqual(a, fx.render(9))
        self.assertEqual(fx.render(7), a)
        for f in (fx.render(0), fx.render(28), person):
            self.assertEqual(f.tobytes(), original.tobytes())

    def test_cloud_cover_and_opening(self):
        for size, mode, frames in [((161, 99), "RGB", 21), ((99, 161), "RGBA", 20)]:
            cloud = Image.linear_gradient("L").resize(size).convert("RGB")
            wipe = CloudWipe(cloud, frames)
            a, b = [Image.new(mode, size, c) for c in ("red", "blue")]
            self.assertEqual(wipe.render(a, b, 0), a)
            self.assertEqual(wipe.render(a, b, frames-1), b)
            mid = wipe.render(a, b, 10)
            self.assertEqual(mid.tobytes(), wipe.render(b, a, 10).tobytes())
            self.assertNotEqual(mid.tobytes(), cloud.convert(mode).tobytes())
            center = tuple(n//2 for n in size)
            for i, base in [(5, a), (15, b)]:
                shown = wipe.render(a, b, i)
                self.assertEqual(shown.getpixel(center), base.getpixel(center))
                self.assertNotEqual(shown.getpixel((0, 0)), base.getpixel((0, 0)))

    def test_arc_spectrum_and_off(self):
        arc = rainbow((200, 200), center=(.5, 1), radius=.75, width=.2)
        self.assertIsNone(rainbow(arc.size, opacity=0).getbbox())
        self.assertEqual(arc.getpixel((100, 190))[3], 0)
        red, green, blue = (arc.getpixel((100, y)) for y in (30, 50, 70))
        self.assertGreater(red[0], red[2])
        self.assertGreater(green[1], green[0])
        self.assertGreater(blue[2], blue[0])
        self.assertGreater(green[3], 160)

    def test_invalid_mattes_and_ranges(self):
        size = (64, 90)
        full = Image.new("RGBA", size, "purple")
        matte = Image.new("L", size)
        actions = [lambda: ShapeDust(matte, 7), lambda: EdgeDrops(full, 7),
                   lambda: EdgeDrops(full, 7, protect=Image.new("L", (2, 2))),
                   lambda: rainbow(size, radius=-1), lambda: Drift(size, 2),
                   lambda: Drift(size, 7, count=-2), lambda: Drift(size, 7, seed=True),
                   lambda: CloudWipe(full, 9), lambda: CloudWipe(full.convert("RGB"), 5,
                                                                 center=(.3, 1.1)),
                   lambda: Drift(size, 9).render(-1), lambda: Drift(size, 9).render(9)]
        for action in actions:
            with self.subTest(action=action), self.assertRaises(ValueError):
                action()


if __name__ == "__main__":
    unittest.main()
