"""Four-corner animation and antialiased coverage for projected planes."""
from bisect import bisect_right

from PIL import Image, ImageDraw, ImageFilter


def coverage(size, shapes, feather=0):
    """Rasterize a union of polygons, with brighter values on top at overlaps."""
    w,h = size
    field = Image.new("L",(w*2,h*2))
    draw = ImageDraw.Draw(field)
    for level, points in sorted(shapes, key=lambda pair: pair[0]):
        if level and len(points) >= 3:
            draw.polygon([(round(x*2),round(y*2)) for x,y in points],fill=level)
    result = field.resize(size,Image.Resampling.BOX)
    if feather:
        result = result.filter(ImageFilter.GaussianBlur(feather*min(size)))
    return result


def _cross(a, b):
    return a[0]*b[1] - a[1]*b[0]


def _edges(points):
    return [(x-u, y-v) for (x,y),(u,v) in zip(points[1:]+points[:1],points)]


def validate_span(start, end):
    # Each corner's signed turn is quadratic over a linear interpolation.
    # Check the internal minimum too, e.g. a 180-degree corner permutation.
    e, f = _edges(start), _edges(end)
    sign = 1 if _cross(e[0],e[1]) > 0 else -1
    delta = [(x-u, y-v) for (x,y),(u,v) in zip(f,e)]
    for i in range(4):
        a = sign*_cross(delta[i-1],delta[i])
        b = sign*(_cross(e[i-1],delta[i])+_cross(delta[i-1],e[i]))
        c = sign*_cross(e[i-1],e[i])
        if min(c,a+b+c) <= 1e-10 or (a > 0 and -2*a < b < 0 and c-b*b/(4*a) <= 1e-10):
            raise ValueError("四角蒙版须按同一环绕顺序排列，全程保持凸四边形")


class Quad:
    def __init__(self, keys, duration):
        if not isinstance(keys,list) or not keys:
            raise ValueError("quad 需要四角关键帧")
        self.times, self.points = [], []
        for key in keys:
            if not isinstance(key,dict) or key.keys() != {"time","points"}:
                raise ValueError("quad 关键帧需要 time 和 points")
            t, points = key["time"], key["points"]
            if (type(t) not in (int,float) or not 0 <= t <= duration
                    or (self.times and t <= self.times[-1])):
                raise ValueError("四角时间须在段内严格递增")
            if (not isinstance(points,list) or len(points)!=4 or
                    any(not isinstance(p,list) or len(p)!=2 or
                        any(type(x) not in (int,float) or not -8 <= x <= 8 for x in p)
                        for p in points)):
                raise ValueError("四角需要四组画幅坐标，每轴范围 −8 到 8")
            validate_span(self.points[-1] if self.points else points, points)
            self.times.append(t)
            self.points.append(points)

    def at(self,t):
        i = bisect_right(self.times,t)
        if not i or i == len(self.times):
            return self.points[0 if not i else -1]
        p = (t-self.times[i-1])/(self.times[i]-self.times[i-1])
        return [[x+(u-x)*p,y+(v-y)*p] for (x,y),(u,v) in zip(self.points[i-1],self.points[i])]
