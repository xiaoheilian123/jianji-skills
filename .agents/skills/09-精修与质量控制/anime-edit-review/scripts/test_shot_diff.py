"""Shot-level comparison of frame mappings and independently hashed pictures."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from shot_diff import compare


class ShotDiff(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.a, self.b = [Path(box.name) / n for n in ("a", "b")]
        self.write(self.a)
        self.write(self.b, mapping="011100", picture="011010")

    def write(self, project, mapping="000000", picture="000000", fps=10):
        folder = project / "剪辑分轨/画面"
        (folder / "核查").mkdir(parents=True, exist_ok=True)
        (project / "剪法设计.json").write_text(json.dumps({"fps": fps}), "utf8")
        lines = ["帧,镜号,成片秒,变速"] + [f"{i},1,{i/10},{val}" for i, val in enumerate(mapping)]
        (folder / "帧映射.csv").write_text("\n".join(lines), "utf-8-sig")
        lines = [f"{i},1,{val*64}" for i, val in enumerate(picture)]
        (folder / "核查/压前摘要.csv").write_text("\n".join(lines), "utf8")

    def cli(self, *args):
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", HERE / "shot_diff.py",
                               self.a, self.b, *args], capture_output=True)
        out = json.loads(proc.stdout)
        self.assertEqual(proc.returncode, 0 if out["ok"] else 1, proc.stderr)
        return out

    def test_mapping_change_is_not_a_pixel_change(self):
        r = compare(self.a, self.b)
        self.assertTrue(r["ok"])
        self.assertEqual(r["mapping_only"], [[3, 4]])
        self.assertEqual(r["picture_only"], [[4, 5]])
        self.assertEqual(r["both"], [[1, 3]])
        self.assertEqual(r["picture"], [[1, 3], [4, 5]])
        self.assertEqual(r["unexpected"], [])
        self.assertFalse(r["expected_checked"])

    def test_impact_locks_cannot_be_dropped_by_explicit_ranges(self):
        r = compare(self.a, self.b, expected={"ranges":[[0,6]],"locked_ranges":[[3,4]]},
                    locked=[[4,5]])
        self.assertFalse(r["ok"])
        self.assertEqual(r["locked_changes"], [[3,5]])

    def test_lock_overrides_expected_range_and_catches_mapping_only(self):
        r = compare(self.a, self.b, expected=[[1, 4]], locked=[[2, 4]])
        self.assertFalse(r["ok"])
        self.assertEqual(r["unexpected"], [[4, 5]])
        self.assertEqual(r["locked_changes"], [[2, 4]])
        self.assertEqual(r["expected_unchanged"], [[3, 4]])
        self.assertFalse(compare(self.a, self.b, locked=[[3, 4]])["ok"])
        self.assertTrue(compare(self.a, self.b, expected=[[1, 5]], locked=[[5, 6]])["ok"])

    def test_malformed_or_misaligned_evidence_cannot_pass(self):
        folder = self.b / "剪辑分轨/画面"
        for file, before, after in (
                ("帧映射.csv", "2,1,0.2", "2,1,0.3"),
                ("帧映射.csv", "2,1,0.2", "1,1,0.2"),
                ("核查/压前摘要.csv", "2,1,", "2,2,"),
                ("核查/压前摘要.csv", "2,1,", "2,1,z")):
            with self.subTest(change=after):
                self.write(self.b)
                p = folder / file
                p.write_text(p.read_text("utf8").replace(before, after), "utf8")
                with self.assertRaises(ValueError):
                    compare(self.a, self.b)
        for params in (dict(mapping="00000", picture="00000"), dict(picture="00000"), dict(fps=20)):
            self.write(self.b, **params)
            with self.assertRaises(ValueError):
                compare(self.a, self.b)
        self.write(self.b)
        (folder / "核查/压前摘要.csv").rename(folder / "out.csv")
        self.assertFalse(self.cli()["ok"])

    def test_reject_invalid_ranges_and_unchecked_audio(self):
        for opts in (dict(expected=[[False, 2]]), dict(locked=[[4, 7]]), dict(expected=[[2, 1]]),
                     dict(locked="abc"), dict(lock_audio=True)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                compare(self.a, self.b, **opts)

    def test_cli_shot_impact_and_subtitle_lock(self):
        impact, lock = self.a / "范围.json", self.b / "锁定.json"
        impact.write_text('{"ranges":[[1,5]],"unknown":[]}', "utf8")
        lock.write_text("[[5,6]]", "utf8")
        opts = ["--expected", impact, "--locked", lock]
        self.assertTrue(self.cli(*opts)["ok"])
        srt = [q / "字幕.srt" for q in (self.a, self.b)]
        for i, p in enumerate(srt):
            p.write_text(f"已改字幕{i}", "utf8")
        self.assertFalse(self.cli(*opts, "--srt", *srt)["checks"]["srt_1"]["equal"])
        impact.write_text('{"ranges":[[0,6]],"unknown":["外部合成"]}', "utf8")
        self.assertFalse(self.cli(*opts)["ok"])
        impact.write_text('{"ranges":[[0,6]],"frames":20}', "utf8")
        self.assertFalse(self.cli(*opts)["ok"])


if __name__ == "__main__":
    unittest.main()
