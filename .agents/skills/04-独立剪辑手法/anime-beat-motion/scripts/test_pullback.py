import unittest
from PIL import Image
from pullback import Pullback, flash_hold, zoom_blur
from falling_petals import Petals


class TestPullback(unittest.TestCase):
    def test_irregular(self):
        p=Pullback([0,7,14,17,21],30)
        for i in range(21):
            ls=p.layers(i)
            self.assertIn(len(ls),(1,2))
            self.assertEqual(ls[0][1],1.)
        for k,i in enumerate([7,14,17]):
            self.assertEqual([r[0] for r in p.layers(i)],[k])
            self.assertGreater(p.layers(i)[0][2],p.layers(i+1)[0][2])
        self.assertLess(p.layers(12)[0][3],p.layers(7)[0][3])
        self.assertEqual(p.layers(10),Pullback([0,14,28,34,42],60).layers(20))
        self.assertEqual(zoom_blur(0),0)
        self.assertEqual(zoom_blur(-20),.09)
        self.assertRaises(ValueError,p.layers,21)
        self.assertRaises(ValueError,Pullback,[0,4,5,12],24)
        self.assertRaises(ValueError,Pullback,[0,4,4,12],24)

    def test_rgb_and_white(self):
        p=Pullback([0,4,8,12],30)
        def get(k):return Image.new('RGB',(160,90),('red','blue')[k])
        self.assertEqual(p.render(6,get).getpixel((76,43)),(127,0,127))
        self.assertEqual(flash_hold(376,375,378),(1.,True))
        self.assertEqual(flash_hold(378,375,378),(0.,False))
        self.assertEqual(flash_hold(374,375,378),(0.,True))
        self.assertRaises(ValueError,flash_hold,1,4,4)

    def test_petals(self):
        def pic(t):
            out=Image.new('RGBA',(360,202))
            for x,y,img in Petals(out.size).sprites(t):out.alpha_composite(img,(x,y))
            return out.tobytes()
        self.assertEqual(pic(.5),pic(.5))
        self.assertNotEqual(pic(.5),pic(.6))
        self.assertRaises(ValueError,Petals,(360,202),count=0)


if __name__=="__main__":
    unittest.main()
