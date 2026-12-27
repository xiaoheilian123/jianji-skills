"""Full-frame pullbacks. Time in frames, speed in log magnification per second."""
from bisect import bisect_right
from pathlib import Path
import sys
import math
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
sys.path.insert(0, str(skill_dir("anime-visual-effects") / "scripts"))
from effects import number
from optics import Optical


def zoom_blur(speed, shutter=0.014, limit=0.09):
    """Projected radial trail relative to the optical center. Independent of fps."""
    shutter = number(shutter, "shutter", 0, 1)
    limit = number(limit, "limit", 0, .5)
    if not math.isfinite(speed):
        raise ValueError("speed must be finite")
    return min(limit, abs(speed)*shutter)


class Pullback:
    """points = [start, peak0, ..., peakN, exclusive_stop]. No hidden frame cache."""
    def __init__(self, points, fps, *, amount=.80, shutter=.014, limit=.09):
        self.points = tuple(points)
        if (len(self.points)<3 or self.points[0]!=0
                or any(type(i) is not int for i in self.points)
                or any(b-a<2 for a,b in zip(self.points,self.points[1:]))):
            raise ValueError("帧界须从零起，包含各主图帧和段尾，每两点至少相隔两帧")
        self.fps = number(fps, "fps", 1, 240)
        self.amount = number(amount, "amount", 0, 4)
        zoom_blur(0, shutter, limit)
        self.shutter, self.limit = shutter, limit

    def layers(self, i):
        """Return (index, opacity over previous, zoom, radial distance) back to front."""
        p = self.points
        number(i, "i", 0, p[-1]-1, True)
        j = bisect_right(p,i)-1
        out = []
        for k in range(max(0,j-1),min(len(p)-2,j+1)):
            a,peak,b = p[k:k+3]
            t = (i-a)/(b-a)
            u = min(1., (i-a)/(peak-a))
            opacity = 1. if not k else u*u*(3-2*u)
            if not opacity:
                continue
            zoom = 1+self.amount*(1-t)**2
            speed = 2*self.amount*(1-t)*self.fps/((b-a)*zoom)
            out.append((k,opacity,zoom,zoom_blur(speed,self.shutter,self.limit)))
        return out

    def render(self, i, photo, *, center=(.5,.5), samples=7):
        """photo(k) supplies a same-size RGB image. Custom compositors can use layers()."""
        x,y = (number(t,"center",0,1) for t in center)
        number(samples, "samples", 2, 24, True)
        result = None
        for k,opacity,z,d in self.layers(i):
            src = photo(k)
            if src.mode!='RGB' or (result is not None and src.size!=result.size):
                raise ValueError("照片须为同尺寸 RGB")
            w,h = src.size
            img = src.transform((w,h),Image.Transform.AFFINE,
                                (1/z,0,x*w*(1-1/z),0,1/z,y*h*(1-1/z)),
                                Image.Resampling.BILINEAR)
            if d>1.e-6:
                blur=Optical("radial_blur",dict(center=[x,y],distance=d,samples=samples))
                img=blur.apply(img.convert("RGBA"),1.).convert("RGB")
            result = img if result is None else Image.blend(result,img,opacity)
        return result


def flash_hold(frame, first, stop, peak=1.):
    """Return white alpha and whether the independent foreground still belongs on top."""
    if any(type(i) is not int or i<0 for i in (frame,first,stop)) or stop-first<2:
        raise ValueError("闪白须按帧给出，至少两帧")
    peak=number(peak,"peak",0,1)
    if not first<=frame<stop:
        return 0., frame<stop
    x=abs(2*(frame-first)-(stop-first-1))/max(1,stop-first-1)
    return peak*(1-.18*x*x),True
