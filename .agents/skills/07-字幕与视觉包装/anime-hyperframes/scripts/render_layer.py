"""Render a timed, silent HyperFrames decoration from one existing cue."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from merge_layer import probe
sys.path.insert(0, str(skill_dir("anime-edit-director") / "scripts"))
from workflow import LOCAL_BIN

COLORS = {"ripple": "#a2edff", "thread": "#ff4355", "lights": "#fff2ae"}


def number(value, low, high, name):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"Invalid {name}: expected {low}..{high}")
    return value


def settings(plan, cue_no, *, effect="ripple", color=None, radius=None, strength=.90,
             life=None, dx=0, dy=0, snap_frame=None, seed=42):
    w, h, fps = (plan[k] for k in ("width", "height", "fps"))
    for key, val, limit in (("width", w, 8192), ("height", h, 8192), ("fps", fps, 240)):
        if type(val) is not int or not 1 <= val <= limit:
            raise ValueError(f"{key} must be an integer in [1, {limit}]")
    duration = number(plan["duration"], 0, sys.maxsize, "duration")
    if type(cue_no) is not int or not 1 <= cue_no <= len(plan["cues"]):
        raise ValueError("Select an existing cue, starting at 1")
    if effect not in COLORS or any(type(v) is not int for v in (seed, life, snap_frame) if v is not None):
        raise ValueError("Unknown effect or invalid frame/seed parameter")
    cue = plan["cues"][cue_no - 1]
    a = number(cue["start"], 0, duration, "start")
    b = number(cue["end"], a, duration, "end")
    start, end = round(a * fps), round(b * fps)
    frames = end - start
    if frames < 3:
        raise ValueError("Too few frames for a readable effect")
    parts = cue.get("parts", [cue])
    if not cue["text"].strip() or "".join(p["text"] for p in parts).strip() != cue["text"].strip():
        raise ValueError("Cue text and parts differ")
    anchors = []
    for p in parts:
        first = round(number(p.get("start", a), a, b, "part start") * fps) - start
        if first >= frames:
            raise ValueError("Part has no visible frame")
        x = number(p["x"], 0, w-1, "x") + dx
        y = number(p["y"], 0, h-1, "y") + dy
        anchors.append(dict(frame=first, x=number(x, 0, w-1, "adjusted x"),
                            y=number(y, 0, h-1, "adjusted y"),
                            life=min(frames-first, life if life is not None else round(.94*fps))))
    if effect == "thread":
        if len(anchors) != 2 or snap_frame is None or life is not None:
            raise ValueError("Thread needs two endpoints and --snap-frame, without --life")
        if (anchors[0]["x"], anchors[0]["y"]) == (anchors[1]["x"], anchors[1]["y"]):
            raise ValueError("Thread endpoints coincide")
        snap = number(snap_frame-start, 1, frames-2, "local snap frame")
    else:
        if snap_frame is not None or min(p["life"] for p in anchors) < 3:
            raise ValueError("Need at least three frames per pulse and no --snap-frame")
        snap = None
    if color is None:
        color = COLORS[effect]
    if not re.fullmatch("#[0-9a-fA-F]{6}", color):
        raise ValueError("Use a #RRGGBB color")
    return dict(width=w, height=h, fps=fps, frames=frames, start=start, end=end,
                effect=effect, color=color, strength=number(strength, .001, 1, "strength"),
                radius=number(radius if radius is not None else min(w,h)*.14, 1, max(w,h), "radius"),
                seed=number(seed, 0, 2**32-1, "seed"), snap=snap, anchors=anchors)


def html(cfg):
    source = (ROOT / "assets" / "overlay.html").read_text(encoding="utf-8")
    fields = {"W":cfg["width"], "H":cfg["height"], "D":cfg["frames"]/cfg["fps"],
              "FPS":cfg["fps"], "COLOR":cfg["color"], "DATA":json.dumps(cfg, allow_nan=False)}
    return re.sub(r"@@([A-Z]+)@@", lambda m: str(fields[m[1]]), source)


def bin_env(directory):
    env = dict(os.environ, HYPERFRAMES_NO_TELEMETRY="1")
    if directory is None and not all(shutil.which(n) for n in ("ffmpeg", "ffprobe")):
        directory = LOCAL_BIN
    if directory:
        folder = str(directory.resolve(strict=True))
        if not all(shutil.which(n, path=folder) for n in ("ffmpeg", "ffprobe")):
            raise ValueError("Missing ffmpeg or ffprobe in --bin-dir")
        env["PATH"] = folder + os.pathsep + env["PATH"]
    return env


def save(path, data):
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run_cli(out, env, *args):
    cli = ROOT / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"
    if not cli.is_file() or not shutil.which("node"):
        raise ValueError("Missing Node or local HyperFrames. See the skill setup steps.")
    log = out / (args[0]+".log")
    proc = subprocess.run(["node", cli, *args, "--json"], cwd=out, env=env,
                          capture_output=True, encoding="utf-8", errors="replace")
    log.write_text(proc.stdout+"\n"+proc.stderr, encoding="utf-8")
    if proc.returncode:
        raise ValueError(f"{args[0]} failed ({proc.returncode}): {log}\n{(proc.stderr or proc.stdout)[-500:]}")
    return proc.stdout

def encode(out, cfg, env):
    folder = out / "frames"
    paths = sorted(folder.glob("*.png"))
    count = cfg["frames"]
    if [p.name for p in paths] != [f"frame_{i+1:06}.png" for i in range(count)]:
        raise ValueError("Missing, extra or misnumbered frames")
    dims = (cfg["width"], cfg["height"])
    checksum = hashlib.sha256()
    alpha = []
    for path in paths:
        with Image.open(path) as im:
            if im.size != dims or im.mode != "RGBA":
                raise ValueError(f"Expected RGBA {dims}: {path}")
            lo, hi = im.getchannel("A").getextrema()
            if lo:
                raise ValueError(f"Opaque background: {path}")
            alpha.append(hi)
            checksum.update(im.tobytes())
    if not max(alpha) or len(set(alpha)) < 2:
        raise ValueError("Blank or static transparency, inspect the animation")
    ffmpeg, ffprobe = (shutil.which(n, path=env["PATH"]) for n in ("ffmpeg", "ffprobe"))
    ff = [ffmpeg, "-nostdin", "-n", "-v", "error", "-xerror"]
    target = out / "effect.mov"
    subprocess.run([*ff, "-framerate", str(cfg["fps"]), "-start_number", "1",
                    "-i", "frames/frame_%06d.png", "-an", "-c:v", "qtrle", "-pix_fmt", "argb",
                    "effect.mov"], cwd=out, check=True)
    if probe(ffprobe, target) != (*dims, cfg["fps"], count):
        raise ValueError("Encoded effect timing/geometry differs from the requested interval")
    raw = subprocess.check_output([*ff, "-i", target, "-map", "0:v", "-pix_fmt", "rgba",
                                   "-f", "hash", "-hash", "sha256", "pipe:1"])
    if raw.strip().decode().split("=")[-1] != checksum.hexdigest():
        raise ValueError("RGBA pixels changed in QTRLE round trip")
    return dict(rgba_sha256=checksum.hexdigest(), alpha_max=alpha, mov_sha256=digest(target))


def main():
    ap = argparse.ArgumentParser(description=__doc__, argument_default=argparse.SUPPRESS)
    ap.add_argument("plan", type=Path)
    ap.add_argument("out", type=Path)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--cue", type=int, help="1-based index in cues")
    source.add_argument("--reuse", type=Path, help="Prior settings.json for the same input plan")
    ap.add_argument("--bin-dir", type=Path, default=None)
    ap.add_argument("--effect", choices=COLORS)
    ap.add_argument("--color")
    ap.add_argument("--radius", type=float)
    ap.add_argument("--strength", type=float)
    ap.add_argument("--life", type=int, help="Duration of each pulse in frames")
    ap.add_argument("--dx", type=float)
    ap.add_argument("--dy", type=float)
    ap.add_argument("--snap-frame", type=int, help="Thread break on the final zero-based timeline")
    ap.add_argument("--seed", type=int)
    args = ap.parse_args()
    if any(str(p).startswith(("//", "\\\\")) for p in (args.plan, args.out)):
        raise ValueError("Local files required")
    plan, out = args.plan.resolve(strict=True), args.out.resolve()
    if out.exists() or args.out.is_symlink():
        raise ValueError("Choose a new version folder")
    options = {}
    if hasattr(args, "reuse"):
        previous = json.loads(args.reuse.read_text(encoding="utf-8-sig"))
        if previous["plan_sha256"] != digest(plan):
            raise ValueError("The cue plan changed. Recheck the timeline and select --cue explicitly.")
        args.cue = previous["cue"]
        options.update(previous["options"])
    options.update({k:v for k,v in vars(args).items() if k not in ("cue","bin_dir","plan","out","reuse")})
    cfg = settings(json.loads(plan.read_text(encoding="utf-8-sig")), args.cue, **options)
    env = bin_env(args.bin_dir)
    started = time.perf_counter()
    out.mkdir(parents=True, exist_ok=False)
    doctor = json.loads(run_cli(out, env, "doctor"))
    if not doctor.get("renderReady"):
        raise ValueError(f"Local rendering unavailable. See {out / 'doctor.log'}")
    deps = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["dependencies"]
    for name, expected in deps.items():
        package = ROOT / "node_modules" / name / "package.json"
        if json.loads(package.read_text(encoding="utf-8"))["version"] != expected:
            raise ValueError(f"Unexpected installed version for {name}, need {expected}")
    shutil.copyfile(ROOT/"node_modules/gsap/dist/gsap.min.js", out/"gsap.min.js")
    (out/"index.html").write_text(html(cfg), encoding="utf-8")
    save(out/"settings.json", dict(plan=str(plan), plan_sha256=digest(plan), cue=args.cue,
                                   options=options, resolved=cfg, dependencies=deps,
                                   template_sha256=digest(ROOT/"assets/overlay.html")))
    for action in ("lint", "check"):
        report = json.loads(run_cli(out, env, action))
        if not report.get("ok") or (action == "check" and report.get("browserSkipped") is not False):
            raise ValueError(f"Inspect {out / (action+'.log')}")
        for section in [report] + [v for v in report.values() if isinstance(v, dict)]:
            if section.get("warningCount"):
                print(f"{action} warnings: {out / (action+'.log')}", file=sys.stderr)
    preflight = time.perf_counter()
    run_cli(out, env, "render", "--format", "png-sequence", "--fps", str(cfg["fps"]),
            "--workers", "1", "--output", "frames")
    encoded = time.perf_counter()
    result = encode(out, cfg, env)
    files = [f for f in out.rglob("*") if f.is_file()]
    result.update(start=cfg["start"], end=cfg["end"], frames=cfg["frames"],
                  preflight_seconds=round(preflight-started, 2), render_seconds=round(encoded-preflight, 2),
                  total_seconds=round(time.perf_counter()-started, 2),
                  retained_bytes=sum(f.stat().st_size for f in files))
    save(out/"verification.json", result)
    print(json.dumps(dict(effect=str(out/"effect.mov"), **result), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError, AttributeError, OverflowError,
            subprocess.CalledProcessError) as exc:
        raise SystemExit(f"render_layer: {exc}")
