"""Check shot matching on tiny, known color and motion examples."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shots
from match_shots import rank


class MatchingTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.plan = Path(workspace.name, "候选.json")
        self.video = self.plan.parent / "示例.mp4"
        self.video.touch()
        left = Image.new("RGB", (96, 54), "black")
        left.paste("white", (0, 0, 48, 54))
        self.frames = [left, left.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
                       Image.new("RGB", left.size, "blue"), Image.new("RGB", left.size, "orange")]

    def compare(self, *marks):
        items = [dict({"id": str(i), "source": self.video.name, "at": 0}, **mark)
                 for i, mark in enumerate(marks)]
        self.plan.write_text(json.dumps(dict(reference=items[0], candidates=items[1:])),
                             encoding="utf-8-sig")

        def read(path, at):
            self.assertEqual(path, self.video.resolve())
            return self.frames[at], at + .01
        return rank(self.plan, read)

    def test_color_and_provenance(self):
        report = self.compare(dict(at=2), dict(at=3), dict(at=2))
        first, second = report["candidates"]
        self.assertEqual(report["used"], ["color", "luma", "layout"])
        self.assertEqual((first["id"], first["actual"], first["distance"]), ("2", 2.01, 0))
        self.assertEqual(first["source"], str(self.video.resolve()))
        self.assertGreater(second["differences"]["color"], .9)
        self.assertIsNone(first["differences"]["motion"])

    def test_same_histogram_different_layout(self):
        result = self.compare({}, dict(at=1), {})
        d = result["candidates"][1]["differences"]
        self.assertEqual((d["color"], d["luma"]), (0, 0))
        self.assertGreater(d["layout"], .9)

    def test_annotations_and_missing_data(self):
        ref = dict(motion=[.1, 0], anchor=[.4, .2], scale=.5, facing="right")
        other = dict(motion=[-.3, 0], anchor=[.6, .2], scale=.8, facing="left")
        match = dict(ref, motion=[.3, 0])
        ranked = self.compare(ref, other, match)["candidates"]
        self.assertEqual(ranked[0]["distance"], 0)
        d = ranked[1]["differences"]
        self.assertEqual((d["motion"], d["facing"], d["scale"]), (1, 1, .3))
        self.assertAlmostEqual(d["anchor"], .141421)
        result = self.compare(ref, other, {}, match)
        self.assertNotIn("motion", result["used"])
        self.assertEqual([c["id"] for c in result["candidates"]], ["1", "2", "3"])
        self.assertIsNone(result["candidates"][1]["differences"]["motion"])
        self.assertEqual(result["candidates"][0]["differences"]["motion"], 1)

    def test_bad_input(self):
        for bad in (dict(id="0"), dict(motion=[2, 0]), dict(anchor=[0]),
                    dict(at=float("nan")), dict(scale=True), dict(facing="unknown"),
                    dict(source="//server/example.mp4"), dict(extra=1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.compare({}, bad)

    def test_pts_and_missing_frame(self):
        log = ("[Parsed_showinfo_2] config in time_base: 1/15360\n"
               "[Parsed_showinfo_2] n: 0 pts: 225 pts_time:0.0146484")
        self.assertEqual(shots.frame_times(log, 40.402), [40.417])
        with patch.object(shots, "run", return_value=(self.frames[0].tobytes(), log)):
            image, t = shots.sample(None, self.video, 40.402)
            self.assertEqual(image.tobytes(), self.frames[0].tobytes())
            self.assertEqual(t, 40.416648)
        with patch.object(shots, "run", return_value=(b"", "")), self.assertRaises(ValueError):
            shots.sample(None, self.video, 0)

    def test_paired_translation_and_missing_observations(self):
        self.frames = []
        for x in (30, 33, 36):
            frame = Image.new("RGB", (96, 54), "black")
            frame.paste("white", (x, 11, x+17, 30))
            self.frames.append(frame)
        outgoing = dict(at=1, neighbor=0)
        forward = dict(at=1, neighbor=2)
        # Same cut frame in every shot. Only the neighbor changes direction.
        self.frames.extend([self.frames[1], self.frames[0]])
        backward = dict(at=3, neighbor=4)
        report = self.compare(outgoing, backward, forward)
        first, second = report["candidates"]
        self.assertEqual(report["reference"]["track"]["shift"], [3/96, 0])
        self.assertEqual(first["neighbor_actual"], 2.01)
        self.assertAlmostEqual(first["track"]["highlight"][0], 41.5/96)
        self.assertAlmostEqual(first["track"]["highlight"][1], 20.5/54)
        self.assertIn("shift", report["used"])
        self.assertEqual((first["id"], first["distance"]), ("2", 0))
        self.assertEqual(second["differences"]["shift"], 1)
        partial = self.compare(outgoing, backward, forward, dict(at=1))
        self.assertNotIn("shift", partial["used"])
        self.assertEqual([r["id"] for r in partial["candidates"]], ["1", "2", "3"])
        self.assertIsNone(partial["candidates"][2]["differences"]["shift"])

    def test_pair_rates_and_cover_peak(self):
        self.frames = [Image.new("RGB", (96, 54), (v, v, v)) for v in (0, 40, 80, 40, 0)]
        ref = dict(at=1, neighbor=0, scale=.4, neighbor_scale=.3, cover=.7, neighbor_cover=.3)
        match = dict(ref, neighbor=2, neighbor_scale=.5)
        other = dict(ref, at=3, neighbor=4, neighbor_cover=.9)
        r = self.compare(ref, other, match)
        first, second = r["candidates"]
        self.assertEqual((first["id"], first["distance"]), ("2", 0))
        self.assertAlmostEqual(first["track"]["luma_rate"], 40/255)
        self.assertAlmostEqual(second["track"]["scale_rate"], -.1)
        self.assertEqual(second["differences"]["cover_phase"], .3)
        self.assertGreater(second["differences"]["scale_rate"], 0)
        self.assertGreater(second["differences"]["luma_rate"], 0)
        for axis in ("shift", "highlight"):
            self.assertIsNone(first["differences"][axis])
            self.assertNotIn(axis, r["used"])

    def test_neighbor_validation(self):
        for bad in (dict(neighbor=0), dict(neighbor=-1), dict(neighbor=True),
                    dict(neighbor_scale=.4), dict(cover=2), dict(neighbor_cover=.4, neighbor=1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.compare({}, bad)
        with self.assertRaisesRegex(ValueError, "前镜早于"):
            self.compare(dict(at=0, neighbor=1), {})
        self.compare(dict(at=1, neighbor=0), {})
        with self.assertRaisesRegex(ValueError, "解码时间重合"):
            rank(self.plan, lambda path, at: (self.frames[0], 1))

    def test_dim_lights_and_flat_highlights(self):
        night = Image.new("RGB", (96, 54), "black")
        night.paste((152, 152, 152), (10, 15, 14, 25))
        self.frames = [night, night, Image.new("RGB", night.size, "white"), night]
        result = self.compare(dict(at=1, neighbor=0), dict(at=2, neighbor=3))
        self.assertAlmostEqual(result["reference"]["track"]["highlight"][0], 12/96)
        self.assertIsNone(result["candidates"][0]["track"]["highlight"])
        self.assertNotIn("highlight", result["used"])


if __name__ == "__main__":
    unittest.main()
