"""Exercise the director's read-only lookups without a running library."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sample_links as links
import workflow


def sample(number, **changes):
    point = dict(id="floor", technique="tiles", start_us=100001, end_us=800000, note="看路面")
    row = dict(title="铺路", kind="演示", version_id=str(UUID(int=number)), duration_us=800000,
               local=False, current=True, points=[point])
    row.update(changes)
    return row


def fixture():
    terms = [dict(id="tiles", name="透视路面", aliases=["铺路"], category="独立手法"),
             dict(id="card-draw", name="旋转抽卡", aliases=[], category="开场模板"),
             dict(id="rotating-draw", name="旋转抽卡", aliases=[], category="独立手法")]
    return dict(profile="live", catalog=terms, items=[sample(1), sample(2, current=False), sample(3)],
                candidates=[sample(4, local=True)])


class SampleLinksTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(links.CONFIG["library"], enabled=True, live_port=17868))

    def test_explicit_reference_preserves_version_and_only_builds_url(self):
        key = f"{UUID(int=2)}/floor"
        links.CONFIG["library"]["live_port"] = 18234
        with patch.object(links, "request") as request, redirect_stderr(StringIO()):
            for arg, port in (([], 18234), (["--port", "18000"], 18000)):
                with redirect_stdout(StringIO()) as out:
                    self.assertEqual(links.main(["--reference", key, *arg]), 0)
                result = json.loads(out.getvalue())["references"][0]
                self.assertEqual(result, dict(query=key, status="unverified",
                                              url=f"http://127.0.0.1:{port}/#samples/{key}"))
            for bad in ("tiles", "abc/floor", key + "/../", key + "?redirect"):
                self.assertEqual(links.main(["--reference", bad]), 2)
            request.assert_not_called()

    def test_exact_matches_keep_all_current_points_and_local_warning(self):
        self.assertNotIn("samples", workflow.STAGES)
        data = dict(fixture(), warning="本机候选不可用")
        out = StringIO()
        with patch.object(links, "request", return_value=data) as read, redirect_stdout(out):
            self.assertEqual(links.main(["铺路", "透视路面", "tiles", "--port", "18000"]), 0)
        read.assert_called_once_with(18000, "samples")
        report = json.loads(out.getvalue())
        self.assertEqual(report["warning"], data["warning"])
        self.assertEqual(len(report["results"]), 3)
        for result in report["results"]:
            self.assertEqual(result["status"], "matched")
            points = result["techniques"][0]["points"]
            self.assertEqual([p["url"] for p in points],
                             [f"http://127.0.0.1:18000/#samples/{UUID(int=i)}/floor" for i in (1, 3)])
            self.assertEqual((points[0]["start_s"], points[0]["end_s"]), (0.100001, 0.8))

    def test_ambiguous_name_unknown_term_and_no_current_version(self):
        data = fixture()
        data["items"] = [sample(2, current=False)]
        results = links.match_samples(data, ["旋转抽卡", "card-draw", "路面", "tiles"], 17868)["results"]
        self.assertEqual([r["status"] for r in results], ["ambiguous", "missing", "unknown", "missing"])
        self.assertEqual({t["category"] for t in results[0]["techniques"]}, {"开场模板", "独立手法"})
        self.assertEqual(len(results[1]["techniques"]), 1)
        self.assertEqual(results[3]["techniques"][0]["points"], [])

    def test_reject_invalid_points_and_non_live_services(self):
        with self.assertRaises(links.ServiceError):
            links.match_samples(dict(fixture(), profile="test"), ["tiles"], 17868)
        for change in (dict(id="../floor"), dict(end_us=800001), dict(start_us=800000)):
            data = fixture()
            data["items"][0]["points"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                links.match_samples(data, ["tiles"], 17868)
        with patch.object(links, "request", side_effect=ConnectionRefusedError), redirect_stderr(StringIO()):
            self.assertNotEqual(links.main(["tiles"]), 0)

    def test_local_video_verified_and_missing_code_does_not_hide_samples(self):
        vid = str(UUID(int=7))
        asset = dict(work="作品", version_id=vid)
        out = StringIO()
        with patch.object(links, "request", side_effect=[fixture(), asset, asset]) as read, \
                patch.object(links.http.client, "HTTPConnection") as connect, redirect_stdout(out):
            ok = Mock(status=200)
            ok.getheader.return_value = "video/mp4"
            connect.return_value.getresponse.side_effect = [ok, Mock(status=404)]
            self.assertEqual(links.main(["tiles", "--code", "A01", "--code", "A02"]), 3)
        self.assertEqual(read.call_args_list[1].args, (17868, "editor/show", {"code": "A01"}))
        connect.return_value.request.assert_called_with("HEAD", f"/v1/media/{vid}/main")
        report = json.loads(out.getvalue())
        self.assertEqual(report["results"][0]["status"], "matched")
        good, bad = report["local_assets"]
        self.assertEqual(good["url"], f"http://127.0.0.1:17868/v1/media/{vid}/main")
        self.assertNotIn("url", bad)


class OfflineSamplesTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.file = self.root / "jianji.samples.json"
        self.enterContext(patch.object(links, "PROJECT", self.root))
        self.enterContext(patch.dict(links.CONFIG["library"], enabled=False))
        self.enterContext(patch.object(links, "request", side_effect=AssertionError("unexpected service call")))
        self.enterContext(patch.object(links.http.client, "HTTPConnection",
                                       side_effect=AssertionError("unexpected HEAD request")))

    def test_disabled_without_mapping(self):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(links.main(["tiles", "--port", "18100"]), 0)
        self.assertEqual(json.loads(out.getvalue())["results"], [dict(query="tiles", status="missing")])
        with redirect_stderr(StringIO()):
            self.assertEqual(links.main(["--code", "A01"]), 5)

    def test_mapped_references_and_names(self):
        key = f"{UUID(int=1)}/floor"
        local = self.root / "演示 1.mp4"
        local.write_bytes(b"test")
        public = "https://example.org/sample.mp4"
        self.file.write_text(json.dumps({key: local.name, "演示": public, "tiles": "absent.mp4"}), "utf-8")
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(links.main(["演示", "tiles", "--reference", key]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["references"], [dict(query=key, status="local", url=local.as_uri())])
        self.assertEqual(data["results"], [dict(query="演示", status="unverified", url=public),
                                           dict(query="tiles", status="missing")])

    def test_bad_mapping_is_rejected(self):
        for value in ("../x.mp4", "//server/share", "http://example.org", "https://user@example.org", 2):
            self.file.write_text(json.dumps({"tiles": value}), "utf-8")
            with self.subTest(value=value), redirect_stderr(StringIO()):
                self.assertEqual(links.main(["tiles"]), 2)


if __name__ == "__main__":
    unittest.main()
