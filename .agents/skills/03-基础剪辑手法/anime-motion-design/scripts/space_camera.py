"""Right/down/forward pinhole camera. Coordinates are canvas edges in pixels."""
import math

import numpy as np

from motion import _ease, _number, _object, _unit_list


def vector(values, n, label):
    if not isinstance(values, list) or len(values) != n:
        raise ValueError(f"{label} 需要 {n} 个坐标")
    result = np.array([_number(v, label) for v in values])
    if np.max(np.abs(result)) > 1e6:
        raise ValueError(f"{label} 坐标超出范围")
    return result


def clip(points, axis, boundary, sign):
    """Sutherland-Hodgman half-plane clip, including the camera near plane."""
    if not points:
        return []
    out = []
    a = points[-1]
    da = sign * (a[axis] - boundary)
    for b in points:
        db = sign * (b[axis] - boundary)
        if (da < 0) != (db < 0):
            u = da / (da - db)
            out.append(tuple(i + (j-i)*u for i,j in zip(a,b)))
        if db >= 0:
            out.append(b)
        a, da = b, db
    return out


class Camera:
    """Use one camera for the whole set. Pose indices are local output frames."""

    def __init__(self, spec, size, fps, frames):
        self.size = size
        self.frames = frames
        self.track = None
        if "track" in spec:
            _object(spec, {"track"}, "跟踪相机")
            data = spec["track"]
            if (not isinstance(data, dict) or (data["width"], data["height"]) != size
                    or abs(_number(data["fps"], "fps")-float(fps)) > 1e-5
                    or not isinstance(data["poses"], list) or len(data["poses"]) != frames):
                raise ValueError("跟踪画幅、帧率和姿态数须与段落一致")
            self.focal = _number(data["focal"], "focal")
            self.center = vector(data["principal"], 2, "principal")
            self.track = []
            for i, item in enumerate(data["poses"]):
                _object(item, {"R","t"}, "pose")
                rows = item["R"]
                if not isinstance(rows, list) or len(rows) != 3:
                    raise ValueError(f"第 {i} 帧需要 3×3 相机旋转矩阵")
                r = np.stack([vector(row, 3, "R") for row in rows])
                if np.max(np.abs(r @ r.T - np.eye(3))) > 1e-5 or np.linalg.det(r) < 0:
                    raise ValueError(f"第 {i} 帧相机旋转异常")
                self.track.append((r, vector(item["t"], 3, "t")))
        else:
            _object(spec, {"start","end","focal","center","angles","end_angles","easing"}, "手动相机")
            self.focal = _number(spec.get("focal", .68*size[0]), "focal")
            self.center = np.array(_unit_list(spec.get("center",[.5,.5]),2,"center"))*size
            self.start = vector(spec.get("start", [0,-1.5,0]), 3, "start")
            self.end = vector(spec.get("end",self.start.tolist()), 3, "end")
            self.a = vector(spec.get("angles",[0,0,0]), 3, "angles")
            self.b = vector(spec.get("end_angles",self.a.tolist()), 3, "end_angles")
            self.ease = _ease(spec.get("easing","linear"))
        if not 0 < self.focal <= 100*max(size):
            raise ValueError("相机像素焦距越界")

    def pose(self, frame):
        if not 0 <= frame < self.frames:
            raise ValueError("相机帧越界")
        if self.track is not None:
            return self.track[frame]
        p = self.ease(frame/max(1, self.frames-1))
        eye = (1-p)*self.start + p*self.end
        yaw, pitch, roll = np.radians((1-p)*self.a + p*self.b)
        cy, cp, cr = map(math.cos, (yaw,pitch,roll))
        sy, sp, sr = map(math.sin, (yaw,pitch,roll))
        r = (np.array([[cr,sr,0],[-sr,cr,0],[0,0,1]])
             @ np.array([[1,0,0],[0,cp,-sp],[0,sp,cp]])
             @ np.array([[cy,0,-sy],[0,1,0],[sy,0,cy]]))
        return r, -(r @ eye)

    def project(self, points, frame):
        r, t = self.pose(frame)
        return self.visible((np.asarray(points) @ r.T + t).tolist())

    def visible(self, camera_points):
        # Clip before perspective division to keep panel edges continuous as they pass the eye.
        points = clip(camera_points, 2, .01, 1)
        ox, oy = self.center.tolist()
        xy = [(ox+self.focal*x/z, oy+self.focal*y/z) for x,y,z in points]
        for axis, edge in enumerate(self.size):
            xy = clip(clip(xy, axis, 0, 1), axis, edge, -1)
        return xy if len(xy) >= 3 else []
