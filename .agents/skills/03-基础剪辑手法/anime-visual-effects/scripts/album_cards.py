"""Effects in card coordinates and two independent album arrangements."""
from pathlib import Path
import math
import sys

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
sys.path.insert(0, str(skill_dir("anime-motion-design") / "scripts"))
from motion import Motion
from effects import number
from scene_wipes import _Wipe


def _smooth(t):
    t = min(1,max(t,0))
    return t*t*(3-2*t)


class GridFace:
    """Shade cells before any geometric transform. Works on one RGB face."""

    def __init__(self, frames, *, cols=4, rows=6, seed=0, strength=1):
        self.last = number(frames, "frames", 3, 2**31-1, True)-1
        self.strength = number(strength, "strength", 0, 1)
        shape = (number(rows,"rows",1,128,True), number(cols,"cols",1,128,True))
        rng = np.random.default_rng(number(seed, "seed", 0, 2**32-1, True))
        self.phase = rng.uniform(0,math.tau,shape)
        self.speed = rng.uniform(.5,1.45,shape)

    def render(self, photo, i):
        number(i,"i",0,self.last,True)
        if photo.mode != "RGB" or any(n < q for n,q in zip(photo.size,self.phase.shape[::-1])):
            raise ValueError("RGB 卡面每格至少一个像素")
        t = i/self.last
        if t == 1 or not self.strength:
            return photo.copy()
        coverage = (.5+.5*np.sin(self.phase+math.tau*self.speed*t))
        shade = self.strength*(1-_smooth((t-.73)/.27))
        mask = Image.fromarray(np.rint(255*coverage*shade).astype('uint8'))
        return Image.composite(Image.new("RGB",photo.size), photo,
                               mask.resize(photo.size,Image.Resampling.NEAREST))


class FourCards:
    """Fly each face to a distinct corner. Completed faces remain underneath."""

    def __init__(self, size, starts, travel, *, order=("tl","tr","br","bl"),
                 seed=0, grid=True, blur=.009, border=.033):
        if len(size)!=2 or any(type(n) is not int or n<16 or n%2 for n in size):
            raise ValueError("四卡画幅需要至少 16 的偶数宽高")
        if len(starts)!=4 or any(type(n) is not int or n<0 for n in starts) or sorted(set(starts))!=list(starts):
            raise ValueError("四个非负入点帧须严格递增")
        corners = {"tl":(0,0),"tr":(1,0),"br":(1,1),"bl":(0,1)}
        if sorted(order)!=sorted(corners) or type(grid) is not bool:
            raise ValueError("四角必须各用一次，grid 为布尔值")
        self.size = tuple(size)
        self.box = tuple(n//2 for n in size)
        self.starts = tuple(starts)
        self.travel = number(travel,"travel",12,2**31-1,True)
        self.blur = number(blur,"blur",0,.05)*min(size)
        self.border = number(border,"border",0,.12)*min(self.box)
        self.offsets = [(corners[c][0]*self.box[0],corners[c][1]*self.box[1]) for c in order]
        end = round(.55*(travel-1))
        self.face = GridFace(end+1,seed=seed,cols=min(4,self.box[0]),rows=min(6,self.box[1]),
                             strength=1 if grid else 0)
        self.motion = []
        for x,y in self.offsets:
            side = 1 if x else -1
            keys = []
            for t,s,a,tilt,reach,opacity in [(0,.055,-326,22,0,0),(.38,.56,-184,-16,.29,1),
                                             (.55,.75,-90,-9,.53,1),(.72,.91,0,0,.83,1),(.84,1,0,0,1,1)]:
                keys.append(dict(time=t,scale=s,rotation_y=side*a,rotation=side*tilt,
                                 x=(x/size[0]-.25)*reach,y=(y/size[1]-.25)*reach+.10*(1-reach),
                                 opacity=opacity))
            self.motion.append(Motion(dict(perspective=.52,keyframes=keys),1))

    def render(self, before, photos, i):
        if before.mode!="RGB" or before.size!=self.size or len(photos)!=4:
            raise ValueError("需要同画幅 RGB 底图和四张按入场次序提供的照片")
        number(i,"i",0,2**31-1,True)
        out = before.copy()
        w,h = self.box
        for n,photo in enumerate(photos):
            j = i-self.starts[n]
            if j<0:
                continue
            if photo.mode!="RGB":
                raise ValueError("四卡使用 RGB 图")
            face = photo if photo.size==self.box else ImageOps.fit(photo,self.box,Image.Resampling.LANCZOS)
            if j>=self.travel-1:
                out.paste(face,self.offsets[n])
                continue
            t = j/(self.travel-1)
            if j<=self.face.last:
                face = self.face.render(face,j)
            rim = round(self.border*(1-_smooth((t-.76)/.1)))
            if rim:
                face = ImageOps.expand(face.crop((rim,rim,w-rim,h-rim)),rim,"white")
            if .79<t<1 and self.blur:
                face = face.filter(ImageFilter.GaussianBlur(self.blur*math.sin(math.pi*(t-.79)/.21)**2))
            if t>=.84:
                out.paste(face,self.offsets[n])
            else:
                layer = Image.new("RGBA",self.size)
                layer.paste(face,(w//2,h//2))
                layer = self.motion[n].apply(layer,t)
                out.paste(layer,mask=layer.getchannel("A"))
        return out


class GrayInset(_Wipe):
    """The desaturated wide shot and the color print arrive from opposite edges."""

    def __init__(self, size, frames, *, scale=.76, flash=.36):
        super().__init__(size,frames,0)
        self.scale = number(scale,"scale",.25,.95)
        self.flash = number(flash,"flash",0,1)
        number(frames,"frames",8,2**31-1,True)

    def _mix(self, before, after, i):
        t = i/self.last
        arrive = 1-(1-min(1,t/.46))**3
        release = _smooth((t-.70)/.3)
        w,h = self.size
        base = ImageEnhance.Color(after).enhance(.07+.93*release)
        base = ImageEnhance.Brightness(base).enhance(.68+.32*release)
        frame = before.copy()
        frame.paste(base, (round(-w*(1-arrive)),0))
        factor = self.scale+(1-self.scale)*release
        box = max(1,round(w*factor)), max(1,round(h*factor*.75+h*.25*release))
        x,y = round((w-box[0])/2+w*(1-arrive)), (h-box[1])//2
        if x<w:
            shadow = Image.new("L", self.size)
            shadow.paste(round(150*(1-release)), (x,y,x+box[0],y+box[1]))
            frame.paste(Image.new(frame.mode,self.size,"black"),mask=shadow.filter(
                ImageFilter.GaussianBlur(.018*min(w,h))))
            frame.paste(ImageOps.fit(after,box,Image.Resampling.LANCZOS),(x,y))
        strength = self.flash*max(0,1-abs(t-.84)/.12)
        return Image.blend(frame,Image.new(frame.mode,self.size,"white"),strength)
