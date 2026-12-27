"""Synthetic image tests for shared camera motion, peg placement and album geometry."""
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
from photo_scene import Camera, Photo, bend_wall, camera_at, project_photos, spiral_photos


class PhotoSceneTests(unittest.TestCase):
    size = (180,120)

    def setUp(self):
        self.red = Image.new("RGB",(80,60),"red")
        self.blue = Image.new("RGB",(80,60),"blue")
        self.camera = Camera({"start":[0,0,0], "focal":120}, self.size,30,1)

    def render(self, photos, **kwargs):
        return project_photos(self.camera,0,photos,border=0,**kwargs)

    def test_projection_and_overlap(self):
        front = Photo(self.red,(0,0,3),1)
        back = Photo(self.blue,(0,0,6),1)
        self.assertEqual(self.render([front]).getbbox(), (70,45,110,75))
        self.assertEqual(self.render([back]).getbbox()[::2], (80,100))
        for photos in ([front,back],[back,front]):
            self.assertEqual(self.render(photos).getpixel((90,60)), (255,0,0,255))
        self.assertEqual(self.render([Photo(self.blue,(0,0,3),1,90)]).getbbox(),(75,40,105,80))
        self.assertEqual(self.render([Photo(self.blue,(2,0,3),1)]).getbbox(),(150,45,180,75))
        self.assertIsNone(self.render([Photo(self.blue,(5,0,3),1)]).getbbox())

    def test_rgba_layer_preserves_holes(self):
        mask = self.red.convert("RGBA")
        mask.paste((0,0,0,0),(25,15,55,45))
        frame = self.render([Photo(mask,(0,0,3),1), Photo(self.blue,(0,0,4),1)])
        self.assertEqual(frame.getpixel((90,60)), (0,0,255,255))
        self.assertEqual(frame.getpixel((74,60)), (255,0,0,255))
        self.assertEqual(mask.getpixel((40,30)), (0,0,0,0))

    def test_tour_hits_timed_stops(self):
        stops = [(7,(-1,0,0),(0,0,0)), (12,(0,0,0),(0,0,-7)), (26,(1,0,0),(0,0,0))]
        photos = [Photo(self.red,(-1,0,3),1), Photo(self.blue,(1,0,3),1)]
        outputs = []
        for i in range(7,27):
            camera,j = camera_at(stops,self.size,30,i,focal=120)
            layer = project_photos(camera,j,photos,rope=True)
            outputs.append(layer.getpixel((90,60)))
        self.assertEqual(outputs[0], (255,0,0,255))
        self.assertEqual(outputs[5][3], 0)
        self.assertEqual(outputs[-1], (0,0,255,255))
        camera,j = camera_at(stops,self.size,30,12,focal=120)
        self.assertEqual(j,5)
        self.assertAlmostEqual(camera.pose(j)[0][0,1],np.sin(np.deg2rad(-7)))

    def test_rope_hits_rotated_top(self):
        photo = Photo(self.red,(0,0,3),1,90)
        loose = self.render([photo])
        hanging = self.render([photo],rope=True)
        self.assertEqual(loose.getpixel((106,60))[3],0)
        self.assertNotEqual(hanging.getpixel((106,60)),hanging.getpixel((120,60)))
        self.assertEqual(hanging.getpixel((120,60))[3],255)
        self.assertEqual(hanging.getpixel((120,57))[3],0)

    def test_contract_and_clear_trace(self):
        images = [self.red]+[self.blue]*7
        start = spiral_photos(images,0)
        middle = spiral_photos(images,.5)
        end = spiral_photos(images,1)
        self.assertEqual([len(sequence) for sequence in [start,middle,end]],[8,8,1])
        self.assertAlmostEqual(np.linalg.norm(start[-1].center[:2]),2*np.linalg.norm(middle[-1].center[:2]))
        self.assertNotEqual(self.render(start).tobytes(),self.render(start,trace=True).tobytes())
        self.assertEqual(self.render(end,trace=True).tobytes(),self.render(start[:1]).tobytes())

    def test_bend_whole_wall(self):
        wall = Image.new("RGB",self.size,"red")
        wall.paste("blue",(90,0,180,120))
        self.assertEqual(bend_wall(wall,0).tobytes(),wall.convert("RGBA").tobytes())
        outer = bend_wall(wall,.75)
        inner = bend_wall(wall,-.75)
        self.assertEqual(outer.getpixel((0,3))[3],0)
        self.assertEqual(inner.getpixel((90,3))[3],0)
        # Bicubic sampling mixes the two pixel centers immediately around the seam.
        self.assertEqual(outer.getpixel((88,3)), (255,0,0,255))
        left, right = (outer.getpixel((x,3)) for x in (89,90))
        self.assertEqual(left, (right[2],0,right[0],255))
        self.assertGreater(right[2],right[0])
        self.assertEqual(outer.getpixel((91,3)), (0,0,255,255))
        self.assertEqual(inner.getpixel((0,3))[:3], (255,0,0))
        for layer in (outer,inner):
            self.assertEqual(layer.getchannel("A").crop((0,42,180,78)).getextrema(),(255,255))

    def test_mirror_at_edge_before_bend(self):
        tile = self.red.copy()
        tile.paste("blue",(49,0,80,27))
        w,h = tile.size
        wall = Image.new(tile.mode,(2*w,h))
        wall.paste(tile,(0,0))
        wall.paste(ImageOps.mirror(tile),(w,0))
        self.assertEqual(wall.crop((w-1,0,w,h)).tobytes(),wall.crop((w,0,w+1,h)).tobytes())
        self.assertEqual(wall.tobytes(),ImageOps.mirror(wall).tobytes())
        self.assertEqual(tile.crop((0,h-1,w,h)).tobytes(),ImageOps.flip(tile).crop((0,0,w,1)).tobytes())

    def test_invalid_inputs(self):
        stops = [(3,(0,0,0),(0,0,0))]*2
        for invalid in (lambda: Photo(self.red,(0,0,3),0),
                        lambda: Photo(self.red,(0,float("nan"),1),1),
                        lambda: self.render([Photo(self.red,(0,0,0),1)]),
                        lambda: self.render([]),
                        lambda: camera_at(stops,self.size,30,3),
                        lambda: spiral_photos([self.red],0),
                        lambda: spiral_photos([self.red,self.blue],1.1),
                        lambda: bend_wall(self.red,False)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                invalid()


if __name__ == "__main__":
    unittest.main()
