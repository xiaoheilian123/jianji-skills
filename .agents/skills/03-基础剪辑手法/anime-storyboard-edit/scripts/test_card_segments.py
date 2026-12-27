"""Exercise still projection, generated layers, real decoding and plan reuse."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import segments as s
import card_flip
from motion import Motion
from visual_edit import graphic_source

BIN = s.flash.workflow.LOCAL_BIN
FF = [shutil.which("ffmpeg") or str(BIN / "ffmpeg.exe"), "-nostdin", "-v", "error", "-xerror", "-n"]
SIZE = 320, 180


class CardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for color in ["red", "blue"]:
            Image.new("RGB", (96,144), color).save(self.dir/(color+".png"))

    def build(self, **spec):
        return card_flip.build("card_flip", dict(images=["red.png","blue.png"], **spec),
                               30, 30, SIZE, self.dir, self.dir)

    def test_variable_cuts_and_shared_axis(self):
        for axis,dimension in [("x",1),("y",0)]:
            layers = self.build(cuts=[0,12,30], entry_frames=4, exit_frames=3,
                                electric_frame={}, axis=axis, direction=-1)
            for i in [0,2]:
                photo, frame = layers[i:i+2]
                self.assertEqual(photo["motion"], frame["motion"])
                self.assertEqual(photo["at"], i/5)
                self.assertEqual(photo["end"], [.4,.6][i//2])
                motion = Motion(photo["motion"], photo["end"])
                with Image.open(photo["source"]) as card:
                    self.assertIsNone(motion.apply(card, 0).getbbox())
                    box = motion.apply(card, 2/30).getbbox()
                    self.assertLess(box[dimension+2]-box[dimension],
                                    card.getbbox()[dimension+2]-card.getbbox()[dimension])
                    self.assertEqual(motion.apply(card, 4/30).getbbox(), card.getbbox())

    def test_static_same_image_and_moving_background(self):
        layers = self.build(flip=False, background={"blur":0,"opacity":.5})
        self.assertEqual(len(layers),5)
        self.assertNotIn("motion",layers[-1])
        for bg in layers[1:3]:
            self.assertNotIn("effects", bg)
            motion = Motion(bg["motion"], .5)
            with Image.open(bg["source"]) as image:
                for i in range(15):
                    self.assertEqual(motion.apply(image,i/30).getchannel("A").getextrema(),(128,128))

    def test_bad_inputs(self):
        for params in (dict(axis="z"), dict(cuts=[0,15,29]), dict(center=[0,1]),
                       dict(entry_frames=10,exit_frames=5), dict(flip=False,axis="x"),
                       dict(electric_frame=dict(size=[1,1])), dict(background=None),
                       dict(direction=True), dict(waveform={"type":"ring_text"})):
            with self.subTest(params=params), self.assertRaises(ValueError):
                self.build(**params)
        with self.assertRaises(ValueError):
            s.resolve_sources(dict(source="red.png",graphic={}),self.dir)

    def test_waveform_clock(self):
        with wave.open(str(self.dir/"sound.wav"),"wb") as out:
            out.setparams((1,2,24000,0,"NONE",""))
            out.writeframes(b"\0\0"*12000 + b"\0\x40"*12000)

        def layer(**opts):
            return graphic_source(dict(type="waveform",audio="sound.wav",**opts),SIZE,
                                  lambda p:self.dir/p, .5, .5, Path(FF[0]).parent)
        loud = layer().render(.25).getbbox()
        quiet = layer(offset=0).render(.25).getbbox()
        self.assertGreater(loud[3]-loud[1],10)
        self.assertEqual(quiet[3]-quiet[1],1)
        for opts in (dict(offset=.7),dict(gain=False),dict(dots=0),dict(y=1),dict(unknown=1)):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                layer(**opts)

    def test_render_and_recompile(self):
        subprocess.run([*FF,"-f","lavfi","-i","color=black:s=320x180:r=30:d=1",
                        "-c:v","ffv1",str(self.dir/"base.mkv")],check=True)
        request = self.dir/"request.json"
        s.save(request,dict(base="base.mkv",segments=[
            dict(id="faces",kind="card_flip",frames=30,
                 card_flip=dict(images=["red.png","blue.png"],entry_frames=4,exit_frames=4,
                                electric_frame=dict(color="#FFFFFF")))]))
        report = s.compile_plan(request,self.dir/"edit",render=True)
        self.assertEqual(report["layer_frames"],[[0,15]]*2+[[15,30]]*2)
        rgb = subprocess.check_output([*FF,"-i",report["preview"],"-an","-pix_fmt","rgb24","-f","rawvideo","-"])
        self.assertEqual(len(rgb),30*320*180*3)
        for n,target in [(0,(0,0,0)),(7,(255,0,0)),(15,(0,0,0)),(23,(0,0,255))]:
            k = ((n*180+90)*320+160)*3
            self.assertLess(max(abs(a-b) for a,b in zip(rgb[k:k+3],target)),12)
        s.save(self.dir/"add.json",dict(plan=report["plan"],before_layer=0,segments=[
            dict(id="bg",kind="photo_move",frames=30,photo_move=dict(images=["red.png"])),
            dict(id="border",kind="electric_frame",frames=5,electric_frame={},**{"with":"bg"})]))
        extra = s.compile_plan(self.dir/"add.json",self.dir/"add")
        self.assertEqual(extra["layer_frames"],[[0,30],[0,30],[0,5]]+report["layer_frames"])


if __name__ == "__main__":
    unittest.main()
