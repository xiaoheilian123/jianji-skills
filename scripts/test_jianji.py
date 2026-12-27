"""Exercise local tool selection and task scoping without external services."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jianji
import jianji_config


class EntryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.bin = self.root / ".venv/Lib/site-packages/portable_ffmpeg/binaries/windows-amd64-fixture"
        self.bin.mkdir(parents=True)
        for tool in ("ffmpeg.exe", "ffprobe.exe"):
            (self.bin / tool).touch()

    def settings(self):
        return jianji_config.load_config(self.root)

    def test_wheel_beats_path_and_config_beats_wheel(self):
        with patch.object(jianji_config, "CONFIG", self.settings()), patch.dict(os.environ, {"PATH": ""}):
            found = jianji_config.describe()["detected"]
            for tool in ("ffmpeg", "ffprobe"):
                self.assertEqual(found[tool], str(self.bin / (tool + ".exe")))
        (self.root / "jianji.local.toml").write_text('[tools]\nffmpeg_dir = "custom"\n')
        (self.root / "custom").mkdir()
        (self.root / "custom/ffmpeg.exe").touch()
        with patch.object(jianji_config, "CONFIG", self.settings()):
            found = jianji_config.describe()["detected"]
            self.assertIsNone(found["ffprobe"])
            self.assertEqual(found["ffmpeg"], str(self.root / "custom/ffmpeg.exe"))

    def test_task_isolation_and_arguments(self):
        initial = os.environ.copy()
        with patch.object(jianji_config, "CONFIG", self.settings()), patch("subprocess.run") as run:
            run.return_value.returncode = 7
            self.assertEqual(jianji.main(["--task", "短 片", "edit", "a.json", "--check"]), 7)
            self.assertEqual(run.call_args.args[0][-3:], ["edit", "a.json", "--check"])
            env = run.call_args.kwargs["env"]
            for k in ("TEMP", "TMP", "TMPDIR"):
                self.assertEqual(Path(env[k]), self.root / "temp/短 片")
            self.assertEqual(env["PATH"].split(os.pathsep)[0], str(self.bin))
            self.assertTrue((self.root / "cache").is_dir())
        self.assertEqual(initial, os.environ.copy())

    def test_unsafe_tasks_and_readonly_env(self):
        with patch.object(jianji_config, "CONFIG", self.settings()), redirect_stdout(io.StringIO()):
            self.assertEqual(jianji.main(["env"]), 0)
            for name in ("..", "a/b", "c:drive", "nul", "a.", "bad "):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    jianji.main(["--task", name, "env"])
        self.assertFalse((self.root / "temp").exists())


if __name__ == "__main__":
    unittest.main()
