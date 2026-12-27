"""Bake a solve_camera.py track into a new, empty Blender scene."""
import argparse
import json
import math
from pathlib import Path
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Matrix, Vector
import numpy as np

# World right/down/forward -> Blender X/Y/Z. Local camera looks down -Z.
WORLD = Matrix(((1,0,0), (0,0,1), (0,-1,0)))
LOCAL = Matrix.Diagonal((1,-1,-1))


def finished(status):
    if "FINISHED" not in status:
        raise RuntimeError(f"Blender operation failed: {status}")


def camera_matrix(pose):
    rot, shift = np.asarray(pose["R"], float), np.asarray(pose["t"], float)
    if (rot.shape != (3,3) or shift.shape != (3,) or not np.isfinite(shift).all() or
            not np.isfinite(rot).all() or not np.allclose(rot @ rot.T, np.eye(3), atol=1e-6)
            or np.linalg.det(rot) < 0):
        raise ValueError("Expected a right-handed rotation and a finite translation")
    axes = WORLD @ Matrix(rot.T)
    return -(axes @ Vector(shift)), (axes @ LOCAL).to_quaternion()


def main():
    parser = argparse.ArgumentParser(description="Import a calibrated ground-camera track")
    parser.add_argument("camera", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    path, out = args.camera.absolute(), args.output.absolute()
    for p in (path, out):
        if p.is_reserved() or p.as_posix().startswith("//") or ":" in str(p)[len(p.drive):]:
            raise ValueError("Use local paths")
    if (not path.is_file() or path.suffix.lower() != ".json" or not out.parent.is_dir()
            or out.exists() or out.is_symlink()):
        raise ValueError("Expected a camera JSON and a new output directory")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    w, h, fps, focal = (data[k] for k in ("width", "height", "fps", "focal"))
    cx, cy = data["principal"]
    poses = data["poses"]
    if (not 1 <= fps <= 240 or not 0 < focal <= 100*w or not 0 <= cx < w or not 0 <= cy < h
            or not poses or any(type(n) is not int or n < 4 for n in (w, h))):
        raise ValueError("Invalid camera intrinsics, frame rate or poses")
    finished(bpy.ops.wm.read_factory_settings(use_empty=True))
    scene = bpy.context.scene
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100
    scene.render.fps, scene.render.fps_base = round(fps), round(fps)/fps
    scene.frame_start, scene.frame_end = 1, len(poses)
    lens = bpy.data.cameras.new("Tracked Camera")
    lens.sensor_fit, lens.sensor_width = "HORIZONTAL", 36
    lens.lens, lens.shift_x, lens.shift_y = 36*focal/w, (.5-cx/w), (cy-h*.5)/w
    camera = bpy.data.objects.new("Tracked Camera", lens)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.rotation_mode = "QUATERNION"
    previous = None
    for n, pose in enumerate(poses, 1):
        center, rotation = camera_matrix(pose)
        if previous is not None and previous.dot(rotation) < 0:
            rotation.negate()
        previous = rotation
        camera.location = center
        camera.rotation_quaternion = rotation
        for prop in ("location", "rotation_quaternion"):
            if not camera.keyframe_insert(data_path=prop, frame=n):
                raise RuntimeError(f"Failed to key {prop} on frame {n}")
    for channel in camera.animation_data.action.fcurves:
        for key in channel.keyframe_points:
            key.interpolation = "LINEAR"

    out.mkdir()
    scene.frame_set(1)
    project = out / "camera.blend"
    finished(bpy.ops.wm.save_as_mainfile(filepath=str(project)))
    finished(bpy.ops.wm.open_mainfile(filepath=str(project), load_ui=False, use_scripts=False))
    scene = bpy.context.scene
    render = scene.render
    if (scene.frame_end != len(poses) or (render.resolution_x, render.resolution_y) != (w,h)
            or not math.isclose(render.fps/render.fps_base, fps, rel_tol=1e-6)):
        raise RuntimeError("Frame count, resolution or frame rate changed on reopen")
    # Check extrinsics, sensor fit and principal point with off-axis rays on every frame.
    error = 0.
    for n, pose in enumerate(poses, 1):
        scene.frame_set(n)
        for x, y in ((0,0), (-.3,.15), (.28,-.21)):
            xyz = np.array(pose["R"]).T @ (np.array([x,y,1.])*6 - pose["t"])
            ndc = world_to_camera_view(scene, scene.camera, WORLD @ Vector(xyz))
            err = math.hypot(w*ndc.x - (cx+x*focal), h*(1-ndc.y) - (cy+y*focal))
            if ndc.z <= 0 or not math.isfinite(err) or err > .05:
                raise RuntimeError(f"Reprojection failed on frame {n}: {err} px")
            error = max(error, err)
    result = dict(blender=bpy.app.version_string, frames=len(poses), max_error_px=error)
    (out / "check.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
