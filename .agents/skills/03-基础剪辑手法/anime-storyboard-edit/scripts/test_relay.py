"""Verify ad hoc layers and combined stages on real timeline clocks."""
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import segments
from visual_edit import Effects, Mask, Motion, graphic_source


class RelayTests(unittest.TestCase):
    def test_impact_matches_two_independent_layers(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            front = Image.new("RGBA", (160,90))
            ImageDraw.Draw(front).ellipse((45,20,85,60),"#FCE395")
            full = Image.new("RGBA", front.size, "#20374F")
            full.alpha_composite(front)
            front.save(folder/"person.png")
            full.save(folder/"next.png")
            slide = dict(source="person.png", side="right", easing="ease_out", blur=20)
            entry = dict(source="next.png", entry_frames=5, distance=0, blur=0, exposure=0,
                         accents=dict(radial_blur=dict(samples=5), radial_split={}, warp=dict(stretch=.2)))
            for rate in (24, 30000/1001, 60):
                def build(kind,count,opts):
                    return segments.generated(dict(id="测试",kind=kind,frames=count,**{kind:opts}),
                                              folder,folder,rate,*front.size)
                def render(layer, img, n, frame):
                    motion = Motion(layer["motion"], n/rate)
                    effects = Effects(layer["effects"], n/rate, rate, n, None)
                    return effects.renderer(lambda t: motion.apply(img,t))(frame/rate)
                a,b = build("impact", 24, dict(cut=9,slide=slide,flash_in=entry))
                self.assertEqual(a, build("slide", 9, slide)[0])
                self.assertEqual(b, dict(build("flash_in", 15, entry)[0], at=9/rate))
                self.assertEqual(round(b["at"]*rate), 9)
                self.assertIsNone(render(a,front,9,0).getbbox())
                self.assertNotEqual(render(a,front,9,4),front)
                self.assertEqual(render(a,front,9,8).tobytes(),front.tobytes())
                self.assertNotEqual(render(b,full,15,0),full)
                self.assertEqual(render(b,full,15,4).tobytes(),full.tobytes())
                for cut in (1,True,22.1,23):
                    with self.assertRaises(ValueError):
                        build("impact",24,dict(cut=cut,slide=slide,flash_in=entry))
                with self.assertRaises(ValueError):
                    build("flash_in",15,dict(entry,accents=dict(bokeh=dict(fade_in=.3))))

    def test_panel_and_strips_combined(self):
        source = Image.new("RGBA", (160,90), "#803122")
        ImageDraw.Draw(source).line((60,0,60,89),"white",width=2)
        layer, = segments.generated(dict(id="拼合", kind="windows",frames=30,windows=dict(cards=[
            dict(source="test.png",keys=[dict(frame=0,size=[1,.1]),dict(frame=9,size=[1,1])],
                 outer_stroke=dict(width=.01),effects=dict(slices=dict(cuts=[0,2,4],travel=6),
                 bokeh=dict(radius=.06,end=.2,fade_out=.2)))])),Path.cwd(),None,30,*source.size)
        mask = Mask(layer["mask"],1)
        fn = Effects(layer["effects"],1,30,30,None).renderer(lambda t: source)
        def at(n):
            return mask.apply(fn(n/30),n/30)
        self.assertIsNone(at(0).getbbox())
        self.assertFalse(at(9).getpixel((158,89))[3])
        self.assertEqual(at(10).tobytes(),source.tobytes())
        self.assertEqual(at(29).tobytes(),source.tobytes())

    def test_opaque_until_star_expires(self):
        def make(kind,n,opts):
            layer, = segments.generated(dict(id="独立",kind=kind,frames=n,**{kind:opts}),
                                        Path.cwd(),None,30,160,90)
            return graphic_source(layer["graphic"],(160,90),None,0,n/30,None,30)
        matte = make("shutter",24,dict(travel=8))
        flare = make("starburst",16,dict(streak=1))
        self.assertEqual(matte.render(8/30).getchannel("A").getextrema(),(255,255))
        self.assertGreater(flare.render(0).getpixel((80,45))[3],230)
        self.assertIsNone(flare.render(15/30).getbbox())
        self.assertEqual(matte.render(23/30).getchannel("A").getextrema(),(255,255))


if __name__ == "__main__":
    unittest.main()
