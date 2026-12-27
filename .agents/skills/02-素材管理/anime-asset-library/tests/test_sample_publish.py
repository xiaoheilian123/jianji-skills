"""Isolated loopback responses. No live requests, uploads or catalogue edits."""
import copy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sample_publish as pub


def sample(key="card", technique="photo-inset", digest="5"):
    point = dict(id="push", technique=technique, start_us=0, end_us=1000000, note="看相框")
    return dict(id=key, title="信使", description="画面缩入相框", kind="合成演示",
                sources=[], sha256=digest*64, points=[point])


def item(row, local=True):
    obj = copy.deepcopy(row)
    obj["points"][0]["sources"] = []
    return dict(obj, local=local, current=not local, parent_id=None,
                version_id=None if local else "c276bece-8245-4443-8bcc-9558c1592bc2", size=100)


class SamplePublishTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(pub.client.CONFIG["library"], enabled=True, auto_publish_samples=True))
        self.dir = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.http = self.enterContext(patch.object(pub.client, "request", side_effect=self.serve))
        self.rows = [sample()]
        self.live = dict(profile="live", warning=None, items=[], candidates=[item(self.rows[0])],
                         device_id="desk", batch_id="samples-example",
                         catalog=[dict(id="photo-inset"), dict(id="hanging-photos")])
        self.preview = dict(fingerprint="b"*64, total_bytes=125,
                            items=[dict(id="card", title="信使", size=100, reuse=False)])

    def serve(self, port, route, data=None):
        if route == "samples":
            return self.live
        if route == "samples/preview":
            self.assertNotIn("fingerprint", data)
            return self.preview
        self.assertEqual(route, "samples/publish")
        self.assertEqual(data["fingerprint"], "b"*64)
        return dict(items=[dict(id="card", title="信使",
                                version_id="c276bece-8245-4443-8bcc-9558c1592bc2")])

    def run_mode(self, mode):
        return pub.execute(self.rows, 17869, mode, "desk", "samples-example", self.dir)

    def test_preview_and_publish_require_separate_permission(self):
        for mode in ("preview", "publish"):
            with self.subTest(mode=mode), patch.dict(pub.client.CONFIG["library"], auto_publish_samples=False):
                with self.assertRaises(pub.client.LibraryDisabled):
                    self.run_mode(mode)
                self.http.assert_not_called()

    def test_new_only_receipt_and_stable_retry(self):
        old = sample("rope", "hanging-photos", "7")
        self.rows.append(old)
        self.live["items"].append(item(old, False))
        self.assertEqual(self.run_mode("plan"), dict(pending=["card"], reused=["rope"]))
        self.assertEqual(list(self.dir.iterdir()), [])
        self.run_mode("preview")
        selection = self.http.call_args.args[2]
        self.assertEqual([r["id"] for r in selection["items"]], ["card"])
        self.assertIsNone(selection["items"][0]["parent_id"])
        self.assertEqual(selection["items"][0]["points"], self.rows[0]["points"])
        # An interrupted submission can already have moved the remote pointer.
        self.live["items"].append(item(self.rows[0], False))
        self.live["candidates"][0]["parent_id"] = self.live["items"][-1]["version_id"]
        self.run_mode("preview")
        self.assertEqual(self.http.call_args.args[2], selection)
        receipt = self.run_mode("publish")["receipt"]
        self.assertEqual(json.loads(Path(receipt).read_text(encoding="utf8"))["batch"],"samples-example")
        with self.assertRaises(ValueError):
            self.run_mode("publish")
        self.assertEqual(sum(c.args[1]=="samples/publish" for c in self.http.call_args_list),1)

    def test_reuse_by_technique_and_no_write(self):
        self.live["items"] = [item(sample("earlier",digest="a"),False)]
        self.assertEqual(self.run_mode("preview"),dict(pending=[], reused=["card"]))
        self.http.assert_called_once_with(17869, "samples")
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_no_submission_without_preview_or_after_drift(self):
        with self.assertRaises(ValueError):
            self.run_mode("publish")
        self.run_mode("preview")
        self.rows[0]["points"][0]["note"] = "另一个看点"
        self.live["candidates"] = [item(self.rows[0])]
        with self.assertRaises(ValueError):
            self.run_mode("publish")
        self.assertNotIn("samples/publish", [c.args[1] for c in self.http.call_args_list])

    def test_conflicts_do_not_preview(self):
        for change in [dict(profile="test"), dict(device_id="other"), dict(batch_id="samples-other"),
                       dict(warning="本机核验失败"),dict(catalog=[]),dict(candidates=[]),
                       dict(items=[item(sample(digest="9"),False)]),
                       dict(items=[item(sample("dup","hanging-photos"),False)])]:
            with self.subTest(fields=change.keys()),patch.dict(self.live, change):
                with self.assertRaises(ValueError):
                    self.run_mode("preview")
                self.assertEqual(self.http.call_args.args[1], "samples")

    def test_wrong_preview_or_changed_fingerprint(self):
        self.run_mode("preview")
        self.preview["fingerprint"] = "c"*64
        with self.assertRaises(ValueError):
            self.run_mode("preview")
        self.preview["items"][0]["size"] = 500
        with self.assertRaises(ValueError):
            self.run_mode("preview")


if __name__ == "__main__":
    unittest.main()
