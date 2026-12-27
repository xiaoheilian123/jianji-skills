"""Managed revisions: actual CLI, temporary projects, no delivery of production media."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_creative
import creative


class Versions(unittest.TestCase):
    setUp = test_creative.CreativeTests.setUp
    write = test_creative.CreativeTests.write
    cli = test_creative.CreativeTests.cli
    check = test_creative.CreativeTests.check

    def save(self, name, value):
        path = self.root / name
        path.write_text(json.dumps(value), "utf8")
        return path

    def init(self, **spec):
        self.book = self.save("board.json", {"fps": 24, "clips": [{"source": x} for x in "abc"]})
        self.spec = self.save("deps.json", dict({"complete": True}, **spec))
        self.start = self.cli("shot-init", self.root, "--plan", self.root / "plan.json",
                              "--timeline", self.root / "timeline.json", "--spec", self.spec,
                              "--storyboard", self.book)["revision"]

    def cur(self):
        return self.cli("shot-status", self.root)

    def choices(self, **fields):
        def item(tag, score):
            return dict(id=tag, approach=tag + "揭幕", source="本镜素材 0–1s",
                        evidence="检查眼位和重拍 " + tag, scores=[score]*6,
                        recipe=dict(clip={"motion": {"scale": score}}))
        data = dict(parent=self.start, shot="S002", part="motion", goal="重拍看清抬眼",
                    anchors=["低头", "抬起", "露眼", "接下镜"], fail="眼线跳动",
                    candidates=[item("A", 6), item("B", 9)])
        data.update(fields)
        return self.save("options.json", data)

    def select(self, path, *args):
        return self.cli("shot-select", self.root, "--choices", path, *args)

    def test_legacy_read_does_not_create_records(self):
        self.assertFalse(self.cur()["managed"])
        self.assertFalse(self.log.parent.exists())

    def test_legacy_approval_does_not_sign_new_managed_choices(self):
        self.assertEqual(self.check(True)["final"]["state"], "current")
        self.init()
        self.select(self.choices())
        self.assertEqual(self.cli("status", self.root)["final"]["state"], "recheck")

    def test_preview_must_show_the_actual_effect(self):
        self.init()
        items = creative.document(self.choices())["candidates"]
        for row in items:
            path = self.save(row["id"] + ".mp4", row)
            row.update(preview=path.name, sha256=creative.digest(path),
                       recipe={"params":{"id":row["id"]}, "window":[36,40]})
        with self.assertRaisesRegex(ValueError,"未覆盖"):
            self.select(self.choices(candidates=items,context=dict(range=[0,32], fps=24,
                        audio="同段混音", neighbors="前后相同")))

    def test_overlap_cannot_assign_the_incoming_transition_to_the_previous_shot(self):
        self.init()
        items = creative.document(self.choices())["candidates"]
        for row in items:
            row["recipe"] = dict(transition=self.cuts[0], params={"preset":row["id"]})
        with self.assertRaisesRegex(ValueError, "入镜"):
            self.select(self.choices(shot="S001",candidates=items, part="transition"))

    def test_missing_preview_proof_is_not_a_visual_pass(self):
        self.init()
        items = creative.document(self.choices())["candidates"]
        for row in items:
            path = self.save(row["id"] + ".mp4", row)
            row.update(preview=path.name, sha256=creative.digest(path))
        with self.assertRaisesRegex(ValueError, "解码"):
            self.select(self.choices(candidates=items, context=dict(range=[0,60], fps=24,
                        audio="同段混音", neighbors="前后相同")))

    def test_history_and_lock_boundaries_survive_new_choices(self):
        self.init()
        selected = self.select(self.choices())
        locked = self.cli("shot-lock", self.root, "--base", selected["revision"], "--shot", "S003")
        history = self.cli("shot-history", self.root, "--shot", "S002")
        self.assertEqual([r["revision"] for r in history["changes"]], [selected["revision"]])
        self.assertEqual(locked["locked_ranges"], [[48,72]])
        self.assertEqual(self.cli("shot-impact", self.root, "--shot","S002", "--part","motion")["locked_ranges"],
                         [[48,72]])

    def test_event_and_timeline_binding(self):
        self.init()
        current = self.cli("shot-export", self.root, "--kind", "plan")
        altered = self.save("map2.json", dict(self.timeline, source="unexpected"))
        with self.assertRaisesRegex(ValueError, "时间线"):
            self.cli("creative-check", "--project", self.root, "--plan",
                     self.save("selected.json", current), "--timeline", altered)

    def test_editor_cannot_replace_incoming_by_editing_other_shot(self):
        self.init()
        items = creative.document(self.choices())["candidates"]
        for row in items:
            row["recipe"] = dict(transition=self.cuts[-1], params={"preset":row["id"]})
        with self.assertRaises(ValueError):
            self.select(self.choices(candidates=items, part="transition"))

    def test_narrow_range_and_rebind_after_actual_change(self):
        mapping = self.root / "map.csv"
        rows = ["帧,镜号,值"] + [f"{n},{1+n//24},0" for n in range(72)]
        self.plan["transitions"][0]["at"] = 24
        self.write()
        mapping.write_text("\n".join(rows), "utf8")
        spec = self.save("graph.json", dict(complete=True,edges=[
            {"from":"S002", "to":"S003", "read":[47,48], "write":[48,53]}]))
        state = self.cli("shot-init", self.root, "--plan", self.root/"plan.json",
                         "--timeline",mapping,"--spec",spec)
        self.start = state["revision"]
        items = creative.document(self.choices())["candidates"]
        for item in items:
            item["recipe"] = dict(params={"variant": item["id"]}, window=[24,31])
        selected = self.select(self.choices(parent=state["revision"], candidates=items))
        self.assertEqual(selected["impact"]["ranges"], [[24,31]])
        updated = self.root/"new.csv"
        bind = ("shot-bind", self.root, "--before", mapping, "--timeline", updated,
                "--base",selected["revision"],"--reason","仅修改开头位移")
        rows[32] = "31,2,2"
        updated.write_text("\n".join(rows), "utf8")
        with self.assertRaisesRegex(ValueError,"范围"):
            self.cli(*bind)
        rows[32], rows[31] = "31,2,0", "30,2,1"
        updated.write_text("\n".join(rows), "utf8")
        bound = self.cli(*bind)
        self.assertEqual(bound["selected"],selected["selected"])
        self.assertNotEqual(bound["revision"],selected["revision"])
        checked = self.cli("creative-check","--project",self.root,"--plan",
            self.save("new.json", self.cli("shot-export",self.root,"--kind","plan")), "--timeline",updated)
        self.assertEqual(checked["shot_revision"],bound["revision"])
        restored = self.cli("shot-restore",self.root,"--base",bound["revision"],
                            "--shot","S002","--part","motion","--from",state["revision"])
        self.assertFalse(restored["selected"])

    def test_default_winner_export_stale_and_restore(self):
        self.init()
        options = self.choices()
        self.assertEqual(self.cli("shot-candidates", self.root, "--choices", options)["winner"], "B")
        self.assertEqual(self.cur()["revision"], self.start)
        selected = self.select(options)
        self.assertEqual(selected["selected"]["S002"]["motion"]["id"], "B")
        board = self.cli("shot-export", self.root, "--kind", "storyboard")
        self.assertEqual(board["clips"][1]["motion"], {"scale": 9})
        with self.assertRaisesRegex(ValueError, "父版"):
            self.select(options)
        restored = self.cli("shot-restore", self.root, "--base", selected["revision"], "--from",
                            self.start, "--shot", "S002", "--part", "motion")
        self.assertNotEqual(restored["revision"], self.start)
        self.assertEqual(self.cli("shot-export", self.root, "--kind", "storyboard"), creative.document(self.book))
        self.assertEqual(self.cli("shot-status", self.root, "--revision", selected["revision"])["selected"],
                         selected["selected"])

    def test_user_mode_waits_and_failed_candidate_excluded(self):
        self.init()
        opt = self.choices(mode="user")
        with self.assertRaisesRegex(ValueError, "用户"):
            self.select(opt)
        self.assertEqual(self.cur()["revision"], self.start)
        items = creative.document(opt)["candidates"]
        items[1]["reject"] = "挡眼"
        path = self.choices(candidates=items)
        with self.assertRaises(ValueError):
            self.select(path, "--pick", "B", "--reason", "指定")
        self.assertEqual(self.select(path, "--pick", "A", "--reason", "用户指定")["selected"]["S002"]["motion"]["id"], "A")

    def test_substantive_difference_and_single_exception(self):
        self.init()
        items = creative.document(self.choices())["candidates"]
        items[1]["approach"] = items[0]["approach"]
        with self.assertRaises(ValueError):
            self.select(self.choices(candidates=items))
        with self.assertRaises(ValueError):
            self.select(self.choices(candidates=items[:1]))
        self.select(self.choices(candidates=items[:1], limitation="仅一个合法机位"))

    def test_lock_rejects_direct_and_downstream_change(self):
        self.init(edges=[dict(**{"from":"S002"}, to="S003", read=[47,48], write=[48,54])])
        for target in ["S003", "S002"]:
            locked = self.cli("shot-lock", self.root, "--shot", target, "--part", "all", "--base", self.start)
            self.start = locked["revision"]
            with self.assertRaisesRegex(ValueError, "锁定"):
                self.select(self.choices())
            self.start = self.cli("shot-lock", self.root, "--shot", target, "--part", "all",
                                  "--base", self.start, "--unlock")["revision"]

    def test_final_requires_current_selection_and_draft_is_inert(self):
        self.init()
        with self.assertRaises(ValueError):
            self.check(True)
        self.inputs["plan"] = self.cli("shot-export", self.root, "--kind", "plan")
        self.write()
        self.craft["plan_sha256"] = creative.digest(self.root / "plan.json")
        self.craft["shot_revision"] = self.start
        self.assertEqual(self.check(True)["final"]["state"], "current")
        opt = self.choices()
        self.assertEqual(self.cli("status", self.root)["final"]["state"], "current")
        self.select(opt)
        self.assertEqual(self.cli("status", self.root)["final"]["state"], "recheck")
        with self.assertRaises(ValueError):
            self.check(True)

    def test_no_path_or_score_or_cross_track_bypass(self):
        self.init()
        with self.assertRaises(ValueError):
            self.cli("shot-status", self.root, "--revision", "../plan")
        for patch in [dict(scores=[9]*5), dict(scores=[11]*6), dict(scores=[True]*6),
                      dict(recipe={"clip":{"source":"elsewhere"}})]:
            items = creative.document(self.choices())["candidates"]
            items[1].update(patch)
            with self.assertRaises(ValueError):
                self.select(self.choices(candidates=items))


if __name__ == "__main__":
    unittest.main()
