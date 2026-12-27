"""Locate skills by their stable names, relative to this checkout."""
from pathlib import Path
import re

SKILLS = Path(__file__).resolve().parent
PROJECT = SKILLS.parent.parent


def skill_dir(name: str) -> Path:
    """Require one matching entry at <category>/<name>/SKILL.md."""
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise ValueError(f"Invalid skill name: {name}")
    matches = [p.parent for p in SKILLS.glob(f"*/{name}/SKILL.md") if p.is_file()]
    if len(matches) != 1:
        raise ValueError(f"Expected one skill named {name} under {SKILLS}, found {len(matches)}")
    return matches[0]
