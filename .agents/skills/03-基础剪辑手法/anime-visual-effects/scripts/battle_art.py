"""Independent RGBA helpers for hinged cutouts, ink flashes and travelling arcs."""
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from composite import _edge_color, _frame, _pair, _same_size
from effects import number


def ink(image, color="#648CFF", *, impact=False):
    """Tint the midtones or invert the ink with a steep, continuous response."""
    _frame(image)
    color = _edge_color({"color": color}, "ink")
    if type(impact) is not bool:
        raise ValueError("impact 需要布尔值")
    gray = image.convert("L")
    if impact:
        gray = gray.point(lambda v: max(0, min(255, 128 + 2*(128-v))))
    result = ImageOps.colorize(gray, "#06050D", "#FFFFFF", mid=color)
    result.putalpha(image.getchannel("A"))
    return result


def hinge(base, part, pivot, angle):
    """Rotate just the supplied part around a fixed pivot on a clean plate."""
    _same_size(base, part, False)
    if part.getchannel("A").getextrema() == (255, 255):
        raise ValueError("局部动作层需要透明区域")
    x, y = _pair(pivot, "pivot")
    center = (x * base.width, y * base.height)
    degrees = number(angle, "angle", -360, 360)
    moved = part.rotate(degrees, Image.Resampling.BICUBIC, center=center)
    return Image.alpha_composite(base, moved)


def energy(size, phase, origin, *, target=None, radius=.12, color="#9B53FF", release=.6):
    """Return a straight-alpha layer. Phase 0 and 1 are transparent."""
    if (not isinstance(size, (list, tuple)) or len(size) != 2 or
            any(type(n) is not int or n < 2 for n in size)):
        raise ValueError("size 需要两个不小于 2 的整数")
    p = number(phase, "phase", 0, 1)
    start = number(release, "release", .01, .99)
    peak = min(size) * number(radius, "radius", .001, 1)
    color = _edge_color({"color": color}, "energy")
    x, y = (v*(n-1) for v, n in zip(_pair(origin, "origin"), size))
    if target is not None:
        tx, ty = (v*(n-1) for v, n in zip(_pair(target, "target"), size))
        if (x, y) == (tx, ty):
            raise ValueError("放电终点需要与光源分离")
    layer = Image.new("RGBA", size)
    if p in (0, 1):
        return layer

    charge = min(1., p/start)
    discharge = max(0., (p-start)/(1-start))
    # Strike after 3/4 of the release interval; leave a tail to fade in place.
    reach = min(1., discharge / .75)
    opacity = charge * min(1., (1-discharge)*4)
    r = max(1., peak * charge * (1-.65*reach))
    stroke = max(1, round(.05*peak))
    core = Image.new("L", size)
    draw = ImageDraw.Draw(core)
    draw.ellipse((x-r*.48, y-r*.48, x+r*.48, y+r*.48), fill=255)
    # Modulate a closed path continuously so nonsequential sampling stays stable.
    points = []
    for i in range(97):
        a = math.tau*i/96
        d = r*(1 + .09*math.sin(7*a-27*p) + .05*math.cos(19*a+38*p))
        points.append((x+d*math.cos(a), y+d*math.sin(a)))
    draw.line(points, fill=225, width=stroke, joint="curve")
    if target is not None and reach:
        dx, dy = tx-x, ty-y
        length = math.hypot(dx, dy)
        path = []
        for i in range(49):
            u = i/48
            wiggle = math.sin(47*u+21*p) + .6*math.cos(113*u-37*p)
            offset = math.sin(math.pi*u)*wiggle*min(.15*peak, .05*length)*reach
            path.append((x+u*reach*dx-offset*dy/length, y+u*reach*dy+offset*dx/length))
        path[0] = (round(x), round(y))
        path[-1] = (round(x+reach*dx), round(y+reach*dy))
        draw.line(path, fill=255, width=stroke, joint="curve")
    halo = core.filter(ImageFilter.GaussianBlur(.24*peak))
    rim = core.filter(ImageFilter.GaussianBlur(stroke))
    layer.paste(color, (0, 0, *size))
    layer.putalpha(ImageChops.add(halo, rim, scale=.75))
    hot = Image.new("RGBA", size, "white")
    hot.putalpha(core)
    layer.alpha_composite(hot)
    layer.putalpha(layer.getchannel("A").point(lambda v: round(v*opacity)))
    return layer
