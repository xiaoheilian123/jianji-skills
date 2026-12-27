"""Project installation boundaries, using a small fixture and no dependency downloads."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install_project as installer


class ProjectInstallTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name).resolve()
        self.project, self.source = base / "已有 项目", base / "source"
        self.project.mkdir()
        self.runtime = self.project / ".jianji"
        self.entry = self.project / ".agents/skills/jianji/SKILL.md"
        self.template = "integration/jianji/SKILL.md"
        self.text = b"---\nname: jianji\n---\n"
        (self.source / self.template).parent.mkdir(parents=True)
        (self.source / self.template).write_bytes(self.text)
        self.files = {self.template: self.text, "scripts/install.ps1": b"script",
                      "scripts/install.py": b"bootstrap", "README.md": b"tool"}
        self.enterContext(patch.object(installer.package, "ROOT", self.source))
        self.enterContext(patch.object(installer.package, "collect", side_effect=lambda _: self.files.copy()))
        self.run_tool = self.enterContext(patch.object(installer.subprocess, "run"))

    def install(self, skills=".agents/skills"):
        installer.install(self.project, skills, "pwsh", False)

    def test_repeat_keeps_host_and_local_settings(self):
        before = {name: name.encode() for name in
                  ("README.md", "AGENTS.md", ".venv/marker", ".agents/skills/other/SKILL.md", ".gitignore")}
        for name, data in before.items():
            path = self.project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        with patch.dict(os.environ, {"UV_PROJECT_ENVIRONMENT": "host", "VIRTUAL_ENV": "host"}):
            self.install()
        self.assertNotIn("VIRTUAL_ENV", self.run_tool.call_args_list[0].kwargs["env"])
        self.assertNotIn("UV_PROJECT_ENVIRONMENT", self.run_tool.call_args_list[0].kwargs["env"])
        config = self.runtime / "jianji.local.toml"
        self.assertEqual(config.read_bytes(), installer.CONFIG)
        config.write_bytes(b"[paths]\nprojects = '../outputs'\n")
        self.install()
        self.assertEqual(config.read_bytes(), b"[paths]\nprojects = '../outputs'\n")
        self.assertEqual(self.entry.read_bytes(), self.text)
        self.assertEqual((self.runtime / ".gitignore").read_bytes(), b"*\n")
        for name, data in before.items():
            self.assertEqual((self.project / name).read_bytes(), data)

    def test_project_uses_python_for_setup_and_probe(self):
        installer.install(self.project, ".agents/skills", vision=True)
        setup, probe = self.run_tool.call_args_list
        self.assertEqual(setup.args[0], [sys.executable, "-I", "-B", "-X", "utf8",
                                         self.runtime / "scripts/install.py", "--vision"])
        self.assertEqual(setup.kwargs["cwd"], self.runtime)
        self.assertEqual(probe.args[0][0], self.runtime / ".venv/Scripts/python.exe")
        self.assertEqual(probe.kwargs["cwd"], self.project)
        self.assertTrue(setup.kwargs["check"] and probe.kwargs["check"])

    def test_unknown_venv_is_untouched(self):
        self.install()
        (self.runtime / ".venv").mkdir()
        self.run_tool.reset_mock()
        with self.assertRaises(ValueError):
            self.install()
        self.run_tool.assert_not_called()
        self.assertEqual(list((self.runtime / ".venv").iterdir()), [])

    def test_team_checkout_can_restore_runtime(self):
        self.entry.parent.mkdir(parents=True)
        copy = self.text.replace(b"\n", b"\r\n")
        self.entry.write_bytes(copy)
        self.install()
        self.assertEqual(self.entry.read_bytes(), copy)
        self.assertTrue((self.runtime / installer.MARKER).is_file())

    def test_foreign_entry_is_untouched(self):
        self.entry.parent.mkdir(parents=True)
        self.entry.write_bytes(b"unrelated")
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(self.entry.read_bytes(), b"unrelated")
        self.assertFalse(self.runtime.exists())
        self.run_tool.assert_not_called()

    def test_unknown_runtime_is_untouched(self):
        self.runtime.mkdir()
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(list(self.runtime.iterdir()), [])
        self.run_tool.assert_not_called()

    def test_changed_tool_stops_before_running_it(self):
        self.install()
        changed = self.runtime / "scripts/install.ps1"
        changed.write_bytes(b"edited")
        self.run_tool.reset_mock()
        with self.assertRaises(ValueError):
            self.install()
        self.assertEqual(changed.read_bytes(), b"edited")
        self.run_tool.assert_not_called()

    def test_failed_check_then_retry(self):
        self.run_tool.side_effect = [None, subprocess.CalledProcessError(1, "edit")]
        with self.assertRaises(subprocess.CalledProcessError):
            self.install()
        self.assertFalse(self.entry.exists())
        self.run_tool.side_effect = None
        self.install()
        self.assertTrue(self.entry.exists())

    def test_only_known_project_directories(self):
        for value in ("../other", ".agents/skills/../../outside", "/tmp"):
            with self.assertRaises(ValueError):
                self.install(value)
        for path in (self.source, self.source / "integration", self.project.parent.parent.anchor):
            with self.assertRaises(ValueError):
                installer.locations(Path(path), ".agents/skills")
        self.run_tool.assert_not_called()
        self.install(".claude/skills")
        self.assertTrue((self.project / ".claude/skills/jianji/SKILL.md").is_file())
        self.assertFalse(self.entry.exists())


if __name__ == "__main__":
    unittest.main()
