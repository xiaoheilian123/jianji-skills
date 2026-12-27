import unittest
from PIL import Image
from portrait_pullback import Motion, PortraitPullback, Trim, lift_highlights

class PortraitTests(unittest.TestCase):
    def test_fixed_center_and_trim(self):
        trim = Trim(1.25, (.56,.42), (.5,.45))
        for z in (1.,1.3,1.8):
            x, y = trim.eye_at(z)
            self.assertAlmostEqual(x,.5)
            self.assertAlmostEqual(y,.5-.05*z)
        self.assertEqual(Trim(1.25,(.02,.90)).offset(),(0,.25))
        im = Image.new("RGB",(201,121),"#fffffe")
        im.putpixel((100,60),(255,0,0))
        seq = PortraitPullback([0,7,13],30)
        for i in range(13):
            photo = seq.render(i,lambda k: im)
            self.assertEqual(photo.getpixel((100,60)), (255,0,0))
            self.assertEqual(photo.getextrema()[0],(255,255))

    def test_time_in_seconds_and_settle(self):
        q = PortraitPullback([0,7,14,21],30)
        p = PortraitPullback([0,14,28,42],60)
        for i in range(21):
            self.assertEqual(q.layers(i),p.layers(2*i))
        self.assertEqual(q.layers(20),[(1,1.,1.,0.)])
        self.assertGreater(q.layers(7)[0][3],q.layers(9)[0][3])
        self.assertAlmostEqual(q.layers(7)[0][2],1.133771856136142,places=5)

    def test_portrait_transition(self):
        q = PortraitPullback([0,195,206,217],48,windows={1:PortraitPullback.SHORT},
                             motions={1: Motion(.72,.087,1.02)})
        # Close-up handoff. The first peak is local to this sequence.
        k, alpha, zoom, blur = q.layers(201)[1]
        self.assertEqual(k,1)
        self.assertAlmostEqual(alpha,.42540820652743544)
        self.assertAlmostEqual(zoom,1.141259526136772)
        self.assertAlmostEqual(blur,.021216)
        self.assertEqual(len(q.layers(206)),1)
        self.assertEqual(q.layers(206)[0][:2],(1,1.))

    def test_light_and_boundaries(self):
        im = Image.new("RGB",(60,42),"#346182")
        self.assertIs(lift_highlights(im,0.),im)
        self.assertGreater(lift_highlights(im,1.).convert("L").getpixel((2,2)),
                           im.convert("L").getpixel((2,2)))
        self.assertRaises(ValueError,lift_highlights,im,1.1)
        self.assertRaises(ValueError,Motion,1.,0.)
        for kw in [dict(windows={1:(.6,.4)}),dict(trims=[]),dict(motions={2:Motion()})]:
            self.assertRaises(ValueError,PortraitPullback,[0,3,8,13],48,**kw)

if __name__ == "__main__":
    unittest.main()
