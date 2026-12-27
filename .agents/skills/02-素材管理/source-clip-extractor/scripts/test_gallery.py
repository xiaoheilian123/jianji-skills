"""Exercise publication with temporary clips and CSVs, without touching the real library."""
import base64
import csv
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gallery

FF = gallery.LOCAL_BIN / "ffmpeg.exe" if gallery.LOCAL_BIN.is_dir() else shutil.which("ffmpeg")


def write_rows(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


class GalleryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.catalog = self.root / gallery.CATALOG
        self.batch = self.root / "本批.csv"
        self.page = self.root / gallery.PAGE
        self.first, self.second = self.clip("A0001", "作品甲"), self.clip("A0002", "作品乙")
        write_rows(self.root / gallery.INDEX, [self.second, self.first])
        write_rows(self.catalog, [self.first])
        write_rows(self.batch, [self.second])

    def clip(self, ident, title):
        video = self.root / f"{ident} #片段.mp4"
        receipt = self.root / f"{ident}.json"
        subprocess.run([FF, "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-s", "64x36",
                        "-pix_fmt", "rgb24", "-r", "2", "-i", "pipe:0", "-c:v", "mpeg4", video],
                       input=b"\xff\x00\x00" * (64*36) + b"\x00\xff\x00" * (64*36), check=True)
        receipt.write_text(json.dumps(dict(file=str(video), source=str(video), start=0, end=1)), encoding="utf-8")
        return dict(编号=ident, 作品=title, 集数="E01", 角色='甲<&"', 动作="转身|挥手", 同镜角色="", 同镜动作="",
                    显示PTS="1", 时间基="1/2", 原片路径=str(video), 原片入秒="0", 原片出秒不含="1", 落点秒="0.5",
                    片内帧号从0起="1", 帧数="2", 时长秒="1", 片内落点秒="0.5", 视频=video.name, 素材索引=receipt.name,
                    编码="MPEG-4", 分辨率="64×36", 帧率="2", 动作过程与方向=ident, 净尾版="", 外挂字幕="")

    def test_merge_recut_and_rerun(self):
        self.assertEqual(gallery.publish(self.root, FF)["total"], 1)
        result = gallery.publish(self.root, FF, self.batch, ["A0002"])
        self.assertEqual((result["total"], result["thumbnails"]), (2, 1))
        text = self.page.read_text(encoding="utf-8")
        self.assertIn("2 部作品 · 2 段", text)
        self.assertIn("A0002%20%23", text)
        self.assertIn("甲&lt;&amp;&quot;", text)
        self.assertLess(text.index('id="A0001"'), text.index('id="A0002"'))
        img = re.findall(r'base64,([^"]+)', text)[1]
        pixel = Image.open(io.BytesIO(base64.b64decode(img))).getpixel((10, 10))
        self.assertGreater(pixel[1], 245)
        self.assertEqual(gallery.publish(self.root, FF)["thumbnails"], 0)
        self.assertEqual(self.page.read_text(encoding="utf-8"), text)
        write_rows(self.batch, [dict(self.second, **{"片内帧号从0起":"0", "片内落点秒":"0"})])
        self.assertEqual(gallery.publish(self.root, FF, self.batch)["total"], 2)
        self.assertEqual(self.page.read_text(encoding="utf-8").count(img), 1)

    def test_invalid_batch_leaves_both_files_unchanged(self):
        gallery.publish(self.root, FF)
        before = self.catalog.read_bytes(), self.page.read_bytes()
        for changes in ({"视频":"../外部.mp4"}, {"外挂字幕":"不存在.srt"}, {"片内帧号从0起":"3"},
                        {"作品":"错误"}, {"帧数":"5", "片内帧号从0起":"4"}):
            with self.subTest(changes=changes):
                write_rows(self.batch, [dict(self.second, **changes)])
                with self.assertRaises(ValueError):
                    gallery.publish(self.root, FF, self.batch)
        write_rows(self.batch, [self.second, self.second])
        with self.assertRaises(ValueError):
            gallery.publish(self.root, FF, self.batch)
        with self.assertRaises(ValueError):
            gallery.publish(self.root, FF, expect=["A0002"])
        self.assertEqual(before, (self.catalog.read_bytes(), self.page.read_bytes()))

    def test_page_write_failure_rolls_back_catalog(self):
        gallery.publish(self.root, FF)
        before = self.catalog.read_bytes(), self.page.read_bytes()
        replace = gallery.replace
        def guarded(path, data):
            if path == self.page:
                raise PermissionError(path)
            replace(path, data)
        with patch.object(gallery, "replace", guarded), self.assertRaises(PermissionError):
            gallery.publish(self.root, FF, self.batch)
        self.assertEqual(before, (self.catalog.read_bytes(), self.page.read_bytes()))


if __name__ == "__main__":
    unittest.main()
