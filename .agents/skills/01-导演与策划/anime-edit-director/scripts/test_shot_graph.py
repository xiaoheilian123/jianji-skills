"""Independent, tiny timelines. No render, project write or acceptance."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from shot_graph import build, impact


class ShotGraphTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.csv = Path(tmp.name) / "map.csv"
        self.tsv = self.csv.with_suffix(".json")
        self.csv.write_text("帧,镜号,第二路显示帧,分屏,交接参照帧\n"
                            "0,1,,0,\n1,1,,0,\n2,2,98,0,1\n3,2,99,.4,1\n"
                            "4,2,100,1,\n5,3,,0,4\n6,3,,0,\n7,4,,0,\n", "utf-8-sig")
        self.data = dict(fps=24, frames=8, clip_frames=[[0, 3], [2, 5], [5, 8]],
                         layer_frames=[[0, 2], [3, 5]])
        self.spec = dict(complete=True, visibility=[dict(track="red", column="分屏")])

    def preflight(self, **spec):
        self.tsv.write_text(json.dumps(self.data), "utf-8")
        return build(self.tsv, 24, dict(complete=True, **spec))

    def test_reference_stops_where_next_hold_reads_unaffected_base(self):
        g = build(self.csv, 24, self.spec)
        for part in ("source", "motion", "color", "layer", "transition"):
            with self.subTest(part=part):
                found = impact(g, "S001", part)
                self.assertEqual(found["ranges"], [[0, 4]])
                self.assertEqual(found["parts"], {"S001": [part], "S002": ["transition"]})
                self.assertEqual(found["review"], [[0, 7]])
                self.assertFalse(found["unknown"])
        self.assertEqual(impact(g, "S002", "source")["ranges"], [[2, 6]])
        for part in ("titles", "audio"):
            self.assertEqual(impact(g, "S001", part)["ranges"], [[0, 2]])
        self.assertEqual(impact(g, "S002", "timing")["ranges"], [[2, 8]])

    def test_window_visibility_independent_of_second_decoder(self):
        g = build(self.csv, 24, self.spec)
        self.assertEqual(g["events"], [dict(track="red", at=3), dict(track="red", at=5)])
        self.assertEqual(build(self.csv, 24, {})["events"], [])
        self.assertEqual(self.preflight(events=[dict(track="inner", at=4)])["events"],
                         [dict(track="inner", at=4)])

    def test_overlap_and_order_do_not_assume_contiguous_id_numbers(self):
        g = self.preflight(ids=["S003", "S001", "S009"])
        self.assertEqual(g["shots"][0], dict(id="S003", start=0, end=3))
        self.assertEqual(impact(g, "S003", "source")["parts"],
                         {"S003": ["source"], "S001": ["transition"]})
        self.assertEqual(impact(g, "S001", "source")["ranges"], [[2, 5]])
        self.assertEqual(impact(g, "S001", "source")["affected"], ["S003", "S001"])

    def test_explicit_edge_can_carry_custom_title_composite_to_a_later_layer(self):
        edge = {"from": "S001", "to": "S002", "part": "titles", "read": [0, 1],
                "as": "layer", "write": [4, 5]}
        g = build(self.csv, 24, dict(self.spec, edges=[edge]))
        result = impact(g, "S001", "titles")
        self.assertEqual(result["ranges"], [[0, 2], [4, 6]])
        self.assertEqual(result["parts"],
                         {"S001": ["titles"], "S002": ["layer"], "S003": ["transition"]})
        self.assertEqual(impact(g, "S001", "source")["ranges"], [[0, 4]])

    def test_later_reference_to_shared_dissolve_is_followed_only_within_overlap(self):
        edge = {"from": "S002", "to": "S003", "read": [2, 3], "write": [6, 7]}
        g = self.preflight(edges=[edge])
        self.assertEqual(impact(g, "S001", "source")["ranges"], [[0, 3], [6, 7]])
        g = self.preflight(edges=[dict(edge, read=[3, 4])])
        self.assertEqual(impact(g, "S001", "source")["ranges"], [[0, 3]])

    def test_missing_or_partial_declaration_never_certifies_reuse(self):
        for spec in ({}, {"complete": False}, {"complete": True, "unknown": ["自定义合成"]}):
            found = impact(build(self.csv, 24, spec), "S003", "source")
            self.assertTrue(found["unknown"])
            self.assertEqual(found["ranges"], [[0, 8]])
            self.assertEqual(found["affected"], ["S001", "S002", "S003", "S004"])

    def test_invalid_metadata_is_not_silently_ignored(self):
        for spec in (dict(complete="yes"), dict(ids=["S001"] * 4), dict(ids=["S001"]),
                     dict(events=[dict(track="main", at=2)]), dict(events=[dict(track="x", at=8)]),
                     dict(events=[dict(track="red", at=3)], visibility=self.spec["visibility"]),
                     dict(visibility=[dict(column="不存在", track="x")]),
                     dict(edges=[{"from": "S001", "to": "S002", "read": [0, 4], "write": [2, 3]}])):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                build(self.csv, 24, spec)
        g = build(self.csv, 24, self.spec)
        for shot, part in (("S007", "layer"), ("S003", "unknown")):
            with self.assertRaises(ValueError):
                impact(g, shot, part)
        for bad in (dict(fps=60), dict(layer_frames=[[0, 9]]), dict(clip_frames=[[0, 3], [4, 8]])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.data = dict(fps=24, frames=8, clip_frames=[[0, 3], [2, 8]])
                self.data.update(bad)
                self.preflight()
        content = self.csv.read_text("utf-8-sig")
        for invalid in ("2,2,98,0,2", "2,2,98,nan,1", "3,2,98,0,1"):
            self.csv.write_text(content.replace("2,2,98,0,1", invalid), "utf-8")
            with self.assertRaises(ValueError):
                build(self.csv, 24, self.spec)


if __name__ == "__main__":
    unittest.main()
