"""Run with the project's jianji Python. All media are synthetic and temporary."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
DIRECTOR = skill_dir("anime-edit-director") / "scripts"
sys.path[:0] = [str(HERE), str(DIRECTOR)]
import mask_beat
import workflow


class MaskBeat(unittest.TestCase):
    def test_clock(self):
        for fps in (24, 30, 60):
            plan = dict(fps=fps, clips=[{}], layers=[{"note": "keep"}])
            frames = [round(s * fps) for s in (2.093, 2.238, 2.383, 2.528, 2.673)]
            stop = mask_beat.append_group(plan, "b", 1.5, frames, "columns", .4, [.9, .8])
            self.assertEqual(plan["layers"][0], {"note": "keep"})
            self.assertEqual(len(plan["layers"]), 5)
            for first, layer in zip(frames, plan["layers"][1:]):
                self.assertAlmostEqual(layer["at"] * fps, first)
                self.assertAlmostEqual(layer["start"] - layer["at"], 1.5 - frames[0] / fps)
                self.assertEqual(layer["end"], stop)
            self.assertAlmostEqual(stop, 1.5 + (frames[-1] - frames[0]) / fps)

    def test_shapes_and_errors(self):
        for w, h in [(1920, 1080), (1080, 1920)]:
            circles = mask_beat.masks("circle", w, h, [1, 1])
            for item, ratio in zip(circles, [.48, .64, .78, .89]):
                self.assertAlmostEqual(item["size"][0] * w, ratio * min(w, h))
                self.assertAlmostEqual(item["size"][1] * h, ratio * min(w, h))
        for frames in ([3, 3, 9, 12, 15], [0, 4, 8, 12, 14], [-1, 4, 8, 12, 16]):
            plan = {"clips": [{}]}
            with self.assertRaises(ValueError):
                mask_beat.append_group(plan, "b", 0, frames, "grid", .5, [1, 1])
            self.assertNotIn("layers", plan)

    def test_render(self):
        with tempfile.TemporaryDirectory(prefix="mask_beat_") as folder:
            self.render(Path(folder))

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

        for name in ("old.mkv", "new.mkv"):
            colors = [(0, 0, 220) if name == "old.mkv" else (50 + i * 7, 0, 0) for i in range(30)]
            run([*ff, "-f", "rawvideo", "-video_size", "320x180", "-pixel_format", "rgb24",
                 "-framerate", "30", "-i", "pipe:0", "-c:v", "ffv1", name],
                b"".join(Image.new("RGB", size, color).tobytes() for color in colors))
        plan = dict(fps=30, width=320, height=180,
                    clips=[dict(source="old.mkv", start=0, end=2/3),
                           dict(source="new.mkv", start=2/3, end=1)])
        (folder / "base.json").write_text(json.dumps(plan), encoding="utf-8")
        for shape in mask_beat.SHAPES:
            cmd = [*py, HERE / "mask_beat.py", "base.json", shape + ".json", "--source", "new.mkv",
                   "--start", "0", "--frames", "0", "5", "10", "15", "20",
                   "--shape", shape, "--flash", "1"]
            result = json.loads(run(cmd))
            self.assertAlmostEqual(result["next_source_start"], 2/3)
            check = json.loads(run([*edit, shape + ".json", "--check"]))
            self.assertEqual(check["layer_frames"], [[n, 20] for n in (0, 5, 10, 15)])
            self.assertEqual(check["clip_frames"], [[0, 20], [20, 30]])
            if shape != "columns":
                continue
            duplicate = subprocess.run(cmd, cwd=folder, capture_output=True, timeout=10)
            self.assertNotEqual(duplicate.returncode, 0)
            actual = json.loads(run([*edit, shape + ".json", "out.mp4"]))
            self.assertEqual(actual["layer_frames"], check["layer_frames"])
            raw = run([*ff, "-i", "out.mp4", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"])
            stride = 320 * 180 * 3
            self.assertEqual(len(raw), 30 * stride)
            for i in (0, 2, 5, 7, 10, 12, 15, 17, 20, 21, 29):
                frame = Image.frombytes("RGB", size, raw[i*stride:(i+1)*stride])
                for k in range(4):
                    rgb = frame.getpixel((40 + 80*k, 90))
                    expected = (0, 0, 220) if i < 5*k else (50 + 7*i, 0, 0)
                    if i == 5*k + 2:
                        expected = (255, 255, 255)
                    self.assertLess(max(abs(a-b) for a,b in zip(rgb, expected)), 12, (i, k, rgb))
        self.assertEqual(json.loads((folder / "base.json").read_text(encoding="utf-8")), plan)


if __name__ == "__main__":
    unittest.main()
