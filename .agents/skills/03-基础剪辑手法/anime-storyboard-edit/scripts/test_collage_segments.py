"""Test the independent and combined segment compiler paths with real CFR media."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import segments as s

BIN = s.flash.workflow.LOCAL_BIN
FF = [shutil.which("ffmpeg") or str(BIN / "ffmpeg.exe"), "-nostdin", "-v", "error", "-xerror", "-n"]


class CardEdits(unittest.TestCase):
    def test_single_and_combined(self):
        with tempfile.TemporaryDirectory() as directory:
            self.check_edits(Path(directory))

    def check_edits(self, folder):
        size = (320, 180)
        for color in ("red", "blue", "yellow"):
            Image.new("RGB", size, color).save(folder / (color+".png"))
        subprocess.run([*FF, "-f", "lavfi", "-i", "color=black:s=320x180:r=30:d=1",
                        "-c:v","ffv1",str(folder/"base.mkv")], check=True)

        def compile_edit(label, sections, render=False):
            request = folder / (label+".json")
            s.save(request, dict(base="base.mkv", segments=sections))
            return s.compile_plan(request, folder / label, render=render)

        a = dict(id="a",kind="collage",frames=14,at=2,collage=dict(
            cuts=[0,4],flash=.5,flash_frames=2,outer_stroke=dict(width=.01,feather=.003),
            cards=[dict(source="red.png",size=[.7,.8]),
                   dict(source="blue.png",size=[.4,.4],stop=9,outer_stroke=False,flash=0)]))
        b = dict(id="b",kind="reveal",frames=10,after="a",offset=-4,
                 reveal=dict(source="yellow.png",shape="rows",order="reverse",
                             cuts=[0,2,4],flash=.25,flash_frames=2))
        c = dict(id="c",kind="flash_in",frames=8,
                 flash_in=dict(source="blue.png",entry_frames=4,direction="up"))
        self.assertEqual(compile_edit("cards",[a])["layer_frames"], [[2,16],[6,11]])
        self.assertEqual(compile_edit("entry",[c])["layer_frames"], [[0,8]])
        report = compile_edit("joint",[a,b,dict(c,after="b",window=dict(type="linear",direction="right"))],True)
        self.assertEqual(report["layer_frames"], [[2,16],[6,11],[12,16],[14,16],[16,22],[22,30]])
        self.assertEqual(report["frames"],30)
        result = subprocess.check_output([*FF,"-i",report["preview"],"-an","-pix_fmt","rgb24","-f","rawvideo","-"])
        stride = 3 * size[0] * size[1]
        self.assertEqual(len(result), 30*stride)

        def pixel(frame,x,y,color):
            idx = frame*stride + (y*size[0]+x)*3
            actual = tuple(result[idx:idx+3])
            self.assertLess(max(abs(a-b) for a,b in zip(actual,color)),12,(frame,x,y,actual))

        for n in [5,11]:
            pixel(n,160,70,(255,0,0))
        for n in [6,10]:
            pixel(n,160,70,(0,0,255))
        pixel(12,160,40,(255,0,0))
        for n in [14,16,21]:
            pixel(n,160,140,(255,255,0))
        pixel(25,70,90,(0,0,255))
        pixel(25,240,90,(0,0,0))


if __name__ == "__main__":
    unittest.main()
