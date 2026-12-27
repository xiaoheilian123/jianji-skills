"""Both production entry points read the same synthetic HTTP receipt without backend imports."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import PROJECT, SKILLS, skill_dir

DIRECTOR = [skill_dir("anime-edit-director") / "scripts/workflow.py", "delivery"]
EXTRACTOR = [skill_dir("source-clip-extractor") / "scripts/delivery.py"]


class DeliveryHandler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        self.server.requests.append((self.command, self.path))

    def do_GET(self):
        status, body = self.server.replies.get(self.path, (404, b'{"detail":"private"}'))
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class BatchDeliveryTest(unittest.TestCase):
    def setUp(self):
        # Run the real subprocess chain against an isolated test configuration.
        self.home = Path(self.enterContext(TemporaryDirectory())).resolve()
        files = list(SKILLS.glob("*.py"))
        for name in ("anime-edit-director", "source-clip-extractor", "anime-asset-library"):
            folder = skill_dir(name)
            files.append(folder / "SKILL.md")
            files.extend((folder / "scripts").glob("*.py"))
        for file in files:
            target = self.home / file.relative_to(PROJECT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
        (self.home / "jianji.local.toml").write_text("[library]\nenabled = true\n", encoding="utf-8")
        self.server = HTTPServer(("127.0.0.1", 0), DeliveryHandler)
        self.addCleanup(self.server.server_close)
        self.server.requests = []
        self.server.replies = {}
        thread = Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def receipt(self, batch, *statuses):
        items = [dict(code=f"A{i:04d}", purpose="主版", status=status,
                      files=[dict(role=role, name="private") for role in ("main", "subtitle", "receipt")])
                 for i, status in enumerate(statuses, 1)]
        report = dict(project_id="synthetic", revision="A", device_id="desk", batch_id=batch,
                      proposed=len(items), items=items, scope="本机验收记录",
                      selected=sum(s not in ("undecided", "skipped") for s in statuses),
                      delivered=sum(s in ("ready", "reused") for s in statuses),
                      primary_counts={s:statuses.count(s) for s in ("undecided", "skipped", "ready", "reused")},
                      tag_counts=dict(pending=0, confirmed=0, rejected=0, conflict=0),
                      project_references=0, duplicate_versions=0, unlisted=0)
        self.server.replies["/v1/deliveries/desk/" + batch] = (200, json.dumps(report).encode())

    def run_entry(self, entry, batch, *flags, expected=0):
        before = self.server.replies.copy()
        self.server.requests.clear()
        script = self.home / entry[0].relative_to(PROJECT)
        p = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", script, *entry[1:], "--device-id", "desk",
                            "--batch-id", batch, "--port", str(self.server.server_port), *flags],
                           capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(p.returncode, expected, p.stderr+p.stdout)
        self.assertNotIn("private", p.stderr+p.stdout)
        self.assertEqual(before, self.server.replies)
        self.assertEqual(self.server.requests, [] if expected == 2 else [("GET", "/v1/deliveries/desk/" + batch)])
        return p.stdout+p.stderr

    def test_shared_summary_and_replay(self):
        statuses = ("skipped", "ready", "reused", "retry")
        self.receipt("cut", *statuses)
        flags = ["--project-id","synthetic","--revision","A","--expect","A0001","A0002","A0003","A0004"]
        summary = self.run_entry(DIRECTOR, "cut", *flags)
        self.assertEqual(summary, self.run_entry(EXTRACTOR, "cut", *flags))
        for text in ("跳过 1", "新发布 1", "复用 1", "A0004 主版 · 可重试", "附件 2", "本机标签"):
            self.assertIn(text, summary)
        self.receipt("cut", *statuses)
        self.assertEqual(summary, self.run_entry(DIRECTOR, "cut", *flags))

    def test_all_skipped_undecided_and_missing_are_distinct(self):
        self.receipt("skip", "skipped")
        self.receipt("pending", "undecided")
        self.assertIn("待决定 1", self.run_entry(EXTRACTOR, "pending"))
        skipped = self.run_entry(DIRECTOR, "skip")
        self.assertIn("跳过 1", skipped)
        self.assertIn("新发布 0", skipped)
        self.assertIn("未找到", self.run_entry(EXTRACTOR, "missing", expected=3))

    def test_missing_item_or_wrong_project_stops_reconciliation(self):
        self.receipt("cut", "skipped")
        self.assertIn("A0002", self.run_entry(DIRECTOR, "cut", "--expect","A0001","A0002",expected=5))
        self.assertIn("项目", self.run_entry(EXTRACTOR, "cut","--project-id","other",expected=5))
        self.assertIn("修订", self.run_entry(DIRECTOR, "cut","--revision","B",expected=5))
        self.run_entry(DIRECTOR, "cut","--apply",expected=2)
        self.run_entry(EXTRACTOR, "cut", "--state", "other", expected=2)

    def test_service_conflict_is_not_retried(self):
        self.server.replies["/v1/deliveries/desk/cut"] = (409, b'{"detail":"private"}')
        self.assertIn("无法核对", self.run_entry(DIRECTOR, "cut", expected=5))


if __name__ == "__main__":
    unittest.main()
