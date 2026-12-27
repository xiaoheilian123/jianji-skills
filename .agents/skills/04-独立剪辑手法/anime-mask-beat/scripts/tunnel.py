"""A transparent cutout over a single continuous plate, with optional light door."""
from dataclasses import dataclass
import random

import numpy as np
from PIL import Image, ImageChops

# visual_edit has added the trusted skill directories via skill_dir.
from effects import number
from planes import Door, strip
from quad import coverage
from space_camera import Camera

GROUPS = ("floor","left","right","roof")


@dataclass(frozen=True)
class Panel:
    group: str
    first: int
    corners: tuple


class Tunnel:
    def __init__(self, spec, size, fps, frames):
        extra = spec.keys() - {"groups","width","height","bevel","rows","columns","pitch",
                               "gap","near","reveal","fade","seed","camera","door","mode",
                               "floor_cuts","roof_columns"}
        if extra:
            raise ValueError(f"不支持的隧道参数 {sorted(extra)}")
        groups = spec.get("groups",list(GROUPS))
        if (not isinstance(groups,list) or any(k not in GROUPS for k in groups)
                or len(set(groups)) != len(groups) or (not groups and "door" not in spec)):
            raise ValueError("groups 选不重复的 floor、left、right、roof，空组须搭配 door")
        self.mode = spec.get("mode","overlay")
        if self.mode not in ("overlay","matte") or ("door" in spec and self.mode=="matte"):
            raise ValueError("选择 overlay，或不含光门的黑白 matte")
        self.fps, self.frames = fps, frames
        def value(key, default, low, high, integer=False):
            return number(spec.get(key,default),key,low,high,integer)
        half = value("width",4,.1,500)/2
        height = value("height",3.4,.1,500)
        bevel = value("bevel",.32,0,.95)*min(half,height)
        rows = value("rows",12,1,128,True)
        columns = value("columns",3,1,12,True)
        roof = value("roof_columns",2,1,12,True)
        step = value("pitch",1.65,.1,500)
        near = value("near",1,0,500)
        gap = value("gap",.15,0,.95)
        reveal = value("reveal",frames//3,0,frames-1,True)
        self.fade = value("fade",0,0,frames,True)
        cuts = spec.get("floor_cuts",[round(i*reveal/max(rows-1,1)) for i in range(rows)])
        if (not isinstance(cuts,list) or len(cuts)!=rows or
                any(type(n) is not int or not 0 <= n < frames for n in cuts)
                or cuts != sorted(cuts) or ("floor_cuts" in spec and "floor" not in groups)):
            raise ValueError("floor_cuts 需按路面排数指定非递减的段内帧号")
        if max(cuts[-1] if "floor" in groups else 0,
               reveal if set(groups)-{"floor"} else 0) + self.fade > frames:
            raise ValueError("显现渐入超出段尾")
        self.panels = []
        # Use independent random streams. Disabling one wall never retimes another.
        seed = value("seed",0,0,2**31-1,True)
        ridge = half-bevel
        for g, group in enumerate(GROUPS):
            if group not in groups:
                continue
            rng = random.Random(4*seed+g)
            if group == "floor":
                edges = [((-half,0),(half,0),1)]
            elif group == "roof":
                edges = [((-ridge,-height),(ridge,-height),roof)]
            else:
                side = -1 if group == "left" else 1
                joint = (side*half,bevel-height)
                edges = [((side*half,0),joint,columns)]
                if bevel:
                    edges.append((joint,(side*ridge,-height),1))
            for i in range(rows):
                for a,b,n in edges:
                    for corners in strip(a,b,n,gap,near+i*step,step):
                        first = cuts[i] if group=="floor" else rng.randint(0,reveal)
                        self.panels.append(Panel(group,first,corners))
        self.vertices = np.array([p.corners for p in self.panels])
        depth = near+rows*step
        self.door = Door(spec["door"],depth,frames) if "door" in spec else None
        camera = spec.get("camera",{})
        if not isinstance(camera,dict):
            raise ValueError("camera 需要对象")
        if "track" not in camera and "end" not in camera:
            dest = self.door.z-.25 if self.door else depth*.48
            camera = dict(camera,end=[0,-1.5,dest])
        self.camera = Camera(camera,size,fps,frames)
        if self.door:
            self.door.check(self.camera)

    def render(self,t):
        frame = min(self.frames-1, int(t*self.fps+1e-8))
        size = self.camera.size
        if self.panels:
            r, shift = self.camera.pose(frame)
            points = (self.vertices @ r.T + shift).tolist()
            shapes = []
            for p, corners in zip(self.panels,points):
                if frame >= p.first:
                    alpha = min(1,(frame+1-p.first)/self.fade) if self.fade else 1
                    shapes.append((round(255*alpha),self.camera.visible(corners)))
            mask = coverage(size,shapes)
            if self.mode == "matte":
                return mask.convert("RGBA")
            image = Image.new("RGBA",size,"black")
            image.putalpha(ImageChops.invert(mask))
        else:
            image = Image.new("RGBA",size)
        return self.door.apply(image,self.camera,frame) if self.door else image
