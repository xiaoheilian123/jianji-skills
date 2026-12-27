"""Test the uv bootstrap boundary without installing packages or touching media."""
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        for name in install.install_project.package.CONFIG:
            (self.root / name).touch()
        self.python = self.root / ".venv/Scripts/python.exe"
        self.uv = str(self.root / "uv.exe")
        self.enterContext(patch.object(install.shutil, "which", return_value=self.uv))
        self.run = self.enterContext(patch.object(install.subprocess, "run"))
        self.enterContext(redirect_stdout(StringIO()))

    def make_environment(self, version="3.12.0"):
        self.python.parent.mkdir(parents=True)
        (self.root / ".venv/pyvenv.cfg").write_text("version_info = " + version + "\n", encoding="utf-8")
        self.python.touch()

    def test_sync_is_isolated_and_runs_check_before_trial(self):
        def first_install(command, **options):
            if command[1] == "sync":
                self.assertFalse(self.python.exists())
                self.make_environment()

        self.run.side_effect = first_install
        host = {"VIRTUAL_ENV": "host", "UV_PROJECT_ENVIRONMENT": "other", "UV_WORKING_DIR": "host",
                "UV_PROJECT": "project", "PROCESSOR_ARCHITECTURE": ""}
        with patch.dict(os.environ, host):
            install.prepare(self.root, vision=True)
            for key, value in host.items():
                self.assertEqual(os.environ[key], value)
        sync, check, trial = self.run.call_args_list
        self.assertEqual(sync.args[0][:4], [self.uv, "sync", "--project", self.root])
        self.assertEqual(sync.args[0][-4:], ["--python", "3.12", "--extra", "vision"])
        for flag in ("--managed-python", "--locked", "--inexact", "--no-config"):
            self.assertIn(flag, sync.args[0])
        for call in (sync, check, trial):
            self.assertTrue(call.kwargs["check"])
            self.assertEqual(call.kwargs["cwd"], self.root)
            env = call.kwargs["env"]
            self.assertEqual(env["UV_PROJECT_ENVIRONMENT"], str(self.root / ".venv"))
            self.assertEqual(env["PROCESSOR_ARCHITECTURE"], "AMD64")
            for key in ("VIRTUAL_ENV", "UV_PROJECT", "UV_WORKING_DIR"):
                self.assertNotIn(key, env)
        self.assertEqual(check.args[0], [self.python, *install.PYTHON_FLAGS, self.root / "scripts/install.py",
                                         "--after-sync", "--vision"])
        self.assertEqual(trial.args[0], [self.python, *install.PYTHON_FLAGS, self.root / "scripts/smoke_test.py"])

    def test_check_does_not_sync_or_run_trial(self):
        with self.assertRaises(ValueError):
            install.prepare(self.root, check_only=True)
        self.run.assert_not_called()
        self.assertFalse(self.python.parent.exists())
        self.make_environment()
        install.prepare(self.root, check_only=True)
        self.assertEqual(self.run.call_count, 1)
        self.assertEqual(self.run.call_args.args[0], [self.python, *install.PYTHON_FLAGS,
                                                    self.root / "scripts/install.py", "--check"])
        self.run.reset_mock()
        with patch.object(sys, "executable", str(self.python)), patch.object(install, "check") as check:
            install.prepare(self.root, check_only=True)
            check.assert_called_once_with(self.root, False)
        self.run.assert_called_once_with([self.uv, "--version"], check=True)

    def test_repeat_uses_verified_existing_interpreter(self):
        self.make_environment()
        install.prepare(self.root)
        command = self.run.call_args_list[0].args[0]
        self.assertEqual(command[-2:], ["--python", self.python])
        self.assertIn("--inexact", command)
        self.assertNotIn("--managed-python", command)

    def test_unknown_environment_is_never_replaced(self):
        self.make_environment("3.11")
        with self.assertRaises(ValueError):
            install.prepare(self.root)
        self.run.assert_not_called()

    def test_failed_check_does_not_start_trial(self):
        self.make_environment()
        self.run.side_effect = [None, subprocess.CalledProcessError(1, "check")]
        with self.assertRaises(subprocess.CalledProcessError):
            install.prepare(self.root)
        self.assertEqual(self.run.call_count, 2)
        self.assertNotIn("--extra", self.run.call_args_list[0].args[0])

    def test_media_requires_both_tools_and_codecs(self):
        with self.assertRaises(ValueError):
            install.check_media({"ffmpeg": "ff", "ffprobe": None})
        media = {"ffmpeg": "ff", "ffprobe": "fp"}
        for listing in (b"libx264", b"aac"):
            with patch.object(subprocess, "check_output", side_effect=[b"probe", listing]):
                with self.assertRaises(ValueError):
                    install.check_media(media)
        self.run.assert_not_called()
        with patch.object(subprocess, "check_output", side_effect=[b"probe", b"aac libx264 qtrle"]):
            install.check_media(media)
        self.assertEqual(self.run.call_args.args[0][-7:], ["-c:v", "libx264", "-c:a", "aac", "-f", "null", "-"])
        self.assertTrue(self.run.call_args.kwargs["check"])


if __name__ == "__main__":
    unittest.main()
