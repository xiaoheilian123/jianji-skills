"""Project-local observations. No service IDs, uploads, scanning or automatic recognition."""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import sys

VOCAB = Path(__file__).resolve().parents[1] / "assets/tags.json"
FORMAT = "jianji-local-tags-v1"
PERSON = {"action", "emotion", "stage"}


def local(path):
    path = path.absolute()
    if (path.drive.startswith("\\\\") or ".." in path.parts or ":" in str(path)[len(path.drive):]
            or path.is_reserved() or any(p.is_symlink() or p.is_junction() for p in (path, *path.parents))
            or path.resolve() != path):
        raise ValueError("请指定无重定向的本机路径")
    return path


def text(value):
    return isinstance(value, str) and bool(value) and value == value.strip() and value.isprintable()


def vocabulary(extra):
    base = json.loads(VOCAB.read_text(encoding="utf-8-sig"))
    categories = base["categories"]
    sources = [base]
    if extra:
        sources.append(json.loads(local(extra).read_text(encoding="utf-8-sig")))
    words, lookup = [], {}
    for source in sources:
        if (not isinstance(source, dict) or source.get("version") != 1
                or not isinstance(source.get("tags"), list)):
            raise ValueError("词表需要 version 1 和 tags 数组")
        for word in source["tags"]:
            name, kind = word["name"], word["category"]
            aliases = word.get("aliases", [])
            scope = "person" if kind in PERSON else "scene"
            if (not text(name) or kind not in categories or word["scope"] != scope
                    or not text(word["definition"]) or not isinstance(aliases, list)
                    or not all(map(text, aliases))):
                raise ValueError("请检查词名、分类、适用对象、定义和别名")
            for key in set([name, *aliases]):
                if key in lookup:
                    raise ValueError(f"标签或别名重复 {key}")
                lookup[key] = word
            words.append(word)
    return categories, words, lookup


def canonical(names, lookup, scope=None):
    result = []
    for name in names:
        if name not in lookup:
            raise ValueError(f"未知标签 {name}，请查词或使用 --extra")
        word = lookup[name]
        if scope and word["scope"] != scope:
            raise ValueError(f"{name} 不适用于 {scope}，人物词用 --person-tag，画面词用 --tag")
        if word["name"] not in result:
            result.append(word["name"])
    return result


def validate(row, lookup):
    fields = {"format", "file", "tags", "person", "person_tags", "start", "end", "evidence"}
    if (not isinstance(row, dict) or set(row) != fields or row["format"] != FORMAT or not text(row["file"])
            or not isinstance(row["tags"], list) or not isinstance(row["person_tags"], list)
            or (row["evidence"] is not None and not text(row["evidence"]))):
        raise ValueError("不是有效的本地标签记录")
    if not (row["person_tags"] or row["tags"]):
        raise ValueError("至少指定一个标签")
    if (row["person_tags"] and not row["person"]) or (row["person"] is not None and not text(row["person"])):
        raise ValueError("人物标签必须用 --person 指定同一人物")
    for field, scope in (("tags", "scene"), ("person_tags", "person")):
        if row[field] != canonical(row[field], lookup, scope):
            raise ValueError("索引含重复或非标准词")
    start, end = row["start"], row["end"]
    if start is not None or end is not None:
        if not all(type(t) in (int, float) and math.isfinite(t) for t in (start, end)) or not 0 <= start < end:
            raise ValueError("请同时填写片内起止秒数，满足 0 ≤ start < end")


def records(path, lookup):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.endswith("\n"):
                raise ValueError("索引尾行不完整，未追加")
            row = json.loads(line)
            validate(row, lookup)
            yield row
        if not stream.tell():
            raise ValueError("已有文件为空，请指定新索引")


def invoke(args):
    categories, words, lookup = vocabulary(args.extra)
    if args.command == "categories":
        counts = Counter(w["category"] for w in words)
        return dict(version=1, total=len(words), categories=[
            dict(category=k, name=v, count=counts[k]) for k, v in categories.items()])
    if args.command == "list":
        if args.category and args.category not in categories and args.category not in categories.values():
            raise ValueError("未知分类，请先查看 categories")
        tags = [w for w in words if (not args.category or args.category in (w["category"], categories[w["category"]]))
                and any(args.query in alias for alias in [w["name"], *w.get("aliases", [])])]
        return dict(count=len(tags), tags=tags)

    path = local(args.index)
    if path.suffix.lower() != ".jsonl" or (path.exists() and (not path.is_file() or path.stat().st_nlink != 1)):
        raise ValueError("请选择新建或本工具生成的本地 .jsonl 索引，不能使用硬链接")
    if args.command == "search":
        required = set(canonical(args.tag, lookup))
        matches = [r for r in records(path, lookup) if (args.person is None or r["person"] == args.person)
                   and required.issubset(r["tags"] + r["person_tags"])]
        return dict(count=len(matches), matches=matches)

    file = local(args.file)
    if file == path or not file.is_file():
        raise ValueError("请指定已有素材文件")
    ref = os.path.relpath(file, path.parent) if file.drive == path.drive else str(file)
    row = dict(format=FORMAT, file=ref, tags=canonical(args.tag, lookup, "scene"), person=args.person,
               person_tags=canonical(args.person_tag, lookup, "person"), start=args.start,
               end=args.end, evidence=args.evidence)
    validate(row, lookup)
    exists = path.exists()
    if exists:
        # Validate every line before writing, even when a matching observation was found earlier.
        duplicate = False
        for record in records(path, lookup):
            if record == row:
                duplicate = True
        if duplicate:
            return dict(added=False, record=row)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a" if exists else "x", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    return dict(added=True, record=row)


def parser():
    cli = argparse.ArgumentParser(description="离线标签工具。只记录指定观察，不识别、扫描或上传素材。")
    commands = cli.add_subparsers(dest="command", required=True)
    for name, purpose in (("categories", "查看分类"), ("list", "查标准词或别名"),
                          ("add", "追加一条观察"), ("search", "在同一条记录中匹配所有条件")):
        cmd = commands.add_parser(name, help=purpose, allow_abbrev=False)
        cmd.add_argument("--extra", type=Path, help="本机扩展词表 JSON")
        if name == "list":
            cmd.add_argument("--category", help="中文或英文分类")
            cmd.add_argument("--query", default="", help="词名或别名片段")
        if name in ("add", "search"):
            cmd.add_argument("--index", type=Path, required=True, help="私有 .jsonl 索引，建议放在 .local/ 内")
            cmd.add_argument("--person", help="本条观察的人物")
            cmd.add_argument("--tag", action="append", default=[], help="画面标签，检索时也可用人物词。可重复")
        if name == "add":
            cmd.add_argument("--file", type=Path, required=True, help="本地素材路径")
            cmd.add_argument("--person-tag", action="append", default=[], help="同一人物的标签，可重复")
            cmd.add_argument("--start", type=float, help="片内开始秒数")
            cmd.add_argument("--end", type=float, help="片内结束秒数")
            cmd.add_argument("--evidence", help="观察依据")
    return cli


def main(argv):
    try:
        result = invoke(parser().parse_args(argv))
    except (OSError, KeyError, TypeError, OverflowError, ValueError) as exc:
        detail = str(exc) if isinstance(exc, ValueError) else "请检查本地文件、权限及数据格式"
        print(json.dumps(dict(error=detail), ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
