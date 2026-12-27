"""Test the procedural card border without video files or a display."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from electric_frame import ElectricFrame

SIZE = (400, 240)


class ElectricTests(unittest.TestCase):
    def test_alpha_alignment_and_center(self):
        edge = ElectricFrame(dict(size=[.3,.5], center=[.25,.5], width=2,
                                  amplitude=0, glow=0, flicker=0), SIZE)
        img = edge.render(0)
        self.assertEqual((img.mode, img.size), ("RGBA", SIZE))
        self.assertEqual(img.getpixel((100,120))[3], 0)
        for x, y in ((40,120), (159,120), (100,60), (100,179)):
            self.assertGreater(img.getpixel((x,y))[3], 190)
        self.assertEqual(img.getpixel((300,120))[3], 0)

    def test_motion_reproducible_out_of_order(self):
        edge = ElectricFrame(dict(seed=123, speed=-.5), SIZE)
        sample = edge.render(.5)
        self.assertNotEqual(sample, edge.render(0))
        self.assertEqual(sample, edge.render(2.5))
        self.assertEqual(sample, edge.render(.5))
        self.assertNotEqual(sample, ElectricFrame(dict(seed=9, speed=-.5), SIZE).render(.5))
        still = ElectricFrame(dict(speed=0), SIZE)
        self.assertEqual(still.render(0), still.render(9))

    def test_branch_glow_and_flicker_switches(self):
        base = ElectricFrame({}, SIZE).render(.24)
        for option in (dict(branches=0), dict(amplitude=0), dict(flicker=0), dict(glow=0)):
            with self.subTest(option=option):
                self.assertNotEqual(base, ElectricFrame(option, SIZE).render(.24))
        self.assertEqual(ElectricFrame(dict(glow=0), SIZE).render(.24),
                         ElectricFrame(dict(strength=0), SIZE).render(.24))

    def test_reject_unknown_or_out_of_range(self):
        for spec in (dict(width=0), dict(size=[0,.4]), dict(center=[0,.5]), dict(glow=65),
                     dict(amplitude=42), dict(speed=math.inf), dict(seed=True), dict(flicker=2),
                     dict(color="cyan"), dict(branches=2.5), dict(count=2)):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                ElectricFrame(spec, SIZE)
        with self.assertRaises(ValueError):
            ElectricFrame({}, SIZE).render(-.01)


if __name__ == "__main__":
    unittest.main()
