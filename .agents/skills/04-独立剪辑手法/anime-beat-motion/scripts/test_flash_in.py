"""Check full-shot entries using the actual motion, effects and video decoder."""
from fractions import Fraction
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from flash_in import build
from beat_motion import LOCAL_BIN
from visual_edit import Effects, Motion, decoder, schedule


SIZE = (160, 90)


def render_still(spec, image, count, fps):
    layer, = build(dict(source="test.png", **spec), count, fps, *image.size)
    motion = Motion(layer.get("motion", {}), layer["end"])
    effects = Effects(layer.get("effects", {}), layer["end"], fps, count, None)
    render = effects.renderer(lambda t: motion.apply(image, t))
    return [render(float(i / Fraction(str(fps)))) for i in range(count)]


class FlashInTests(unittest.TestCase):
    def test_cover_direction_and_last_clear_frame(self):
        for size in (SIZE, SIZE[::-1]):
            still = Image.new("RGBA", size, "black")
            x, y = (n // 2 for n in size)
            ImageDraw.Draw(still).ellipse((x-3, y-3, x+3, y+3), "white")
            for direction in ("up", "down", "left", "right", "up_left", "up_right",
                              "down_left", "down_right"):
                with self.subTest(direction=direction, size=size):
                    images = render_still(dict(direction=direction, exposure=0, blur=0),
                                          still, 24, 30)
                    for frame in images:
                        self.assertEqual(frame.getchannel("A").getextrema(), (255, 255))
                    left, top, right, bottom = images[0].getchannel("R").getbbox()
                    dx, dy = (left+right)/2-x, (top+bottom)/2-y
                    self.assertEqual((dx > 1, dx < -1), ("left" in direction, "right" in direction))
                    self.assertEqual((dy > 1, dy < -1), ("up" in direction, "down" in direction))
                    self.assertNotEqual(images[5].tobytes(), still.tobytes())
                    for frame in images[11:]:
                        self.assertEqual(frame.tobytes(), still.tobytes())

    def test_independent_exposure_blur_and_motion(self):
        still = Image.new("RGBA", SIZE, (74, 74, 74, 255))
        ImageDraw.Draw(still).line((0, 45, 159, 45), "white")
        for distance in (0, .1):
            for exposure in (0, 1):
                for blur in (0, 18):
                    with self.subTest(distance=distance, exposure=exposure, blur=blur):
                        images = render_still(dict(distance=distance, exposure=exposure, blur=blur,
                                                   entry_frames=4), still, 8, 30)
                        first = images[0].getchannel("R")
                        self.assertEqual(first.getpixel((0, 3)) > 80, bool(exposure))
                        peak = 54 if distance else 45
                        self.assertEqual(first.getpixel((80, peak)) < 240, bool(blur))
                        for frame in images[3:]:
                            self.assertEqual(frame.tobytes(), still.tobytes())

    def test_easing_and_decimal_clocks(self):
        spec = dict(source="a.mp4", distance=.2, entry_frames=5, start=1.25)
        for fps in (24, 30, 59.94, 24000/1001):
            rate = Fraction(str(fps))
            for ease, y in (("linear", .1), ("ease_out", .05), ([0, 0, 1, 1], .1)):
                with self.subTest(fps=fps, ease=ease):
                    layer, = build(dict(spec, easing=ease), 6, fps, *SIZE)
                    self.assertEqual(layer["at"], 0)
                    self.assertEqual(layer["start"], 1.25)
                    self.assertAlmostEqual(layer["end"], 1.25+6/fps)
                    motion = Motion(layer["motion"], 6/fps)
                    self.assertAlmostEqual(motion._value("y", float(2/rate)), y)
                    self.assertEqual(motion._value("y", float(4/rate)), 0)
                    for fx in layer["effects"].values():
                        self.assertEqual(fx["end"], float(4/rate))
        self.assertEqual(build({"source": "a.mp4"}, 3, 60, *SIZE)[0]["motion"]["keyframes"][-1]["time"],
                         2/60)

    def test_reject_bad_input(self):
        for value in (dict(source=""), dict(direction="top"), dict(start=-1), dict(distance=1.1),
                      dict(blur=513), dict(exposure=5), dict(entry_frames=True), dict(entry_frames=1),
                      dict(entry_frames=7), dict(start=.1), dict(distance=float("nan")),
                      dict(easing="cubic"), dict(unsupported=1)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build({"source": "x.png", **value}, 6, 30, *SIZE)
        for frames, fps, w, h in [(1, 30, *SIZE), (2.5, 24, *SIZE), (2, 0, *SIZE), (2, 30, 9, 6)]:
            with self.assertRaises(ValueError):
                build(dict(source="a.mp4"), frames, fps, w, h)

    def test_actual_video_decodes_at_source_offset(self):
        ff = shutil.which("ffmpeg") or str(LOCAL_BIN / "ffmpeg.exe")
        with tempfile.TemporaryDirectory(prefix="flash_in_") as root:
            file = Path(root) / "video.mkv"
            raw = b"".join(Image.new("RGB", SIZE, (i*7, 20, 20)).tobytes() for i in range(30))
            subprocess.run([ff, "-nostdin", "-n", "-v", "error", "-f", "rawvideo",
                            "-pixel_format", "rgb24", "-video_size", "160x90", "-framerate", "30",
                            "-i", "pipe:0", "-c:v", "ffv1", "-pix_fmt", "bgr0", file],
                           input=raw, check=True, timeout=30)
            layers = build(dict(source=file.as_posix(), start=.2, entry_frames=5), 12, 30, *SIZE)
            plan = dict(width=160, height=90, clips=[dict(source=file.as_posix(), start=0, end=1)],
                        layers=layers)
            _, shots = schedule(plan, Fraction(30), lambda name, *_: (Path(name), False),
                                lambda _: [{"video": {"avg_frame_rate": "30/1"}}], None)
            self.assertEqual(shots[0].interval(), [0, 12])
            with decoder(ff, shots[0], SIZE) as read:
                images = [read(i/30) for i in range(12)]
            self.assertGreater(images[0].getpixel((0, 0))[0], 42)
            for i, image in enumerate(images):
                self.assertEqual(image.getchannel("A").getextrema(), (255, 255))
                if i >= 4:
                    self.assertEqual(image.getpixel((80, 45)), ((i+6)*7, 20, 20, 255))


if __name__ == "__main__":
    unittest.main()
