"""Unit checks for timing, visibility and ordinary storyboard-layer compatibility."""
import copy
from fractions import Fraction
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from memory_grid import append_grid, boundaries, check_visibility, CORNERS
from visual_edit import schedule


class MemoryGrid(unittest.TestCase):
    def test_timing(self):
        beats = [1.003 + i * .4615 for i in range(17)]
        for fps in (24, 30, 60):
            self.assertEqual(boundaries(Fraction(fps), beats=beats), [round(t*fps) for t in beats])
        for bad in ([-1] + list(range(16)), [0] * 17, list(range(16)), [True] + list(range(1, 17))):
            with self.assertRaises(ValueError):
                boundaries(Fraction(30), frames=bad)
        for bad in ([i / 60 for i in range(17)], [0] + [float("inf")] * 16):
            with self.assertRaises(ValueError):
                boundaries(Fraction(30), beats=bad)

    def test_visibility(self):
        alpha = Image.new("L", (160, 90))
        alpha.paste(255, (60, 30, 100, 60))
        order = tuple(CORNERS)
        clear = [[.5, .5]] * 16
        self.assertEqual(set(check_visibility(alpha, order, clear)), set(order))
        blocked = [[0, 0]] + [None] * 15
        with self.assertRaisesRegex(ValueError, "1.*br"):
            check_visibility(alpha, order, blocked)
        check_visibility(alpha, order[::-1], blocked)
        for invalid in ([], [None] * 15 + [[-1, .5]], [[True, 0]] * 16):
            with self.assertRaises(ValueError):
                check_visibility(alpha, order, invalid)
        with self.assertRaises(ValueError):
            check_visibility(alpha, ["br"] * 4, clear)
        alpha.paste(255, (0, 0, 80, 45))
        with self.assertRaisesRegex(ValueError, "tl"):
            check_visibility(alpha, order, clear)

    def test_portrait_with_beats(self):
        with tempfile.TemporaryDirectory(prefix="grid_png_") as folder:
            image, person = Path(folder) / "回忆.png", Path(folder) / "人物.png"
            size = (90, 160)
            Image.new("RGB", size, "white").save(image)
            alpha = Image.new("RGBA", size)
            alpha.paste("white", (35, 40, 55, 120))
            alpha.save(person)
            beats = [.5 + i * .35 for i in range(17)]
            plan = dict(width=90, height=160, fps=24, clips=[dict(source="base", start=0, end=7)])
            info = append_grid(plan, [image]*16, person, beats=beats, order=["tl", "tr", "bl", "br"],
                               glow=.12, vignette=.15, focus=[[.5,.5]] * 16)
            self.assertEqual((info["layers_added"], info["focus_checked"]), (17, 16))
            self.assertNotIn("effects", plan["layers"][-1])
            _, layers = schedule(plan, Fraction(24), lambda path, *_: (path, False),
                                 lambda _: ({"video": {}}, None), Path)
            cuts = [round(t*24) for t in beats]
            self.assertEqual([a.interval() for a in layers], [
                [cuts[i], cuts[-1] if i % 4 == 3 else cuts[i+1]] for i in range(16)
            ] + [[cuts[0], cuts[-1]]])
            for i, rect in enumerate(((0, 0, 45, 80), (45, 0, 90, 80),
                                      (0, 80, 45, 160), (45, 80, 90, 160))):
                shot = layers[i*4]
                sample = shot.effects.renderer(lambda t: shot.motion.apply(Image.new("RGBA", size, "white"), t))
                self.assertEqual(sample(0).getbbox(), rect)
            before = copy.deepcopy(plan)
            for bad in (dict(foreground=image), dict(images=[image]*15 + [person]), dict(glow=1.2),
                        dict(images=[image]*15), dict(order=["tl"] * 4)):
                params = dict(images=[image]*16, foreground=person, beats=beats)
                with self.assertRaises(ValueError):
                    append_grid(plan, **(params | bad))
                self.assertEqual(plan, before)
            Image.new("RGB", (80, 80)).save(image)
            with self.assertRaisesRegex(ValueError, "尺寸"):
                append_grid(plan, [image]*16, person, beats=beats)
            self.assertEqual(plan, before)


if __name__ == "__main__":
    unittest.main()
