"""Check relocation, legacy logs, and media-tool selection without rendering."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import runpy
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
import skill_paths


class PortableWorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.project = self.root / "作品 A"
        self.file = self.project / "成片" / "清单.json"
        self.file.parent.mkdir(parents=True)
        self.file.write_text("{}", encoding="utf-8")
        self.external = self.root / "外部素材.txt"
        self.external.write_text("music", encoding="utf-8")
        self.local = self.workflow()
        (self.root / "pyproject.toml").touch()
        (self.root / "uv.lock").touch()
        self.portable = self.workflow()

    def workflow(self):
        with patch.object(skill_paths, "PROJECT", self.root), patch.object(sys, "path", sys.path.copy()):
            return runpy.run_path(str(HERE / "workflow.py"))

    def cli(self, wf, *args):
        with patch.object(sys, "argv", ["workflow.py", *map(str, args)]), redirect_stdout(StringIO()) as out:
            self.assertEqual(wf["main"](), 0)
        return json.loads(out.getvalue())

    def test_relocation_and_changed_dependency(self):
        self.assertTrue(self.portable["PORTABLE"])
        state = self.cli(self.portable, "record", self.project, "brief", "--output", self.file,
                         "--input", self.external)
        self.assertEqual(state["brief"]["outputs"], ["成片/清单.json"])
        log = self.project / "创作记录" / "流程.jsonl"
        self.assertEqual(json.loads(log.read_text(encoding="utf-8"))["inputs"][0]["path"], str(self.external))
        copy = self.root / "搬迁后的作品"
        shutil.copytree(self.project, copy)
        self.file.write_text("modified original", encoding="utf-8")
        self.assertEqual(self.cli(self.portable, "status", copy)["brief"]["state"], "current")
        self.external.write_text("changed", encoding="utf-8")
        self.assertEqual(self.cli(self.portable, "status", copy)["brief"]["state"], "recheck")

    def test_legacy_absolute_log_can_be_continued(self):
        self.assertFalse(self.local["PORTABLE"])
        state = self.cli(self.local, "record", self.project, "brief", "--output", self.file)
        self.assertEqual(state["brief"]["outputs"], [str(self.file)])
        state = self.cli(self.portable, "record", self.project, "shots", "--after", "brief",
                         "--output", self.file)
        self.assertEqual(state["shots"]["state"], "current")
        self.assertEqual(state["shots"]["outputs"], ["成片/清单.json"])

    def test_rejects_unsafe_paths(self):
        for path in ("../outside", "a/../../outside", "//server/share/file", "name:stream", ""):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.portable["checkpoint_path"](path, self.project)
        with self.assertRaises(ValueError):
            self.local["checkpoint_path"]("plain.txt", self.project)
        with patch.object(Path, "resolve", return_value=self.external), self.assertRaises(ValueError):
            self.portable["checkpoint_path"]("redirected.txt", self.project)

    def test_media_path_precedence(self):
        folder = self.root / ".runtime" / "ffmpeg" / "bin"
        folder.mkdir(parents=True)
        self.assertEqual(self.portable["LOCAL_BIN"], folder)
        with patch("subprocess.run") as run, patch("shutil.which", return_value=None) as which:
            launch = self.portable["launch"]
            launch("edit", ["plan.json"])
            self.assertEqual(run.call_args.args[0][-2:], ["--bin-dir", str(folder)])
            for args in (["--bin-dir=other"], ["--bin-dir", "other"]):
                launch("edit", list(args))
                self.assertEqual(run.call_args.args[0][6:], args)
            which.return_value = "found"
            launch("edit", ["plan.json"])
            self.assertEqual(run.call_args.args[0][-1], "plan.json")


if __name__ == "__main__":
    unittest.main()
