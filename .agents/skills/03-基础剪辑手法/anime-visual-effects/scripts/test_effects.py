"""Checks for timing, camera exposure, directional blur and isolated trails."""
from pathlib import Path
import sys
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from effects import Effects


def effects(**spec):
    return Effects(spec, 1, 20, 20, Path)


def patch(t):
    return Image.new("RGBA", (16, 8), (round(200 * t), 0, 0, 255))


class EffectTests(unittest.TestCase):
    def test_no_effect(self):
        self.assertIs(effects().renderer(patch), patch)

    def test_exposure_samples_within_shot_and_window(self):
        times = []
        def sample(t):
            times.append(t)
            return patch(t)
        render = effects(motion_blur=dict(samples=4, shutter=1, start=0.1, end=0.23)).renderer(sample)
        render(0)
        self.assertEqual(times, [0])
        out = render(0.2)
        self.assertTrue(all(.2 <= t < .23 for t in times[1:]))
        self.assertEqual(sorted(times), times)
        self.assertEqual(len(times), 6)
        self.assertAlmostEqual(out.getpixel((2, 2))[0], 43, delta=2)
        self.assertEqual(render(.25).getpixel((2, 2))[0], 50)

    def test_directional_blur_angle_and_edges(self):
        stripe = Image.new("RGBA", (19, 19), "black")
        stripe.paste("white", (9, 0, 10, 19))
        def blurred(angle):
            return effects(motion_blur=dict(samples=9, distance=8, angle=angle)).renderer(lambda _: stripe)(0)
        flat, vertical = blurred(0), blurred(90)
        self.assertTrue(20 <= flat.getpixel((6, 10))[0] <= 32)
        self.assertEqual(flat.getchannel("A").getextrema(), (255, 255))
        self.assertEqual(vertical.getpixel((6, 10))[0], 0)
        self.assertGreaterEqual(vertical.getpixel((9, 10))[0], 254)

    def test_echo_spacing_decay_and_no_feedback(self):
        def pulse(t):
            return Image.new("RGBA", (1, 1), "white" if t == 0 else "black")
        fx = effects(echo=dict(spacing=2, count=2, strength=.6, decay=.5))
        run = fx.renderer(pulse)
        values = [run(i/20).getpixel((0, 0))[0] for i in range(8)]
        for actual, expected in zip(values, (255, 0, 153, 0, 51, 0, 0, 0)):
            self.assertAlmostEqual(actual, expected, delta=2)
        fresh = fx.renderer(patch)
        self.assertEqual(fresh(0).getpixel((0, 0)), (0, 0, 0, 255))

    def test_trails_keep_transparency_and_expire(self):
        def source(t):
            return Image.new("RGBA", (1, 1), "red" if t == 0 else (0, 0, 255, 0))
        run = effects(echo=dict(spacing=1, count=1, strength=.5, end=.1)).renderer(source)
        run(0)
        r, g, b, a = run(.05).getpixel((0, 0))
        self.assertEqual((r,g,b), (255,0,0))
        self.assertAlmostEqual(a, 127, delta=1)
        self.assertEqual(run(.1).getpixel((0, 0))[3], 0)

    def test_light_fades_and_order(self):
        spec = effects(light_leak=dict(center=[0, 0], intensity=1, color="#FFFFFF",
                                       start=.1, end=.7, fade_in=.2, fade_out=.2),
                       grade=dict(brightness=-1))
        render = spec.renderer(patch)
        for time, expected in [(0, 0), (.2, 127), (.3, 255), (.6, 127), (.7, 0)]:
            self.assertAlmostEqual(render(time).getpixel((0,0))[0], expected, delta=2)

    def test_defocus_ramp_and_transparent_edges(self):
        plate = Image.new("RGBA", (64, 32), (0, 255, 0, 0))
        plate.paste((255, 0, 0, 255), (0, 0, 32, 32))
        render = effects(defocus=dict(start=.1, end=.9, radius=.15, fade_in=.2, fade_out=.2)).renderer(
            lambda t: plate)
        self.assertIs(render(.1), plate)
        self.assertIs(render(.9), plate)
        self.assertGreater(render(.5).getpixel((35, 16))[3], render(.2).getpixel((35, 16))[3])
        self.assertEqual(render(.5).getpixel((34, 16))[:3], (255, 0, 0))
        self.assertEqual(render(.2).tobytes(), render(.8).tobytes())

    def test_reject_invalid_defocus(self):
        for cfg in ({"radius": 0}, {"radius": .51}, {"radius": True}, {"depth": .1}):
            with self.subTest(cfg=cfg), self.assertRaisesRegex(ValueError, "defocus"):
                effects(defocus=cfg)

    def test_invalid_effects(self):
        with self.assertRaisesRegex(ValueError, "非零权重"):
            Effects({"glow": {"start": .875, "end": .91, "fade_in": .01}}, 1, 24, 24, Path)
        Effects({"glow": {"start": .875, "end": .91}}, 1, 24, 24, Path)
        for wrong in [
            {"echo": {"count": True}}, {"echo": {"spacing": 0}}, {"echo": {"spacing": 3, "count": 5}},
            {"echo": {"decay": float("nan")}}, {"motion_blur": {"angle": 23}},
            {"motion_blur": {"samples": 1}}, {"motion_blur": {"distance": 1, "shutter": 1}},
            {"glow": {"start": .01, "end": .02}}, {"grade": {"fade_in": .9, "fade_out": .3}},
            {"glow": {"end": 2}}, {"vignette": None}, {"unknown": {}}
        ]:
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                effects(**wrong)


if __name__ == "__main__":
    unittest.main()
