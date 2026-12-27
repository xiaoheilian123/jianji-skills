"""Create editable SRT, an optional transparent title track and an optional preview."""
import argparse
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from functools import lru_cache


def stamp(sec):
    n, ms = divmod(round(sec * 1000), 1000)
    m, s = divmod(n, 60)
    h, m = divmod(m, 60)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("plan", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--layer", action="store_true")
    cli.add_argument("--base", type=Path, help="Also composite onto a matching MP4 with AAC or no audio")
    cli.add_argument("--bin-dir", type=Path)
    args = cli.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    d = float(plan["duration"])
    if args.out.exists() or not plan["cues"] or not math.isfinite(d):
        raise ValueError("Need a new output folder and nonempty cues")
    lines, last = [], 0
    for i,c in enumerate(plan["cues"], 1):
        a,b = c["start"], c["end"]
        text = c["text"].strip()
        if (not text or not last <= a < b <= d or stamp(a) == stamp(b)
                or "\n\n" in text or "-->" in text):
            raise ValueError(f"Invalid or overlapping cue {i}")
        lines.append(f"{i}\n{stamp(a)} --> {stamp(b)}\n{text}\n")
        last = b
    if args.layer or args.base:
        from PIL import Image, ImageDraw, ImageFont
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        w,h,fps = plan["width"],plan["height"],plan["fps"]
        frames = round(d*fps)
        if not (1 <= fps <= 240 and frames > 0 and 1 <= w <= 8192 and 1 <= h <= 8192):
            raise ValueError("Invalid frame geometry")
        def tool(name):
            p = shutil.which(str(args.bin_dir.resolve() / name) if args.bin_dir else name)
            if not p:
                raise ValueError(f"Missing {name}")
            return p
        ff = [tool("ffmpeg"), "-nostdin", "-n", "-v", "error", "-xerror"]
        def verify(p):
            raw = subprocess.check_output([tool("ffprobe"), "-v", "error", "-protocol_whitelist", "file",
                                           "-select_streams", "V:0", "-show_streams", "-of", "json", p])
            s = json.loads(raw)["streams"][0]
            if ((s["width"],s["height"],int(s["nb_frames"])) != (w,h,frames)
                    or abs(float(s["duration"])-frames/fps) > .001):
                raise ValueError(f"Size, frame count or duration differs from plan: {p}")
        if args.base:
            verify(args.base.resolve(strict=True))
        @lru_cache(maxsize=80)
        def font(name, size):
            return ImageFont.truetype(str((args.plan.parent / name).resolve(strict=True)), size)
        words = []
        artwork = {"bilingual", "stripes", "spacing", "glow", "stroke", "shadow"}
        for cue in plan["cues"]:
            if "parts" in cue and artwork.intersection(cue):
                raise ValueError("Set title artwork on an individual part or an unsplit cue")
            parts = cue.get("parts", [cue])
            if "".join(p["text"] for p in parts).strip() != cue["text"].strip():
                raise ValueError("Parts do not spell cue text")
            for p in parts:
                a,b = p.get("start", cue["start"]), cue["end"]
                if not cue["start"] <= a < b or round(a*fps) >= round(b*fps):
                    raise ValueError("Invalid word timing")
                name = p.get("font", plan.get("font"))
                ft = font(name, p["size"])
                xy = p["x"], p["y"]
                style = dict(text=p["text"], font=ft, fill=p.get("color","#fff6e2"),
                             anchor="mm", stroke_width=1, stroke_fill="#171519")
                glyph = None
                if artwork.intersection(p):
                    from title_styles import styled_glyph
                    glyph, box = styled_glyph(p, ft, font, name, (w, h))
                else:
                    box = ImageDraw.Draw(Image.new("RGBA",(1,1))).textbbox(xy, **{k:v for k,v in style.items() if k not in ("fill","stroke_fill")})
                if box[0] < 0 or box[1] < 0 or box[2] > w or box[3] > h:
                    raise ValueError(f"Text exceeds canvas: {p['text']}")
                first, stop = round(a*fps), round(b*fps)
                spec = p.get("animation", cue.get("animation", {}))
                animation = None
                if spec != {} or glyph is not None:
                    from title_animation import TitleAnimation
                    animation = TitleAnimation(spec, fps, stop-first, xy, style, box, (w,h), glyph=glyph)
                words.append((first,stop,xy,style,animation))
    args.out.mkdir(parents=True,exist_ok=False)
    srt = args.out/"titles.srt"
    srt.write_text("\n".join(lines),encoding="utf-8-sig")
    if args.layer or args.base:
        layer = args.out/"titles.mov"
        cmd = [*ff, "-f", "rawvideo", "-pix_fmt", "rgba", "-video_size", f"{w}x{h}",
               "-framerate", str(fps), "-i", "pipe:0", "-c:v", "qtrle", "-pix_fmt", "argb", layer]
        # Reserve stdout for the single machine-readable result.
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=sys.stderr) as proc:
            prev = None
            with proc.stdin:
                for t in range(frames):
                    # Reuse the full frame throughout static holds, including animated cues.
                    active = tuple((i, anim.state(t-a) if anim else None)
                                   for i,(a,b,_,_,anim) in enumerate(words) if a <= t < b)
                    if active != prev:
                        canvas = Image.new("RGBA",(w,h))
                        draw = ImageDraw.Draw(canvas)
                        for i, state in active:
                            _, _, xy, style, animation = words[i]
                            if animation is None:
                                draw.text(xy, **style)
                            else:
                                animation.draw(canvas, state)
                        data = canvas.tobytes()
                        prev = active
                    proc.stdin.write(data)
            if proc.wait():
                raise ValueError("Overlay render failed")
        verify(layer)
        if args.base:
            target = args.out/"preview.mp4"
            enc = subprocess.check_output([ff[0], "-hide_banner", "-encoders"]).decode().split()
            cpu = next((e for e in ("libx264","libbytevc0") if e in enc),None)
            codec = ["-c:v",cpu,"-crf","16"] if cpu else ["-c:v","h264_nvenc","-cq","16","-b:v","0"]
            subprocess.run([*ff, "-protocol_whitelist", "file", "-i", args.base.resolve(),
                            "-i", layer, "-filter_complex", "[0:V:0][1:v]overlay=format=auto,format=yuv420p[v]",
                            "-map", "[v]", "-map", "0:a:0?", *codec, "-c:a","copy",
                            "-movflags","+faststart",target],check=True,stdout=sys.stderr)
            verify(target)
    print(json.dumps(dict(out=str(args.out.resolve()),cues=len(lines)),ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ImportError, ValueError, TypeError, KeyError, OSError, IndexError, OverflowError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"titles: {exc}")
