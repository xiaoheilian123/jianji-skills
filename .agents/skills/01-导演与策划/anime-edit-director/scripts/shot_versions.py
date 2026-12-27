"""Shot choices and immutable, project-local revisions. A selection is never a release."""
from contextlib import contextmanager
from copy import deepcopy
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import uuid

from creative import check_plan, digest, document, require, rows, words

PARTS = ("source", "motion", "transition", "color", "layer", "titles", "audio", "timing")
WEIGHTS = (25, 20, 20, 15, 10, 10)
CLIP = {"source": {"source", "start", "end"}, "motion": {"motion", "speed_curve"},
        "transition": {"transition_out"}, "color": {"effects"}, "layer": {"mask"}}
HEAD = "创作记录/镜头版本.json"


def local(path):
    path = Path(path)
    require(not path.as_posix().startswith("//") and not path.is_reserved()
            and ":" not in str(path)[len(path.drive):], f"仅支持本机路径 {path}")
    return path.resolve(strict=True)


def safe(root, name):
    path = root / name
    require(path.resolve() == path, f"拒绝重定向的版本路径 {path}")
    return path


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def identity(data):
    return hashlib.sha256(canonical(data)).hexdigest()


def history(root, revision):
    require(isinstance(revision, str) and re.fullmatch("[a-f0-9]{64}", revision), "无效镜头版本")
    return safe(root, f"创作记录/镜头历史/{revision}.json")


def load(root, revision=None):
    if revision is None:
        head = safe(root, HEAD)
        require(head.is_file(), "未启用镜头管理，请先 shot-init")
        revision = document(head)["revision"]
    data = document(history(root, revision))
    require(identity(data) == revision, "镜头历史与登记摘要不符")
    return dict(data, revision=revision)


@contextmanager
def writer(root):
    # Serialize the parent check and publication. The OS releases locks on crashes.
    path = safe(root, "创作记录/镜头写入.lock")
    path.parent.mkdir(exist_ok=True)
    with path.open("a+b") as file:
        file.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def commit(root, data, parent, operation):
    state = dict(data, parent=parent, operation=operation, event=uuid.uuid4().hex)
    state.pop("revision", None)
    rev = identity(state)
    with writer(root):
        head = safe(root, HEAD)
        require((document(head)["revision"] if head.exists() else None) == parent,
                "父版已变，重新读取当前版")
        dest = history(root, rev)
        dest.parent.mkdir(exist_ok=True)
        with dest.open("xb") as file:
            file.write(canonical(state))
        pointer = head.with_suffix("." + uuid.uuid4().hex + ".tmp")
        with pointer.open("xb") as file:
            file.write(canonical(dict(revision=rev, parent=parent)))
        pointer.replace(head)
    return summary(dict(state, revision=rev))


def summary(data):
    graph = data["graph"]
    return dict(managed=True, revision=data["revision"], parent=data["parent"],
                operation=data["operation"], locks=data["locks"], selected=data["selected"],
                shots=[{k: s[k] for k in ("id", "start", "end")} for s in graph["shots"]],
                unknown=graph["unknown"], events=graph["events"], impact=data.get("impact"),
                locked_ranges=locked_ranges(data))


def locked_ranges(data):
    return [[s["start"], s["end"]] for s in data["graph"]["shots"]
            if "all" in data["locks"].get(s["id"], [])]


def changes(root, current, shot):
    result = []
    while True:
        op = current["operation"]
        if shot is None or op.get("shot") == shot:
            result.append(dict(revision=current["revision"], parent=current["parent"],
                               **{k: v for k, v in op.items() if k != "comparison"}))
        if not current["parent"]:
            break
        current = load(root, current["parent"])
    return dict(changes=result)


def slot(data, shot):
    for i, s in enumerate(data["graph"]["shots"]):
        if s["id"] == shot:
            return i, s
    raise ValueError(f"未知镜头 {shot}")


def pinned_events(plan, graph, spec):
    actual = {(e["track"], e["at"]) for e in graph["events"]}
    tracks = {e["track"] for e in spec.get("visibility", [])} | {k for k, _ in actual}
    if spec.get("all_events"):
        tracks.update(e["track"] for e in plan["transitions"] if e["track"] != "main")
    given = {(e["track"], e["at"]) for e in plan["transitions"] if e["track"] in tracks}
    require(given == actual, f"层内交接缺漏或错帧 {sorted(actual ^ given)}")


def initialize(root, args):
    import shot_graph
    require(not safe(root, HEAD).exists(), "镜头版本已存在，不得重复初始化")
    plan_path, timeline = local(args.plan), local(args.timeline)
    plan, info = check_plan(plan_path, timeline)
    plan.pop("shot_revision", None)
    spec = document(local(args.spec)) if args.spec else {}
    graph = shot_graph.build(timeline, info["fps"], spec)
    pinned_events(plan, graph, spec)
    board = document(local(args.storyboard)) if args.storyboard else None
    if board is not None:
        require(len(rows(board, "clips")) == len(graph["shots"]) and
                abs(float(board["fps"]) - info["fps"]) < .001, "分镜与时间线镜数或帧率不符")
    state = dict(schema=1, graph=graph, spec=spec, plan=plan, storyboard=board,
                 timeline_sha256=info["timeline_sha256"], selected={}, locks={})
    return commit(root, state, None, {"action": "init"})


def recipe(data, shot, part, option):
    i, s = slot(data, shot)
    r = option["recipe"]
    require(isinstance(r, dict) and r and not set(r) - {"clip", "transition", "params", "window"},
            "recipe 需可重放的 clip、transition 或独立脚本 params")
    if "window" in r:
        a, b = r["window"]
        require("clip" not in r and part not in {"timing","source"} and type(a) is int
                and type(b) is int and s["start"] <= a < b <= s["end"], "局部合成范围无效")
    if "clip" in r:
        require(data["storyboard"] and isinstance(r["clip"], dict) and r["clip"]
                and set(r["clip"]) <= CLIP.get(part, set()), "分镜参数越过所选部件或缺原分镜")
        require(part != "transition" or i > 0, "首镜没有前镜的 transition_out")
    if "params" in r:
        require(isinstance(r["params"], dict) and r["params"], "需独立脚本的实际参数")
    if "transition" in r:
        row = r["transition"]
        require(part == "transition" and isinstance(row, dict)
                and set(row) == {"track", "at", "technique", "out", "in", "trigger", "change"},
                "需完整转场记录")
        for key in ("track", "technique", "out", "in", "trigger", "change"):
            words(row, key, "候选转场")
        if row["track"] == "main":
            require(row["at"] == s["start"] and i > 0, "主轨转场属于入镜，不能改到相邻镜头")
        require(type(row["at"]) is int and s["start"] <= row["at"] < s["end"]
                and any((t["track"], t["at"]) == (row["track"], row["at"])
                        for t in data["plan"]["transitions"]), "转场与本镜帧界不符")
    require(part != "transition" or "transition" in r, "转场候选需同步剪法设计")
    require("clip" in r or "params" in r, "只有方案文字，缺少制作参数")


def check_previews(choices, seen, path, bin_dir):
    import sys
    from skill_paths import skill_dir
    sys.path.insert(0, str(skill_dir("anime-edit-review") / "scripts"))
    import compare_versions as av

    ctx = choices["context"]
    a, b = ctx["range"]
    audio = None
    for item in rows(choices, "candidates"):
        if "reject" in item:
            continue
        tag = item["id"]
        proof = document(local(path.parent / words(item, "technical", f"{tag} 短样解码")))
        decode = proof["decode_check"]
        require(proof["ok"] is True and proof["decoded"] is True and proof["errors"] == [] and
                proof["film_sha256"] == item["sha256"] and proof["fps"] == ctx["fps"]
                and decode["ok"] is True and decode["software"]["frames"] == b - a
                and decode["checks"] and all(c["status"] == "match" and c["different_frames"] == 0
                and c["frames"] == b - a for c in decode["checks"].values()), f"{tag} 短样解码或范围不符")
        if choices["part"] != "audio":
            current = av.inspect(seen[item["sha256"]], bin_dir, True)
            require(audio is None or av.compare(audio, current)["equal"], "候选短样声音或时序不一致")
            audio = current


def rank(data, choices, path, bin_dir):
    require(choices["parent"] == data["revision"], "候选父版已变，请重新核对")
    shot, part = choices["shot"], choices["part"]
    _, s = slot(data, shot)
    require(part in PARTS, "候选须明确一个部件")
    require(choices.get("mode", "auto") in ("auto", "user"), "未知比选方式")
    for k in ("goal", "fail"):
        words(choices, k, shot)
    anchors = choices["anchors"]
    require(isinstance(anchors, list) and len(anchors) == 4 and
            all(isinstance(a, str) and a.strip() for a in anchors), "需起、变、峰、收四个观察点")
    items = rows(choices, "candidates")
    require(items, "候选为空")
    if len(items) == 1:
        words(choices, "limitation", "单一可行方案")
    ids, concepts, configs, seen = set(), set(), set(), {}
    ranked = []
    for item in items:
        tag = words(item, "id", shot)
        concept = words(item, "approach", tag)
        source = words(item, "source", tag)
        words(item, "evidence", tag)
        require(tag == item["id"] and tag not in ids and (concept, source) not in concepts,
                "重复编号或同素材同剪法，参数变体不另计")
        ids.add(tag)
        concepts.add((concept, source))
        if "reject" in item:
            words(item, "reject", tag)
            continue
        recipe(data, shot, part, item)
        key = identity(item["recipe"])
        require(key not in configs, "制作参数重复")
        configs.add(key)
        scores = item["scores"]
        require(isinstance(scores, list) and len(scores) == 6 and
                all(type(x) in (int, float) and math.isfinite(x) and 0 <= x <= 10 for x in scores),
                "需六项 0 至 10 分")
        total = round(sum(x*w for x, w in zip(scores, WEIGHTS)) / 100, 4)
        ranked.append(dict(id=tag, score=total, evidence=item["evidence"]))
        if "preview" in item:
            f = local(path.parent / words(item, "preview", tag))
            sha = digest(f)
            require(f.stat().st_size and sha not in seen and sha == item["sha256"],
                    "短样为空、重复或摘要已改变")
            seen[sha] = f
    require(ranked, "没有通过硬性条件的候选，退回重做")
    if seen:
        context = choices["context"]
        a, b = context["range"]
        require(len(seen) == len(ranked) and type(a) is int and type(b) is int and
                0 <= a < b <= data["graph"]["frames"] and
                context["fps"] == data["graph"]["fps"], "短样不齐或时基、上下文不符")
        for item in items:
            if "reject" in item:
                continue
            start, end = item["recipe"].get("window", [s["start"],s["end"]])
            require(a <= start < end <= b, "短样未覆盖所比较的镜头或效果范围")
        words(context, "audio", shot)
        words(context, "neighbors", shot)
        check_previews(choices, seen, path, bin_dir)
    ranked.sort(key=lambda c: -c["score"])
    return dict(winner=ranked[0]["id"], ranking=ranked, mode=choices.get("mode", "auto"),
                stage="preview" if seen else "design", choices=choices)


def analyze(data, shot, part, window=None):
    from shot_graph import impact
    out = impact(data["graph"], shot, part, window)
    conflicts = {}
    for sid, parts in out["parts"].items():
        locked = set(data["locks"].get(sid, []))
        affected = set(parts)
        if "timing" in affected or "all" in affected or "all" in locked:
            conflict = locked
        else:
            conflict = affected & locked
        if conflict:
            conflicts[sid] = sorted(conflict)
    return dict(out, shot=shot, part=part, conflicts=conflicts, locked_ranges=locked_ranges(data),
                revision=data["revision"],
                fps=data["graph"]["fps"], frames=data["graph"]["frames"])


def materialize(data, kind):
    if kind == "recipe":
        return dict(shot_revision=data["revision"], selected=data["selected"],
                    spec=data["spec"], graph=data["graph"], locks=data["locks"])
    board = deepcopy(data["storyboard"])
    if kind == "storyboard":
        require(board is not None, "独立工程请导出 recipe")
    plan = dict(deepcopy(data["plan"]), shot_revision=data["revision"])
    for shot, selected in data["selected"].items():
        i, _ = slot(data, shot)
        for part, option in selected.items():
            r = option["recipe"]
            if "transition" in r:
                row = r["transition"]
                for j, old in enumerate(plan["transitions"]):
                    if (row["track"], row["at"]) == (old["track"], old["at"]):
                        plan["transitions"][j] = row
            if kind == "storyboard":
                require("clip" in r or part in ("titles", "audio"), "独立参数需导出 recipe 交给专项合成")
                if "clip" in r:
                    clip = board["clips"][i - int(part == "transition")]
                    for key, value in r["clip"].items():
                        if value is None:
                            clip.pop(key, None)
                        else:
                            clip[key] = value
    return plan if kind == "plan" else board


def update_impact(data, shot, part, next_choice):
    # Changing variants may also remove a previous effect outside the new interval.
    old = data["selected"].get(shot, {}).get(part)
    spans = [item["recipe"].get("window") for item in (old, next_choice) if item]
    window = [min(x[0] for x in spans), max(x[1] for x in spans)] if spans and all(spans) else None
    out = analyze(data, shot, part, window)
    require(not out["conflicts"], f"锁定冲突 {out['conflicts']}")
    data["impact"] = out
    data.setdefault("pending_ranges", []).extend(out["ranges"])


def select(root, data, args):
    path = local(args.choices)
    choices = document(path)
    result = rank(data, choices, path, args.bin_dir)
    if args.action == "shot-candidates":
        return result
    require(result["mode"] != "user" or args.pick, "等待用户选定方案")
    tag = args.pick or result["winner"]
    require(any(row["id"] == tag for row in result["ranking"]), "候选未通过或不存在")
    if args.pick:
        require(args.reason and args.reason.strip(), "手动选用请说明依据")
    option = next(item for item in choices["candidates"] if item["id"] == tag)
    shot, part = choices["shot"], choices["part"]
    update_impact(data, shot, part, option)
    data["selected"].setdefault(shot, {})[part] = option
    return commit(root, data, data["revision"], dict(action="select", shot=shot, part=part,
                  picked=tag, reason=args.reason or option["evidence"], comparison=result))


def change(root, data, args):
    shot, part = args.shot, args.part
    slot(data, shot)
    op = dict(action=args.action, shot=shot, part=part)
    if args.action == "shot-lock":
        locked = set(data["locks"].get(shot, []))
        require((part in locked) == args.unlock, "锁定状态没有变化")
        if args.unlock:
            locked.remove(part)
        else:
            locked.add(part)
        if locked:
            data["locks"][shot] = sorted(locked)
        else:
            data["locks"].pop(shot)
        op["unlock"] = args.unlock
        data.pop("impact", None)
    else:
        old = load(root, args.restore)
        slot(old, shot)
        require(old["graph"] == data["graph"]
                and old["storyboard"] == data["storyboard"] and old["plan"] == data["plan"],
                "历史基准不同，先重新匹配镜头与时间线")
        target = data["selected"].setdefault(shot, {})
        prior = old["selected"].get(shot, {})
        update_impact(data, shot, part, prior.get(part))
        before = deepcopy(target)
        for key in PARTS if part == "all" else [part]:
            if key in prior:
                target[key] = prior[key]
            else:
                target.pop(key, None)
        require(target != before, "已采用这版，无需回退")
        if not target:
            data["selected"].pop(shot)
        op["from"] = args.restore
    return commit(root, data, args.base, op)


def bind(root, data, args):
    """Rebind changed per-frame inputs only within approved, fixed-layout edits."""
    from shot_graph import build
    before, after = local(args.before), local(args.timeline)
    require(args.reason.strip() and before.suffix.lower() == after.suffix.lower() == ".csv",
            "按帧重绑需要两版 CSV 和改动说明")
    require(digest(before) == data["timeline_sha256"], "重绑前的映射与当前版不符")
    sha = digest(after)
    require(sha != data["timeline_sha256"], "帧映射未改变，不需重绑")
    graph = data["graph"]
    require(not graph["unknown"] and graph == build(after, graph["fps"], data["spec"]),
            "帧界或依赖已改变或不完整，需要新基准")
    allowed = bytearray(graph["frames"])
    for a, b in data.get("pending_ranges", []):
        allowed[a:b] = bytes([1]) * (b-a)
    for a, b in locked_ranges(data):
        allowed[a:b] = bytes(b-a)
    with before.open(encoding="utf-8-sig", newline="") as f, after.open(encoding="utf-8-sig", newline="") as g:
        for i, (left, right) in enumerate(zip(csv.DictReader(f), csv.DictReader(g), strict=True)):
            require(left == right or allowed[i], f"帧映射在允许范围外发生变化 F{i}")
    require(sha == digest(after), "映射在检查过程中发生变化")
    data["timeline_sha256"] = sha
    data["pending_ranges"] = []
    return commit(root, data, args.base, dict(action="bind", reason=args.reason))


def verify(root, plan, timeline, info, craft=None):
    """The version stamp must travel in the plan and in the independent craft report."""
    if not safe(root, HEAD).exists():
        require("shot_revision" not in plan, "缺少与版本化剪法设计配套的镜头记录")
        return []
    data = load(root)
    rev = data["revision"]
    require(plan == materialize(data, "plan"), "请按当前镜头版本导出剪法设计并重新复核")
    require(data["timeline_sha256"] == info["timeline_sha256"], "时间线已变化，请核对实际依赖并登记新版")
    pinned_events(plan, data["graph"], data["spec"])
    if craft is not None:
        require(document(craft).get("shot_revision") == rev, "技巧报告未复核本次镜头版本")
    info["shot_revision"] = rev
    return [safe(root, HEAD), history(root, rev)]


def commands(subs):
    def command(name, help_text):
        p = subs.add_parser("shot-" + name, help=help_text)
        p.add_argument("project", type=Path)
        return p

    init = command("init", "从核实的计划和帧界登记首版，不改工程")
    init.add_argument("--plan", required=True, type=Path)
    init.add_argument("--timeline", required=True, type=Path)
    init.add_argument("--spec", type=Path)
    init.add_argument("--storyboard", type=Path)
    status = command("status", "只读核对当前或指定历史版本")
    status.add_argument("--revision")
    bind_cmd = command("bind", "核对固定帧界局部改版的两版 CSV 并更新当前映射")
    bind_cmd.add_argument("--before", type=Path, required=True)
    bind_cmd.add_argument("--timeline", type=Path, required=True)
    bind_cmd.add_argument("--base", required=True)
    bind_cmd.add_argument("--reason", required=True)
    command("history", "按镜头查找可恢复的历史版本").add_argument("--shot")
    export = command("export", "向标准输出写剪法设计、可渲染分镜或专项制作参数")
    export.add_argument("--kind", required=True, choices=("plan", "storyboard", "recipe"))
    export.add_argument("--revision")
    lock = command("lock", "锁定指定镜头或部件")
    restore = command("restore", "将历史选项恢复到新版本")
    for p in (lock, restore):
        p.add_argument("--base", required=True)
    lock.add_argument("--unlock", action="store_true")
    restore.add_argument("--from", dest="restore", required=True)
    impact = command("impact", "只读计算影响、复看区间和冲突")
    impact.add_argument("--window", nargs=2, type=int)
    for p in (impact, lock, restore):
        p.add_argument("--shot", required=True)
        p.add_argument("--part", choices=(*PARTS, "all"), default="all")
    choose = command("select", "默认采用最优可行案，用户指定需 --pick 与 --reason")
    choose.add_argument("--pick")
    choose.add_argument("--reason")
    for p in (command("candidates", "只读核对、比较候选"), choose):
        p.add_argument("--choices", type=Path, required=True)
        p.add_argument("--bin-dir", type=Path)


def run(args, root):
    name = args.action
    if name == "shot-init":
        return initialize(root, args)
    rev = getattr(args, "revision", None)
    if name == "shot-status" and not rev and not safe(root, HEAD).exists():
        return dict(managed=False)
    data = load(root, rev)
    if name == "shot-status":
        return summary(data)
    if name == "shot-history":
        return changes(root, data, args.shot)
    if name == "shot-export":
        return materialize(data, args.kind)
    if name in ("shot-candidates", "shot-select"):
        return select(root, data, args)
    if name == "shot-impact":
        return analyze(data, args.shot, args.part, args.window)
    require(args.base == data["revision"], "父版已变，重新读取当前版")
    if name == "shot-bind":
        return bind(root, data, args)
    return change(root, data, args)
