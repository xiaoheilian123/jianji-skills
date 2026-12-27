"""Exercise the offline CLI without media decoding, user configuration or services."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_tags


class LocalTagsTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.index = self.root / ".local/镜头.jsonl"
        self.video = self.root / "素材 样例.mp4"
        self.video.write_bytes(b"fixture")
        self.transport = self.enterContext(patch("socket.socket"))
        self.addCleanup(self.transport.assert_not_called)

    def cli(self, *args, ok=True):
        with redirect_stdout(StringIO()) as stream:
            code = local_tags.main(list(map(str, args)))
        data = json.loads(stream.getvalue())
        self.assertEqual(code, 0 if ok else 2, data)
        return data

    def add(self, *args, ok=True):
        return self.cli("add", "--index", self.index, "--file", self.video, *args, ok=ok)

    def search(self, *args):
        return self.cli("search", "--index", self.index, *args)["matches"]

    def test_shipped_dictionary(self):
        data = self.cli("categories")
        self.assertEqual(data["total"], 768)
        self.assertEqual({c["category"]: c["count"] for c in data["categories"]},
                         dict(scene=410, action=317, shot=12, usage=11, emotion=8, camera=7, stage=3))
        for category in ("动作", "action"):
            words = self.cli("list", "--category", category, "--query", "瞪大眼睛")["tags"]
            self.assertIn("睁大眼", [word["name"] for word in words])
            self.assertTrue(all(word["scope"] == "person" for word in words))
        self.cli("list", "--category", "未知类", ok=False)

    def test_alias_range_and_one_person_per_observation(self):
        opts = ["--person", "甲", "--person-tag", "瞪大眼睛", "--person-tag", "喜悦",
                "--tag", "夜景", "--start", "1.5", "--end", "3", "--evidence", "连续三帧"]
        self.assertTrue(self.add(*opts)["added"])
        self.assertFalse(self.add(*opts)["added"])
        self.add("--person", "乙", "--person-tag", "转身", "--tag", "夜景")
        self.assertEqual(self.search("--person", "甲", "--tag", "转身"), [])
        self.assertEqual(self.search("--tag", "转身", "--tag", "喜悦"), [])
        self.assertEqual(self.search("--tag", "睁大眼"), self.search("--tag", "瞪大眼睛"))
        row, = self.search("--person", "甲", "--tag", "睁大眼", "--tag", "夜景")
        self.assertEqual(row["person_tags"], ["睁大眼", "喜悦"])
        self.assertEqual((row["start"], row["end"], row["evidence"]), (1.5, 3, "连续三帧"))
        self.assertEqual((self.index.parent / row["file"]).resolve(), self.video)
        self.assertFalse(Path(row["file"]).is_absolute())
        self.assertEqual(self.video.read_bytes(), b"fixture")

    def test_invalid_scope_time_and_unknown_words_do_not_create_an_index(self):
        for opts in [[], ["--tag", "转身"], ["--person-tag", "回头"],
                     ["--person", "甲", "--person-tag", "教室"], ["--tag", "无此标签"],
                     ["--tag", "教室", "--start", "1"], ["--tag", "教室", "--end", "2"],
                     ["--tag", "教室", "--start", "nan", "--end", "2"],
                     ["--tag", "教室", "--start", "0", "--end", "inf"],
                     ["--tag", "教室", "--start", "2", "--end", "1"]]:
            with self.subTest(opts=opts):
                self.add(*opts, ok=False)
        self.assertFalse(self.index.exists())

    def test_extension_is_explicit_and_cannot_redefine_terms(self):
        extra = self.root / "extra.json"
        word = dict(category="action", name="风吹衣角", aliases=["衣角飘动"], scope="person", definition="衣角被风吹起。")
        for alias in ("教室", "瞪大眼睛"):
            data = dict(version=1, tags=[dict(word, aliases=[alias])])
            extra.write_text(json.dumps(data), encoding="utf-8")
            self.cli("categories", "--extra", extra, ok=False)
        extra.write_text(json.dumps(dict(version=1, tags=[word])), encoding="utf-8")
        self.add("--extra", extra, "--person", "甲", "--person-tag", "衣角飘动")
        self.assertEqual(len(self.search("--extra", extra, "--tag", "风吹衣角")), 1)
        self.assertEqual(self.cli("list", "--query", "风吹衣角")["count"], 0)

    def test_refuse_to_append_to_unrelated_or_damaged_files(self):
        self.add("--tag", "夜景")
        original = self.index.read_bytes()
        for data in (b"", b"{}\n", original[:-1], original + b"broken\n", original + b"{}\n"):
            self.index.write_bytes(data)
            self.add("--tag", "教室", ok=False)
            self.assertEqual(self.index.read_bytes(), data)
        self.index = self.video
        self.add("--tag", "教室", ok=False)
        self.assertEqual(self.video.read_bytes(), b"fixture")

    def test_hard_link_cannot_redirect_writes(self):
        self.add("--tag", "夜景")
        original = self.index.read_bytes()
        os.link(self.index, self.root / "second.jsonl")
        self.add("--tag", "教室", ok=False)
        self.assertEqual(self.index.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
