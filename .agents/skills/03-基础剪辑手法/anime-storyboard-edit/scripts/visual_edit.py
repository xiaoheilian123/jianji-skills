"""Frame-accurate optional effects for the storyboard editor. All intervals are half-open."""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from fractions import Fraction
import csv
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

from roughcut import encoder, number, tool, verify_output

# -I deliberately excludes user directories. Only load known project skills.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(name) / "scripts")
                for name in ("anime-motion-design", "anime-visual-effects",
                             "anime-lyric-design", "anime-sound-design", "anime-mask-beat")]
from motion import Motion, SpeedCurve
from effects import Effects
from composite import Mask, MODES, TRANSITIONS, blend, transition


def fields(obj, allowed):
    if not isinstance(obj, dict):
        raise ValueError("需要 JSON 对象")
    unknown = obj.keys() - allowed
    if unknown:
        raise ValueError(f"不支持的字段: {sorted(unknown)}")


@dataclass
class Shot:
    path: Path | None
    start: Fraction
    end: Fraction
    sound: bool
    first: int
    stop: int
    rate: Fraction | None  # None for generated graphics and still PNG layers
    curve: SpeedCurve
    motion: Motion
    mask: Mask
    effects: Effects
    mode: str
    outgoing: str | None
    graphic: object | None = None

    def interval(self):
        return [self.first, self.stop]


GRAPHICS = {"ring_text", "electric_frame", "waveform", "tunnel", "shutter", "starburst", "music_player"}


def graphic_source(spec, size, resolve_file, at, duration, bin_dir, fps=None):
    if not isinstance(spec, dict):
        raise ValueError("graphic 需要对象")
    options = dict(spec)
    kind = options.pop("type")
    if kind == "music_player":
        from music_player import MusicPlayer
        if "font" in options:
            options["font"] = str(resolve_file(options["font"]))
        return MusicPlayer(options, size)
    if kind in ("shutter", "starburst"):
        from light_close import Starburst, Shutter
        factory = Starburst if kind == "starburst" else Shutter
        return factory(options, size, float(fps), round(duration*fps))
    if kind == "tunnel":
        from tunnel import Tunnel
        camera = options.get("camera", {})
        if not isinstance(camera, dict):
            raise ValueError("camera 需要对象")
        if "track" in camera:
            if camera.keys() != {"track"} or not isinstance(camera["track"], str):
                raise ValueError("跟踪相机只接受 track 文件路径，不能同时指定手动相机")
            path = resolve_file(camera["track"])
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            options["camera"] = dict(camera, track=data)
        return Tunnel(options, size, float(fps), round(duration*fps))
    if kind == "ring_text":
        from ring_text import RingText
        options["font"] = str(resolve_file(options["font"]))
        return RingText(options, size)
    if kind == "electric_frame":
        from electric_frame import ElectricFrame
        return ElectricFrame(options, size)
    if kind == "waveform":
        from audio_waveform import Waveform
        return Waveform(options, size, tool("ffmpeg", bin_dir), resolve_file, at, duration)
    raise ValueError(f"不支持的图形类型 {kind}")


def schedule(spec, fps, source, probe, resolve_file, bin_dir=None):
    fields(spec, {"width", "height", "fps", "clips", "audio", "layers", "note"})
    if not isinstance(spec.get("layers", []), list):
        raise ValueError("layers 需要数组")
    clips, layers = [], []
    cursor = Fraction(0)
    for is_layer, items in ((False, spec["clips"]), (True, spec.get("layers", []))):
        for i, item in enumerate(items):
            label = ("叠加层" if is_layer else "主镜头") + str(i + 1)
            try:
                common = {"source", "start", "end", "note", "speed_curve", "motion", "mask", "effects"}
                fields(item, common | ({"at", "blend", "dissolve_next", "graphic"} if is_layer else {"transition_out"}))
                start, end = number(item["start"]), number(item["end"])
                if start >= end:
                    raise ValueError("素材入点必须早于出点")
                name = item.get("source")
                graphic = None
                if "graphic" in item:
                    if "source" in item or start or "speed_curve" in item:
                        raise ValueError("图形层从 0 开始，不能同时指定 source 或变速")
                    path, sound, rate = None, False, None
                elif is_layer and isinstance(name, str) and name.lower().endswith(".png"):
                    if start or "speed_curve" in item:
                        raise ValueError("PNG 静帧图层须从 0 开始且不变速")
                    path, sound, rate = resolve_file(name), False, None
                    size = spec.get("width", 1920), spec.get("height", 1080)
                    with Image.open(path, formats=["PNG"]) as still:
                        if still.size != size or still.is_animated:
                            raise ValueError("需要与成片同尺寸的单帧 PNG")
                        still.load()
                else:
                    path, sound = source(item["source"], "video", end)
                    stream = probe(path)[0]["video"]
                    rate = stream.get("avg_frame_rate")
                    rate = max(fps, Fraction(rate)) if rate and rate != "0/0" else fps
                for key, kind in (("motion", dict), ("mask", dict), ("speed_curve", list)):
                    if key in item and not isinstance(item[key], kind):
                        raise ValueError(f"{key} 格式错误")
                curve = SpeedCurve(item.get("speed_curve"), float(end - start))
                duration = number(curve.duration) if "speed_curve" in item else end - start
                if "speed_curve" in item and sound and not is_layer and not spec.get("audio"):
                    raise ValueError("变速镜头带原声，请按成片时间准备 audio 总混，避免变速后声画错位")
                at = number(item["at"]) if is_layer else cursor
                first, stop = round(at * fps), round((at + duration) * fps)
                if stop <= first:
                    raise ValueError("不足一个输出帧")
                mode = item.get("blend", "normal")
                if not isinstance(mode, str) or mode not in MODES:
                    raise ValueError(f"不支持的混合模式 {mode}")
                kind = None
                if is_layer:
                    if stop > clips[-1].stop:
                        raise ValueError("图层超出主时间线")
                    if "graphic" in item:
                        size = spec.get("width", 1920), spec.get("height", 1080)
                        graphic = graphic_source(item["graphic"], size, resolve_file, first/fps,
                                                 (stop-first)/fps, bin_dir, fps)
                    if type(item.get("dissolve_next", False)) is not bool:
                        raise ValueError("dissolve_next 需要布尔值")
                    if item.get("dissolve_next"):
                        if i + 1 == len(items):
                            raise ValueError("末层没有下一层可叠化")
                        kind = "dissolve"
                    if layers and layers[-1].outgoing:
                        prev = layers[-1]
                        if not prev.first < first <= prev.stop - 2 or stop <= prev.stop:
                            raise ValueError("叠化层须依次开始和结束，交叠至少两帧")
                        if i > 1 and layers[-2].outgoing and first < layers[-2].stop:
                            raise ValueError("相邻两次图层叠化不能重叠")
                else:
                    cursor = at + duration
                    if "transition_out" in item:
                        trans = item["transition_out"]
                        fields(trans, {"type", "duration"})
                        kind = trans["type"]
                        if not isinstance(kind, str) or kind not in TRANSITIONS or i == len(items) - 1:
                            raise ValueError("转场类型无效或末镜没有下一镜")
                        cursor -= number(trans["duration"])
                        next_frame = round(cursor * fps)
                        if stop - next_frame < 2 or next_frame <= first:
                            raise ValueError("转场须至少两帧且短于当前镜头")
                        if clips and next_frame < clips[-1].stop:
                            raise ValueError("前后转场重叠")
                    if clips and clips[-1].stop >= stop:
                        raise ValueError("转场须短于下一镜头")
                shot = Shot(path, start, end, sound, first, stop, rate, curve,
                            Motion(item.get("motion", {}), float(duration)),
                            Mask(item.get("mask"), float(duration)),
                            Effects(item.get("effects", {}), float(duration), fps, stop-first, resolve_file),
                            mode, kind, graphic)
                (layers if is_layer else clips).append(shot)
            except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
                raise ValueError(f"{label}: {exc}") from exc
    return clips, layers


def audio_graph(clips, fps, mix, window=None):
    """Audio starts at input 1. Share the exact rounded video boundaries."""
    inputs, graph = [], []

    def samples(frame):
        return round(frame * 48000 / fps)

    input_index = 0
    for i, shot in enumerate(clips[:1] if mix else clips):
        count = samples(clips[-1].stop) if mix else samples(shot.stop) - samples(shot.first)
        if mix or shot.sound:
            inputs.extend(["-protocol_whitelist", "file"])
            if not mix:
                inputs.extend(["-ss", f"{float(shot.start):.9f}", "-t", f"{float(shot.end-shot.start):.9f}"])
            inputs.extend(["-i", str(mix or shot.path)])
            input_index += 1
            src = f"[{input_index}:a:0]aresample=48000:async=1:first_pts=0"
        else:
            src = "anullsrc=r=48000:cl=stereo"
        graph.append(f"{src},aformat=sample_fmts=fltp:channel_layouts=stereo,apad,"
                     f"atrim=end_sample={count},asetpts=N/SR/TB[a{i}]")
        if not i:
            previous = "a0"
            continue
        overlap = samples(clips[i-1].stop) - samples(shot.first)
        join = f"acrossfade=ns={overlap}" if overlap else "concat=n=2:v=0:a=1"
        graph.append(f"[{previous}][a{i}]{join}[sum{i}]")
        previous = f"sum{i}"
    if window:
        first, stop = map(samples, window)
        graph.append(f"[{previous}]atrim=start_sample={first}:end_sample={stop},asetpts=N/SR/TB[preview]")
        previous = "preview"
    return [*inputs, "-filter_complex", ";".join(graph), "-map", "0:v:0", "-map", f"[{previous}]"]


@contextmanager
def pipe(cmd, writing=False):
    # Keep stderr off the raw frame pipe, even on long or malformed sources.
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
        cmd, stdin=subprocess.PIPE if writing else subprocess.DEVNULL,
        stdout=subprocess.DEVNULL if writing else subprocess.PIPE, stderr=errors
    ) as proc:
        stream = proc.stdin if writing else proc.stdout
        try:
            with stream:
                yield stream
                if not writing:
                    while stream.read(1 << 20):
                        pass
        except BrokenPipeError as exc:
            errors.seek(0)
            raise ValueError(errors.read().decode("utf-8", "replace") or "FFmpeg 管道中断") from exc
        if proc.wait():
            errors.seek(0)
            raise ValueError(errors.read().decode("utf-8", "replace") or f"FFmpeg: {proc.returncode}")


@contextmanager
def decoder(ff, shot, size):
    w, h = size
    if shot.rate is None:
        if shot.graphic is None:
            with Image.open(shot.path, formats=["PNG"]) as png:
                still = png.convert("RGBA")
            sample = lambda t: still
        else:
            sample = shot.graphic.render
        render = shot.effects.renderer(lambda t: shot.motion.apply(sample(t), t))
        yield lambda t: shot.mask.apply(render(t), min(t, shot.curve.duration))
        return
    count = math.ceil((shot.end - shot.start) * shot.rate)
    filters = (f"fps={shot.rate}:start_time=0:eof_action=pass,tpad=stop_mode=clone:stop=1,"
               f"scale='max(2,trunc(min({w},{h}*dar)/2)*2)':"
               f"'max(2,trunc(min({h},{w}/dar)/2)*2)',format=rgba,"
               f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black@0,setsar=1")
    cmd = [ff, "-nostdin", "-v", "error", "-xerror", "-threads", "2", "-filter_threads", "1",
           "-protocol_whitelist", "file", "-ss", f"{float(shot.start):.9f}",
           "-t", f"{float(shot.end-shot.start):.9f}", "-i", str(shot.path),
           "-map", "0:v:0", "-an", "-vf", filters, "-frames:v", str(count),
           "-pix_fmt", "rgba", "-threads", "1", "-f", "rawvideo", "pipe:1"]
    with pipe(cmd) as stream:
        pos, image = -1, None

        def sample(t):
            nonlocal pos, image
            t = min(t, shot.curve.duration)
            index = min(count - 1, int(shot.curve.source_time(t) * float(shot.rate) + 1e-8))
            while pos < index:
                buf = stream.read(4 * w * h)
                if len(buf) != 4 * w * h:
                    raise ValueError(f"{shot.path} 解码帧不足，读取到 {pos + 1} 帧，需要第 {index + 1} 帧")
                pos += 1
                if pos == index:
                    image = Image.frombytes("RGBA", size, buf)
            return shot.motion.apply(image, t)

        render_frame = shot.effects.renderer(sample)

        def read(t):
            return shot.mask.apply(render_frame(t), min(t, shot.curve.duration))

        yield read


def compose(ff, size, fps, clips, layers, output, window=None, record=None):
    black = Image.new("RGBA", size, "black")
    with ExitStack() as cleanup:
        active = {}

        def frame(shot, n):
            key = id(shot)
            if key not in active:
                stack = cleanup.enter_context(ExitStack())
                active[key] = stack, stack.enter_context(decoder(ff, shot, size))
            stack, read = active[key]
            image = read(float((n - shot.first) / fps))
            if n + 1 == shot.stop:
                stack.close()
                del active[key]
            return image

        first, stop = window or (0, clips[-1].stop)
        # Replay active shots from their own start so temporal effects keep their history.
        warm = min(s.first for s in [*clips, *layers] if s.first <= first < s.stop)
        i = 0
        for n in range(warm, stop):
            while n >= clips[i].stop:
                i += 1
            shot = clips[i]
            result = blend(black, frame(shot, n), "normal")
            if shot.outgoing and n >= clips[i+1].first:
                following = clips[i+1]
                # Sample frame centers so a two-frame dissolve still has two blended frames.
                progress = (n - following.first + 0.5) / (shot.stop - following.first)
                other = blend(black, frame(following, n), "normal")
                result = transition(result, other, shot.outgoing, progress)
            consumed = None
            for j, layer in enumerate(layers):
                if j == consumed:
                    continue
                if layer.first <= n < layer.stop:
                    current = blend(result, frame(layer, n), layer.mode)
                    if layer.outgoing and n >= layers[j+1].first:
                        # Both alternatives see the same background. Stacking two
                        # feathered mattes instead would darken the seam mid-fade.
                        consumed = j + 1
                        following = layers[consumed]
                        progress = (n - following.first + .5) / (layer.stop - following.first)
                        other = blend(result, frame(following, n), following.mode)
                        current = transition(current, other, layer.outgoing, progress)
                    result = current
            if n >= first:
                raw = result.tobytes()
                if record:
                    incoming = i + 1 < len(clips) and n >= clips[i+1].first
                    record(n, i + int(incoming), raw)
                output.write(raw)


def audit_writer(stack, folder, spec, clips, layers, fps):
    folder.mkdir()
    (folder / "核查").mkdir()
    def table(name):
        return csv.writer(stack.enter_context((folder / name).open("x", encoding="utf-8", newline="")))
    frames, hashes = table("帧映射.csv"), table("核查/压前摘要.csv")
    frames.writerow(["帧", "成片秒", "镜号", "镜头参数", "图层参数"])
    def fingerprints(rows):
        return [hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest() for row in rows]
    main, overlay = fingerprints(spec["clips"]), fingerprints(spec.get("layers", []))

    def record(n, index, raw):
        inputs = [main[i] for i, clip in enumerate(clips) if clip.first <= n < clip.stop]
        active = [overlay[i] for i, layer in enumerate(layers) if layer.first <= n < layer.stop]
        frames.writerow([n, f"{float(n/fps):.9f}", index+1, "|".join(inputs), "|".join(active)])
        hashes.writerow([n, index+1, hashlib.sha256(raw).hexdigest()])
    return record


def render(spec, fps, source, probe, target, check, bin_dir, resolve_file, *, window=None, audit=None):
    size = spec.get("width", 1920), spec.get("height", 1080)
    clips, layers = schedule(spec, fps, source, probe, resolve_file, bin_dir)
    frames = clips[-1].stop
    duration = frames / fps
    mix = source(spec["audio"], "audio", duration)[0] if "audio" in spec else None
    if window:
        if not 0 <= window[0] < window[1] <= frames:
            raise ValueError("试剪区间越界或为空")
        frames = window[1] - window[0]
        duration = frames / fps
    if audit:
        audit = audit.absolute()
        if (audit.as_posix().startswith("//") or ":" in audit.as_posix()[len(audit.drive):]
                or audit.is_reserved() or audit.resolve() != audit or not audit.parent.is_dir()
                or audit.exists()):
            raise ValueError("核查目录已存在或不是安全的本机新路径")
    summary = dict(clips=len(clips), frames=frames, seconds=float(duration), fps=float(fps),
                   width=size[0], height=size[1], audio="mix" if mix else "original",
                   clip_frames=[s.interval() for s in clips], layer_frames=[s.interval() for s in layers])
    if window:
        summary.update(window=window, timeline_frames=clips[-1].stop)
    if not check:
        ff = tool("ffmpeg", bin_dir)
        encode = encoder(ff)
        cmd = [ff, "-nostdin", "-n", "-v", "error", "-xerror", "-f", "rawvideo",
               "-pixel_format", "rgba", "-video_size", f"{size[0]}x{size[1]}", "-framerate", str(fps),
               "-i", "pipe:0", *audio_graph(clips, fps, mix, window), *encode, "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)]
        with ExitStack() as stack:
            record = audit_writer(stack, audit, spec, clips, layers, fps) if audit else None
            output = stack.enter_context(pipe(cmd, writing=True))
            compose(ff, size, fps, clips, layers, output, window, record)
        verify_output(probe, target, *size, frames, fps, duration)
        summary["output"] = str(target)
    print(json.dumps(summary, ensure_ascii=False))
