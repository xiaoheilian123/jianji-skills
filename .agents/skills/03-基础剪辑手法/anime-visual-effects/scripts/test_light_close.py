from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from light_close import Shutter, Starburst


class LightCloseTest(unittest.TestCase):
    def test_close_and_hold(self):
        for axis, size in (("x", (80,45)), ("y", (45,80))):
            effect = Shutter(dict(axis=axis, center=.25, travel=8, power=1), size, 30, 11)
            alpha = lambda i: np.asarray(effect.render(i/30).getchannel("A"))
            self.assertEqual(int(alpha(0).max()), 0)
            a = alpha(4)
            a = a if axis == "y" else a.T
            self.assertTrue((a[:10] == 255).all() and (a[50:] == 255).all())
            self.assertFalse(a[10:50].any())
            self.assertTrue((alpha(8) == 255).all() and (alpha(10) == 255).all())
            other = Shutter(dict(axis=axis, center=.25, travel=8, power=1, reverse=True), size, 30, 11)
            for i in range(9):
                np.testing.assert_array_equal(alpha(i), other.render((8-i)/30).getchannel("A"))

    def test_peak_center_rays_and_decay(self):
        fx = Starburst(dict(peak=2,center=[.25,.5], pairs=0), (161,91), 30, 12)
        alpha = [np.asarray(fx.render(i/30).getchannel("A")) for i in range(12)]
        self.assertFalse(alpha[0].any() or alpha[-1].any())
        self.assertEqual(alpha[2][45,40], 255)
        self.assertGreater(alpha[2][45,70], alpha[2][75,40])
        self.assertGreater(alpha[2].sum(), alpha[1].sum())
        for a,b in zip(alpha[2:],alpha[3:]):
            self.assertGreater(a.sum(), b.sum())
        rays = Starburst(dict(pairs=4,angle=0,streak=0,halo=0), (161,91), 30, 9)
        p = np.asarray(rays.render(0).getchannel("A"))
        self.assertGreater(p[65,80],p[64,87])
        self.assertEqual(p[45,100],p[65,80])

    def test_validation(self):
        for cls,bad in [(Shutter, [dict(travel=10),dict(reverse=1),dict(axis="z")]),
                        (Starburst, [dict(peak=9),dict(radius=0),dict(pairs=1.5)])]:
            for options in bad + [dict(missing=True), dict(color="white")]:
                with self.assertRaises(ValueError):
                    cls(options, (128,72), 24, 10)


if __name__ == "__main__":
    unittest.main()
