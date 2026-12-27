"""Timing, alternating-role validation and continuous motion across a cut."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
sys.path.insert(0, str(skill_dir("anime-storyboard-edit") / "scripts"))
import segments
from beat_run import check_landings
from visual_edit import Effects, Motion

SIZE = (160, 96)


def compile_run(options, frames, rate=30):
    part = dict(id="轮换", kind="beat_run", frames=frames, beat_run=options)
    return segments.generated(part, Path.cwd(), None, rate, *SIZE)


class LandingTests(unittest.TestCase):
    def test_multiple_visible_events_offset_and_hold(self):
        events = [dict(kind="cut", target=10, actual=10),
                  dict(kind="action", target=14, source_frame=32, offset=-2),
                  dict(kind="focus", target=13, actual=14, tolerance=1),
                  dict(kind="light", target=17, actual=14, offset=-2),
                  dict(kind="color", target=14, actual=None),
                  dict(kind="speed", target=11, actual=10),
                  dict(kind="scale", target=14, actual=15)]
        saved = deepcopy(events)
        results = check_landings(events, 10, 16, source_frames=[30, 31, 32, 32, 33, None])
        self.assertEqual([r["delta"] for r in results], [0, 0, 1, -1, None, -1, 1])
        self.assertEqual([r["ok"] for r in results], [True, True, True, False, None, False, False])
        self.assertEqual(results[1]["evidence"], "source_map")
        self.assertEqual(results[1]["actual"], 12)
        self.assertEqual(results[4]["evidence"], "unverified")
        self.assertEqual(events, saved)

    def test_skipped_or_revisited_source_is_inconclusive(self):
        events = [dict(kind="action", target=1, source_frame=f) for f in [11, 10]]
        results = check_landings(events, 0, 5, source_frames=[10, None, 12, 12, 10])
        self.assertEqual([r["evidence"] for r in results], ["unsampled", "ambiguous"])
        self.assertTrue(all(r["ok"] is None and r["actual"] is None for r in results))

    def test_invalid_marks_and_map(self):
        mark = dict(kind="light", target=0, actual=0)
        for changes in (dict(kind="brightness"), dict(actual=2), dict(target=True),
                        dict(target=1, offset=1), dict(tolerance=-1), dict(source_frame=0),
                        dict(actual=.5), dict(error=0)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check_landings([dict(mark, **changes)], 0, 2)
        for mapping in (None, [0], [False, 0], [-1, 0]):
            with self.subTest(mapping=mapping), self.assertRaises(ValueError):
                check_landings([dict(kind="action", target=0, source_frame=0)], 0, 2,
                               source_frames=mapping)


class BeatRunTests(unittest.TestCase):
    def test_focus_across_cuts(self):
        # Run-level envelope, a clear hold for acting, and a clean exit.
        config = dict(in_frames=3, out_frames=2, radius=.08)
        shots = [dict(source="x.png"), dict(source="x.png", bokeh=None),
                 dict(source="x.png", bokeh=dict(in_frames=3, radius=.08))]
        spec = dict(cuts=[0, 10, 14, 23], shots=shots, bokeh=config)
        image = Image.new("RGBA", SIZE, "black")
        image.putpixel((80, 48), (255, 255, 255, 255))
        for fps in (24, 30000/1001, 60):
            a, b, c = compile_run(spec, 23, fps)
            self.assertNotIn("effects", b)
            self.assertEqual(round(c["at"]*fps), 14)
            def samples(layer, count):
                render = Effects(layer["effects"], count/fps, fps, count, None).renderer(lambda t: image)
                return [render(i/fps).getpixel((80, 48))[0] for i in range(count)]
            values = samples(a, 10)
            self.assertEqual(values[0], values[-1])
            self.assertLess(values[0], values[2])
            self.assertLess(values[2], 255)
            self.assertEqual(values[3:8], [255]*5)
            self.assertLess(values[8], 255)
            self.assertEqual(samples(c, 9), values[:3]+[255]*6)

    def test_dark_then_light_preserves_whip_and_cut(self):
        shots = [dict(source="x.png", exposure_curve=dict(keyframes=[
                     dict(time=0, exposure=0), dict(time=5/30, exposure=-4)])),
                 dict(source="x.png", exposure_curve=dict(keyframes=[
                     dict(time=0, offset=.5), dict(time=3/30, offset=0)]))]
        spec = dict(cuts=[0, 6, 18], shots=shots, group_size=1,
                    entries=[None, dict(exit_frames=3, exposure=0)])
        a, b = compile_run(spec, 18)
        self.assertIn("motion_blur", a["effects"])
        self.assertEqual(b["at"], 6/30)
        still = Image.new("RGBA", SIZE, (96, 96, 96, 255))
        def red(layer, count, i):
            render = Effects(layer["effects"], count/30, 30, count, None).renderer(lambda t: still)
            return render(i/30).getpixel((80, 48))[0]
        self.assertLess(red(a, 6, 5), 40)
        self.assertGreater(red(b, 12, 0), 180)
        self.assertEqual(red(b, 12, 3), 96)

    def test_focus_rejects_ambiguous_timing(self):
        for cfg in (dict(in_frames=True), dict(out_frames=1.2), dict(in_frames=-1),
                    dict(in_frames=3, out_frames=3), dict(in_frames=0, out_frames=0),
                    dict(in_frames=2, fade_out=.1)):
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                Effects(dict(bokeh=cfg), .2, 30, 6, None)
        with self.assertRaises(ValueError):
            compile_run(dict(cuts=[0, 6], shots=[dict(source="x.png")],
                             bokeh=dict(in_frames=2), entries=[dict(accents=dict(bokeh={}))]), 6)

    def test_reviewed_marks(self):
        marks = [389,403,417,431,445,459,472,486,500,514,527,542,556,
                 569,583,597,611,624,638,652,666,680,694,708,722]
        spec = dict(cuts=[n-marks[0] for n in marks], alternate_from=12,
                    shots=[dict(source="test.mkv", start=1.25,
                                role="自由" if n<12 else "甲乙"[n%2]) for n in range(24)],
                    entries=[{}, {"exit_frames":3}, {"exit_frames":3}, {},
                             {"exit_frames":3}, {}])
        saved = deepcopy(spec)
        for rate in (24, 30, 30000/1001, 60):
            layers = compile_run(spec, 333, rate)
            self.assertEqual(len(layers), 24)
            for i,layer in enumerate(layers):
                self.assertEqual(round(layer["at"]*rate)+389, marks[i])
                self.assertEqual(layer["start"], 1.25)
                self.assertEqual(round((layer["end"]-1.25)*rate), marks[i+1]-marks[i])
                self.assertEqual("motion" in layer, i%4 == 0 or i in (3,7,15))
            self.assertEqual(layers[-1]["note"], "乙")
        self.assertEqual(spec, saved)

    def test_two_sided_whip_pixels(self):
        image = Image.new("RGBA", SIZE, "black")
        ImageDraw.Draw(image).rectangle((78,46,82,50),fill="white")
        for rate in (30, 30000/1001):
            spec = dict(cuts=[0,12,24], group_size=1, shots=[dict(source="x.png")]*2,
                        entries=[None,dict(exit_frames=4, entry_frames=4, exposure=0,
                                           direction="left", blur=8, distance=.10)])
            a,b = compile_run(spec, 24, rate)
            def render(layer, frame):
                m = Motion(layer["motion"], layer["end"])
                e = Effects(layer["effects"], layer["end"], rate, 12, None)
                result = e.renderer(lambda t: m.apply(image,t))(frame/rate)
                self.assertEqual(result.getchannel("A").getextrema(), (255,255))
                return result
            self.assertEqual(render(a,8).tobytes(), image.tobytes())
            self.assertLess(render(a,11).getchannel("R").getbbox()[2], 80)
            self.assertGreater(render(b,0).getchannel("R").getbbox()[0], 80)
            self.assertEqual(render(b,3).tobytes(), image.tobytes())

    def test_short_final_group_and_direct_cut(self):
        shots = [dict(source="x.png")]*5
        layers = compile_run(dict(cuts=[0,4,6,9,11,15],shots=shots,
                                  entries=[None,dict(blur=0,exposure=0)]),15)
        self.assertTrue(all("motion" not in s for s in layers[:4]))
        self.assertNotIn("effects", layers[4])
        self.assertEqual(layers[4]["end"],4/30)

    def test_invalid_requests(self):
        shots = [dict(source="x.png",role=x) for x in "甲乙甲"]
        spec = dict(cuts=[0,4,8,12], shots=shots, group_size=2, alternate_from=0)
        for change in [dict(alternate_from=2),dict(shots=shots[:2]+[shots[1]]),
                       dict(cuts=[1,4,8,12]),dict(cuts=[0,4,4,12]),dict(cuts=[0,4,8,13]),
                       dict(group_size=True),dict(entries=[{}]),dict(entries=[{"exit_frames":2},None]),
                       dict(entries=[None,{"exit_frames":5}]),dict(entries=[None,{"entry_frames":5}]),
                       dict(entries=[None,{"source":"replace.png"}]),
                       dict(shots=[dict(shots[0],start=1)]+shots[1:])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                compile_run(dict(spec, **change),12)


if __name__ == "__main__":
    unittest.main()
