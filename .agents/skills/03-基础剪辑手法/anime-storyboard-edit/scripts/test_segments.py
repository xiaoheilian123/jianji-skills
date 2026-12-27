"""Composition, source time, and edit round trips on synthetic media."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import segments as s
import side_memory

FF = [shutil.which("ffmpeg") or str(s.flash.workflow.LOCAL_BIN / "ffmpeg.exe"),
      "-nostdin", "-v", "error", "-xerror", "-n"]
BAND = {"keyframes": [{"time":0, "angle":0, "width":.2},
                      {"time":.3, "angle":-90, "width":.4},
                      {"time":.5, "angle":-180, "width":1}]}
FLASH = dict(id="窗", kind="flash", images=["red.png", "blue.png"], frames=12, band=BAND)
MEMORY = dict(id="往事", kind="memory", images=["blue.png", "red.png"], frames=12)


class Timing(unittest.TestCase):
    def test_side_memory_crops_and_overlap(self):
        shots = [dict(source="a.mkv", start=.5, motion={"keyframes":[
                     {"time":0,"scale":1.05}, {"time":.2,"x":.05}]}),
                 dict(source="b.mkv", first=21), dict(source="c.mkv", first=51, dissolve=4)]
        fps = 30000/1001
        for side, direction, shift in (("left","right",-.3), ("right","left",.2)):
            data = dict(side=side, boundary=.4, feather=.07, shots=shots, dissolve=6)
            a,b,c = side_memory.build(data, 80, fps, 320, 180)
            self.assertEqual(a["mask"], dict(type="linear",direction=direction,center=[.4,.5],feather=.07))
            self.assertEqual(b["mask"], c["mask"])
            self.assertAlmostEqual(a["motion"]["keyframes"][1]["x"], shift+.05)
            self.assertEqual(shots[0]["motion"]["keyframes"][1]["x"], .05)
            self.assertAlmostEqual(a["end"], .5+27/fps)
            self.assertAlmostEqual(b["at"], 21/fps)
            self.assertAlmostEqual(b["end"], 34/fps)
            self.assertAlmostEqual(c["end"], 29/fps)
            self.assertTrue(a["dissolve_next"] and b["dissolve_next"])
            self.assertNotIn("dissolve_next", c)

    def test_invalid_side_memory(self):
        a,b = dict(source="a.mkv"), dict(source="b.mkv")
        data = dict(shots=[a,b])
        for change in (dict(shots=[a]), dict(side="up"), dict(dissolve=1),
                       dict(boundary=0), dict(boundary=1), dict(feather=-.2),
                       dict(shots=[dict(a,first=1),b]), dict(shots=[dict(a,dissolve=2),b]),
                       dict(shots=[a,dict(b,first=False)]), dict(shots=[a,dict(b,first=39)]),
                       dict(shots=[a,dict(b,first=10),dict(a,first=13)])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                side_memory.build(dict(data, **change), 40, 20, 160, 96)

    def test_moves_relative_not_locked(self):
        a = dict(FLASH, at=3)
        b = dict(MEMORY, after="窗", offset=-4)
        c = dict(FLASH, id="同起", **{"with":"窗"}, offset=1)
        d = dict(MEMORY, id="副歌", at=40)
        self.assertEqual(s.layout([a,b,c,d], 60),
                         {"窗":[3,15],"往事":[11,23],"同起":[4,16],"副歌":[40,52]})
        a["frames"] = 14
        self.assertEqual(s.layout([a,b,c,d], 60),
                         {"窗":[3,17],"往事":[13,25],"同起":[4,16],"副歌":[40,52]})
        self.assertEqual(s.layout([a, MEMORY], 60)["往事"], [17,29])

    def test_invalid_boundaries(self):
        for items in ([], [FLASH, FLASH], [dict(FLASH, at=50)], [dict(FLASH, after="缺")],
                      [dict(FLASH, offset=-1)], [dict(FLASH, at=1, offset=0)],
                      [dict(FLASH, frames=True)], [dict(FLASH, at=1, after="窗")]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                s.layout(items, 60)
        for seg in (dict(MEMORY, frames=4), dict(MEMORY, images=["a"]),
                    dict(MEMORY, cuts=[0,5,5,12]), dict(MEMORY, cuts=[0,4,7,10]),
                    dict(FLASH, cuts=[1,4,12]), dict(FLASH, typo=1)):
            with self.subTest(seg=seg), self.assertRaises(ValueError):
                list(s.sequence(seg, 20))

    def test_curve_across_overlapping_layers(self):
        for fps in (24, 30, 60):
            seg = dict(MEMORY, frames=fps, band=BAND)
            (_, end, first), (start, _, second) = s.sequence(seg, fps)
            for n in range(start, end):
                one = s.flash.band_at(first["mask"]["keyframes"], n/fps)
                two = s.flash.band_at(second["mask"]["keyframes"], (n-start)/fps)
                for x,y in zip(one, two):
                    self.assertAlmostEqual(x, y)
            self.assertEqual(second["motion"]["keyframes"][-1]["opacity"], 0)
            self.assertEqual(first["motion"]["keyframes"][-1]["opacity"], 1)

    def test_variable_peaks(self):
        a,b = s.sequence(dict(MEMORY, cuts=[0,3,7,12]), 30)
        self.assertEqual([a[:2],b[:2]], [(0,7),(3,12)])
        self.assertAlmostEqual(b[2]["motion"]["keyframes"][1]["time"], 4/30)


class Compose(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        subprocess.run([*FF, "-f", "lavfi", "-i", "color=black:s=160x96:r=20:d=2",
                        "-f", "lavfi", "-i", "sine=440:d=2", "-c:v", "ffv1", "-c:a",
                        "pcm_s16le", self.root/"base.mkv"], check=True)
        for color in ("red","blue"):
            Image.new("RGB", (160,96), color).save(self.root/(color+".png"))
        role = Image.new("RGBA", (160,96))
        role.paste((0,255,0,255), (68,22,92,74))
        role.save(self.root/"role.png")

    def build(self, name, spec, render=False):
        src = self.root/(name+".json")
        if not src.exists():
            src.write_text(json.dumps(spec), encoding="utf8")
        return s.compile_plan(src, self.root/name, render=render)

    def test_side_memory_moving_video_and_stable_feather(self):
        # Each source changes every frame, but R+B stays constant even across the seam.
        raw = b"".join(Image.new("RGB", (160,96), (240,5*i,0) if i < 20 else
                                 (0,5*i,240)).tobytes() for i in range(40))
        subprocess.run([*FF, "-f","rawvideo","-pix_fmt","rgb24","-s","160x96","-r","20",
                        "-i","pipe:0","-c:v","ffv1",self.root/"past.mkv"],input=raw,check=True)
        shots = [dict(source="past.mkv",start=t) for t in (0,1,0)]
        data = dict(side="right",boundary=.4,feather=.08,shots=shots,dissolve=5)
        seg = dict(id="读信",kind="side_memory",at=3,frames=30,side_memory=data)
        result = self.build("来信",dict(base="base.mkv",segments=[seg],foreground="role.png"),True)
        self.assertEqual(result["layer_frames"],[[3,18],[13,28],[23,33],[3,33]])
        self.assertEqual(result["frames"],40)
        self.assertEqual(result["audio"],"original")
        raw = subprocess.check_output([*FF,"-i",result["preview"],"-an","-pix_fmt","rgb24",
                                       "-f","rawvideo","pipe:1"])
        def pixel(n,x):
            i = ((n*96+48)*160+x)*3
            return tuple(raw[i:i+3])
        self.assertEqual(len(raw), 40*160*96*3)
        for n in range(40):
            self.assertLess(max(pixel(n,12)), 15)
            if not 3 <= n < 33:
                self.assertLess(max(pixel(n,120)), 15)
                continue
            self.assertGreater(pixel(n,80)[1], 210)
            r,g,b = pixel(n,63)
            self.assertAlmostEqual(r+b, 115, delta=20)
            self.assertAlmostEqual(sum(pixel(n,120)[::2]), 240, delta=17)
        self.assertGreater(pixel(12,120)[1]-pixel(3,120)[1], 30)
        for n, red, green in ((3,240,0),(15,120,85),(18,0,125),(25,120,85),(28,240,25)):
            r,g,b = pixel(n,120)
            self.assertAlmostEqual(r,red,delta=15)
            self.assertAlmostEqual(g,green,delta=15)
        reuse = dict(plan="来信/plan.json",segments=[FLASH],before_layer=1)
        with self.assertRaisesRegex(ValueError,"before_layer"):
            self.build("误拆",reuse)
        again = self.build("接续",dict(reuse,before_layer=3))
        self.assertEqual(again["layer_frames"][:3],result["layer_frames"][:3])

    def test_render_stack_and_reuse(self):
        data = dict(base="base.mkv", segments=[dict(FLASH, at=2), dict(MEMORY, offset=-4)],
                    foreground="role.png")
        result = self.build("融合", data, True)
        self.assertEqual(result["layer_frames"], [[2,8],[8,14],[10,18],[14,22],[2,22]])
        self.assertEqual(result["clip_frames"], [[0,40]])
        with self.assertRaises(ValueError):
            self.build("融合", data)
        raw = subprocess.check_output([*FF, "-i", result["preview"], "-an",
                                       "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"])
        frame = 160*96*3
        self.assertEqual(len(raw), frame*40)
        def pixel(n, x, y):
            pos = frame*n + (y*160+x)*3
            return tuple(raw[pos:pos+3])
        for n in range(2,22):
            self.assertGreater(pixel(n,80,48)[1], 210)
        self.assertGreater(pixel(2,24,48)[0], 200)
        self.assertLess(max(pixel(2,24,10)), 25)
        self.assertGreater(pixel(14,24,10)[2], 200)
        self.assertGreater(pixel(18,24,10)[0], 200)
        self.assertLess(max(pixel(21,24,10)), 25)
        self.assertLess(max(pixel(22,80,48)), 25)
        other = self.build("复用", {"plan":"融合/plan.json","segments":[dict(FLASH,at=25)]})
        self.assertEqual(other["layer_frames"], result["layer_frames"]+[[25,31],[31,37]])
        self.assertEqual(other["clip_frames"], [[0,40]])

    def test_overlap_and_local_video_source(self):
        item = dict(source="base.mkv", at=.1, start=.5, end=.7)
        native = dict(id="补镜", kind="layers", frames=6, at=22, layers=[item])
        result = self.build("叠加", dict(base="base.mkv", segments=[
            MEMORY, dict(FLASH, **{"with":"往事"}), native]))
        self.assertEqual(result["layer_frames"], [[0,8],[4,12],[0,6],[6,12],[24,28]])
        last = s.read(Path(result["plan"]))["layers"][-1]
        self.assertEqual(last["start"], .5)
        self.assertEqual(last["end"], .7)
        with self.assertRaisesRegex(ValueError, "超出本段"):
            self.build("超长", dict(base="base.mkv", segments=[dict(native,frames=5)]))

    def test_relative_paths_and_mix(self):
        origin = self.root/"旧版"
        origin.mkdir()
        plan = dict(width=160,height=96,fps=20,audio="../base.mkv",
                    clips=[dict(source="../base.mkv",start=.2,end=1.7)],
                    layers=[dict(source="../red.png",at=0,start=0,end=.2)])
        path = origin/"edit.json"
        path.write_text(json.dumps(plan), encoding="utf8")
        report = self.build("新版",dict(plan="旧版/edit.json",segments=[dict(MEMORY,at=5,band=BAND)]))
        self.assertEqual(report["layer_frames"],[[0,4],[5,13],[9,17]])
        self.assertEqual(report["audio"],"mix")
        self.assertEqual(report["frames"],30)
        self.assertEqual(s.read(path),plan)
        self.assertEqual(Path(s.read(Path(report["plan"]))["audio"]),self.root.resolve()/"base.mkv")

    def test_insert_below_existing_foreground(self):
        original = dict(width=160,height=96,fps=20,clips=[dict(source="base.mkv",start=0,end=2)],
                        layers=[dict(source="role.png",at=0,start=0,end=2)])
        s.save(self.root/"old.json", original)
        spec = dict(plan="old.json",before_layer=0,segments=[MEMORY])
        result = self.build("保留前景",spec,True)
        self.assertEqual(result["layer_frames"], [[0,8],[4,12],[0,40]])
        raw = subprocess.check_output([*FF, "-i", result["preview"], "-an",
                                       "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"])
        def channel(n,x,c):
            return raw[((n*96+48)*160+x)*3+c]
        self.assertGreater(channel(4,24,2), 200)
        self.assertGreater(channel(8,24,0), 200)
        for n in range(40):
            self.assertGreater(channel(n,80,1), 210)
        with self.assertRaisesRegex(ValueError, "before_layer"):
            self.build("非法位置",dict(spec,before_layer=2))


if __name__ == "__main__":
    unittest.main()
