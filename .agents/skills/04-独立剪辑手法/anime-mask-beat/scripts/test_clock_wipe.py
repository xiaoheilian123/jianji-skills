"""Clock wipe geometry, plan validation and an end-to-end synthetic edit."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(skill_dir("anime-edit-director") / "scripts"),
                str(skill_dir("anime-motion-design") / "scripts")]
from clock_wipe import append_clock
from composite import Mask
from effects import Effects
from motion import Motion
import workflow


class ClockWipe(unittest.TestCase):
    def test_opposed_rings_and_alpha(self):
        plan = dict(fps=30, clips=[{}])
        append_clock(plan, "b", 2, [0, 15, 31], [0, 90, 180], radius=.25)
        mask = Mask(plan["layers"][0]["mask"], 31/30)
        for w, h in ((160, 100), (100, 160)):
            frame = Image.new("RGBA", (w, h), (20, 30, 40, 137))
            self.assertIsNone(mask.apply(frame, 0).getbbox())
            self.assertEqual(mask.apply(frame, 1), frame)
            alpha = mask.apply(frame, .5).getchannel("A")
            self.assertEqual(alpha.histogram()[137], w*h // 2)
            for x, y in [(1, 1), (-1, -1), (1, -1), (-1, 1)]:
                outer = alpha.getpixel((w//2 + x*25, h//2 + y*25))
                inner = alpha.getpixel((w//2 + x*10, h//2 + y*10))
                self.assertEqual(outer, 137 if x == y else 0)
                self.assertEqual(inner, 137 - outer)
            self.assertEqual(frame.getchannel("A").getextrema(), (137, 137))

    def test_reverse_interpolation_hold_and_wrap(self):
        plan = dict(fps=24, clips=[{}])
        append_clock(plan, "b", 0, [3, 15, 27, 40], [45, -135, -135, -315],
                     center=(.25, .5), sectors=1, radius=0)
        mask = Mask(plan["layers"][0]["mask"], 37/24)
        src = Image.new("RGBA", (200, 100), "white")
        quarter = mask.apply(src, .25)
        self.assertEqual(quarter.getpixel((90, 50))[3], 255)
        self.assertEqual(quarter.getpixel((50, 15))[3], 0)
        self.assertEqual(quarter.getpixel((49, 50))[3], 0)
        self.assertEqual(mask.apply(src, .5), mask.apply(src, 1))
        self.assertEqual(mask.apply(src, 1.5), src)

    def test_sync(self):
        for fps in (24, 30, 60):
            plan = dict(fps=fps, clips=[{}], layers=[{"note": "keep"}])
            stop = append_clock(plan, "b", 1.5, [6, 15, 26], [15, 90, 195],
                                pointer="hand.png", center=(.45, .6))
            old, reveal, hand = plan["layers"]
            self.assertEqual(old, {"note": "keep"})
            self.assertAlmostEqual(stop, 1.5 + 20/fps)
            self.assertEqual(reveal["end"], stop)
            self.assertEqual(reveal["at"], hand["at"])
            self.assertEqual(hand["end"], 20/fps)
            self.assertEqual(hand["motion"]["anchor"], reveal["mask"]["center"])
            self.assertEqual(hand["effects"]["motion_blur"], dict(shutter=.5, samples=5))
            for n, key, turn in zip((6, 15, 25), reveal["mask"]["keyframes"], hand["motion"]["keyframes"]):
                self.assertAlmostEqual((reveal["at"] + key["time"])*fps, n)
                self.assertEqual(turn, dict(time=key["time"], rotation=key["angle"]))

    def test_blur_follows_rotation_and_stops_at_last_frame(self):
        plan = dict(fps=30, clips=[{}])
        append_clock(plan, "b", .2, [6, 15, 26], [0, 90, 180], pointer="hand.png")
        reveal, hand = plan["layers"]
        self.assertNotIn("effects", reveal)
        motion = Motion(hand["motion"], hand["end"])
        src = Image.new("RGBA", (320, 180))
        ImageDraw.Draw(src).rectangle((160, 84, 239, 95), fill="white")
        render = Effects(hand["effects"], hand["end"], 30, 20, None).renderer(
            lambda t: motion.apply(src, t))
        self.assertEqual(src.getpixel((230, 98))[3], 0)
        self.assertTrue(0 < render(0).getpixel((230, 98))[3] < 255)
        self.assertEqual(render(19/30), motion.apply(src, 19/30))

    def test_reject_before_mutation(self):
        for bad in (dict(frames=[0, 10, 11]), dict(frames=[0, 1.5, 5]), dict(angles=[0, 180]),
                    dict(angles=[0, -10, 180]), dict(angles=[0, 45, 179]), dict(angles=[0, 90, 181]),
                    dict(angles=[0, float("nan"), 180]), dict(sectors=3), dict(radius=-.1),
                    dict(offset=float("inf")), dict(center=[1.2, .5]), dict(samples=1), dict(shutter=2)):
            plan = dict(clips=[{}])
            opts = dict(frames=[0, 5, 10], angles=[0, 90, 180]) | bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                append_clock(plan, "b", 0, **opts)
            self.assertNotIn("layers", plan)
        for keys in ([], [{"time": 0, "angle": 0}, {"time": 0, "angle": 90}],
                     [{"time": 0, "angle": 0}, {"time": 2, "angle": 90}]):
            with self.assertRaises(ValueError):
                Mask(dict(type="sector", keyframes=keys), 1)

    def test_render(self):
        with tempfile.TemporaryDirectory(prefix="clock_wipe_") as temp:
            self.render(Path(temp))

    def render(self, folder):
        ff = [shutil.which("ffmpeg") or str(workflow.LOCAL_BIN / "ffmpeg.exe"),
              "-nostdin", "-v", "error", "-xerror", "-n"]
        py = [sys.executable, "-I", "-B", "-X", "utf8"]
        edit = [*py, workflow.__file__, "edit"]
        size = (320, 180)

        def run(cmd, data=None):
            p = subprocess.run(cmd, cwd=folder, input=data, capture_output=True, timeout=90)
            self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace"))
            return p.stdout

        for name in ("a.mkv", "b.mkv"):
            colors = [(0, 0, 220) if name == "a.mkv" else (40 + 7*i, 0, 0) for i in range(30)]
            run([*ff, "-f", "rawvideo", "-video_size", "320x180", "-pixel_format", "rgb24",
                 "-framerate", "30", "-i", "pipe:0", "-c:v", "ffv1", name],
                b"".join(Image.new("RGB", size, c).tobytes() for c in colors))
        hand = Image.new("RGBA", size)
        ImageDraw.Draw(hand).rectangle((160, 84, 239, 95), fill=(0, 255, 0, 255))
        hand.save(folder / "hand.png")
        run([*ff, "-f", "rawvideo", "-video_size", "320x180", "-pixel_format", "rgba",
             "-framerate", "30", "-i", "pipe:0", "-c:v", "qtrle", "-pix_fmt", "argb",
             "hand.mov"], hand.tobytes()*20)
        plan = dict(fps=30, width=320, height=180,
                    clips=[dict(source="a.mkv", start=0, end=26/30),
                           dict(source="b.mkv", start=26/30, end=1)])
        (folder / "base.json").write_text(json.dumps(plan), encoding="utf-8")
        for ext in ("png", "mov"):
            cmd = [*py, HERE / "clock_wipe.py", "base.json", ext + ".json", "--source", "b.mkv",
                   "--start", "0.2", "--frames", "6", "15", "26", "--angles", "0", "90", "180",
                   "--pointer", "hand." + ext, "--shutter", ".5" if ext == "png" else "0"]
            self.assertAlmostEqual(json.loads(run(cmd))["next_source_start"], 26/30)
            self.assertNotEqual(subprocess.run(cmd, cwd=folder, capture_output=True, timeout=10).returncode, 0)
            check = json.loads(run([*edit, ext + ".json", "--check"]))
            self.assertEqual(check["layer_frames"], [[6, 26], [6, 26]])
            self.assertEqual(check["clip_frames"], [[0, 26], [26, 30]])
            actual = json.loads(run([*edit, ext + ".json", ext + ".mp4"]))
            self.assertEqual(actual["layer_frames"], check["layer_frames"])
            raw = run([*ff, "-i", ext + ".mp4", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
            stride = 320 * 180 * 3
            self.assertEqual(len(raw), 30 * stride)

            def pixel(n, x, y):
                i = n*stride + (y*320+x)*3
                return tuple(raw[i:i+3])

            for n, x, y in [(6, 220, 90), (15, 160, 150), (25, 100, 90)]:
                self.assertGreater(pixel(n, x, y)[1], 200)
            for n, x, y, new in [(5, 220, 90, False), (6, 240, 140, False),
                                 (15, 240, 140, True), (15, 240, 40, False),
                                 (15, 180, 110, False), (15, 180, 70, True),
                                 (25, 240, 40, True), (26, 100, 90, True), (29, 240, 40, True)]:
                rgb = pixel(n, x, y)
                expected = (40 + 7*n, 0, 0) if new else (0, 0, 220)
                self.assertLess(max(abs(a-b) for a,b in zip(rgb, expected)), 12, (ext, n, x, y, rgb))
        self.assertEqual(json.loads((folder / "base.json").read_text(encoding="utf-8")), plan)


if __name__ == "__main__":
    unittest.main()
