"""Exercise the memory grid CLI, storyboard renderer and encoded frames with synthetic media."""
from bisect import bisect_right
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
sys.path.insert(0, str(skill_dir("anime-edit-director") / "scripts"))
import workflow


class MemoryGridRender(unittest.TestCase):
    def test_grid(self):
        with tempfile.TemporaryDirectory(prefix="memory_grid_") as folder:
            self.render(Path(folder))

    def render(self, folder):
        ff = [shutil.which("ffmpeg") or str(workflow.LOCAL_BIN / "ffmpeg.exe"),
              "-nostdin", "-v", "error", "-xerror", "-n"]
        py = [sys.executable, "-I", "-B", "-X", "utf8"]
        edit = [*py, workflow.__file__, "edit", "grid.json"]
        size = (320, 192)
        # Four frames of handles on both sides of the tutorial's 220-frame sequence.
        cuts = [4 + i for i in (0, 14, 28, 41, 55, 69, 83, 96, 110, 124, 138, 151, 165, 179, 193, 206, 220)]

        def run(cmd):
            p = subprocess.run(cmd, cwd=folder, capture_output=True, timeout=90)
            self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace"))
            return p.stdout

        run([*ff, "-f", "lavfi", "-i", "color=black:s=320x192:r=30:d=8",
             "-f", "lavfi", "-i", "sine=frequency=440:duration=8:sample_rate=48000",
             "-c:v", "ffv1", "-c:a", "pcm_s16le", "base.mkv"])
        images = [f"image{i:02}.png" for i in range(16)]
        # Distinct neutral shades keep the seam checks independent of chroma subsampling.
        shades = [32 + 48*(i % 4) + 12*(i // 4) for i in range(16)]
        for name, value in zip(images, shades):
            Image.new("RGB", size, (value,)*3).save(folder / name)
        Image.new("RGB", size, (236,)*3).save(folder / "still.png")
        fg = Image.new("RGBA", size)
        fg.paste("white", (128, 64, 192, 128))
        fg.save(folder / "fg.png")

        base = dict(width=320, height=192, fps=30, audio="base.mkv",
                    clips=[dict(source="base.mkv", start=0, end=7.6)],
                    layers=[dict(source="still.png", start=0, end=2/30, at=0)])
        original = json.dumps(base).encode()
        (folder / "base.json").write_bytes(original)
        cmd = [*py, HERE / "memory_grid.py", "base.json", "grid.json", "--images", *images,
               "--foreground", "fg.png", "--background", "still.png", "--frames", *map(str, cuts)]
        run(cmd)
        generated = (folder / "grid.json").read_bytes()
        self.assertNotEqual(subprocess.run(cmd, cwd=folder, capture_output=True, timeout=30).returncode, 0)
        self.assertEqual((folder / "base.json").read_bytes(), original)
        self.assertEqual((folder / "grid.json").read_bytes(), generated)
        plan = json.loads(generated)
        self.assertEqual(plan["layers"][:1], base["layers"])
        for key in ("clips", "audio", "width", "height", "fps"):
            self.assertEqual(plan[key], base[key])

        check = json.loads(run([*edit, "--check"]))
        whole = [cuts[0], cuts[-1]]
        tiles = [[n, cuts[-1] if i % 4 == 3 else cuts[i+1]] for i, n in enumerate(cuts[:-1])]
        self.assertEqual(check["layer_frames"], [[0, 2], whole, *tiles, whole])
        self.assertEqual(check["clip_frames"], [[0, 228]])
        actual = json.loads(run([*edit, "out.mp4"]))
        actual.pop("output")
        self.assertEqual(actual, check)

        verify = [*py, HERE / "check_memory_grid.py", "grid.json", "out.mp4", "--frames", *map(str, cuts)]
        report = json.loads(run(verify))
        self.assertEqual(report["checked"], 220)
        self.assertEqual(report["review"], [])
        self.assertEqual(set(report["worst"]), {"tl", "tr", "bl", "br", "vertical", "horizontal", "foreground"})
        mistimed = subprocess.run([*verify[:-1], "223"], cwd=folder, capture_output=True, timeout=30)
        self.assertEqual(mistimed.returncode, 2)
        # A different, valid reference image must be detected in the correct quadrant.
        Image.new("RGB", size, "white").save(folder / images[0])
        changed = subprocess.run(verify, cwd=folder, capture_output=True, timeout=30)
        self.assertEqual(changed.returncode, 1, changed.stderr)
        mismatch = json.loads(changed.stdout)
        self.assertIn("br", mismatch["review"])
        self.assertTrue(cuts[0] <= mismatch["worst"]["br"]["frame"] < cuts[1])

        raw = run([*ff, "-i", "out.mp4", "-pix_fmt", "gray", "-f", "rawvideo", "-"])
        stride = size[0] * size[1]
        self.assertEqual(len(raw), 228 * stride)
        for n in range(228):
            inside = cuts[0] <= n < cuts[-1]
            bg = 236 if inside or n < 2 else 0
            active = bisect_right(cuts, n) - 1
            samples = [(160, 96, 255 if inside else bg)]
            for group, (x, y) in enumerate(((240, 144), (80, 144), (240, 48), (80, 48))):
                value = shades[min(active, group*4 + 3)] if inside and active >= group*4 else bg
                # Interior plus both sides of each seam, clear of the foreground.
                samples.extend([(x, y, value), (160 if x > 160 else 159, y, value),
                                (x, 96 if y > 96 else 95, value)])
            for x, y, expected in samples:
                pixel = raw[n*stride + y*320 + x]
                self.assertLess(abs(pixel - expected), 10, (n, x, y, expected, pixel))


if __name__ == "__main__":
    unittest.main()
