"""Exercise the real still-archive CLI, including refusal and no-overwrite cases."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

SAVE = Path(__file__).with_name("save_image.py")


class SaveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.rgb = self.base / "干净底图.png"
        self.rgba = self.base / "前景.png"
        Image.new("RGB", (12, 8), "white").save(self.rgb)
        image = Image.new("RGBA", (12, 8))
        image.paste((8, 12, 16, 128), (2, 3, 10, 6))
        image.save(self.rgba)
        self.folder = self.base / "工作区" / "生图" / "桥头"
        self.prompt = "保留桥头，背景透明。\n保留边缘。"

    def run_cli(self, *args, name="桥头", prompt=None, success=True):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(SAVE), self.base, name,
               *args, "--prompt", self.prompt if prompt is None else prompt]
        result = subprocess.run(cmd, capture_output=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0 if success else 2, result.stderr)
        if success:
            return json.loads(result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        return result.stderr

    def test_version_references_and_original_bytes(self):
        first = self.run_cli(self.rgb, "--opaque")
        original = Path(first["output"])
        self.assertEqual(original, self.folder / "v001" / "image.png")
        second = self.run_cli(self.rgba, "--transparent", "--size", "12", "8",
                              "--reference", original, "--reference", self.rgba)
        self.assertEqual(original.read_bytes(), self.rgb.read_bytes())
        self.assertEqual(Path(second["output"]), self.folder / "v002" / "image.png")
        self.assertEqual(Path(second["output"]).read_bytes(), self.rgba.read_bytes())
        meta = json.loads(Path(second["record"]).read_text(encoding="utf-8"))
        self.assertEqual(meta["prompt"], self.prompt)
        self.assertEqual(meta["sha256"], hashlib.sha256(self.rgba.read_bytes()).hexdigest())
        self.assertEqual(meta["alpha_range"], [0, 128])
        self.assertEqual(meta["bbox"], [2, 3, 10, 6])
        self.assertEqual([item["source"] for item in meta["references"]],
                         [original.relative_to(self.base).as_posix(), "前景.png"])
        self.assertEqual(meta["references"][0]["sha256"], hashlib.sha256(self.rgb.read_bytes()).hexdigest())

    def test_refuse_wrong_alpha_size_and_invalid_input_before_writing(self):
        blank = self.base / "空.png"
        Image.new("RGBA", (12, 8)).save(blank)
        bad = self.base / "损坏.png"
        bad.write_bytes(b"invalid")
        for args in [(self.rgb, "--transparent"), (self.rgba, "--opaque"),
                     (blank, "--transparent"), (self.rgb, "--size", "8", "12"),
                     (bad,), (self.rgb, "--reference", bad)]:
            with self.subTest(args=args):
                self.run_cli(*args, success=False)
        self.run_cli(self.rgb, prompt="  ", success=False)
        self.assertFalse((self.base / "工作区").exists())

    def test_refuse_animated_and_check_layer_format(self):
        animated = self.base / "动图.png"
        Image.new("RGB", (12, 8)).save(animated, save_all=True,
                                      append_images=[Image.new("RGB", (12, 8), "white")])
        jpeg = self.base / "底图.jpg"
        Image.new("RGB", (12, 8)).save(jpeg)
        self.run_cli(animated, success=False)
        self.run_cli(jpeg, "--size", "12", "8", success=False)
        self.assertEqual(Path(self.run_cli(jpeg)["output"]).read_bytes(), jpeg.read_bytes())

    def test_refuse_paths_and_preserve_partial_versions(self):
        for name in ["..", ".", "../外部", "子/层", "子\\层", "盘:文件", "尾点."]:
            with self.subTest(name=name):
                self.run_cli(self.rgb, name=name, success=False)
        self.assertFalse((self.base / "工作区").exists())
        partial = self.folder / "v007"
        partial.mkdir(parents=True)
        self.assertEqual(Path(self.run_cli(self.rgb)["output"]).parent.name, "v008")
        self.assertEqual(list(partial.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
