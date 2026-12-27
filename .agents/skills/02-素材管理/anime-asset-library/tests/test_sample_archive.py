"""Local registration with synthetic reports. No frame service or real archive."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sample_archive as samples


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch.object(samples, "PROJECT", self.home))
        self.enterContext(patch.dict(samples.CONFIG["paths"], projects=self.home / "项目"))
        self.enterContext(patch.dict(samples.CONFIG["library"], enabled=False))
        self.root = self.home / "项目/技能验证"
        self.source = self.root / "示例/本批清单.json"
        self.target = self.root / "样片归档/清单.json"
        self.report = self.target.parent / "核验/demo.json"

    def fixture(self, key="demo", alternate=False):
        name = f"示例/{key}.mp4"
        video = self.root / name
        video.parent.mkdir(parents=True, exist_ok=True)
        video.write_bytes(key.encode())
        row = dict(id=key, kind="合成演示", title="海风", description="云层聚合",
                   video=name, sha256=sha256(video.read_bytes()).hexdigest(), sources=[],
                   points=[dict(id="cloud", technique="cloud-vortex",
                                start_us=100000, end_us=1000000, note="看云纹")])
        source = f"示例/核验/{key}.json"
        if alternate:
            source = row["review"] = f"示例/{key}-审片.json"
        stats = dict(dimensions="960x540", frames=30)
        decode = dict(ok=True, file=str(video), software=stats, checks={
            "cuvid": dict(**stats, status="match", different_frames=0, ranges=[])})
        dump(self.root / source, dict(ok=True, decoded=True, errors=[], size=stats["dimensions"],
             file=video.relative_to(self.home).as_posix(), video="h264", duration=1, fps=30,
             decode_check=decode))
        return row

    def test_preview_apply_replay_and_mix(self):
        first = self.fixture()
        dump(self.source, [first])
        self.assertEqual(samples.archive(self.source), dict(added=["demo"], reused=[], applied=False))
        self.assertFalse(self.target.parent.exists())
        self.assertTrue(samples.archive(self.source, True)["applied"])
        report = samples.read_json(self.report)
        self.assertEqual(report["sha256"], first["sha256"])
        self.assertNotIn(str(self.home), str(report))
        self.assertEqual(report["file"], "技能验证/示例/demo.mp4")
        with patch.object(samples, "write_new", side_effect=AssertionError):
            self.assertEqual(samples.archive(self.source, True), dict(added=[], reused=["demo"], applied=False))
        other = self.fixture("two", alternate=True)
        dump(self.source, [first, other])
        self.assertEqual(samples.archive(self.source, True), dict(added=["two"], reused=["demo"], applied=True))
        other.pop("review")
        self.assertEqual(samples.read_json(self.target), [first, other])

    def test_reject_invalid_batch_before_writing(self):
        row = self.fixture()
        invalid = [dict(row, video=name) for name in ("../demo.mp4", "C:/demo.mp4", "/demo.mp4")]
        invalid.extend([dict(row, id="../abc"), dict(row, sources=[{}]), dict(row, sha256="0"*64),
                        dict(row, review="../foo.json"), dict(row, points=row["points"]*2)])
        for change in (dict(end_us=1000001), dict(start_us=True), dict(technique="bad key"),
                       dict(note="D:/私有目录")):
            invalid.append(dict(row, points=[dict(row["points"][0], **change)]))
        other = self.fixture("other")
        for bad in invalid:
            with self.subTest(bad=bad):
                dump(self.source, [other, bad])
                with self.assertRaises(ValueError):
                    samples.archive(self.source, True)
                self.assertFalse(self.target.parent.exists())

    def test_review_mismatch(self):
        dump(self.source, [self.fixture()])
        path = self.root / "示例/核验/demo.json"
        report = samples.read_json(path)
        for change in (dict(file="another.mp4"), dict(fps=25), dict(ok=False),
                       dict(decoded=False), dict(sha256="f"*64)):
            dump(path, dict(report, **change))
            with self.assertRaises(ValueError):
                samples.archive(self.source, True)
        for field, value in (("status","unsupported"), ("different_frames",1), ("frames",29)):
            edited = deepcopy(report)
            edited["decode_check"]["checks"]["cuvid"][field] = value
            dump(path, edited)
            with self.assertRaises(ValueError):
                samples.archive(self.source, True)
        self.assertFalse(self.target.parent.exists())

    def test_conflicts_leave_files_intact(self):
        first = self.fixture()
        dump(self.source, [first])
        samples.archive(self.source, True)
        for changed in (dict(first, id="another"), dict(first, title="另一个标题")):
            dump(self.source, [changed])
            with self.assertRaises(ValueError):
                samples.archive(self.source, True)
            self.assertEqual(samples.read_json(self.target), [first])
        dump(self.source, [first])
        dump(self.report, {"sha256":"bad"})
        with self.assertRaises(ValueError):
            samples.archive(self.source, True)
        self.assertEqual(samples.read_json(self.report), {"sha256":"bad"})

    def test_resume_staged_manifest_and_one_orphan_report(self):
        dump(self.source, [self.fixture(), self.fixture("other")])
        with patch.object(Path, "replace", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                samples.archive(self.source, True)
        self.assertFalse(self.target.exists())
        self.assertTrue(self.report.exists())
        self.assertTrue(samples.archive(self.source, True)["applied"])
        self.assertEqual(samples.read_json(self.target), samples.read_json(self.source))


if __name__ == "__main__":
    unittest.main()
