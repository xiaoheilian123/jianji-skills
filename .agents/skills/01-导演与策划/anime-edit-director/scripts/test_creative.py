"""Workflow tests using isolated fixtures. No film is rendered or approved."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import creative
import workflow


class CreativeTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.film = self.root / "film.mp4"
        self.film.write_bytes(b"fixture")
        self.picture = self.root / "compare.png"
        Image.new("RGB", (20, 20)).save(self.picture)
        self.timeline = dict(clips=3, frames=72, fps=24, clip_frames=[[0, 24], [20, 48], [48, 72]])
        section = dict(start=0, end=72, trigger="落鼓", technique="中心套图", change="倒影铺满屏幕",
                       techniques="中心套图与开窗", combinations="双屏转四格", references="双人对战",
                       samples="offline", sample_note="样片服务未连接，参考本地手法")
        self.cuts = [dict(track="main", at=at, technique=name, trigger="敲击声",
                          out="前镜握拳", change="卡在抬手最高点", **{"in": "后镜接住手势"})
                     for at, name in [(20, "前景遮挡"), (48, "动作匹配")]]
        self.plan = dict(fps=24, sections=[section], transitions=self.cuts)
        self.inputs = {"timeline": self.timeline, "plan": self.plan}
        self.write()
        sha = creative.digest(self.film)
        self.tech = dict(ok=True, decoded=True, errors=[], film_sha256=sha, fps=24,
                         decode_check=dict(ok=True, software=dict(frames=72),
                                           checks=dict(gpu=dict(status="match", frames=72, different_frames=0))))
        common = dict(film_sha256=sha, ok=True, playback=True, issues=[], summary="重拍后表情清楚")
        proof = dict(params="重叠四帧", observed="落点上两手对齐", verified=True, comparison="compare.png")
        self.audience = dict(common, reviewer="agent B", role="audience", blind=True)
        self.craft = dict(common, reviewer="agent A", role="craft", all_transitions_checked=True,
                          plan_sha256=creative.digest(self.root / "plan.json"),
                          timeline_sha256=creative.digest(self.root / "timeline.json"),
                          sections=[dict(proof, at=12, technique=section["technique"])],
                          transitions=[dict(proof, track="main", at=t["at"], technique=t["technique"])
                                       for t in self.cuts])
        self.inputs.update(technical=self.tech, craft=self.craft, audience=self.audience)
        self.log = self.root / "创作记录/流程.jsonl"

    def write(self):
        for k, v in self.inputs.items():
            (self.root / f"{k}.json").write_text(json.dumps(v), "utf-8")

    def cli(self, *args):
        with patch.object(sys, "argv", ["workflow.py", *map(str, args)]), redirect_stdout(StringIO()) as out:
            self.assertEqual(workflow.main(), 0)
        return json.loads(out.getvalue())

    def check(self, final=False):
        self.write()
        cmd = ["finalize", self.root, "--film", self.film] if final else ["creative-check"]
        for k in self.inputs if final else ("plan", "timeline"):
            cmd.extend(["--" + k, self.root / f"{k}.json"])
        return self.cli(*cmd)

    def test_overlap_counted_once_and_direct_match_allowed(self):
        self.assertEqual(self.check()["main_transitions"], 2)
        self.assertFalse(self.log.exists())
        self.assertEqual(self.check(True)["final"]["state"], "current")
        self.picture.write_bytes(b"stale")
        self.assertEqual(self.cli("status", self.root)["final"]["state"], "recheck")

    def test_no_final_via_record_or_technical_stage(self):
        self.write()
        self.assertNotIn("final", self.cli("record", self.root, "review", "--output", self.root / "technical.json"))
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            self.cli("record", self.root, "final", "--output", self.film)

    def test_missing_extra_repeated_or_weak_transition(self):
        a, b = self.cuts
        for cuts in ([a], [a, b, b], [a, dict(b, at=49)], [a, dict(b, track="layer")],
                     [a, dict(b, out="")], [a, dict(b, technique="顺切")],
                     [a, dict(b, technique="原片自带运镜")], [a, dict(b, technique="普通叠化")]):
            self.plan["transitions"] = cuts
            with self.subTest(cuts=cuts), self.assertRaises(ValueError):
                self.check()
        self.assertFalse(self.log.exists())

    def test_incomplete_research_and_section_gaps(self):
        part = self.plan["sections"][0]
        for changes in (dict(end=71), dict(start=1), dict(samples=""), dict(references="-"),
                        dict(combinations=""), dict(techniques="待补"), dict(change="")):
            self.plan["sections"] = [dict(part, **changes)]
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.check()

    def test_inner_switch_and_continuous_shot(self):
        self.timeline.update(clips=1, clip_frames=[[0, 72]], layer_frames=[[10, 30]])
        self.plan["transitions"] = []
        with self.assertRaisesRegex(ValueError, "图层"):
            self.check()
        self.plan["layer_review"] = "已核对固定角标"
        with self.assertRaisesRegex(ValueError, "一镜到底"):
            self.check()
        self.plan["continuous"] = "连续同机位，只有角标"
        self.assertEqual(self.check()["transitions"], 0)
        self.plan["transitions"] = [dict(self.cuts[0], track="window")]
        self.assertEqual(self.check()["transitions"], 1)

    def test_matched_sample_needs_watchable_interval(self):
        section = self.plan["sections"][0]
        section.update(samples="matched", points=[])
        with self.assertRaises(ValueError):
            self.check()
        point = dict(url="http://127.0.0.1/#samples/demo/wipe", start_s=.5, end_s=.5, note="前景扫出")
        section["points"].append(point)
        with self.assertRaises(ValueError):
            self.check()
        point["end_s"] = 1
        self.assertEqual(self.check()["sections"], 1)

    def test_missing_picture_does_not_register(self):
        self.craft["sections"][0]["comparison"] = "missing.png"
        with self.assertRaises(FileNotFoundError):
            self.check(True)
        self.assertFalse(self.log.exists())

    def test_csv_same_source_and_gap(self):
        path = self.root / "帧映射.csv"
        path.write_text("帧,镜号,素材\n0,1,A\n1,1,A\n2,2,A\n", "utf-8-sig")
        self.assertEqual(creative.boundaries(path)[:2], (3, [2]))
        path.write_text("帧,镜号\n0,1\n2,2\n", "utf-8")
        with self.assertRaisesRegex(ValueError, "不连续"):
            creative.boundaries(path)

    def test_stale_reports_and_unresolved_issues(self):
        for obj, k, value in [(self.tech, "ok", False), (self.tech, "film_sha256", "old"),
                              (self.tech["decode_check"]["software"], "frames", 71),
                              (self.craft, "plan_sha256", "old"), (self.craft, "timeline_sha256", "old"),
                              (self.craft, "all_transitions_checked", False),
                              (self.craft, "reviewer", "AGENT B"), (self.audience, "blind", False),
                              (self.audience, "film_sha256", "old"), (self.audience, "playback", False),
                              (self.craft, "issues", [dict(at=30, resolved=False)]),
                              (self.audience, "issues", [dict(at=10, resolved=True, problem="漂移", fix="对齐")])]:
            with self.subTest(field=k, value=value), patch.dict(obj, {k: value}), self.assertRaises(ValueError):
                self.check(True)
        self.assertFalse(self.log.exists())

    def test_missing_or_unverified_actual_effect(self):
        a, b = self.craft["transitions"]
        for proofs in ([a], [a, a], [a, dict(b, verified=False)], [a, dict(b, technique="简单推拉")],
                       [a, dict(b, comparison="../image.png")], [a, dict(b, params="")],
                       [a, dict(b, observed="")], [a, dict(b, technique="前景遮挡")]):
            self.craft["transitions"] = proofs
            with self.subTest(proofs=proofs), self.assertRaises(ValueError):
                self.check(True)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
