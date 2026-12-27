"""Rank explicit shot candidates, leaving every editorial decision to review."""
import json
import math
import sys

import numpy as np
from PIL import Image


MANUAL = ("anchor", "scale", "facing", "motion")
PAIR = ("neighbor", "neighbor_scale", "cover", "neighbor_cover")


def local(path):
    def check(p):
        if p.as_posix().startswith("//") or ":" in str(p)[len(p.drive):]:
            raise ValueError(f"只接受本地路径 {path}")
    check(path)
    resolved = path.resolve(strict=True)
    check(resolved)
    return resolved


def bounded(x, lo, hi):
    return type(x) in (int, float) and lo <= x <= hi


def validate(item, outgoing=False):
    if not isinstance(item, dict) or item.keys() - {"id", "source", "at", *MANUAL, *PAIR}:
        raise ValueError("请检查镜头字段 id、source、at、anchor、scale、facing、motion 及邻帧标注")
    for key in ("id", "source"):
        if not isinstance(item.get(key), str) or not item[key].strip():
            raise ValueError(f"{key} 须为非空文字")
    if not bounded(item.get("at"), 0, sys.float_info.max):
        raise ValueError("at 须为非负秒数")
    for key, lo in (("anchor", 0), ("motion", -1)):
        v = item.get(key)
        if v is not None and not (isinstance(v, list) and len(v) == 2 and
                                  all(bounded(x, lo, 1) for x in v)):
            raise ValueError(f"{key} 须为两个 {lo} 至 1 的数值")
    for key in ("scale", "neighbor_scale", "cover", "neighbor_cover"):
        if item.get(key) is not None and not bounded(item[key], 0, 1):
            raise ValueError(f"{key} 须为 0 至 1 的画面占比")
    neighbor = item.get("neighbor")
    if neighbor is not None:
        if not bounded(neighbor, 0, sys.float_info.max) or (
                neighbor >= item["at"] if outgoing else neighbor <= item["at"]):
            raise ValueError("neighbor 须为非负秒数，前镜早于 at，后镜晚于 at")
    for key in ("scale", "cover"):
        if item.get("neighbor_" + key) is not None and (neighbor is None or item.get(key) is None):
            raise ValueError(f"neighbor_{key} 须同时填写 neighbor 和 {key}")
    if item.get("facing") not in (None, "left", "right", "front", "back"):
        raise ValueError("facing 仅支持 left、right、front、back")


def features(image):
    # Saturation splits each pixel between a circular hue histogram and neutral.
    hsv = np.asarray(image.convert("HSV"), dtype=float)
    hue, sat = hsv[..., 0].ravel() * 12 / 255, hsv[..., 1].ravel() / 255
    base = hue.astype(int)
    fraction = hue - base
    hist = (np.bincount(base % 12, sat * (1-fraction), minlength=12) +
            np.bincount((base+1) % 12, sat * fraction, minlength=12))
    colors = np.append(hist / sat.size, 1-sat.mean())
    gray = image.convert("L")
    light = float(np.asarray(gray).mean()) / 255
    grid = np.asarray(gray.resize((6, 4), Image.Resampling.BOX), dtype=float) / 255
    return colors, light, grid - grid.mean()


def translation(before, after):
    # Search the same central window for a small, unambiguous translation.
    h, w = before.shape
    mx, my = 7, 5
    patch = before[my:h-my, mx:w-mx]
    if patch.size == 0 or patch.std() < .025:
        return None
    patch = (patch - patch.mean()) / patch.std()
    scores = []
    for y in range(-my, my+1):
        for x in range(-mx, mx+1):
            other = after[my+y:h-my+y, mx+x:w-mx+x]
            score = (patch * (other - other.mean())).mean() / max(.025, other.std())
            scores.append((score, x, y))
    scores.sort(reverse=True)
    best, dx, dy = scores[0]
    if best < .85 or best - scores[1][0] < .015 or abs(dx) == mx or abs(dy) == my:
        return None
    return [dx/w, dy/h]


def track(row, image, adjacent, when, outgoing):
    # The previous shot ends at "at". The next shot starts at "at".
    dt = (row["actual"] - when) * (1 if outgoing else -1)
    if dt <= .001:
        raise ValueError(f"{row['id']} 的两个解码时间重合或顺序不符，请重选 neighbor")
    edge, near = (np.asarray(frame.convert("L"), dtype=float)/255 for frame in (image, adjacent))
    before, after = (near, edge) if outgoing else (edge, near)
    # Area sampling dilutes small lamps. Use a lower threshold on dark shots.
    threshold = np.clip(edge.mean() + 2*edge.std(), .35, .72)
    weights = np.maximum(edge - threshold, 0)
    hot = None
    if edge.max() - edge.min() >= .08 and weights.sum() > 0:
        y, x = np.indices(edge.shape)
        hot = [float(np.average((k+.5)/n, weights=weights))
               for k, n in ((x, edge.shape[1]), (y, edge.shape[0]))]
    scale_rate = cover_phase = None
    if row.get("neighbor_scale") is not None:
        scale_rate = (row["scale"]-row["neighbor_scale"]) / (row["actual"]-when)
    if row.get("neighbor_cover") is not None:
        # Compare both sides toward the cut, not in playback direction.
        cover_phase = row["cover"] - row["neighbor_cover"]
    return dict(shift=translation(before, after), highlight=hot,
                luma_rate=float(after.mean()-before.mean())/dt,
                scale_rate=scale_rate, cover_phase=cover_phase)


def angle(a, b):
    u, v = math.hypot(*a), math.hypot(*b)
    if u and v:
        cosine = sum((x/u)*(y/v) for x, y in zip(a, b))
        return math.acos(max(-1, min(1, cosine))) / math.pi
    return int(u != v)


def difference(ref, candidate, left, right):
    result = dict(color=float(abs(left[0]-right[0]).sum()/2),
                  luma=abs(left[1]-right[1]), layout=float(abs(left[2]-right[2]).mean()))
    for key in MANUAL:
        a, b = ref.get(key), candidate.get(key)
        if a is None or b is None:
            result[key] = None
        elif key == "anchor":
            result[key] = math.dist(a, b) / math.sqrt(2)
        elif key == "scale":
            result[key] = abs(a-b)
        elif key == "facing":
            result[key] = int(a != b)
        else:
            # [0,0] is a confirmed hold. Missing motion stays unknown.
            result[key] = angle(a, b)
    return result


def temporal_difference(left, right):
    result = {}
    for key in ("shift", "highlight", "luma_rate", "scale_rate", "cover_phase"):
        a, b = left.get(key), right.get(key)
        if a is None or b is None:
            result[key] = None
        elif key == "shift":
            result[key] = angle(a, b)
        elif key == "highlight":
            result[key] = math.dist(a, b) / math.sqrt(2)
        elif key == "cover_phase":
            result[key] = abs(a-b) / 2
        else:
            result[key] = abs(a/(1+abs(a)) - b/(1+abs(b))) / 2
    return result


def rank(plan, read):
    path = local(plan)
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(data, dict) or data.keys() != {"reference", "candidates"} or
            not isinstance(data["candidates"], list) or not data["candidates"]):
        raise ValueError("需要 reference 和非空 candidates 数组")
    ref = data["reference"]
    rows = [ref, *data["candidates"]]
    for row in rows:
        validate(row, row is ref)
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("id 不能重复")
    paired = any(r.get("neighbor") is not None for r in rows)
    covered = any(r.get("cover") is not None for r in rows)
    deltas = []
    for row in rows:
        source = local(path.parent / row["source"])
        image, actual = read(source, row["at"])
        values = features(image)
        row.update(source=str(source), actual=actual, luma=round(values[1], 5),
                   hue_bins=[round(float(x), 5) for x in values[0]])
        if row.get("neighbor") is not None:
            adjacent, when = read(source, row["neighbor"])
            row["neighbor_actual"] = when
            row["track"] = track(row, image, adjacent, when, row is ref)
        if row is ref:
            first = values
        else:
            delta = difference(ref, row, first, values)
            if covered:
                a, b = ref.get("cover"), row.get("cover")
                delta["cover"] = None if a is None or b is None else abs(a-b)
            if paired:
                delta.update(temporal_difference(ref.get("track", {}), row.get("track", {})))
            deltas.append(delta)
    # Compare every shot on the same axes, never reward missing annotations.
    used = [k for k in deltas[0] if all(d[k] is not None for d in deltas)]
    for row, delta in zip(data["candidates"], deltas):
        row["distance"] = round(sum(delta[k] for k in used)/len(used), 6)
        row["differences"] = {k: None if v is None else round(v, 6) for k, v in delta.items()}
    return dict(reference=ref, used=used,
                candidates=sorted(data["candidates"], key=lambda x: x["distance"]))
