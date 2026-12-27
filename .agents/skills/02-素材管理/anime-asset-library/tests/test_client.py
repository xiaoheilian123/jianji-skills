"""No running services, user state or external packages needed."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
import sys
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import assetctl
import client
import post_ai


class ClientTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(client.CONFIG["library"], enabled=True,
                                     local_port=17865, test_port=17866, live_port=17868))
        self.enterContext(patch.dict(client.CONFIG["paths"], projects=client.PROJECT / "项目"))

    def test_disabled_library_never_opens_transport_even_with_explicit_port(self):
        with patch.dict(client.CONFIG["library"], enabled=False), \
             patch.object(client.http.client, "HTTPConnection") as transport, \
             redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            self.assertEqual(assetctl.main(["doctor", "--local", "--port", "18700"]), 5)
            self.assertIn("帧库未启用", json.loads(out.getvalue())["error"])
            self.assertEqual(post_ai.main(["status"]), 1)
            self.assertIn("帧库未启用", err.getvalue())
            with self.assertRaises(client.LibraryDisabled):
                client.request(18701, "samples")
            transport.assert_not_called()

    def test_configured_roots_and_ports(self):
        projects = client.PROJECT / "data/works"
        assets = client.PROJECT / "data/clips"
        with patch.dict(client.CONFIG["library"], local_port=18001, test_port=18002, live_port=18003), \
             patch.dict(client.CONFIG["paths"], projects=projects, assets=assets), \
             patch.object(assetctl, "request", return_value={}) as http:
            for opts, port in [([], 18001), (["--profile", "test"], 18002),
                               (["--profile", "live"], 18003), (["--port", "18004"], 18004)]:
                assetctl.invoke(assetctl.parser().parse_args(["doctor", *opts]))
                self.assertEqual(http.call_args.args[0], port)
            for name in (projects / "demo", Path("data/works/demo"), Path("demo")):
                self.assertEqual(assetctl.project_parts(name), ["demo"])
            with self.assertRaises(ValueError):
                assetctl.project_parts(projects.parent / "outside")
            for name in (assets, assets.parent, assets / "file"):
                with self.assertRaisesRegex(ValueError, "素材目录"):
                    client.output_path(name)

    def test_tags_follows_live_head_and_refreshes_by_revision(self):
        with patch.object(assetctl, "request") as tags, \
             patch.object(client, "request", return_value={"saved_at": "verified"}) as sync:
            # Publishing and rolling back both increment the head revision.
            for flags, port, target, rev in [([], 17868, "v2", 2),
                                             (["--port", "18701"], 18701, "v3", 3),
                                             (["--with-profiles"], 17868, "v2", 4)]:
                tags.return_value = dict(scope="live", release_id=target, head_revision=rev,
                                         tags={"item": {"name": "天空"}})
                self.assertEqual(assetctl.invoke(assetctl.parser().parse_args(["tags", *flags])),
                                 tags.return_value)
                tags.assert_called_with(port, "editor/tags", {"with_profiles": True})
                sync.assert_called_with(port, "shared/taxonomy/cache",
                                        {"target": target, "expected_revision": rev})
            self.assertEqual(tags.call_count, 3)
            self.assertEqual(sync.call_count, 3)

    def test_tags_never_falls_back_on_missing_service_wrong_scope_or_conflict(self):
        active = dict(scope="live", release_id="v2", head_revision=2, tags={"a": {}})
        with patch.object(client, "request", side_effect=client.ServiceError(409, "版本变化")) as sync:
            for reply in (ConnectionRefusedError(), dict(active, scope="local"),
                          dict(active, head_revision=None), dict(active, tags={}), active):
                with self.subTest(reply=reply), patch.object(assetctl, "request", side_effect=[reply]) as http, \
                     redirect_stdout(StringIO()) as output:
                    self.assertEqual(assetctl.main(["tags"]), 5)
                    http.assert_called_once_with(17868, "editor/tags", {"with_profiles": True})
                    self.assertIn("error", json.loads(output.getvalue()))
            sync.assert_called_once_with(17868, "shared/taxonomy/cache",
                                         {"target": "v2", "expected_revision": 2})

    def test_tagging_commands_use_live_by_default(self):
        with TemporaryDirectory() as tmp, patch.object(assetctl, "capture") as capture, \
             patch.object(assetctl, "request", return_value={}) as http:
            args = ["--code", "A0001"]
            assetctl.invoke(assetctl.parser().parse_args(["evidence", *args, "--output", tmp]))
            self.assertEqual(capture.call_args.args[:2], (17868, "pre"))
            self.assertIs(capture.call_args.args[2]["with_profiles"], True)
            answer = Path(tmp) / "answer.json"
            answer.write_text("{}", encoding="utf-8")
            assetctl.invoke(assetctl.parser().parse_args(
                ["suggest", *args, "--capture-id", "a"*32, "--response", str(answer)]))
            self.assertEqual(http.call_args.args[:2], (17868, "editor/suggest"))
            self.assertIs(http.call_args.args[2]["with_profiles"], True)
            self.assertFalse(http.call_args.args[2]["submit"])

    def test_post_capture_synchronizes_the_actual_revision(self):
        task = dict(release_id="v4", taxonomy_revision=7)
        with patch.object(post_ai, "request", return_value=task), \
             patch.object(client, "request", return_value={"saved_at":"now"}) as sync, \
             redirect_stdout(StringIO()):
            self.assertEqual(post_ai.main(["capture", "--code", "A0001"]), 0)
            sync.assert_called_once_with(17868, "shared/taxonomy/cache",
                                         {"target":"v4", "expected_revision":7})

    def test_cache_failure_does_not_publish_capture(self):
        result = dict(capture_id="a"*32, release_id="v3", head_revision=3,
                      evidence=dict(frames=[dict(frame_index=1, path="frame-000001.png")]))
        with TemporaryDirectory() as tmp, patch.object(client, "_receive"), \
             patch.object(client, "request", side_effect=[result, {}]) as http:
            target = Path(tmp).resolve() / "evidence"
            with self.assertRaises(client.ServiceError):
                client.capture(17868, "pre", dict(with_profiles=True), target)
            http.assert_called_with(17868, "shared/taxonomy/cache",
                                    {"target": "v3", "expected_revision": 3})
            self.assertFalse(target.exists())

    def test_scopes_and_selectors(self):
        with patch.object(assetctl, "request", return_value={}) as http:
            for options, port in [([], 17865), (["--profile", "live"], 17868), (["--profile", "test"], 17866)]:
                assetctl.invoke(assetctl.parser().parse_args(["search", "--person", "艾拉", "--action", "转身", *options]))
                actual, route, data = http.call_args.args
                self.assertEqual((actual, route), (port, "editor/search"))
                self.assertEqual((data["person"], data["action"]), ("艾拉", ["转身"]))
                self.assertFalse({"root","state","port","cmd"} & data.keys())
            assetctl.invoke(assetctl.parser().parse_args(
                ["delivery", "--device-id", "电脑", "--batch-id", "a b", "--port", "17868"]))
            http.assert_called_with(17868, "deliveries/%E7%94%B5%E8%84%91/a%20b")

    def test_draft_does_not_confirm(self):
        args = ["intake","--device-id","d","--batch-id","b","--project-id","p","--revision","1","--code","A0001"]
        with patch.object(assetctl,"request",return_value={}) as http:
            for flag in ("--propose", "--dry-run"):
                assetctl.invoke(assetctl.parser().parse_args(args + [flag]))
                data = http.call_args.args[2]
                self.assertEqual(data["propose"],flag == "--propose")
                self.assertNotIn("accepted",data)

    def test_transport_failure_does_not_retry_or_downgrade(self):
        with patch.object(assetctl,"request",side_effect=ConnectionRefusedError) as http, \
             patch("subprocess.run") as local, redirect_stdout(StringIO()):
            self.assertEqual(assetctl.main(["search","--profile","live"]),5)
            http.assert_called_once()
            local.assert_not_called()

    def test_download_verified_then_exclusively_published(self):
        with TemporaryDirectory() as d, patch.object(client,"response") as transport:
            target = Path(d).resolve() / "new.mp4"
            version = str(uuid4())
            content = b"original"
            digest = sha256(content).hexdigest()
            metadata = {"Content-Length":str(len(content)), "X-Content-SHA256":digest, "X-Version-Id":version}
            for key,bad in (("Content-Length","1234"),("X-Content-SHA256","0"*64),("X-Version-Id",str(uuid4())),(None,None)):
                stream = BytesIO(content)
                stream.getheader = (metadata | {key:bad}).get
                transport.return_value.__enter__.return_value = stream
                if key:
                    with self.assertRaises(ValueError):
                        client.download(17868, version,target,profile="live")
                    self.assertEqual(list(Path(d).iterdir()), [])
                else:
                    self.assertEqual(client.download(17868,version,target,profile="live")["sha256"],digest)
                    with self.assertRaises(FileExistsError):
                        client.download(17868,version,target,profile="live")
                    self.assertEqual(target.read_bytes(),content)

    def test_protected_target_never_requests_data(self):
        target = Path(assetctl.__file__).resolve().parents[5] / "素材" / "forbidden.mp4"
        with patch.object(client,"response") as transport:
            with self.assertRaises(ValueError):
                client.download(17868,str(uuid4()),target,profile="live")
            transport.assert_not_called()

    def test_only_http_no_machine_overrides(self):
        self.assertFalse(hasattr(client, "local_tool"))
        with redirect_stderr(StringIO()), patch("subprocess.run") as spawn, patch.object(assetctl,"request") as http:
            for flags in (["doctor","--root","x"], ["delivery","--batch-id","b","--device-id","d","--state","x"],
                          ["probe","--code","A0001","--ffprobe","program"]):
                with self.assertRaises(SystemExit) as error:
                    assetctl.main(flags)
                self.assertEqual(error.exception.code, 2)
            spawn.assert_not_called()
            http.assert_not_called()

    def test_document_transport_and_scopes(self):
        with TemporaryDirectory() as folder, patch.object(assetctl,"request",return_value={}) as http:
            file = Path(folder) / "sample.json"
            file.write_text('{"val": 3}',encoding="utf8")
            for cmd, route, port, args in [
                ("enqueue","queue/enqueue",17865,["--manifest",file,"--dry-run"]),
                ("recheck","queue/recheck",17865,[]),
                ("submit","labels/submit",17865,["--code","A0001","--candidate",file]),
                ("correct","labels/correct",17865,["--code","A0001","--event","e","--revision","1","--candidate",file]),
                ("review","labels/review",17865,["--event","e","--revision","1","--decision","reject"]),
                ("project-refs","project-refs",17868,["--profile","live","--lock",file,"--project-id","p"]),
                ("diff-taxonomy","diff-taxonomy",17865,["--old",file,"--new",file]),
                ("sync","pilot/sync",17866,["--profile","test","--device-id","d","--batch-id","b"]),
                ("reconcile","pilot/reconcile",17866,["--profile","test"]),
                ("suggest","suggest",17868,["--code","A0001","--capture-id","c","--response",file,"--with-profiles"])]:
                with self.subTest(cmd=cmd):
                    assetctl.invoke(assetctl.parser().parse_args([cmd,*map(str,args)]))
                    actual, path, payload = http.call_args.args
                    self.assertEqual((actual,path), (port,"editor/"+route))
                    self.assertNotIn("sample.json",json.dumps(payload))
                    self.assertFalse(payload.get("apply") or payload.get("submit"))
                    for key in ("manifest","candidate","response","lock","old","new"):
                        if key in payload:
                            self.assertEqual(payload[key], {"val":3})

    def test_lock_is_relative_and_restore_is_exclusive(self):
        raw = b"source"
        doc = dict(files=[dict(path="dir/file.mp4",size=len(raw),sha256=sha256(raw).hexdigest())])
        with TemporaryDirectory() as tmp, patch.object(assetctl,"request",return_value=doc) as http:
            reply = assetctl.invoke(assetctl.parser().parse_args(
                ["lock","--project",str(client.PROJECT / "项目/作品/镜头"),"--revision","r1"]))
            http.assert_called_once_with(17865,"editor/lock",dict(project=["作品","镜头"],revision="r1"))
            self.assertEqual(reply,doc)
            for p in ("../file","look/../../file","C:/file","a\\file","/file","a:stream","CON"):
                with self.assertRaises(ValueError):
                    client.restore(17865, {"files":[{"path":p}]},Path(tmp)/"new",True)
            target = Path(tmp)/"new"
            target.mkdir()
            with patch.object(client,"request",return_value=dict(count=1,restore_id="1"*32)), \
                 patch.object(client,"response") as stream:
                data = BytesIO(raw)
                data.getheader = {"Content-Length":str(len(raw)),"X-Content-SHA256":sha256(raw).hexdigest()}.get
                stream.return_value.__enter__.return_value = data
                self.assertEqual(client.restore(17865,doc,target,True)["restored"],1)
                self.assertEqual((target/"素材/dir/file.mp4").read_bytes(),raw)
                paths = json.loads((target/"paths.json").read_text(encoding="utf8"))
                self.assertEqual(Path(paths["dir/file.mp4"]),target/"素材/dir/file.mp4")
                with self.assertRaises(FileExistsError):
                    client.restore(17865,doc,target,True)

    def test_corrupt_frame_cannot_publish_evidence(self):
        task = dict(capture_id="0"*32, evidence=dict(frames=[
            dict(frame_index=8,path="frame-000008.png",size=3,sha256="0"*64)]))
        with TemporaryDirectory() as tmp, patch.object(client,"request",return_value=task), \
             patch.object(client,"response") as transport:
            data = BytesIO(b"bad")
            data.getheader = {"Content-Length":"3","X-Content-SHA256":"0"*64}.get
            transport.return_value.__enter__.return_value = data
            for phase in ("pre", "post"):
                with self.assertRaises(ValueError):
                    client.capture(17868,phase,{},Path(tmp)/phase)
                self.assertFalse((Path(tmp)/phase).exists())
                transport.assert_called_with(17868, f"editor/evidence/{phase}/{'0'*32}/8")


if __name__ == "__main__":
    unittest.main()
