"""Project textured photo planes with the existing camera, or bend one assembled wall."""
from dataclasses import dataclass
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
sys.path[:0] = [str(skill_dir(name) / "scripts")
                for name in ("anime-motion-design", "anime-visual-effects")]
from effects import number
from motion import _turn
from space_camera import Camera


def _check_image(image):
    if not isinstance(image, Image.Image) or image.mode not in ("RGB", "RGBA") or min(image.size) < 1:
        raise ValueError("需要非空的 RGB 或 RGBA 画面")


@dataclass(frozen=True)
class Photo:
    """Front-facing XY plane. Width includes the optional border. Positive angles turn clockwise."""
    image: Image.Image
    center: tuple
    width: float
    angle: float = 0

    def __post_init__(self):
        _check_image(self.image)
        if not isinstance(self.center, (tuple, list)) or len(self.center) != 3:
            raise ValueError("照片中心需要三个世界坐标")
        for value in self.center:
            number(value, "center", -1e5, 1e5)
        number(self.width, "width", 1e-6, 1e4)
        number(self.angle, "angle", -1e6, 1e6)


def camera_at(stops, size, fps, frame, *, focal=None, easing="ease_in_out"):
    """Pick a shared endpoint once. Each stop is (absolute frame, eye, yaw/pitch/roll)."""
    if len(stops) < 2 or any(len(stop) != 3 or type(stop[0]) is not int for stop in stops):
        raise ValueError("至少给出两组相机帧号、位置和角度")
    if stops[0][0] < 0 or any(a[0] >= b[0] for a, b in zip(stops, stops[1:])):
        raise ValueError("相机落点帧号须非负且严格递增")
    number(frame, "frame", stops[0][0], stops[-1][0], True)
    for (a, eye, angles), (b, end, end_angles) in zip(stops, stops[1:]):
        if frame <= b:
            spec = dict(start=list(eye), end=list(end), angles=list(angles),
                        end_angles=list(end_angles), easing=easing)
            if focal is not None:
                spec["focal"] = focal
            return Camera(spec, size, fps, b-a+1), frame-a


def spiral_photos(images, progress, *, turns=1.15, phase=0, radius=1.72, width=.88, depth=3):
    """The first card stays at the center. Reverse progress to open the array."""
    if len(images) < 2:
        raise ValueError("螺旋需要一张中心图和至少一张外图")
    number(progress, "progress", 0, 1)
    number(phase, "phase", -36000, 36000)
    number(turns, "turns", -8, 8)
    number(radius, "radius", .01, 1000)
    number(width, "width", .01, 1000)
    number(depth, "depth", .02, 1000)
    cards = [Photo(images[0], (0, 0, depth), width)]
    remain = 1-progress
    if remain < .001:
        return cards
    for index, image in enumerate(images[1:], 1):
        u = index / (len(images)-1)
        angle = phase + 360*turns*u + 155*progress
        c, s = _turn(angle)
        r = radius*(.36+.64*u)*remain
        cards.append(Photo(image, (r*c, r*s, depth*(1+.16*u)), width*.72*remain, angle+90))
    return cards


def _spline(points):
    """Join the projected centers smoothly, including both end points."""
    padded = [points[0], *points, points[-1]]
    curve = []
    for a,b,c,d in zip(padded, padded[1:], padded[2:], padded[3:]):
        for j in range(24):
            t = j/24
            q = b+.5*t*((c-a)+t*((2*a-5*b+4*c-d)+t*(3*(b-c)+d-a)))
            curve.append(tuple(q))
    return [*curve, tuple(points[-1])]


def _surface(photo, margin, extra):
    face = photo.image.convert("RGBA")
    if margin:
        face = ImageOps.expand(face, margin, fill="#fffef7")
    if extra:
        # The peg, like the border, shares the image transform. The rope passes at y=extra.
        face = ImageOps.expand(face, (0, extra, 0, 0), fill=(0,0,0,0))
        draw = ImageDraw.Draw(face)
        x, w = face.width//2, max(1, round(extra*.29))
        draw.rectangle((x-w, 0, x+w, 2*extra-1), fill="#ac5526")
        draw.rectangle((x-w, 0, x, 2*extra-1), fill="#e5994c")
        draw.line((x-w, extra-1, x+w, extra-1), fill="#503421", width=max(1,w//3))
    return face


def project_photos(camera, frame, photos, *, rope=False, trace=False, border=.035):
    """Render one RGBA overlay. Input order controls the cord and equal-depth painting."""
    number(frame, "frame", 0, camera.frames-1, True)
    number(border, "border", 0, .25)
    if not photos or type(rope) is not bool or type(trace) is not bool:
        raise ValueError("照片不能为空，rope 和 trace 需要布尔值")
    r,t = camera.pose(frame)
    ox, oy = camera.center
    k = np.array([[camera.focal, 0, ox], [0, camera.focal, oy], [0, 0, 1]])
    pins, centers, layers = [], [], []
    for photo in photos:
        margin = round(min(photo.image.size)*border)
        w, h = (v+2*margin for v in photo.image.size)
        extra = max(1, round(min(w,h)*.09)) if rope else 0
        c,s = _turn(photo.angle)
        # Derivatives in camera coordinates per pixel of the source texture.
        du, dv = ((photo.width/w)*r @ np.array([[c,-s],[s,c],[0,0]])).T
        center = r @ photo.center + t
        pin = center-dv*h/2
        top = pin-du*w/2-dv*extra
        corners = [top, top+w*du, top+w*du+(h+extra)*dv, top+(h+extra)*dv]
        if min(p[2] for p in corners) < .01 or photo.center[2] <= -(r.T @ t)[2]:
            raise ValueError("相机越过照片或近裁面，后移相机或减小角度")
        for path, point in ((pins,pin), (centers,center)):
            path.append(camera.center+camera.focal*point[:2]/point[2])
        visible = camera.visible([p.tolist() for p in corners])
        if not visible:
            continue
        x, y = np.floor(np.min(visible,axis=0)).astype(int).tolist()
        right, bottom = np.ceil(np.max(visible,axis=0)).astype(int).tolist()
        if right <= x or bottom <= y:
            continue
        # Inverse map from the clipped destination box back to the full texture.
        matrix = np.linalg.inv(k @ np.column_stack((du,dv,top)))
        matrix[:,2] += x*matrix[:,0]+y*matrix[:,1]
        if abs(matrix[2,2]) < 1e-12:
            raise ValueError("照片投影退化，请调整相机角度")
        params = tuple((matrix/matrix[2,2]).flat[:8])
        layers.append((photo, margin, extra, (x,y), (right-x,bottom-y), params))

    overlay = Image.new("RGBA",camera.size)
    draw = ImageDraw.Draw(overlay)
    if rope:
        draw.line([(0, pins[0][1]), *map(tuple,pins), (overlay.width,pins[-1][1])],
                  fill="#fff6e1", width=max(1,round(.009*min(camera.size))))
    if trace and len(centers) > 1:
        draw.line(_spline(centers), fill=(255,255,255,215), width=max(1,round(.004*min(camera.size))))
    # All planes are parallel in world space. View-space center depth would reorder
    # overlapping photos incorrectly as the camera pans.
    for photo, margin, extra, pos, size, params in sorted(layers,key=lambda row: -row[0].center[2]):
        face = _surface(photo,margin,extra)
        patch = face.transform(size, Image.Transform.PERSPECTIVE, params, Image.Resampling.BICUBIC)
        overlay.alpha_composite(patch,pos)
    return overlay


def bend_wall(wall, amount):
    """A single inverse mesh for an already composited mosaic, including the gutters."""
    _check_image(wall)
    number(amount, "amount", -1, 1)
    wall = wall.convert("RGBA")
    if amount == 0:
        return wall
    w,h = wall.size
    theta = abs(amount)*1.22
    def edge(x):
        u = 2*x/w-1
        # Cylindrical horizontal spacing; compress height at the receding edge.
        src = .5*w*(1+math.asin(math.sin(theta)*u)/theta)
        dy = .24*h*abs(amount)*(u*u if amount > 0 else 1-u*u)
        return src, -dy, src, h+dy

    mesh = []
    step = max(1,round(w/192))
    for x in range(0,w,step):
        end = min(w,x+step)
        a,b,c,d = edge(end)
        mesh.append(((x,0,end,h), (*edge(x), c,d,a,b)))
    return wall.transform(wall.size, Image.Transform.MESH, mesh, Image.Resampling.BICUBIC)
