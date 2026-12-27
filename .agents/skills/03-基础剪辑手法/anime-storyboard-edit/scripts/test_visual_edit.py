"""End-to-end tests using only synthetic local media and the public workflow CLI."""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-edit-director") / "scripts"))
import workflow

BIN = None if all(shutil.which(p) for p in ("ffmpeg", "ffprobe")) else str(workflow.LOCAL_BIN)
FF = [shutil.which("ffmpeg", path=BIN), "-nostdin", "-v", "error", "-xerror", "-n"]
WF = [sys.executable, "-I", "-B", "-X", "utf8", workflow.__file__]
SIZE = (160, 96)


def clip(name, **kwargs):
    return dict(source=name + ".mkv", start=0, end=1, **kwargs)


def plan(*clips, **kwargs):
    return dict(width=SIZE[0], height=SIZE[1], fps=20, clips=clips, **kwargs)


class Rendering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(prefix="visual_edit_")
        cls.addClassCleanup(folder.cleanup)
        cls.dir = Path(folder.name)
        for name, color in (("red", "red"), ("blue", "blue"), ("green", "lime"), ("white", "white")):
            raw = b"".join(Image.new("RGB", SIZE, (50, 0, 0) if name == "red" and i < 9 else color).tobytes()
                           for i in range(40))
            audio = ["-f", "lavfi", "-i", "sine=440:sample_rate=48000:duration=2",
                     "-c:a", "pcm_s16le"] if name == "blue" else []
            subprocess.run([*FF, "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "160x96",
                            "-framerate", "20", "-i", "pipe:0", *audio, "-c:v", "ffv1", name + ".mkv"],
                           input=raw, cwd=cls.dir, check=True)

    def call(self, spec, *args, error=None):
        p = self.dir / "分镜.json"
        p.write_text(json.dumps(spec), encoding="utf-8")
        r = subprocess.run([*WF, "edit", p, *args], cwd=self.dir, capture_output=True,
                           encoding="utf-8", timeout=60)
        if error:
            self.assertNotEqual(r.returncode, 0)
            self.assertIn(error, r.stderr)
        else:
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)

    def render(self, spec, frames):
        name = self.id().split(".")[-1] + ".mp4"
        pre = self.call(spec, "--check")
        self.assertFalse((self.dir / name).exists())
        actual = self.call(spec, name)
        self.assertEqual(Path(actual.pop("output")), self.dir / name)
        self.assertEqual(pre, actual)
        self.assertEqual(actual["frames"], frames)
        r = subprocess.run([*WF, "review", name, "--duration", str(frames / spec["fps"]),
                            "--fps", str(spec["fps"]), "--size", "160x96"],
                           cwd=self.dir, capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        data = subprocess.check_output([*FF, "-i", name, "-pix_fmt", "rgb24",
                                        "-f", "rawvideo", "-"], cwd=self.dir)
        stride = 3 * SIZE[0] * SIZE[1]
        self.assertEqual(len(data), stride * frames)
        self.video = [Image.frombytes("RGB", SIZE, data[i:i+stride]) for i in range(0, len(data), stride)]
        return actual

    def pixel(self, n, x, rgb):
        actual = self.video[n].getpixel((x, 48))
        self.assertLess(max(abs(a-b) for a, b in zip(actual, rgb)), 15, (n, x, actual, rgb))

    def test_png_layer_and_focus_change(self):
        png = Image.new("RGBA", SIZE)
        png.paste("white", (40, 10, 80, 90))
        png.save(self.dir / "人物.png")
        item = dict(source="人物.png", start=0, end=.6, at=.2,
                    motion={"keyframes": [dict(time=0, x=0), dict(time=.2, x=.25)]},
                    effects={"defocus": dict(start=.2, radius=.08, fade_in=.15)})
        actual = self.render(plan(clip("blue"), layers=[item]), 20)
        self.assertEqual(actual["layer_frames"], [[4, 16]])
        self.pixel(3, 52, (0, 0, 255))
        self.pixel(4, 52, (255, 255, 255))
        self.pixel(8, 52, (0, 0, 255))
        self.pixel(8, 89, (255, 255, 255))
        self.assertGreater(self.video[14].getpixel((76, 48))[0], 30)
        self.pixel(16, 100, (0, 0, 255))
        for update in (dict(start=.1), dict(speed_curve=[])):
            self.call(plan(clip("blue"), layers=[dict(item, **update)]), "--check", error="PNG 静帧")
        png.crop((0, 0, 60, 80)).save(self.dir / "小图.png")
        self.call(plan(clip("blue"), layers=[dict(item, source="小图.png")]), "--check", error="同尺寸")

    def test_local_window_matches_full_frame_hashes_and_audio_duration(self):
        spec = plan(clip("red"), clip("blue", transition_out={"type":"dissolve","duration":.25}),
                    clip("green"), layers=[clip("white", at=1.7)])
        for a, b in [(-1, 3), (1, 1), (18, 56)]:
            self.call(spec, "--check", "--window", str(a), str(b), error="区间")
        self.call(spec, "all.mp4", "--audit-dir", "full")
        local = self.call(spec, "slice.mp4", "--window", "33", "46", "--audit-dir", "part")
        self.assertEqual(local["window"], [33, 46])
        self.assertEqual(local["frames"], 13)
        for name in ["帧映射.csv", "核查/压前摘要.csv"]:
            whole, part = [(self.dir / folder / name).read_text("utf-8-sig").splitlines()
                           for folder in ("full", "part")]
            h = int(name == "帧映射.csv")
            self.assertEqual(part[h:], whole[33+h:46+h])
            self.assertEqual(len(part[h:]), 13)
        self.call(spec, "other.mp4", "--audit-dir", "full", error="已存在")

    def test_combined(self):
        speed = [{"time": 0, "speed": 0.5}, {"time": 1, "speed": 1.5}]
        first = clip("red", speed_curve=speed, transition_out={"type": "dissolve", "duration": 0.25})
        moving = clip("green", at=0, motion={"keyframes": [
            {"time": 0, "x": -0.5}, {"time": 1, "x": 0}]},
            mask={"type": "linear", "center": [0.7, 0.5]})
        top = clip("white", at=0.4, mask={"type": "ellipse", "size": [0.2, 0.4]}, blend="screen")
        actual = self.render(plan(first, clip("blue"), layers=[moving, top]), 35)
        self.assertEqual(actual["clip_frames"], [[0, 20], [15, 35]])
        self.assertEqual(actual["layer_frames"], [[0, 20], [8, 28]])
        self.pixel(0, 94, (50, 0, 0))
        self.pixel(6, 94, (0, 255, 0))           # motion uncovers more green
        self.pixel(10, 80, (255, 255, 255))      # top over green
        self.pixel(10, 134, (50, 0, 0))         # speed samples source frame 7
        self.pixel(12, 134, (255, 0, 0))        # mask clips the moving green
        self.pixel(17, 134, (127, 0, 127))      # middle of the dissolve
        self.pixel(20, 32, (0, 0, 255))
        self.pixel(28, 80, (0, 0, 255))         # half-open overlay interval

    def test_retimed_mix(self):
        spec = plan(clip("blue", speed_curve=[{"time": 0, "speed": 2}, {"time": 0.5, "speed": 2}]),
                    audio="blue.mkv")
        self.assertEqual(self.render(spec, 10)["audio"], "mix")
        self.pixel(9, 80, (0, 0, 255))

    def test_legacy(self):
        actual = self.render(plan(clip("red"), clip("blue")), 40)
        self.assertNotIn("clip_frames", actual)
        self.pixel(19, 80, (255, 0, 0))
        self.pixel(20, 80, (0, 0, 255))

    def test_plain_preflight_can_report_cumulative_boundaries(self):
        spec = plan(*(dict(clip("red"), end=.61) for _ in range(3)))
        result = self.call(spec, "--check", "--clip-frames")
        self.assertEqual(result["clip_frames"], [[0, 12], [12, 24], [24, 37]])
        self.assertEqual(result["frames"], 37)

    def test_documented_plan(self):
        ref = skill_dir("anime-storyboard-edit") / "references" / "visual-timeline.md"
        example = ref.read_text(encoding="utf-8").split("```json", 1)[1].split("```", 1)[0]
        spec = json.loads(example)
        spec.update(width=SIZE[0], height=SIZE[1], audio="blue.mkv")
        spec["clips"][0]["source"] = "red.mkv"
        spec["clips"][1]["source"] = "blue.mkv"
        spec["layers"][0]["source"] = "white.mkv"
        actual = self.render(spec, 48)
        self.assertEqual(actual["clip_frames"], [[0, 36], [24, 48]])
        self.assertEqual(actual["layer_frames"], [[30, 48]])
        self.pixel(0, 40, (255, 0, 0))
        self.pixel(36, 16, (71, 71, 255))
        self.pixel(36, 135, (0, 0, 255))
        self.pixel(47, 16, (0, 0, 255))

    def test_short_transition(self):
        first = clip("red", transition_out={"type": "dissolve", "duration": 0.1})
        self.render(plan(first, clip("blue")), 38)
        self.pixel(18, 80, (191, 0, 64))
        self.pixel(19, 80, (64, 0, 191))

    def test_exposure_on_motion(self):
        first = clip("white", motion={"keyframes": [
            {"time": 0, "x": -0.5}, {"time": .05, "x": .5}]},
            effects={"motion_blur": {"samples": 4, "shutter": 1, "end": .05}})
        self.render(plan(first), 20)
        self.pixel(0, 120, (191, 191, 191))
        self.pixel(0, 80, (255, 255, 255))
        self.pixel(1, 32, (0, 0, 0))

    def test_echo_never_crosses_cuts(self):
        echo = {"echo": {"strength": .5, "count": 1, "spacing": 2}}
        self.render(plan(clip("red", effects=echo), clip("blue", effects=echo)), 40)
        self.pixel(9, 80, (153, 0, 0))
        self.pixel(11, 80, (255, 0, 0))
        self.pixel(20, 80, (0, 0, 255))

    def test_masked_layer_lut_and_timed_light(self):
        lines = ["LUT_3D_SIZE 2"] + [f"{1-r} {1-g} {1-b}" for b in range(2)
                                   for g in range(2) for r in range(2)]
        (self.dir / "反色.cube").write_text("\n".join(lines), encoding="utf-8")
        overlay = clip("green", at=0, mask={"type": "linear"},
                       effects={"grade": {"lut": "反色.cube", "end": .5},
                                "light_leak": {"start": .6, "center": [.25, .5],
                                               "color": "#FFFFFF", "intensity": 1}})
        self.render(plan(clip("blue"), layers=[overlay]), 20)
        self.pixel(4, 40, (255, 0, 255))
        self.pixel(10, 40, (0, 255, 0))
        self.pixel(15, 40, (255, 255, 255))
        self.pixel(15, 120, (0, 0, 255))

    def test_invalid_plans(self):
        transition = {"type": "dissolve", "duration": 0.6}
        curve = [{"time": 0, "speed": 2}, {"time": 0.5, "speed": 2}]
        def half(name, at, **options):
            return dict(clip(name, at=at, **options), end=.5)

        cases = [
            (plan(clip("red"), layers=[clip("blue",at=0,dissolve_next=1)]), "布尔"),
            (plan(clip("red"), layers=[clip("blue",at=0,dissolve_next=True)]), "末层"),
            (plan(clip("red"), layers=[half("blue",0,dissolve_next=True),
                                        half("white",.45)]), "交叠至少两帧"),
            (plan(clip("red"), layers=[half("blue",0,dissolve_next=True),
                                        half("white",.2,dissolve_next=True),
                                        half("green",.4)]), "图层叠化不能重叠"),
            (plan(clip("blue", speed_curve=curve)), "audio"),
            (plan(clip("blue", transition_out=transition)), "末镜"),
            (plan(clip("red", transition_out=transition), clip("blue", transition_out=transition),
                  clip("red")), "前后转场重叠"),
            (plan(clip("red"), layers=[clip("white", at=0.5)]), "超出主时间线"),
            (plan(clip("blue", motion={"keyframes": [{"time": 2, "x": 0}]})), "关键帧"),
            (plan(clip("blue", effects=["unknown"])), "不支持的字段"),
            (plan(clip("blue", effects={"motion_blur": {"shutter": 2}})), "shutter"),
            (plan(clip("blue", effects={"glow": {"start": .2, "end": .24, "fade_in": .01}})),
             "非零权重"),
            (plan(clip("red", effects={"grade": {"lut": "missing.cube"}})), "effects.grade"),
            (plan(clip("red"), layers=[clip("white", at=0, blend="invalid")]), "混合模式"),
        ]
        for spec, error in cases:
            with self.subTest(error=error):
                self.call(spec, "--check", error=error)


if __name__ == "__main__":
    unittest.main()
