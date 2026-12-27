"""Import a self-contained static GLB, save a new studio scene, reopen and render."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np


def finished(status):
    if "FINISHED" not in status:
        raise RuntimeError(f"Blender operation failed: {status}")


def inspect_scene():
    bpy.context.view_layer.update()
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    positions = []
    triangles = 0
    for obj in meshes:
        data = obj.data
        xyz = np.empty((len(data.vertices), 3), dtype=np.float32)
        data.vertices.foreach_get('co', xyz.ravel())
        matrix = np.asarray(obj.matrix_world)
        positions.append(xyz @ matrix[:3, :3].T + matrix[:3, 3])
        triangles += len(data.loop_triangles)
    if not triangles:
        raise ValueError("No triangles found")
    points = np.concatenate(positions)
    span = np.ptp(points, axis=0)
    if not np.isfinite(span).all() or not span.max():
        raise ValueError("Invalid mesh extent")
    stats = dict(mesh_objects=len(meshes), meshes=len({o.data for o in meshes}),
                 triangles=triangles, materials=len({m for o in meshes for m in o.data.materials if m}),
                 size_mm=(span * 1000).round(3).tolist())
    return stats, points


def studio(scene, points, args):
    yaw, pitch = map(math.radians, (args.yaw, args.pitch))
    back = Vector((math.sin(yaw)*math.cos(pitch), -math.cos(yaw)*math.cos(pitch), math.sin(pitch)))
    rotation = (-back).to_track_quat('-Z', 'Y')
    axes = rotation.to_matrix()
    local = points @ np.asarray(axes)
    low, high = local.min(axis=0), local.max(axis=0)
    center = axes @ Vector((low + high) / 2)
    span = float(max(high - low))
    scale = float(max((high - low)[:2])) * 1.14
    if scale <= 0:
        raise ValueError("The mesh is edge-on. Choose a different view.")
    rig = bpy.data.collections.new("Preview Studio")
    scene.collection.children.link(rig)
    camera = bpy.data.cameras.new("Camera")
    obj = bpy.data.objects.new("Camera", camera)
    rig.objects.link(obj)
    scene.camera = obj
    obj.location = center + back * (span * 3)
    obj.rotation_euler = rotation.to_euler()
    camera.type = 'ORTHO'
    camera.ortho_scale = scale
    camera.clip_start, camera.clip_end = span * .001, span * 10

    for name, offset, power, width, color in (
            ("Key", (-.85, 1.15, 1.35), 37, 1.3, (1, .91, .81)),
            ("Fill", (1, .45, 1.1), 16, 1.5, (.74, .86, 1)),
            ("Rim", (.55, .95, -.8), 38, .95, (1, .94, .83))):
        lamp = bpy.data.lights.new(name, 'AREA')
        lamp.shape = 'DISK'
        lamp.color, lamp.energy, lamp.size = color, power * span**2, width * span
        light = bpy.data.objects.new(name, lamp)
        rig.objects.link(light)
        light.location = center + (axes @ Vector(offset)) * span
        light.rotation_euler = (center - light.location).to_track_quat('-Z', 'Y').to_euler()

    scene.world = bpy.data.worlds.new("Soft daylight")
    scene.world.color = (.52, .55, .6)
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.render.film_transparent = args.transparent
    scene.render.resolution_x = scene.render.resolution_y = args.size
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA' if args.transparent else 'RGB'
    scene.render.filepath = '//preview.png'
    finished(bpy.ops.object.select_all(action='DESELECT'))
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                view = area.spaces.active
                view.shading.color_type = 'MATERIAL'
                view.overlay.show_overlays = False
                view.region_3d.view_rotation = rotation
                view.region_3d.view_location = center
                view.region_3d.view_distance = scale * 1.6
                view.region_3d.view_perspective = 'ORTHO'


def main():
    parser = argparse.ArgumentParser(prog="run.py preview")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--yaw", type=float, default=0)
    parser.add_argument("--pitch", type=float, default=0)
    parser.add_argument("--size", type=int, default=960)
    parser.add_argument("--transparent", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    src = args.source.resolve(strict=True)
    out = args.output.resolve()
    if src.suffix.lower() != ".glb" or not src.is_file():
        raise ValueError("Expected a .glb file")
    if not 64 <= args.size <= 8192 or not math.isfinite(args.yaw) or not -90 <= args.pitch <= 90:
        raise ValueError("Use a finite yaw, pitch in [-90,90], size in [64,8192]")
    if out.exists():
        raise FileExistsError(f"Choose a new output directory: {out}")
    with src.open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    finished(bpy.ops.wm.read_factory_settings(use_empty=True))
    finished(bpy.ops.import_scene.gltf(filepath=str(src)))
    before, points = inspect_scene()
    studio(bpy.context.scene, points, args)
    del points
    out.mkdir(parents=True, exist_ok=False)
    project = out / (src.stem + '.blend')
    finished(bpy.ops.wm.save_as_mainfile(filepath=str(project), relative_remap=False))
    finished(bpy.ops.wm.open_mainfile(filepath=str(project), load_ui=False, use_scripts=False))
    after, _ = inspect_scene()
    if before != after or not bpy.context.scene.camera:
        raise RuntimeError(f"Scene changed on reopening: {before} -> {after}")
    png = out / "preview.png"
    bpy.context.scene.render.filepath = str(png)
    finished(bpy.ops.render.render(write_still=True))
    if not project.stat().st_size or not png.stat().st_size:
        raise RuntimeError("Empty output")
    report = dict(version=bpy.app.version_string, source=src.name, sha256=digest,
                  imported=before, reopened=after, yaw=args.yaw, pitch=args.pitch,
                  pixels=args.size, transparent=args.transparent)
    (out / "check.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Verified", after)


if __name__ == "__main__":
    main()
