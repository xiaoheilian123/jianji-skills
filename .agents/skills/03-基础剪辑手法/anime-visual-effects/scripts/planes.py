"""World-space strips and a luminous, independently composited rectangle."""
from PIL import Image, ImageChops, ImageFilter

from effects import number
from quad import coverage


def strip(a, b, count, gap, z, step):
    """Split a cross-section edge and extrude the pieces along positive Z."""
    near, far = z+step*gap/2, z+step*(1-gap/2)
    def at(u):
        return tuple(i+(j-i)*u/count for i,j in zip(a,b))
    for i in range(count):
        p, q = at(i+gap/2), at(i+1-gap/2)
        yield ((*p,near),(*q,near),(*q,far),(*p,far))


class Door:
    def __init__(self, spec, depth, frames):
        if not isinstance(spec, dict) or spec.keys()-{
                "z","x","bottom","width","height","glow","strength","first","fade","cover"}:
            raise ValueError("光门参数错误")
        self.z = number(spec.get("z",depth),"z",.01,1e5)
        x = number(spec.get("x",0),"x",-1e5,1e5)
        y = number(spec.get("bottom",0),"bottom",-1e5,1e5)
        half = number(spec.get("width",1.45),"width",.01,1e4)/2
        top = y-number(spec.get("height",3.1),"height",.01,1e4)
        self.corners = [(x-half,top,self.z),(x+half,top,self.z),
                        (x+half,y,self.z),(x-half,y,self.z)]
        self.glow = number(spec.get("glow",.035),"glow",0,.5)
        self.strength = number(spec.get("strength",.85),"strength",0,1)
        self.first = number(spec.get("first",0),"first",0,frames-1,True)
        self.fade = number(spec.get("fade",0),"fade",0,frames-self.first,True)
        self.cover = spec.get("cover",False)
        if type(self.cover) is not bool:
            raise ValueError("cover 需要布尔值")

    def core(self, camera, frame):
        return coverage(camera.size,[(255,camera.project(self.corners,frame))])

    def check(self, camera):
        if not self.cover:
            return
        # Verify plane is ahead throughout. A back-facing door after a crossing is invalid.
        for i in range(self.first, camera.frames):
            r,t = camera.pose(i)
            if -(r.T@t)[2] >= self.z:
                raise ValueError(f"第 {i} 帧相机已越过光门")
        if self.core(camera,camera.frames-1).getextrema()[0] != 255:
            raise ValueError("末帧光门未全遮，调整镜头终点、门宽高或关闭 cover 单用")

    def apply(self, image, camera, frame):
        if frame < self.first:
            return image
        core = self.core(camera,frame)
        alpha = core
        if self.glow and self.strength:
            # Blur coverage, not RGB inside the rectangle. Spill extends into empty pixels.
            radius = self.glow*min(camera.size)
            halo = core.filter(ImageFilter.GaussianBlur(radius))
            soft = core.filter(ImageFilter.GaussianBlur(radius*.25))
            halo = Image.blend(halo,soft,.32).point(lambda a: round(self.strength*a))
            alpha = ImageChops.screen(core,halo)
        if frame+1 < self.first+self.fade:
            opacity = (frame+1-self.first)/self.fade
            alpha = alpha.point(lambda a: round(a*opacity))
        layer = Image.new("RGBA",camera.size,"white")
        layer.putalpha(alpha)
        return Image.alpha_composite(image,layer)
