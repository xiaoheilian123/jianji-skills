"""Exercise the director's matcher against a simulated formal service, with no live access."""
from contextlib import contextmanager, redirect_stdout
from copy import deepcopy
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sample_verify as verify


class VerifySamples(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(verify.client.CONFIG["library"], enabled=True, live_port=17868))
        self.video = b"example video" * 100
        self.version = str(uuid4())
        self.term = dict(id="tour", name="照片巡游", aliases=["相册巡游"], category="独立手法")
        point = dict(id="entrance", technique="tour", note="先看中央照片", start_us=166667, end_us=2250000)
        self.manifest = [dict(id="album", title="动态相册", kind="合成演示",
                              sha256=sha256(self.video).hexdigest(), points=[point])]
        self.row = dict(deepcopy(self.manifest[0]), local=False, current=True, duration_us=3600000,
                        size=len(self.video), version_id=self.version)
        self.row["points"][0]["name"] = self.term["name"]
        self.live = dict(profile="live", catalog=[self.term], items=[self.row],
                         candidates=[self.manifest[0]])
        self.receipt = dict(items=[dict(id="album", version_id=self.version)])
        self.service = self.enterContext(patch.object(verify.client, "request", return_value=self.live))
        self.poster = self.enterContext(patch.object(verify.client, "response"))
        self.transport = self.enterContext(patch.object(verify.http.client, "HTTPSConnection"))

    def test_subset_receipt_and_director_lookup(self):
        self.live["catalog"].append(dict(self.term, id="template", aliases=[], category="开场模板"))
        self.live["items"].append(dict(self.row, id="reused", version_id=str(uuid4())))
        self.manifest.append(dict(self.manifest[0], id="reused"))
        report = verify.verify(self.manifest, port=18768, receipt=self.receipt)
        self.assertEqual((report["samples"], report["points"], report["queries"]), (2, 2, 3))
        self.assertFalse(report["media_verified"])
        link = report["items"][0]["points"][0]
        self.assertEqual(link["url"], f"http://127.0.0.1:18768/#samples/{self.version}/entrance")
        self.assertEqual((link["start_s"], link["end_s"]), (.166667, 2.25))
        self.service.assert_called_once_with(18768, "samples")
        self.transport.assert_not_called()

    def test_nonlive_stale_missing_extra_or_altered_rejected(self):
        for field, value in (("profile", "test"), ("warning", "校验失败")):
            self.service.return_value = dict(self.live, **{field: value})
            with self.assertRaises(verify.Mismatch):
                verify.verify(self.manifest)
        self.service.return_value = self.live
        for key, value in (("id","other"), ("current",False), ("local",True),
                           ("sha256","0"*64), ("points",[])):
            with self.subTest(key=key), patch.dict(self.row, {key: value}), self.assertRaises(verify.Mismatch):
                verify.verify(self.manifest)
        for key, value in (("start_us",166666), ("note","错误提示"), ("name","同名"),
                           ("technique","other"), ("id","other")):
            with self.subTest(key=key), patch.dict(self.row["points"][0], {key: value}), \
                    self.assertRaises(verify.Mismatch):
                verify.verify(self.manifest)
        self.receipt["items"][0]["version_id"] = str(uuid4())
        with self.assertRaises(verify.Mismatch):
            verify.verify(self.manifest, receipt=self.receipt)
        with self.assertRaises(verify.Mismatch):
            verify.verify(self.manifest, receipt=dict(items=[]))
        with self.assertRaises(verify.Mismatch):
            verify.verify(self.manifest * 2)
        with patch.object(verify, "match_samples", return_value={"results": []}), \
                self.assertRaises(verify.Mismatch):
            verify.verify(self.manifest)
        self.transport.assert_not_called()

    def media_run(self, status=206, bad_cover=False, bad_video=False, failure=None):
        @contextmanager
        def poster(port, route):
            self.assertEqual(port, 17868)
            self.assertIn(route, (f"samples/{self.version}/poster", "samples/local/album/poster"))
            yield BytesIO(b"\xff\xd8" + (b"x" if bad_cover and "local/" in route else b"y"))

        self.poster.side_effect = poster
        self.service.side_effect = [self.live, dict(url="https://stream.invalid/demo?private-test")]
        conn = self.transport.return_value
        conn.request.side_effect = failure
        part = BytesIO(self.video[:1024])
        part.status = status
        part.getheader = lambda _: f"bytes 0-1023/{len(self.video)}"
        full = BytesIO(self.video[:-1]+b"x" if bad_video else self.video)
        full.status = 200
        full.getheader = lambda _: str(len(self.video))
        conn.getresponse.side_effect = [part, full]
        output = StringIO()
        with patch.object(verify.client, "read_json", side_effect=[self.receipt, self.manifest]), \
                redirect_stdout(output):
            code = verify.main(["batch.json", "--receipt", "receipt.json", "--media"])
        self.assertNotIn("private-test", output.getvalue())
        return code, json.loads(output.getvalue())

    def test_complete_readback(self):
        code, result = self.media_run()
        self.assertEqual(code, 0)
        self.assertTrue(result["media_verified"])
        self.assertEqual(result["items"][0]["range_status"], 206)
        self.assertEqual(result["items"][0]["poster_sha256"], sha256(b"\xff\xd8y").hexdigest())
        self.assertEqual(self.service.call_args.args, (17868, f"samples/{self.version}/link", {}))

    def test_incomplete_readback_and_transport_error_redaction(self):
        for options in (dict(bad_cover=True), dict(bad_video=True), dict(status=200),
                        dict(failure=OSError("private-test"))):
            with self.subTest(options=options):
                code, result = self.media_run(**options)
                self.assertNotEqual(code, 0)
                self.assertFalse(result["ok"])


if __name__ == "__main__":
    unittest.main()
