"""Compile stills into independently editable photo, face and graphic layers."""
from fractions import Fraction
from pathlib import Path
import sys

from PIL import Image, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(name) / "scripts") for name in
                ("anime-beat-motion", "anime-mask-beat", "anime-storyboard-edit")]
import band_flash as flash
import flash_in
from composite import _pair
from effects import number
from roughcut import local_file
from visual_edit import fields

MOVE = {"direction", "distance", "entry_frames", "easing", "blur", "tilt", "opacity"}
FLIP = {"axis", "direction", "entry_frames", "exit_frames", "perspective", "easing"}


def flip_motion(options, length, fps, center):
    """The exclusive exit edge is the next card's first, fully edge-on, frame."""
    axis = options.get("axis", "y")
    sign = options.get("direction", 1)
    if axis not in ("x", "y") or type(sign) is not int or sign not in (-1, 1):
        raise ValueError("翻卡轴用 x 或 y，方向用 1 或 -1")
    default = min(round(.5*fps), (length-1)//2)
    enter = number(options.get("entry_frames", default), "entry_frames", 0, length, True)
    leave = number(options.get("exit_frames", default), "exit_frames", 0, length, True)
    if enter+leave >= length or leave == 1 or not (enter or leave):
        raise ValueError("卡面至少完整展示一帧，出场需 2 帧以上或关闭，静止请用 flip=false")
    prop = "rotation_" + axis
    keys = {0: -90*sign if enter else 0, enter: 0}
    if leave:
        keys[length-leave] = 0
        keys[length] = 90*sign
    return dict(anchor=center, perspective=options.get("perspective", .25),
                easing=options.get("easing", "linear"),
                keyframes=[{"time": i/fps, prop: a} for i,a in keys.items()])


def camera(options, path, length, fps, size):
    """Use the established padded entry and blur. Only the plane tilt is new."""
    fields(options, MOVE)
    tilt = number(options.get("tilt", 9), "tilt", -25, 25)
    opacity = number(options.get("opacity", .5), "opacity", 0, 1)
    args = dict(direction="left", distance=.085, exposure=0, source=path.as_posix())
    args.update({k:v for k,v in options.items() if k not in ("tilt", "opacity")})
    layer, = flash_in.build(args, length, fps, *size)
    motion = layer["motion"]
    first, last = motion["keyframes"]
    first["opacity"] = opacity
    if tilt:
        axis = "rotation_x" if args["direction"] in ("up", "down") else "rotation_y"
        first[axis], last[axis] = tilt, 0
        # Extra overscan for the far edge of the tilted plane.
        motion["perspective"] = .25
        first["scale"] *= 1 + abs(tilt)/55
    return layer


def graphic(kind, options, duration, at=0):
    if not isinstance(options, dict) or "type" in options:
        raise ValueError(f"{kind} 请提供参数对象，不重复指定 type")
    return dict(graphic=dict(options, type=kind), at=at, start=0, end=duration)


def build(kind, spec, frames, fps, size, folder, out, index=0):
    """Prepare source-space crops before projecting them. Never crop after a flip."""
    photo = kind == "photo_move"
    fields(spec, {"images", "cuts"} | (MOVE if photo else FLIP | {
        "size", "center", "flip", "background", "electric_frame", "ring_text", "waveform"}))
    images = spec["images"]
    if not isinstance(images, list) or not images:
        raise ValueError("images 需要非空静帧列表")
    steps = [round(Fraction(i*frames, len(images))) for i in range(len(images)+1)]
    points = flash.cuts({"cuts": spec.get("cuts", steps)}, len(images), frames)
    if points[0] != 0 or points[-1] != frames:
        raise ValueError("翻卡与照片运镜须覆盖整段")
    move = {k:v for k,v in spec.items() if k in MOVE} if photo else spec.get("background")
    if photo or "background" in spec:
        fields(move, MOVE)
    flip = spec.get("flip", True)
    if not photo and (type(flip) is not bool or (not flip and spec.keys() & FLIP)):
        raise ValueError("flip 须为布尔值，关闭时请移除翻转参数")
    w, h = size
    center = list(_pair(spec.get("center", [.5,.5]), "center"))
    height = min(.64*h, .76*w*16/9)
    extent = list(_pair(spec.get("size", [height*9/16/w, height/h]), "size"))
    box = tuple(round(v*n) for v,n in zip(extent, size))
    origin = tuple(round(n*c-d/2) for n,c,d in zip(size, center, box))
    if not photo and (min(box) < 2 or any(min(c,1-c)+1e-9 < v/2 for c,v in zip(center,extent))):
        raise ValueError("卡面至少 2 像素且须完整落在画幅内")
    layers, faces = [], []
    if move is not None:
        black = flash.picture({"solid":"black"}, folder, out, size, 0)
        layers.append(dict(source=black.as_posix(), start=0, end=frames/fps, at=0))
    if "electric_frame" in spec:
        frame = spec["electric_frame"]
        if not isinstance(frame, dict) or frame.keys() & {"center", "size"}:
            raise ValueError("卡面框自动跟随中心和大小，请仅填写电光样式")
    for i, item in enumerate(images):
        a, b = points[i:i+2]
        entry = {"source":item} if isinstance(item, str) else item
        fields(entry, {"source", "focus"})
        focus = _pair(entry.get("focus", [.5,.5]), "focus")
        path = local_file(entry["source"], folder)
        stem = f"photo-{index:04}-{i:04}"
        with Image.open(path, formats=["PNG","JPEG","WEBP"]) as source:
            if getattr(source, "is_animated", False):
                raise ValueError("请先从动图选出一张静帧")
            image = ImageOps.exif_transpose(source).convert("RGBA")
            if move is not None:
                if image.getchannel("A").getextrema()[0] != 255:
                    raise ValueError("同源背景需要不透明底图")
                bg = out / (stem+"-bg.png")
                ImageOps.fit(image, size, Image.Resampling.LANCZOS, centering=focus).save(bg)
                layer = camera(move, bg, b-a, fps, size)
                layer["at"] = a/fps
                layers.append(layer)
            if photo:
                continue
            canvas = Image.new("RGBA", size)
            canvas.paste(ImageOps.fit(image, box, Image.Resampling.LANCZOS, centering=focus), origin)
            face = out / (stem+"-face.png")
            canvas.save(face)
        duration = (b-a)/fps
        motion = dict(motion=flip_motion(spec, b-a, fps, center)) if flip else {}
        faces.append(dict(source=face.as_posix(), start=0, end=duration, at=a/fps, **motion))
        if "electric_frame" in spec:
            params = dict(frame, center=center, size=extent)
            faces.append(dict(graphic("electric_frame", params, duration, a/fps), **motion))
    if "waveform" in spec:
        layers.append(graphic("waveform", spec["waveform"], frames/fps))
    layers.extend(faces)
    if "ring_text" in spec:
        layers.append(graphic("ring_text", spec["ring_text"], frames/fps))
    return layers
