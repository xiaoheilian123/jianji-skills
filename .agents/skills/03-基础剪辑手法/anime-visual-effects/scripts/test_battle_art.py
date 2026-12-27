"""Check generated pixels without source footage, video encoders or a display."""
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from battle_art import energy, hinge, ink


class BattleArtTests(unittest.TestCase):
    def test_midtones_ink_and_alpha(self):
        art = Image.new("RGBA", (4, 1))
        art.putdata([(0, 0, 0, 255), (128, 128, 128, 127),
                     (255, 255, 255, 255), (0, 0, 0, 0)])
        red, blue = ink(art, "#FF3030"), ink(art)
        self.assertGreater(red.getpixel((1, 0))[0], red.getpixel((1, 0))[2])
        self.assertGreater(blue.getpixel((1, 0))[2], blue.getpixel((1, 0))[0])
        flash = ink(art, impact=True)
        self.assertEqual(flash.getpixel((0, 0)), (255, 255, 255, 255))
        self.assertEqual(flash.getpixel((2, 0)), blue.getpixel((0, 0)))
        for layer in (red, blue, flash):
            self.assertEqual(layer.getchannel("A"), art.getchannel("A"))

    def test_pin_and_clean_plate(self):
        plate = Image.new("RGBA", (100, 100), "navy")
        part = Image.new("RGBA", plate.size)
        ImageDraw.Draw(part).rectangle((47, 47, 86, 53), "white")
        still = hinge(plate, part, [.5, .5], 0)
        swing = hinge(plate, part, [.5, .5], 90)
        self.assertEqual(still, Image.alpha_composite(plate, part))
        self.assertEqual(swing.getpixel((50, 50)), still.getpixel((50, 50)))
        self.assertEqual(swing.getpixel((50, 20)), still.getpixel((80, 50)))
        self.assertEqual(swing.getpixel((80, 50)), plate.getpixel((80, 50)))
        self.assertEqual(swing.getchannel("A").getextrema(), (255, 255))

    def test_charge_travel_hit_and_fade(self):
        for size in ((201, 101), (101, 201)):
            def sample(p):
                return energy(size, p, [.2, .2], target=[.8, .8])
            dest = tuple(round(.8*(v-1)) for v in size)
            mid = tuple((v-1)//2 for v in size)
            for phase in (0, 1):
                self.assertIsNone(sample(phase).getchannel("A").getbbox())
            self.assertLess(sum(sample(.25).getchannel("A").tobytes()),
                            sum(sample(.6).getchannel("A").tobytes()))
            self.assertEqual(sample(.6), energy(size, .6, [.2, .2]))
            self.assertEqual(sample(.75).getpixel(mid)[3], 255)
            self.assertEqual(sample(.75).getpixel(dest)[3], 0)
            hit = sample(.9)
            self.assertEqual(hit.getpixel(dest), (255, 255, 255, 255))
            self.assertEqual(sample(.95).getpixel(dest)[3], 128)
            self.assertEqual(hit, sample(.9))
            self.assertEqual(hit.getpixel((0, 0))[3], 0)

    def test_invalid_inputs(self):
        plate = Image.new("RGBA", (20, 20), "white")
        for opts in (dict(target=[.5, .5]), dict(target=[2, 0]), dict(color="red"),
                     dict(radius=0), dict(release=1)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                energy(plate.size, .5, [.5, .5], **opts)
        with self.assertRaises(ValueError):
            energy(plate.size, float("nan"), [.5, .5])
        with self.assertRaises(ValueError):
            hinge(plate, plate, [.5, .5], 0)
        with self.assertRaises(ValueError):
            hinge(plate, Image.new("RGBA", (1, 1)), [.5, .5], 0)
        with self.assertRaises(ValueError):
            ink(plate, impact=1)


if __name__ == "__main__":
    unittest.main()
