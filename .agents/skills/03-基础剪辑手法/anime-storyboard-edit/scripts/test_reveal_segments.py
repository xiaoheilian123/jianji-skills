"""Combined segment regressions on temporary, synthetic CFR inputs."""

import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import unittest

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import segments as s
import light_sweep
from composite import Mask

FF = [
    shutil.which("ffmpeg") or str(s.flash.workflow.LOCAL_BIN / "ffmpeg.exe"),
    "-v",
    "error",
    "-xerror",
    "-nostdin",
    "-n",
]


class Combination(unittest.TestCase):
    def test_sweep_and_window(self):
        for direction in ("up", "down", "left", "right", "full"):
            (item,) = light_sweep.build(dict(direction=direction, peak=4), 9, 30, "white.png")
            self.assertEqual(item["motion"]["keyframes"][1]["time"], 4 / 30)
            if direction != "full":
                mask = Mask(item["mask"], 0.3)
                rgba = Image.new("RGBA", (320, 180), "white")
                at = mask.apply(rgba, 4 / 30)
                self.assertGreater(at.getpixel((160, 90))[3], 200)
                self.assertLess(at.getpixel((1, 1))[3], 15)
        for opts in (
            dict(direction="x"),
            dict(direction="full", width=0.3),
            dict(strength=2),
            dict(peak=True),
            dict(peak=8),
            dict(width=0),
        ):
            with self.assertRaises(ValueError):
                light_sweep.build(opts, 9, 30, "white.png")
        window = dict(type="linear", direction="right")
        mask = Mask(dict(type="band", keyframes=[dict(time=0, angle=0, width=0.4)], window=window), 1)
        image = mask.apply(Image.new("RGBA", (320, 180), "white"), 0)
        self.assertEqual(image.getbbox(), (0, 54, 160, 126))
        for bad in (None, dict(type="sector"), dict(window, window=window), dict(window, keyframes=[])):
            with self.assertRaises(ValueError):
                Mask(dict(type="ellipse", window=bad), 1)

    def test_split_reveal_slide_sweep(self):
        with tempfile.TemporaryDirectory() as folder:
            self.render(Path(folder))

    def render(self, root):
        size = (320, 180)
        sp.run(
            [
                *FF,
                "-f",
                "lavfi",
                "-i",
                "color=black:s=320x180:r=30:d=2",
                "-f",
                "lavfi",
                "-i",
                "sine=440:d=2",
                "-c:v",
                "ffv1",
                "-c:a",
                "pcm_s16le",
                root / "base.mkv",
            ],
            check=True,
        )
        frames = b"".join(Image.new("RGB", size, (35 + 3 * i, 0, 0)).tobytes() for i in range(60))
        sp.run(
            [
                *FF,
                "-f",
                "rawvideo",
                "-pixel_format",
                "rgb24",
                "-video_size",
                "320x180",
                "-framerate",
                "30",
                "-i",
                "pipe:0",
                "-c:v",
                "ffv1",
                root / "moving.mkv",
            ],
            input=frames,
            check=True,
        )
        for color in ("blue", "lime", "yellow"):
            Image.new("RGB", size, color).save(root / (color + ".png"))
        subject = Image.new("RGBA", size)
        subject.paste("lime", (130, 30, 190, 170))
        subject.save(root / "person.png")
        parts = [
            dict(
                id="pair",
                kind="split",
                frames=24,
                split=dict(
                    layout="columns",
                    tracks=[[dict(source="blue.png")], [dict(source="lime.png", first=4)]],
                ),
            ),
            dict(
                id="join",
                kind="reveal",
                frames=24,
                after="pair",
                offset=-12,
                reveal=dict(
                    source="moving.mkv", start=0.1, shape="grid", order="cw", cuts=[0, 3, 6, 9, 12]
                ),
            ),
            dict(
                id="window",
                kind="reveal",
                frames=16,
                after="join",
                offset=-8,
                window=dict(type="linear", direction="right"),
                reveal=dict(
                    source="yellow.png",
                    shape="rect",
                    direction="in",
                    sizes=[0.3, 0.7],
                    cuts=[0, 4, 8, 12],
                    fill=True,
                    flash=[0, 1, 0],
                ),
            ),
            dict(
                id="actor",
                kind="slide",
                frames=9,
                at=44,
                slide=dict(source="person.png", side="bottom", defocus=0.01, exposure=0.5),
            ),
            dict(
                id="light",
                kind="sweep",
                after="actor",
                frames=7,
                sweep=dict(direction="down", strength=1),
            ),
        ]
        request = root / "test.json"
        request.write_text(json.dumps(dict(base="base.mkv", segments=parts)), encoding="utf8")
        report = s.compile_plan(request, root / "test", render=True)
        self.assertEqual(
            [g["frames"] for g in report["segments"]], [[0, 24], [12, 36], [28, 44], [44, 53], [53, 60]]
        )
        self.assertEqual(
            report["layer_frames"][:7],
            [[0, 24], [4, 24], [12, 24], [15, 24], [18, 24], [21, 24], [24, 36]],
        )
        raw = sp.check_output(
            [*FF, "-i", report["preview"], "-an", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        )
        self.assertEqual(len(raw), 320 * 180 * 3 * 60)

        def check(i, x, y, expected):
            p = ((i * 180 + y) * 320 + x) * 3
            got = raw[p : p + 3]
            self.assertLess(
                max(abs(a - b) for a, b in zip(got, expected)), 14, (i, x, y, list(got), expected)
            )

        black, blue, green, yellow = (0, 0, 0), (0, 0, 255), (0, 255, 0), (255, 255, 0)
        for i in range(28):
            for x, y, first in [(80, 45, 12), (240, 45, 15), (240, 135, 18), (80, 135, 21)]:
                expected = blue if x < 160 else (green if i >= 4 else black)
                check(i, x, y, (35 + 3 * (i - 12 + 3), 0, 0) if i >= first else expected)
        check(28, 16, 90, yellow)
        check(32, 16, 90, yellow)
        check(32, 96, 90, (255, 255, 255))
        check(32, 146, 90, (35 + 3 * 23, 0, 0))
        check(43, 150, 90, yellow)
        check(43, 170, 90, black)
        check(44, 160, 90, black)
        check(52, 160, 90, green)
        check(53, 160, 90, black)
        check(56, 160, 90, (255, 255, 255))
        check(59, 160, 90, black)


if __name__ == "__main__":
    unittest.main()
