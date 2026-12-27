"""Read-only shot dependencies in half-open display frames.

A reference is a potential read, not proof that a pixel changed. In particular,
a held pre-title composite carries picture changes but not final lettering.
"""
from bisect import bisect_right
import csv
import math
import re

from creative import boundaries, document, require, rows, words


PICTURE = {"source", "motion", "color", "transition", "layer"}
PARTS = PICTURE | {"titles", "audio", "timing", "all"}


def _interval(pair, start, end):
    require(isinstance(pair, list) and len(pair) == 2 and all(type(n) is int for n in pair)
            and start <= pair[0] < pair[1] <= end, f"区间 {pair} 超出 [{start},{end}) 或为空")
    return pair


def _track(row):
    name = words(row, "track", "层内交接")
    require(name != "main", "主轨交接由实际分镜自动定位")
    return name


def _edge(item, shots):
    src, dst = item.get("from"), item.get("to")
    require(src in shots and dst in shots, f"依赖镜头不存在 {src} → {dst}")
    read, write = item.get("read"), item.get("write")
    _interval(read, shots[src]["start"], shots[src]["end"])
    _interval(write, shots[dst]["start"], shots[dst]["end"])
    part, target = item.get("part", "picture"), item.get("as", "transition")
    require(part in PARTS | {"picture"} and target in PARTS, "依赖部件无效")
    return {"from": src, "to": dst, "read": read, "write": write, "part": part, "as": target}


def _csv_dependencies(path, shots, visibility, events):
    starts = [s["start"] for s in shots]
    edges = []
    states = {}
    for rule in visibility:
        track = _track(rule)
        require(track not in states, f"重复显隐规则 {track}")
        states[track] = words(rule, "column", track), False

    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        cols = reader.fieldnames
        require(cols and len(cols) == len(set(cols)), "帧映射缺表头或列名重复")
        for name, _ in states.values():
            require(name in cols, f"未找到显隐列 {name}")
        for n, row in enumerate(reader):
            require(None not in row and None not in row.values(), f"第 {n} 帧列数不符")
            for track, (name, was_visible) in states.items():
                value = float(row[name])
                require(math.isfinite(value), f"第 {n} 帧显隐参数无效")
                visible = value > 0
                if n and visible != was_visible:
                    events.append(dict(track=track, at=n))
                states[track] = name, visible

            ref = row.get("交接参照帧", "").strip()
            if not ref:
                continue
            frame = int(ref)
            require(0 <= frame < n, f"第 {n} 帧的底画参照不是此前的有效帧")
            src = shots[bisect_right(starts, frame) - 1]["id"]
            dst = shots[bisect_right(starts, n) - 1]["id"]
            if (edges and edges[-1]["read"][0] == frame and edges[-1]["to"] == dst
                    and edges[-1]["write"][1] == n):
                edges[-1]["write"][1] += 1
            else:
                edges.append({"from": src, "to": dst, "part": "picture", "as": "transition",
                              "read": [frame, frame + 1], "write": [n, n + 1]})
    return edges


def build(timeline, fps, spec):
    """Import actual shot boundaries. Only a verified complete spec allows narrow work."""
    require(type(fps) in (float, int) and math.isfinite(fps) and fps > 0, "帧率无效")
    require(isinstance(spec, dict), "需要镜头依赖说明")
    frames, cuts, rate, _ = boundaries(timeline)
    intervals = list(zip([0, *cuts], [*cuts, frames]))
    csv_input = timeline.suffix.lower() == ".csv"
    layers = []
    visibility = rows(spec, "visibility") if "visibility" in spec else []
    if not csv_input:
        require(type(rate) in (float, int) and math.isfinite(rate) and rate > 0
                and abs(rate - fps) < .001, "分镜帧率与计划不符")
        require(not visibility, "显隐列仅适用于帧映射 CSV")
        data = document(timeline)
        intervals = data["clip_frames"]
        layers = data.get("layer_frames", [])
        require(isinstance(layers, list), "图层区间需要数组")
        for layer in layers:
            _interval(layer, 0, frames)
    ids = spec.get("ids", [f"S{i+1:03}" for i in range(len(intervals))])
    require(isinstance(ids, list) and len(ids) == len(intervals)
            and all(isinstance(k, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", k) for k in ids)
            and len(set(ids)) == len(ids), "镜头 ID 数量、格式有误或重复")
    shots = [dict(id=k, start=a, end=b) for k, (a, b) in zip(ids, intervals)]
    by_id = {s["id"]: s for s in shots}

    events = []
    for item in rows(spec, "events") if "events" in spec else []:
        at = item.get("at")
        require(type(at) is int and 0 < at < frames, f"无效层内交接帧 {at}")
        events.append(dict(track=_track(item), at=at))
    edges = _csv_dependencies(timeline, shots, visibility, events) if csv_input else []
    for edge in rows(spec, "edges") if "edges" in spec else []:
        edges.append(_edge(edge, by_id))
    require(len({(e["track"], e["at"]) for e in events}) == len(events), "重复的层内交接")
    events.sort(key=lambda event: (event["at"], event["track"]))
    complete, unknown = spec.get("complete", False), spec.get("unknown", [])
    require(type(complete) is bool and isinstance(unknown, list)
            and all(isinstance(note, str) and note.strip() for note in unknown), "需明确依赖完整性或未核实项")
    if not complete:
        unknown = [*unknown, "跨镜、共享层或自定义脚本依赖未核全，扩大到全片"]
    return dict(frames=frames, fps=fps, shots=shots, layer_frames=layers, events=events,
                edges=edges, unknown=unknown)


def _merge(spans):
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def _reads(expected, change):
    return (expected == change or expected == "all" or change in ("all", "timing")
            or (expected == "picture" and change in PICTURE))


def impact(graph, shot, part, window=None):
    """Follow only consumed ranges, then add immediate neighbours for continuous review."""
    shots = graph["shots"]
    by_id = {s["id"]: s for s in shots}
    require(shot in by_id and part in PARTS, f"未知镜头或部件 {shot}/{part}")
    root = by_id[shot]
    if window is not None:
        require(part not in {"all", "timing"}, "改时长或整镜替换不能缩小检查区间")
        _interval(window, root["start"], root["end"])
    unknown = graph["unknown"]
    if unknown:
        return dict(ranges=[[0, graph["frames"]]], review=[[0, graph["frames"]]],
                    affected=list(by_id), parts={k: ["all"] for k in by_id}, unknown=unknown)
    work = [(shot, part, window or (root["start"], root["end"]))]
    order = {s["id"]: i for i, s in enumerate(shots)}
    pending = {}
    for edge in graph["edges"]:
        pending.setdefault(edge["from"], []).append(edge)

    # Each edge maps to its entire declared write interval. Once propagated,
    # another hit cannot enlarge that interval, even with cyclic shared layers.
    seen = set()
    parts = {}
    ranges = []
    while work:
        sid, change, (a, b) = work.pop()
        if (sid, change, a, b) in seen:
            continue
        seen.add((sid, change, a, b))
        parts.setdefault(sid, set()).add(change)
        ranges.append((a, b))
        i = order[sid]
        if change == "timing" and i + 1 < len(shots):
            following = shots[i + 1]
            work.append((following["id"], "timing", (following["start"], following["end"])))
        # Either shot can be named as the source of a sampled dissolve.
        # Only reads of the shared composite change on the other side.
        inputs = [(sid, change, a, b)]
        if change in PICTURE | {"all", "timing"}:
            for s in shots:
                if s["id"] != sid and s["start"] < b and a < s["end"]:
                    parts.setdefault(s["id"], set()).add("transition")
                    inputs.append((s["id"], "transition", max(a, s["start"]), min(b, s["end"])))
        for source, component, start, end in inputs:
            for edge in pending.get(source, []):
                left, right = edge["read"]
                if left < end and start < right and _reads(edge["part"], component):
                    work.append((edge["to"], edge["as"], edge["write"]))
    review = []
    affected = []
    for i, s in enumerate(shots):
        if s["id"] in parts:
            affected.append(s["id"])
            review.append((shots[max(0, i-1)]["start"], shots[min(len(shots)-1, i+1)]["end"]))
    return dict(ranges=_merge(ranges), review=_merge(review), affected=affected,
                parts={k: sorted(parts[k]) for k in affected}, unknown=[])
