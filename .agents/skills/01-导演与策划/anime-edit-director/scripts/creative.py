"""Creative sign-off for a specific film. Visual judgments belong to the reviewers."""
import csv
import hashlib
import json
import math
from pathlib import Path
import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def document(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(data, dict), f"{path.name} 需要 JSON 对象")
    return data


def words(row, field, where):
    value = row.get(field)
    require(isinstance(value, str) and value.strip().lower() not in
            {"", "-", "—", "无", "待定", "待补", "待验证", "未核验", "略", "同上", "todo", "tbd", "none", "n/a"},
            f"{where} 缺少 {field} 的具体内容")
    return value.strip()


def rows(data, key):
    entries = data.get(key)
    require(isinstance(entries, list) and all(isinstance(item, dict) for item in entries),
            f"{key} 需要对象数组")
    return entries


def frame(n, stop):
    require(type(n) is int and 0 <= n < stop, f"帧号 {n} 超出 [0,{stop}) 或格式不符")
    return n


def boundaries(path):
    """Use actual display frames. An overlap has only one incoming boundary."""
    if path.suffix.lower() == ".csv":
        starts, previous, count = [], None, 0
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                require(int(row["帧"]) == count, f"帧映射在第 {count} 帧不连续")
                current = words(row, "镜号", f"第 {count} 帧")
                if current != previous:
                    starts.append(count)
                previous = current
                count += 1
        require(count, "空帧映射")
        return count, starts[1:], None, False

    timeline = document(path)
    total = timeline["frames"]
    require(type(total) is int and total > 0, "时间线缺少有效总帧数")
    clips = timeline["clip_frames"]
    require(isinstance(clips, list) and clips and timeline.get("clips", len(clips)) == len(clips),
            "clip_frames 与镜头数不符")
    starts, last = [], 0
    for pair in clips:
        require(isinstance(pair, list) and len(pair) == 2, f"无效镜头区间 {pair}")
        first, stop = pair
        frame(first, total)
        frame(stop, total + 1)
        require((not starts or first > starts[-1]) and first <= last < stop,
                f"非连续或倒序主轨 {pair}")
        starts.append(first)
        last = stop
    require(last == total, "主轨未覆盖全片")
    return total, starts[1:], timeline["fps"], bool(timeline.get("layer_frames"))


def technique(row, where):
    name = words(row, "technique", where)
    generic = r"(?:普通|简单|基础|直接|原片|原画|原作|自带|自然|纯|常规|默认|无技巧|仅|无|不做|沿用)*"
    generic += r"(?:顺切|硬切|直切|切镜|切换|顺接|切|转场|运镜|特效|战斗特效|推拉|推近|拉远|变速|调色|卡点|叠化|淡入淡出|留白|cut|hardcut|dissolve)(?:转场)?"
    require(not re.fullmatch(generic, re.sub(r"\s+", "", name), re.I),
            f"{where} 的「{name}」缺少具体剪辑技巧")
    return name


def key(row, total):
    return words(row, "track", "转场"), frame(row["at"], total)


def check_plan(plan_path, timeline_path):
    plan = document(plan_path)
    total, cuts, fps, layered = boundaries(timeline_path)
    speed = plan["fps"]
    require(type(speed) in (int, float) and math.isfinite(speed) and speed > 0 and
            (fps is None or abs(fps - speed) < .001), "计划帧率与时间线不符")
    sections = rows(plan, "sections")
    end = 0
    for i, s in enumerate(sections, 1):
        where = f"第 {i} 段"
        require(frame(s["start"], total) == end < frame(s["end"], total + 1),
                f"{where} 未连续覆盖成片")
        end = s["end"]
        technique(s, where)
        for field in ("trigger", "change", "techniques", "combinations", "references", "sample_note"):
            words(s, field, where)
        require(s.get("samples") in ("matched", "no_match", "offline", "user_excluded"),
                f"{where} 缺少样片查询结果")
        if s["samples"] == "matched":
            points = rows(s, "points")
            require(points, f"{where} 已匹配但没有看点")
            for point in points:
                begin, finish = point["start_s"], point["end_s"]
                require(all(type(t) in (int, float) and math.isfinite(t) for t in (begin, finish))
                        and 0 <= begin < finish and "#samples/" in words(point, "url", where),
                        f"{where} 看点链接或区间无效")
                words(point, "note", where)
    require(end == total, "段落未覆盖全片")
    if layered:
        words(plan, "layer_review", "图层换景核对")
    transitions = rows(plan, "transitions")
    seen = set()
    for item in transitions:
        track, at = k = key(item, total)
        where = f"{track} 第 {at} 帧转场"
        require(at > 0 and k not in seen, f"{where} 重复或位于首帧")
        seen.add(k)
        technique(item, where)
        for field in ("trigger", "out", "in", "change"):
            words(item, field, where)
    actual = {at for track, at in seen if track == "main"}
    missing, extra = sorted(set(cuts) - actual), sorted(actual - set(cuts))
    require(not missing and not extra, f"主轨转场遗漏帧 {missing}，多报帧 {extra}")
    if not transitions:
        words(plan, "continuous", "一镜到底依据")
    return plan, dict(frames=total, fps=speed, sections=len(sections), main_transitions=len(cuts),
                      transitions=len(seen), plan_sha256=digest(plan_path), timeline_sha256=digest(timeline_path))


def reviewer(report, role, sha, total):
    require(report.get("role") == role and report.get("film_sha256") == sha,
            f"{role} 审片角色或成片摘要不符")
    require(report.get("playback") is True and report.get("ok") is True,
            f"{role} 未连看或未通过")
    words(report, "summary", role)
    for issue in rows(report, "issues"):
        frame(issue["at"], total)
        require(issue.get("resolved") is True, f"{role} 第 {issue['at']} 帧问题未解决")
        for name in ("problem", "fix", "recheck"):
            words(issue, name, role)
    return words(report, "reviewer", role).casefold()


def evidence(root, proof, expected, where):
    require(proof.get("verified") is True and technique(proof, where) == expected["technique"].strip(),
            f"{where} 未落实计划手法，调整后需更新方案并复核")
    for name in ("params", "observed"):
        words(proof, name, where)
    ref = Path(words(proof, "comparison", where))
    require(not ref.anchor and ".." not in ref.parts and ":" not in str(ref) and not ref.is_reserved(),
            f"{where} 对照图须用审片目录内相对路径")
    path = (root / ref).resolve(strict=True)
    require(path.is_relative_to(root) and path.is_file(), f"{where} 对照图越界或不可用")
    return path


def validate(args):
    """Return evidence dependencies only after technical and independent reviews agree."""
    plan, info = check_plan(args.plan, args.timeline)
    sha = digest(args.film)
    tech, craft, audience = map(document, (args.technical, args.craft, args.audience))
    total = info["frames"]
    decode = tech["decode_check"]
    require(tech.get("film_sha256") == sha and tech.get("ok") is True and tech.get("decoded") is True
            and tech.get("errors") == [] and decode["ok"] is True and decode["software"]["frames"] == total
            and abs(tech["fps"] - info["fps"]) < .001 and decode["checks"]
            and all(c["status"] == "match" and c["frames"] == total and c["different_frames"] == 0
                    for c in decode["checks"].values()), "技术复核失败或成片版本、帧数、帧率不符")
    a = reviewer(craft, "craft", sha, total)
    b = reviewer(audience, "audience", sha, total)
    require(a != b and audience.get("blind") is True, "需不同审片人独立审片，观众须盲看")
    require(all(craft.get(k) == info[k] for k in ("plan_sha256", "timeline_sha256")),
            "技巧复核与当前分镜或时间线不符")
    require(craft.get("all_transitions_checked") is True, "未对画面核清实际交接，包括层内换景")
    if not info["transitions"]:
        words(craft, "continuous", "实际成片无转场的核验依据")
    root = args.craft.parent
    files = set()
    proofs = rows(craft, "sections")
    require(len(proofs) == info["sections"], "段落实见记录数量不符")
    for i, (expected, proof) in enumerate(zip(plan["sections"], proofs), 1):
        require(expected["start"] <= frame(proof["at"], total) < expected["end"],
                f"第 {i} 段实见帧错位")
        files.add(evidence(root, proof, expected, f"第 {i} 段"))
    pending = {key(row, total): row for row in plan["transitions"]}
    for proof in rows(craft, "transitions"):
        k = key(proof, total)
        require(k in pending, f"转场 {k} 重复或错位")
        files.add(evidence(root, proof, pending.pop(k), f"转场 {k}"))
    require(not pending, f"缺少实际转场复核 {list(pending)}")
    from PIL import Image
    for path in sorted(files):
        with Image.open(path) as image:
            image.verify()
    return sorted(files), dict(info, film_sha256=sha)
