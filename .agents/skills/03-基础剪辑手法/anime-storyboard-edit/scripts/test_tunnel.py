"""Projection, mask geometry, frame timing and integration with existing plans."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import segments as s
from visual_edit import Mask, graphic_source
from space_camera import Camera

SIZE = (320, 180)
IDENTITY = [[1,0,0],[0,1,0],[0,0,1]]
POSE = dict(R=IDENTITY, t=[0,1.5,0])


def tunnel(n=30, **spec):
    return graphic_source(dict(type="tunnel", **spec), SIZE, Path, 0, n/30, None, 30)


def track(n=30):
    return dict(width=320, height=180, fps=30, principal=[160,90],
                focal=160, poses=[POSE]*n)


class TunnelTests(unittest.TestCase):
    def test_manual_projection_and_near_clip(self):
        cam = Camera(dict(focal=160, end=[0,-1.5,2]), SIZE, 30, 31)
        panel = [(-1,0,4),(1,0,4),(1,0,8),(-1,0,8)]
        self.assertEqual(cam.project(panel, 0)[0], (120,150))
        self.assertEqual(cam.project(panel, 15)[0], (160-160/3,170))
        self.assertEqual(cam.project([(x,y,1) for x,y,z in panel],30), [])
        crossing = [(-1,0,1),(1,0,1),(1,0,7),(-1,0,7)]
        self.assertTrue(cam.project(crossing,30))
        for x,y in cam.project(crossing,30):
            self.assertTrue(0 <= x <= 320 and 0 <= y <= 180)

    def test_external_rotation_and_translation(self):
        data = track()
        data["poses"][2] = dict(R=[[0,0,-1],[0,1,0],[1,0,0]], t=[0,0,-1])
        cam = Camera(dict(track=data), SIZE, 30, 30)
        self.assertEqual(cam.project([(5,0,1),(5,1,1),(5,1,0),(5,0,0)],2)[0], (120,90))
        for bad in (dict(fps=29), dict(width=640), dict(poses=[POSE]*29),
                    dict(poses=[dict(R=[[1,0,0]]*3,t=[0,0,0])]*30),dict(focal=0)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                Camera(dict(track={**track(), **bad}), SIZE, 30, 30)

    def test_quad_motion_and_alpha(self):
        keys = [dict(time=t, points=[[a,0],[a+.25,0],[a+.25,1],[a,1]])
                for t,a in [(0,0),(1,.5)]]
        mask = Mask(dict(type="quad", keyframes=keys), 1)
        src = Image.new("RGBA", SIZE, (11,22,33,133))
        for t in (0,.5,1):
            result = mask.apply(src,t)
            self.assertEqual(result.getpixel((int(t*160+40),90)),(11,22,33,133))
            self.assertEqual(result.getpixel((300,90))[3],0)
        for bad in ([],keys[::-1],[dict(keys[0],points=[[0,0]]*4)],
                    [keys[0],dict(keys[1],points=keys[1]["points"][::-1])]):
            with self.assertRaises(ValueError):
                Mask(dict(type="quad", keyframes=bad),1)

    def test_seed_floor_and_door(self):
        opts = dict(seed=83, reveal=16)
        left, right = tunnel(**opts), tunnel(**opts)
        self.assertEqual(left.panels, right.panels)
        self.assertNotEqual(left.panels, tunnel(seed=84,reveal=16).panels)
        firsts = [p.first for p in left.panels if p.group=="floor"]
        self.assertGreater(len(set(firsts)),1)
        self.assertEqual(firsts,sorted(firsts))
        self.assertEqual(left.render(.4).tobytes(),right.render(.4).tobytes())
        road = tunnel(groups=["floor"],reveal=0,mode="matte").render(0)
        self.assertEqual(road.crop((0,0,320,90)).getextrema()[0],(0,0))
        self.assertEqual(road.getextrema()[0],(0,255))
        gate = tunnel(groups=[],door={"cover":True, "glow":.05})
        a = gate.render(0).getchannel("A")
        self.assertTrue(any(a.histogram()[1:255]))
        self.assertEqual(gate.render(29/30).getextrema(), ((255,255),)*4)

    def test_reject_unsafe_and_empty(self):
        for bad in (dict(groups=[]),dict(columns=5000),dict(gap=1),dict(groups=["left","left"]),
                    dict(door={"cover":True}, camera={"end":[0,-1.5,1]}),
                    dict(door={"cover":True},camera={"end":[0,-1.5,60]}),
                    dict(reveal=31),dict(camera={"focal":float("nan")}),dict(seed=True),
                    dict(door={},mode="matte"),dict(camera={"track":track(),"end":[1,2,3]}),
                    dict(camera={"track":"missing.json","end":[1,2,3]})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                tunnel(**bad)

    def test_tracked_render_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ff = s.tool("ffmpeg",s.flash.workflow.LOCAL_BIN)
            subprocess.run([ff,"-v","error","-nostdin","-n","-f","lavfi","-i",
                            "color=red:s=320x180:r=30:d=1","-c:v","png",str(root/"in.mov")],check=True)
            s.save(root/"track.json", track(20))
            spec = dict(id="road", kind="tunnel",at=3,frames=20,
                        tunnel=dict(camera={"track":"track.json"},reveal=0))
            s.save(root/"a.json",dict(base="in.mov", segments=[spec]))
            out = s.compile_plan(root/"a.json",root/"out",render=True)
            rgb = subprocess.check_output([ff,"-v","error","-i",out["preview"],"-an",
                                           "-pix_fmt","rgb24","-f","rawvideo","pipe:1"])
            self.assertEqual(len(rgb),320*180*3*30)
            for n in [2,3,22,23]:
                red = rgb[n*320*180*3:(n+1)*320*180*3:3]
                self.assertGreater(max(red),230)
                if n in [3,22]:
                    self.assertLess(min(red),10)
                else:
                    self.assertGreater(min(red),230)
            s.save(root/"b.json",dict(plan=out["plan"],segments=[dict(
                id="door",kind="tunnel",frames=15,tunnel=dict(groups=[],door={}))]))
            self.assertEqual(s.compile_plan(root/"b.json",root/"more")["layer_frames"],[[3,23],[0,15]])


if __name__ == "__main__":
    unittest.main()
