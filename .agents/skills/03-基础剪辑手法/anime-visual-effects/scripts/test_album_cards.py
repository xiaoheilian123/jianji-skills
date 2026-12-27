"""Pixel and timing checks for card-local shading and the album arrangements."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
from album_cards import FourCards, GrayInset, GridFace
from brush_wipe import BrushWipe


class AlbumTest(unittest.TestCase):
    def setUp(self):
        self.size = (120,160)
        self.a = Image.new("RGB",self.size)
        self.b = Image.new("RGB",self.size,"white")
        self.photos = [Image.new("RGB",(60,80),c) for c in ("red","blue","green","yellow")]

    def test_shade_in_face_coordinates(self):
        fx = GridFace(17,cols=3,rows=4)
        face = self.b.copy()
        first = np.asarray(fx.render(face,4))
        self.assertTrue((first[:40,:40]==first[0,0]).all())
        self.assertGreater(np.ptp(first),100)
        self.assertNotEqual(fx.render(face,4),fx.render(face,5))
        self.assertEqual(fx.render(face,4),GridFace(17,cols=3,rows=4).render(face,4))
        self.assertEqual(fx.render(face,16),self.b)
        self.assertEqual(face,self.b)

    def test_quadrants_hold_and_can_be_reordered(self):
        fx = FourCards(self.size,[0,18,36,54],18,order=["br","tr","tl","bl"])
        self.assertEqual(fx.render(self.a,self.photos,0),self.a)
        self.assertNotEqual(fx.render(self.a,self.photos,7),self.a)
        corners = [(60,80),(60,0),(0,0),(0,80)]
        for n,t in enumerate((17,35,53,71)):
            out = fx.render(self.a,self.photos,t)
            for k,(x,y) in enumerate(corners):
                self.assertEqual(out.crop((x,y,x+60,y+80)),self.photos[k] if k<=n else Image.new("RGB",(60,80)))
        self.assertEqual(out,fx.render(self.a,self.photos,90))

    def test_grid_projects_on_moving_card(self):
        fx = FourCards(self.size,[0,30,60,90],30)
        plain = FourCards(self.size,[0,30,60,90],30,grid=False)
        for i in (4,12,20,29):
            a,b = (obj.render(self.a,self.photos,i) for obj in (fx,plain))
            self.assertEqual(a==b,i>=20)
            self.assertEqual(a.getbbox(),b.getbbox())

    def test_brush_is_monotone_and_directional(self):
        fx = BrushWipe(self.size,21,path=[(0,.5),(1,.5)],width=.5)
        masks = [np.asarray(fx.render(self.a,self.b,i))[:,:,0] for i in range(21)]
        self.assertEqual(masks[0].max(),0)
        self.assertEqual(masks[-1].min(),255)
        self.assertTrue(all((a<=b).all() for a,b in zip(masks,masks[1:])))
        self.assertEqual((masks[8][80,5],masks[8][80,-5],masks[8][0,5]),(255,0,0))
        self.assertTrue(np.array_equal(masks[8],np.asarray(fx.render(self.a,self.b,8))[:,:,0]))
        self.assertNotEqual(fx.render(self.a,self.b,8),BrushWipe(self.size,21,seed=7,
            path=[(0,.5),(1,.5)],width=.5).render(self.a,self.b,8))

    def test_color_window_on_desaturated_base(self):
        for size in [self.size,self.size[::-1]]:
            fx = GrayInset(size,21)
            a,b = (Image.new("RGB",size,c) for c in ("blue","red"))
            self.assertEqual(fx.render(a,b,0),a)
            self.assertEqual(fx.render(a,b,20),b)
            m = fx.render(a,b,12)
            self.assertEqual(m.getpixel((60,60)),(255,0,0))
            self.assertLess(np.ptp(m.getpixel((4,4))),25)
            self.assertEqual(m,fx.render(a,b,12))

    def test_validation(self):
        for invalid in (lambda: BrushWipe(self.size,17,path=[(0,.5),(0,.5)]),
                        lambda: BrushWipe(self.size,17,width=float("nan")),
                        lambda: GridFace(4,rows=True),
                        lambda: FourCards(self.size,[0,1,1,2],13),
                        lambda: FourCards((55,40),[0,1,2,3],13),
                        lambda: GrayInset(self.size,3)):
            with self.assertRaises(ValueError):
                invalid()


if __name__=="__main__":
    unittest.main()
