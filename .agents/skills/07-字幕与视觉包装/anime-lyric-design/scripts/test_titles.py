"""Run via the jianji environment, using temporary synthetic media only."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(skill_dir("anime-edit-director") / "scripts")]
from title_animation import Glitch, TitleAnimation
from title_styles import styled_glyph
import workflow

BIN = None if all(shutil.which(p) for p in ("ffmpeg", "ffprobe")) else str(workflow.LOCAL_BIN)
FF = [shutil.which("ffmpeg", path=BIN), "-nostdin", "-v", "error", "-xerror", "-n"]
WF = [sys.executable, "-I", "-B", "-X", "utf8", workflow.__file__]
SIZE = (320, 160)


def animation(spec):
    return TitleAnimation(spec, 20, 10, (60, 50), {"text": "A"}, (40, 30, 80, 70), (120, 100))


class AnimationTest(unittest.TestCase):
    def test_frame_center_and_static_hold(self):
        anim = animation({"in": {"duration": .1, "x": -12, "scale": .8, "easing": "linear"},
                          "out": {"duration": .1, "y": 8, "opacity": .2, "blur": 3}})
        x, y, scale, alpha, blur = anim.state(0)
        self.assertEqual((x, y, alpha, blur), (-9, 0, .25, 0))
        self.assertAlmostEqual(scale, .85)
        self.assertEqual(anim.state(1)[3], .75)
        self.assertTrue(all(anim.state(i) is None for i in range(2, 8)))
        self.assertGreater(anim.state(8)[3], anim.state(9)[3])
        self.assertAlmostEqual(anim.state(9)[4], 3 * .84375)

    def test_premultiplied_edges(self):
        style = dict(text="A", font=ImageFont.load_default(size=32), fill="#ff0000", anchor="mm")
        canvas = Image.new("RGBA", SIZE)
        xy = (160, 80)
        box = ImageDraw.Draw(canvas).textbbox(xy, text="A", font=style["font"], anchor="mm")
        anim = TitleAnimation({"in": {"duration": .2, "blur": 2, "scale": .8, "opacity": 1}},
                              20, 10, xy, style, box, SIZE)
        anim.draw(canvas, anim.state(0))
        translucent = [p for p in canvas.get_flattened_data() if 0 < p[3] < 255]
        self.assertTrue(translucent)
        self.assertTrue(all(p[:3] == (255, 0, 0) for p in translucent))

    def test_invalid_parameters(self):
        for spec in [None, [], {"fade": {}}, {"in": None}, {"in": {}},
                     {"in": {"duration": .2}, "out": {"duration": .3}},
                     *({"in": {"duration": .1, **opt}} for opt in (
                         {"duration": 0.001}, {"duration": True}, {"opacity": 1.1},
                         {"scale": 0}, {"x": 50}, {"y": -32}, {"blur": 11},
                         {"blur": -1}, {"scale": float("nan")}, {"y": float("inf")},
                         {"easing": "unknown"}, {"bad": 0}))]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                animation(spec)

    def test_glitch_reveal_repeatability_and_color(self):
        sprite = Image.new("RGBa", (140, 40))
        for x in range(20, 120, 6):
            sprite.paste((128, 128, 128, 128), (x, 0, x+3, 40))
        spec = dict(shift=12, rgb=3, band=2, seed=7)
        effect = Glitch(spec)
        middle = effect.apply(sprite, 2, .5)
        self.assertEqual(middle.tobytes(), effect.apply(sprite, 2, .5).tobytes())
        self.assertNotEqual(middle.tobytes(), Glitch(dict(spec, seed=8)).apply(sprite, 2, .5).tobytes())
        self.assertNotEqual(middle.tobytes(), Glitch(dict(spec, shift=0)).apply(sprite, 2, .5).tobytes())
        self.assertEqual(middle.crop((0,0,48,40)).tobytes(), sprite.crop((0,0,48,40)).tobytes())
        self.assertIsNone(middle.crop((92,0,140,40)).getbbox())
        self.assertTrue(any(r != b for r,g,b,a in middle.get_flattened_data()))
        self.assertTrue(all(max(r,g,b) <= a <= 128 for r,g,b,a in middle.get_flattened_data()))
        normal = Glitch(dict(spec, rgb=0)).apply(sprite, 2, .5)
        self.assertTrue(all(r == g == b == a for r,g,b,a in normal.get_flattened_data()))
        self.assertEqual(effect.apply(sprite, 8, 1).tobytes(), sprite.tobytes())

    def test_invalid_glitch(self):
        for glitch in (None, True, {"band": 0}, {"shift": True}, {"rgb": -1},
                       {"shift": 40, "rgb": 1}, {"seed": 2**32}, {"other": 0}):
            with self.subTest(glitch=glitch), self.assertRaises(ValueError):
                animation({"in": {"duration": .3, "glitch": glitch}})
        with self.assertRaises(ValueError):
            animation({"out": {"duration": .3, "glitch": {}}})


class TitleStyleTest(unittest.TestCase):
    def test_plain_outline_and_offset_shadow(self):
        name = "C:/Windows/Fonts/msyh.ttc"
        ft = ImageFont.truetype(name, 32)
        def make(**options):
            part = dict(text="等我", x=160, y=80, color="#ffffff", **options)
            return styled_glyph(part, ft, ImageFont.truetype, name, SIZE)
        stroke = dict(width=3, color="#ff0000")
        ink, box = make(stroke=stroke)
        self.assertIn((255, 0, 0, 255), ink.get_flattened_data())
        self.assertGreater(ink.width, make(stroke={"width": 0})[0].width)
        art, bounds = make(stroke=stroke, shadow=dict(x=-10, y=4, color="#0000ff", blur=0, opacity=.5))
        self.assertEqual(bounds, (box[0]-10, box[1], box[2], box[3]+4))
        self.assertIn((0, 0, 255, 128), art.get_flattened_data())
        for y in range(ink.height):
            for x in range(ink.width):
                if ink.getpixel((x,y))[3] == 255:
                    self.assertEqual(ink.getpixel((x,y)), art.getpixel((x+10,y)))
        for bad in (dict(stroke=None), dict(stroke={"width": True}), dict(stroke={"color": "red"}),
                    dict(shadow={"opacity": 1.2}), dict(shadow={"x": 1.5}), dict(shadow={"blur": -1}),
                    dict(shadow={}, stripes={}), dict(stroke={}, bilingual={"translation": "Hi"})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                make(**bad)

    def glyph(self, **overrides):
        part = dict(text="走走", color="#ffffff", x=160, y=80,
                    bilingual=dict(translation="GO", highlight="走", brackets=False,
                                   gap=8, size=18, accent="#0066ff"))
        part.update(overrides)
        name = "C:/Windows/Fonts/msyh.ttc"
        return styled_glyph(part, ImageFont.truetype(name, 36), ImageFont.truetype, name, SIZE)

    def test_matching_highlights_and_brackets(self):
        art, box = self.glyph()
        self.assertLessEqual(abs(box[0]+box[2]-320), 1)
        for side in (art.crop((0, 0, art.width//2, 24)), art.crop((art.width//2, 0, art.width, 24))):
            self.assertIn((0, 102, 255, 255), side.get_flattened_data())
        wider, _ = self.glyph(bilingual=dict(translation="GO"))
        self.assertGreater(wider.width, art.width)

    def test_invalid_title_styles(self):
        for config in (None, {}, {"translation": " "}, {"translation": "A\nB"},
                       {"translation": "GO", "highlight": "等"}, {"translation": "GO", "gap": -1},
                       {"translation": "GO", "size": 0}, {"translation": "GO", "brackets": "yes"},
                       {"translation": "GO", "accent": "bad"}, {"translation": "GO", "other": 2}):
            with self.subTest(bilingual=config), self.assertRaises(ValueError):
                self.glyph(bilingual=config)
        for config in (None, {"period": 1}, {"period": 4, "thickness": 4}, {"thickness": True},
                       {"glow": 65}, {"strength": -1}, {"glow": float("nan")}, {"other": 2}):
            with self.subTest(stripes=config), self.assertRaises(ValueError):
                self.glyph(stripes=config, bilingual=dict(translation="GO"))
            with self.subTest(stripes_only=config), self.assertRaises(ValueError):
                name = "C:/Windows/Fonts/msyh.ttc"
                styled_glyph(dict(text="走", x=160, y=80, stripes=config),
                             ImageFont.truetype(name, 36), ImageFont.truetype, name, SIZE)


class SubtitleWorkflowTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="subtitle_animation_")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.spec = dict(width=320, height=160, duration=1.5, fps=20, font="C:/Windows/Fonts/msyh.ttc",
                         cues=[dict(text="等我来", start=.1, end=1.1,
                                    parts=[dict(text="等", x=80, y=70, size=32),
                                           dict(text="我", x=160, y=70, size=32, start=.4),
                                           dict(text="来", x=240, y=70, size=32, start=.5)]),
                               dict(text="好", start=1.2, end=1.5, size=32, x=160, y=80)])

    def titles(self, name, *args, error=None):
        (self.root / "字轨.json").write_text(json.dumps(self.spec), encoding="utf8")
        p = subprocess.run([*WF, "titles", "字轨.json", name, *args], cwd=self.root,
                           capture_output=True, encoding="utf8", timeout=45)
        if error:
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(error, p.stderr)
            self.assertFalse((self.root / name).exists())
        else:
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual(json.loads(p.stdout)["cues"], len(self.spec["cues"]))

    def frames(self, path):
        raw = subprocess.check_output([*FF, "-i", path, "-map", "0:v:0", "-pix_fmt", "rgba",
                                       "-f", "rawvideo", "-"], cwd=self.root)
        stride = 4 * SIZE[0] * SIZE[1]
        self.assertEqual(len(raw), 30 * stride)
        return [Image.frombytes("RGBA", SIZE, raw[i:i+stride]) for i in range(0, len(raw), stride)]

    def test_animated_parts_preview_and_legacy(self):
        self.titles("plain", "--layer")
        enc = subprocess.check_output([FF[0], "-hide_banner", "-encoders"]).decode().split()
        codec = next((e for e in ("libx264", "libbytevc0") if e in enc), "h264_nvenc")
        subprocess.run([*FF, "-f", "lavfi", "-i", "color=black:s=320x160:r=20:d=1.5",
                        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5",
                        "-c:v", codec, "-c:a", "aac", "base.mp4"], cwd=self.root, check=True)
        cue, single = self.spec["cues"]
        cue["animation"] = {"in": {"duration": .2, "y": 14, "blur": 1.5, "scale": .85},
                            "out": {"duration": .2, "easing": "linear"}}
        cue["parts"][2]["animation"] = {}
        single["animation"] = {"in": {"duration": .1, "easing": [0.1, .3, .9, .7]}}
        self.titles("motion", "--base", "base.mp4")
        srt = (self.root / "motion/titles.srt").read_bytes()
        self.assertEqual(srt, (self.root / "plain/titles.srt").read_bytes())
        self.assertIn("00:00:00,100 --> 00:00:01,100\n等我来", srt.decode("utf-8-sig").replace("\r\n", "\n"))
        plain = self.frames("plain/titles.mov")
        frames = self.frames("motion/titles.mov")
        def peak(t, x):
            return frames[t].crop((x-36, 0, x+36, 160)).getchannel("A").getextrema()[1]
        self.assertIsNone(frames[1].getbbox())
        self.assertIsNone(frames[22].getbbox())
        self.assertTrue(0 < peak(2, 80) < peak(4, 80) < peak(6, 80) == 255)
        self.assertTrue(peak(7, 160) == 0 < peak(8, 160) < peak(10, 160))
        self.assertEqual(peak(10, 240), 255)
        self.assertTrue(255 > peak(18, 80) > peak(21, 80) > 0)
        self.assertEqual(peak(21, 240), 255)
        self.assertTrue(0 < peak(24, 160) < peak(25, 160) < peak(26, 160) == 255)
        for t in (6, 7, 12, 17, 26, 29):
            self.assertEqual(frames[t].tobytes(), plain[t].tobytes())
        preview = self.frames("motion/preview.mp4")
        self.assertLess(preview[1].getchannel("R").getextrema()[1], 15)
        self.assertGreater(preview[12].getchannel("R").getextrema()[1], 200)
        def audio(path):
            return subprocess.check_output([*FF, "-i", path, "-map", "0:a:0", "-c:a", "copy",
                                            "-f", "adts", "-"], cwd=self.root)
        original = audio("base.mp4")
        self.assertTrue(original)
        self.assertEqual(audio("motion/preview.mp4"), original)

    def test_rejects_off_canvas_before_output(self):
        self.spec["cues"][0]["parts"][0]["animation"] = {"in": {"duration": .1, "x": -100}}
        self.titles("bad", "--layer", error="exceeds canvas")

    def test_glitch_on_parts_and_full_static_recovery(self):
        cue = self.spec["cues"][0]
        cue["parts"][1].update(stroke={"width": 2}, shadow={"x": 3, "y": 3, "blur": 2})
        self.titles("baseline", "--layer")
        cue["animation"] = {"in": {"duration": .25, "opacity": 1, "glitch": {"seed": 8}},
                            "out": {"duration": .15, "blur": 3}}
        cue["parts"][2]["animation"] = {}
        self.titles("glitch", "--layer")
        self.assertEqual((self.root/"baseline/titles.srt").read_bytes(),
                         (self.root/"glitch/titles.srt").read_bytes())
        original, actual = (self.frames(f"{name}/titles.mov") for name in ("baseline", "glitch"))
        for n in [0, 1, 7, *range(13, 19), *range(22, 30)]:
            self.assertEqual(original[n].tobytes(), actual[n].tobytes())
        self.assertEqual(len({image.tobytes() for image in actual[2:7]}), 5)
        self.assertNotEqual(actual[10].tobytes(), original[10].tobytes())
        self.assertNotEqual(actual[20].tobytes(), original[20].tobytes())
        for n in range(10, 22):
            self.assertEqual(actual[n].crop((200,0,320,160)).tobytes(),
                             original[n].crop((200,0,320,160)).tobytes())

    def test_rejects_clipped_glitch_or_shadow_before_output(self):
        item = self.spec["cues"][0]["parts"][0]
        item.update(x=24, animation={"in": {"duration": .2, "glitch": {"shift": 18}}})
        self.titles("clipped", "--layer", error="exceeds canvas")
        item.update(animation={}, shadow={"x": -20})
        self.titles("clipped", "--layer", error="exceeds canvas")

    def test_styled_layers_srt_and_motion(self):
        self.spec["cues"] = [
            dict(text="向前走", start=.1, end=.8, x=160, y=80, size=36, color="#ffffff"),
            dict(text="H", start=.8, end=1.4, x=160, y=80, size=88, color="#ffffff",
                 font="C:/Windows/Fonts/arialbd.ttf")]
        self.titles("source")
        first, second = self.spec["cues"]
        first["bilingual"] = dict(translation="KEEP WALKING", highlight="走",
                                  font="C:/Windows/Fonts/timesbd.ttf", size=20, gap=7)
        first["animation"] = {"in": {"duration": .1, "scale": .9}}
        second["stripes"] = dict(period=6, thickness=3, glow=3, color="#ff0000")
        second["animation"] = {"out": {"duration": .1}}
        self.titles("styled", "--layer")
        self.assertEqual((self.root/"source/titles.srt").read_bytes(),
                         (self.root/"styled/titles.srt").read_bytes())
        frames = self.frames("styled/titles.mov")
        self.assertIsNone(frames[1].getbbox())
        self.assertIsNone(frames[28].getbbox())
        self.assertTrue(0 < frames[2].getchannel("A").getextrema()[1] < 255)
        self.assertTrue(0 < frames[27].getchannel("A").getextrema()[1] < 255)
        top = frames[10].crop((0, 0, 320, 90))
        bottom = frames[10].crop((0, 90, 320, 160))
        self.assertIn((255, 73, 70, 255), top.get_flattened_data())
        self.assertIn((255, 255, 255, 255), top.get_flattened_data())
        self.assertNotIn((255, 73, 70, 255), bottom.get_flattened_data())
        for row in (top, bottom):
            left, _, right, _ = row.getbbox()
            self.assertLessEqual(abs(left+right-320), 2)
        self.assertEqual(90+bottom.getbbox()[1]-top.getbbox()[3], 7)
        # Sample the solid left stem of H. Its gaps must stay clear even with glow on.
        stripe = frames[16]
        y0 = stripe.getchannel("G").getbbox()[1]
        x0 = stripe.getchannel("G").getbbox()[0]+5
        self.assertEqual([stripe.getpixel((x0,y))[3] for y in range(y0,y0+18)],
                         [255]*3+[0]*3+[255]*3+[0]*3+[255]*3+[0]*3)
        self.assertTrue(any(r == 255 and g == b == 0 and 0 < a < 255
                            for r,g,b,a in stripe.get_flattened_data()))

    def test_rejects_clipped_glow_before_output(self):
        self.spec["cues"] = [dict(text="走", x=28, y=80, size=32, start=0, end=1,
                                  stripes=dict(period=6, glow=6))]
        self.titles("bad", "--layer", error="exceeds canvas")

    def test_plain_srt(self):
        self.spec = {"duration": 1, "cues": [{"text": "好", "start": 0, "end": .8}]}
        self.titles("srt")
        self.assertEqual({f.name for f in (self.root / "srt").iterdir()}, {"titles.srt"})


if __name__ == "__main__":
    unittest.main()
