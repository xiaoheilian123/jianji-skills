"""Join an isolated lead-in with a separately reusable whole-shot entry."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
sys.path[:0] = [str(Path(__file__).resolve().parent),
                str(skill_dir("anime-storyboard-edit") / "scripts")]
import beat_motion
import flash_in
from roughcut import local_file
from visual_edit import fields


def build(spec, frames, fps, width, height, folder):
    fields(spec, {"cut", "slide", "flash_in"})
    cut = spec["cut"]
    if type(cut) is not int or not 2 <= cut <= frames - 2:
        raise ValueError("impact.cut 为段内换底帧，前后各至少两帧")
    lead = spec["slide"]
    if not isinstance(lead, dict) or not isinstance(spec["flash_in"], dict):
        raise ValueError("impact 需要 slide 和 flash_in 对象")
    still = local_file(lead["source"], folder).as_posix()
    front = beat_motion.build(dict(lead, source=still), cut, fps, width, height)
    back = flash_in.build(spec["flash_in"], frames-cut, fps, width, height)
    for layer in back:
        layer["at"] += cut / fps
    return front + back
