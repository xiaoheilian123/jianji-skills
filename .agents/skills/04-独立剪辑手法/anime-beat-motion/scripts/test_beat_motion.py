"""Test the shot helper against the project's real editor using synthetic media."""
import io
import json
from functools import partial
from types import SimpleNamespace
from unittest.mock import patch
from fractions import Fraction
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
sys.path.insert(0, str(HERE))
from beat_motion import LOCAL_BIN, SIDES, build, entrance, frame_order
from beat_motion import prepare
from frame_cache import ordered_frames
from motion import Motion
from visual_edit import Effects

PY = [sys.executable, "-I", "-B", "-X", "utf8"]
FF = [shutil.which("ffmpeg") or str(LOCAL_BIN / "ffmpeg.exe"), "-v", "error", "-nostdin", "-n"]
SIZE = (320, 180)


class BeatMotionTests(unittest.TestCase):
    def test_bounded_frame_batches(self):
        order = [0, 2, 2, 5, 4, 2, 0]
        batches = []

        def open_batch(indices):
            batches.append(indices)
            return io.BytesIO(bytes(indices))

        with patch("frame_cache._available_bytes", return_value=8 << 30):
            result = b"".join(ordered_frames(order, 1, open_batch, budget_bytes=2))
            self.assertEqual(result, bytes(order))
            self.assertEqual(batches, [[0, 2], [4, 5], [0, 2]])
            batches.clear()
            self.assertEqual(next(ordered_frames([3], 1, open_batch, budget_bytes=4 << 30)), b"\x03")
        with patch("frame_cache._available_bytes", return_value=5 << 30):
            batches.clear()
            self.assertEqual(b"".join(ordered_frames(order, 1, open_batch, budget_bytes=2)), bytes(order))
            self.assertTrue(all(len(batch) == 1 for batch in batches))
        for bad in [0, -1, (4 << 30) + 1]:
            with self.assertRaises(ValueError):
                next(ordered_frames([0], 1, open_batch, budget_bytes=bad))
        for data in [b"", b"xx"]:
            with self.assertRaises(ValueError):
                next(ordered_frames([0], 1, lambda ids: io.BytesIO(data)))

    def test_uhd_frame_budgets(self):
        # Check the requested batch size without allocating gigabytes of pixels.
        with patch("frame_cache._available_bytes", return_value=12 << 30):
            for options, expected in [({}, 43), ({"budget_bytes": 4 << 30}, 172)]:
                batches = []

                def open_batch(indices):
                    batches.append(indices)
                    return io.BytesIO()

                with self.assertRaisesRegex(ValueError, "解码不完整"):
                    next(ordered_frames(range(200), 3840 * 2160 * 3, open_batch, **options))
                self.assertEqual(batches, [list(range(expected))])

    def test_round_trip(self):
        self.assertEqual(frame_order(6, 7, 1), [0, 2, 4, 6, 4, 2, 0])
        self.assertEqual(frame_order(6, 8, 1), [0, 2, 4, 6, 6, 4, 2, 0])
        # Initial speed 6, final speed 2. Integrating gives 6t - t²/2 before rounding.
        self.assertEqual(frame_order(16, 9, 3), [0, 6, 10, 14, 16, 14, 10, 6, 0])
        for invalid in [(0, 7, 1), (6, 2, 1), (6, 7, float("nan"))]:
            with self.assertRaises(ValueError):
                frame_order(*invalid)

    def test_alpha_timing(self):
        image = Image.new("RGBA", SIZE)
        for blank in (image, Image.new("RGBA", SIZE, "white")):
            with self.assertRaises(ValueError):
                entrance(blank, 30, 15, 7, "left")
        ImageDraw.Draw(image).rectangle((80, 30, 239, 149), "red")
        for fps, visible in [(24, 6), (30, 7), (60, 14)]:
            for side, x in [("left", -0.75), ("right", 0.75)]:
                item = entrance(image, fps, fps, visible, side)
                self.assertEqual(round(item["at"] * fps), fps - visible - 1)
                keys = item["motion"]["keyframes"]
                self.assertEqual(keys[0]["x"], x)
                self.assertEqual(keys[-1]["time"], visible / fps)
                self.assertEqual(keys[-1]["x"], 0)
        with self.assertRaises(ValueError):
            entrance(image, 30, 7, 7, "left")

    def test_eight_sides_follow_visible_contour(self):
        image = Image.new("RGBA", SIZE)
        ImageDraw.Draw(image).ellipse((36, 15, 275, 170), "red")
        self.assertEqual(set(SIDES), {"left", "right", "top", "bottom", "top_left",
                                      "top_right", "bottom_left", "bottom_right"})
        for side in SIDES:
            with self.subTest(side=side):
                item = entrance(image, 60, 120, 14, side)
                self.assertEqual(item["at"], 105 / 60)
                self.assertNotIn("effects", item)
                first = item["motion"]["keyframes"][0]
                x, y = first.get("x", 0), first.get("y", 0)
                self.assertEqual((x < 0, x > 0), ("left" in side, "right" in side))
                self.assertEqual((y < 0, y > 0), ("top" in side, "bottom" in side))
                motion = Motion(item["motion"], 15 / 60)
                self.assertIsNone(motion.apply(image, 0).getbbox())
                self.assertIsNotNone(motion.apply(image, 1 / 60).getbbox())
                self.assertEqual(motion.apply(image, 14 / 60).tobytes(), image.tobytes())

    def test_independent_slide_effects(self):
        with tempfile.TemporaryDirectory(prefix="beat_motion_") as directory:
            path = Path(directory) / "灰.png"
            image = Image.new("RGBA", SIZE)
            ImageDraw.Draw(image).rectangle((80, 30, 239, 149), (100, 100, 100, 255))
            image.save(path)
            for blur in (0, .04):
                for exposure in (0, 1):
                    with self.subTest(blur=blur, exposure=exposure):
                        spec = dict(source=path.as_posix(), side="right", defocus=blur, exposure=exposure)
                        layer, = build(spec, 5, 30, *SIZE)
                        self.assertEqual((layer["at"], layer["start"], layer["end"]), (0, 0, 5/30))
                        motion = Motion(layer["motion"], layer["end"])
                        fx = Effects(layer.get("effects", {}), layer["end"], 30, 5, None)
                        render = fx.renderer(lambda t: motion.apply(image, t))
                        self.assertIsNone(render(0).getbbox())
                        halfway = render(2/30)
                        self.assertEqual(halfway.getpixel((199, 90))[3] > 0, bool(blur))
                        self.assertEqual(halfway.getpixel((250, 90))[0] > 108, bool(exposure))
                        self.assertEqual(render(4/30).tobytes(), image.tobytes())

    def test_fractional_rate_settles_without_edge_requantization(self):
        image = Image.new("RGBA", SIZE)
        ImageDraw.Draw(image).rectangle((80, 30, 239, 149), (100, 100, 100, 255))
        image.putpixel((81, 31), (171, 35, 91, 141))
        with tempfile.TemporaryDirectory(prefix="beat_motion_") as directory:
            path = Path(directory) / "轮廓.png"
            image.save(path)
            spec = dict(source=path.as_posix(), side="top_right", defocus=.03, exposure=1)
            for fps, count in [(29.97, 3), (59.94, 3), (24000/1001, 3), (30000/1001, 4)]:
                with self.subTest(fps=fps):
                    rate = Fraction(str(fps))
                    layer, = build(spec, count, fps, *SIZE)
                    motion = Motion(layer["motion"], layer["end"])
                    fx = Effects(layer["effects"], layer["end"], rate, count, None)
                    render = fx.renderer(lambda t: motion.apply(image, t))
                    self.assertEqual(render(float((count-1)/rate)).tobytes(), image.tobytes())

    def test_slide_rejects_invalid_inputs(self):
        with tempfile.TemporaryDirectory(prefix="beat_motion_") as directory:
            path = Path(directory) / "人.png"
            image = Image.new("RGBA", SIZE)
            ImageDraw.Draw(image).ellipse((30, 30, 150, 150), "red")
            image.save(path)
            spec = dict(source=path.as_posix(), side="bottom")
            self.assertNotIn("effects", build(spec, 2, 30, *SIZE)[0])
            for extra in ({"side": "unknown"}, {"bad": True}, {"source": "人.png"},
                          {"defocus": True}, {"defocus": .51}, {"exposure": float("nan")},
                          {"exposure": -5}, {"exposure": 4.1}):
                with self.subTest(extra=extra), self.assertRaises(ValueError):
                    build({**spec, **extra}, 5, 30, *SIZE)
            for frames, fps, size in [(1, 30, SIZE), (3.1, 30, SIZE), (3, 0, SIZE),
                                      (3, 30, (180, 320)), (2, 30, SIZE)]:
                with self.assertRaises(ValueError):
                    build(dict(spec, exposure=1), frames, fps, *size)
            image.save(path, save_all=True, append_images=[Image.new("RGBA", SIZE)])
            with self.assertRaisesRegex(ValueError, "单帧"):
                build(spec, 8, 30, *SIZE)

    def test_movies_and_storyboard(self):
        helper = [*PY, HERE / "beat_motion.py"]
        wf = [*PY, skill_dir("anime-edit-director") / "scripts/workflow.py", "edit", "分镜.json"]
        with tempfile.TemporaryDirectory(prefix="beat_motion_") as directory:
            def call(*args):
                return subprocess.check_output(list(args), cwd=directory, timeout=60)

            def frames(path, mode):
                raw = call(*FF, "-i", path, "-pix_fmt", mode.lower() if mode == "RGBA" else "rgb24",
                           "-f", "rawvideo", "pipe:1")
                stride = SIZE[0] * SIZE[1] * len(mode)
                return [Image.frombytes(mode, SIZE, raw[i:i+stride]) for i in range(0, len(raw), stride)]

            src = [Image.new("RGB", SIZE, (0, 0, i * 8)) for i in range(30)]
            for frame in src[15:]:
                ImageDraw.Draw(frame).rectangle((80, 30, 239, 149), "red")
            subprocess.run([*FF, "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size",
                            "320x180", "-framerate", "30", "-i", "pipe:0", "-c:v", "qtrle", "源.mov"],
                           input=b"".join(f.tobytes() for f in src), cwd=directory, check=True, timeout=60)
            first = json.loads(call(*helper, "bounce", "源.mov", "往返.mov", "--fps", "30",
                                    "--start", "0.1", "--peak", "0.3", "--ratio", "1", "--frames", "13"))
            decoded = frames("往返.mov", "RGB")
            self.assertEqual([f.getpixel((0, 0))[2] for f in decoded],
                             [8*i for i in (3, 4, 5, 6, 7, 8, 9, 8, 7, 6, 5, 4, 3)])
            args_bounce = SimpleNamespace(mode="bounce", source=str(Path(directory) / "源.mov"),
                                          output=str(Path(directory) / "分批.mov"), bin_dir=None,
                                          fps=30, start=.1, peak=.3, frames=13, ratio=1)
            with patch("beat_motion.ordered_frames",
                       partial(ordered_frames, budget_bytes=2 * SIZE[0] * SIZE[1] * 3)):
                prepare(args_bounce)
            self.assertEqual([f.tobytes() for f in frames("分批.mov", "RGB")],
                             [f.tobytes() for f in decoded])
            self.assertFalse(list(Path(directory).rglob("*.bgr")))
            png = Image.new("RGBA", SIZE)
            ImageDraw.Draw(png).rectangle((80, 30, 239, 149), "red")
            png.putpixel((80, 30), (255, 0, 0, 128))
            png.save(Path(directory) / "人.png")
            args = [*helper, "slide", "人.png", "人.mov", "--fps", "30", "--cut", "13",
                    "--visible", "7", "--side", "right"]
            layer = json.loads(call(*args))
            refused = subprocess.run(args, cwd=directory, capture_output=True, timeout=60)
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("未占用", refused.stderr.decode("utf8"))
            alpha = frames("人.mov", "RGBA")
            self.assertEqual(len(alpha), 8)
            self.assertTrue(all(f.tobytes() == png.tobytes() for f in alpha))
            plan = dict(width=320, height=180, fps=30, clips=[first, dict(source="源.mov", start=0.5, end=1)],
                        layers=[layer])
            (Path(directory) / "分镜.json").write_text(json.dumps(plan), encoding="utf8")
            checked = json.loads(call(*wf, "--check"))
            self.assertEqual(checked["clip_frames"], [[0, 13], [13, 28]])
            self.assertEqual(checked["layer_frames"], [[5, 13]])
            actual = json.loads(call(*wf, "预览.mp4"))
            self.assertEqual(actual["frames"], 28)
            out = frames("预览.mp4", "RGB")
            self.assertEqual(len(out), 28)
            self.assertLess(out[5].getpixel((300, 90))[0], 10)
            self.assertGreater(out[6].getpixel((300, 90))[0], 240)
            for i in (12, 13):
                self.assertGreater(out[i].getpixel((90, 90))[0], 240)
                self.assertLess(out[i].getpixel((70, 90))[0], 10)
            self.assertGreater(out[13].getpixel((70, 90))[2] - out[12].getpixel((70, 90))[2], 75)

            # The standalone MOV helper and the composable PNG produce the same motion and effects.
            corner = json.loads(call(*helper, "slide", "人.png", "斜入.mov", "--fps", "30",
                                     "--cut", "13", "--visible", "7", "--side", "top_right",
                                     "--defocus", ".02", "--exposure", "-2"))
            spec = dict(source=(Path(directory) / "人.png").as_posix(), side="top_right",
                        defocus=.02, exposure=-2)
            still, = build(spec, 8, 30, *SIZE)
            self.assertEqual(still["at"], 0)
            still["at"] += 5/30
            self.assertEqual(dict(still, source=corner["source"]), corner)
            plan["layers"] = [still]
            (Path(directory) / "分镜.json").write_text(json.dumps(plan), encoding="utf8")
            actual = json.loads(call(*wf, "斜入.mp4"))
            self.assertEqual(actual["layer_frames"], [[5, 13]])
            out = frames("斜入.mp4", "RGB")
            self.assertEqual(len(out), 28)
            self.assertLess(out[5].getpixel((300, 30))[0], 10)
            self.assertTrue(100 < out[9].getpixel((260, 30))[0] < 235)
            for i in (12, 13):
                self.assertGreater(out[i].getpixel((90, 90))[0], 240)
                self.assertLess(out[i].getpixel((70, 90))[0], 10)


if __name__ == "__main__":
    unittest.main()
