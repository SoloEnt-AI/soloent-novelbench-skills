"""Validate a blind handoff and expose only the requested stage in a fresh directory."""
import argparse
import json
import re
import zipfile
from pathlib import Path


def check(value):
    if not value:
        raise ValueError("invalid handoff")


def matches(value, prefix):
    return isinstance(value, str) and re.fullmatch(prefix + "[0-9a-f]{12}", value)


def unique(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs))
    return result


def validate(archive, family):
    members = archive.infolist()
    names = {entry.filename for entry in members}
    check(len(names) == len(members) and not archive.comment)
    check(all(not e.extra and not e.comment and e.orig_filename == e.filename
              and e.date_time == (1980, 1, 1, 0, 0, 0) for e in members))
    check(sum(e.file_size for e in members) <= 128 * 1024 * 1024)
    expected = {"papers.json", "groups.json"}
    check(expected <= names)
    manifest = json.loads(archive.read("papers.json"), object_pairs_hook=unique)
    check(set(manifest) == {"包号", "稿件"} and matches(manifest["包号"], "R"))
    papers = manifest["稿件"]
    check(isinstance(papers, list) and papers)
    ids = set()
    sources = {}
    for item in papers:
        fields = {"稿号", "题号", "题面", "方式", "状态"}
        check(set(item) in (fields, fields | {"材料"}))
        sid = item["稿号"]
        check(matches(sid, "S") and sid not in ids)
        ids.add(sid)
        check(re.fullmatch(family + r"\d+", item["题号"]) and matches(item["题面"], "P"))
        check(item["方式"] in ("单次对话", "文件", "分段", "自定义"))
        check(item["状态"] in ("完成", "截断", "残缺", "拒答", "报错", "中止"))
        pid = item["题面"]
        expected.add(pid + ".txt")
        refs = item.get("材料", [])
        check(isinstance(refs, list) and refs == sources.setdefault(pid, refs))
        check(len(refs) == len(set(refs)))
        if "材料" in item:
            check(refs)
            if family in ("W", "U"):
                check(("章纲.md" if family == "W" else "原作.md") in refs)
        for name in refs:
            check(re.fullmatch(r"(?:章纲|原作|已有内容[0-9]{2,})\.md", name))
            expected.add(pid + "-" + name)
        if item["状态"] == "完成":
            expected.add(sid + ".txt")
    check(expected == names)
    groups = json.loads(archive.read("groups.json"), object_pairs_hook=unique)
    check(isinstance(groups, list) and len(groups) == len(ids))
    for link in groups:
        check(set(link) == {"稿号", "组号", "轮次", "尝试"})
        check(matches(link["组号"], "G"))
        check(all(type(link[k]) is int and link[k] > 0 for k in ("轮次", "尝试")))
        ids.remove(link["稿号"])
    check(not ids)
    for name in names:
        check(archive.read(name).decode("utf-8").strip())
    return manifest["包号"], names


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("out", type=Path, help="本次阶段的新目录")
    parser.add_argument("--groups", action="store_true", help="单稿评分锁定后只导出匿名分组")
    args = parser.parse_args()
    skill = Path(__file__).resolve().parents[1] / "SKILL.md"
    family = re.search(r"(?m)^name: soloent-([wuf])-report$", skill.read_text(encoding="utf-8"))
    try:
        with zipfile.ZipFile(args.packet) as archive:
            packet, names = validate(archive, family[1].upper())
            check(args.packet.name == "review-" + packet + ".zip")
            expose = {"groups.json"} if args.groups else names - {"groups.json"}
            data = {name: archive.read(name) for name in expose}
    except (ValueError, TypeError, KeyError, RuntimeError, zipfile.BadZipFile, OSError):
        parser.error("匿名包不完整、含额外字段、题类不符或文件名异常。请由执行方重新核查。")
    if args.out.exists() or args.out.is_symlink():
        parser.error("请使用尚不存在的独立目录")
    args.out.mkdir(mode=0o700, parents=True)
    for name, payload in data.items():
        with (args.out / name).open("xb") as f:
            f.write(payload)
    print(packet, "匿名分组" if args.groups else "题面与单稿", len(data), "份文件")


if __name__ == "__main__":
    main()
