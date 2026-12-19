"""Prepare and verify a SoloEnt run. Desktop actions belong to the operator."""
import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from prompt import build

FIELDS = "批次,题号,题面版本,方式,模型,轮次,尝试,状态,题面路径,原稿路径,平台与配置,耗时秒,输入token,输出token,费用及币种,备注".split(",")
EXTRA = ["实选模型", "发送时间", "结束时间", "题面SHA256", "原稿SHA256", "项目路径", "材料清单"]
FINALS = ["完成", "截断", "残缺", "拒答", "报错", "中止"]


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def content(path):
    require(path.is_file() and not path.is_symlink(), f"缺少普通文件 {path}")
    data = path.read_bytes()
    require(data.decode("utf-8-sig").strip(), f"文件为空 {path}")
    return data


def write_record(folder, row):
    with tempfile.NamedTemporaryFile(dir=folder, mode="w", encoding="utf-8", delete=False) as f:
        json.dump(row, f, ensure_ascii=False, indent=2)
    os.replace(f.name, folder / "record.json")


def read_record(folder):
    return json.loads((folder / "record.json").read_text(encoding="utf-8"))


def check_batch(batch):
    dest = batch / "runs.csv"
    if dest.exists():
        with dest.open(encoding="utf-8-sig", newline="") as f:
            header = next(csv.reader(f), [])
            require(header in (FIELDS + EXTRA, FIELDS + EXTRA[:-1]), "已有其他格式的清单，保留原文件")
            for row in csv.DictReader(f, fieldnames=header):
                source = batch / row["题面路径"]
                require(source.parent.parent == batch and source.parent.name.startswith("run-")
                        and (source.parent / "record.json").is_file(),
                        "清单含手工记录或缺少对应目录，请核实批次，保留原清单")


def summary(batch):
    rows = [read_record(p.parent) for p in sorted(batch.glob("run-*/record.json"))]
    require(rows, "本批次没有运行记录")
    dest = batch / "runs.csv"
    with tempfile.NamedTemporaryFile(dir=batch, mode="w", encoding="utf-8-sig",
                                     newline="", delete=False) as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS + EXTRA)
        writer.writeheader()
        writer.writerows(rows)
    os.replace(f.name, dest)
    for row in rows:
        print(row["项目路径"], row["题号"], row["模型"], row["轮次"], row["尝试"], row["状态"])


def materials(folder, row, live=False):
    """Validate frozen references. Check the project copies before submission."""
    manifest = json.loads(row.get("材料清单") or "{}")
    require(isinstance(manifest, dict), "材料清单格式错误")
    snapshot = folder / "snapshot"
    require(bool(manifest) == snapshot.exists() and not snapshot.is_symlink(), "材料快照与记录不符")
    if not manifest:
        return manifest
    require(set(p.name for p in snapshot.iterdir()) == set(manifest), "快照文件清单不一致")
    if live:
        root = folder / "project" / "资料"
        require(not root.parent.is_symlink() and root.is_dir() and not root.is_symlink(), "缺少项目资料目录")
        require({p.name for p in root.iterdir() if p.name != ".DS_Store"} == set(manifest),
                "项目资料缺失或含额外文件，请先核对")
    for name, expected in manifest.items():
        require(re.fullmatch(r"(?:章纲|原作|已有内容[0-9]{2,})\.md", name), "材料名称异常")
        require(digest(content(snapshot / name)) == expected, "原始材料快照已变")
        if live:
            require(digest(content(root / name)) == expected, "项目材料已变，请先核对")
    return manifest


def prepare(batch, args):
    require(args.model.strip() and args.round > 0 and args.attempt > 0, "检查模型、轮次和尝试编号")
    skill = Path(__file__).resolve().parents[1]
    text = (skill / "SKILL.md").read_text(encoding="utf-8")
    family = re.search(r"(?m)^name: soloent-([wuf])-run$", text)
    require(family and re.fullmatch(family[1].upper() + r"[0-9]+", args.case), "请核对题号")
    data, refs = build(text, args.case, reference=args.reference,
                       existing=args.existing, instructions=args.input)
    if args.case.startswith("F") and refs:
        args.version += "-开卷"
    manifest = {name: digest(raw) for name, raw in refs.items()}
    model = args.model.strip()
    key = "-".join([args.case, digest(model.encode())[:12], f"r{args.round:02d}", f"a{args.attempt:02d}"])
    folder = batch / ("run-" + key)
    require(not folder.exists(), "本次记录已存在，先用 status 核实，手动重试请增加 --attempt")
    folder.mkdir(parents=True)
    (folder / "project").mkdir()
    if refs:
        for root in (folder / "project" / "资料", folder / "snapshot"):
            root.mkdir()
            for name, raw in refs.items():
                (root / name).write_bytes(raw)
    (folder / "input.md").write_bytes(data)
    row = dict.fromkeys(FIELDS + EXTRA, "")
    row.update(批次=batch.name, 题号=args.case, 题面版本=args.version, 方式=args.mode,
               模型=model, 轮次=args.round, 尝试=args.attempt, 状态="待运行",
               题面路径=folder.name + "/input.md", 题面SHA256=digest(data),
               项目路径=folder.name + "/project",
               材料清单=json.dumps(manifest, ensure_ascii=False, sort_keys=True))
    materials(folder, row, live=True)
    write_record(folder, row)
    print(folder)


def update(folder, args):
    row = read_record(folder)
    require(row["题面SHA256"] == digest(content(folder / "input.md")), "实际输入已变，先核实原题")
    refs = materials(folder, row, live=args.command in ("check", "submitted") or
                     getattr(args, "status", None) == "完成")
    if args.command in ("check", "submitted"):
        if row["题号"][0] in "WU":
            require(refs, "旧版内嵌题面无法用于新发题，请新建独立项目")
        require(row["状态"] == "待运行", "已有发送记录，不可再次提交")
        require(args.actual.strip() == row["模型"], "实选模型与计划不符，请核实，勿重复发题")
        if args.command == "check":
            print("提示词、项目材料及模型名称匹配，尚未发送")
            return
        require(args.config.strip(), "请登记实际平台与配置")
        row.update(实选模型=args.actual.strip(), 平台与配置=args.config, 状态="运行中", 发送时间=now())
    else:
        require(row["状态"] == "运行中", "仅可结束已提交且尚未结案的尝试")
        path = folder / "output.md"
        if path.exists() or args.status == "完成":
            data = content(path)
            require(digest(data) != row["题面SHA256"], "原稿与题面相同，请检查复制来源")
            if args.status == "完成":
                require(digest(data) not in refs.values(), "原稿与参考材料完全相同，请检查导出来源")
            row.update(原稿路径=folder.name + "/output.md", 原稿SHA256=digest(data))
        require(args.status == "完成" or args.note.strip(), "异常时请给出 --note")
        require(args.seconds is None or args.seconds >= 0, "耗时不能为负")
        row.update(状态=args.status, 结束时间=now(), 备注=args.note,
                   耗时秒=args.seconds if args.seconds is not None else "",
                   输入token=args.tokens_in, 输出token=args.tokens_out, 费用及币种=args.cost)
    write_record(folder, row)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("batch", type=Path)
    prep.add_argument("case", type=str.upper)
    prep.add_argument("model")
    prep.add_argument("--round", type=int, default=1)
    prep.add_argument("--attempt", type=int, default=1)
    prep.add_argument("--version", default="v0.3")
    prep.add_argument("--mode", default="单次对话")
    prep.add_argument("--input", type=Path, help="仅含任务指令的 UTF-8 文本")
    prep.add_argument("--reference", type=Path, help="替换本题章纲或原作，须同时提供 --input")
    prep.add_argument("--existing", type=Path, action="append", default=[],
                      help="附加已有正文或设定，按阅读顺序重复传入")
    sub.add_parser("status").add_argument("batch", type=Path)
    check = sub.add_parser("check")
    check.add_argument("folder", type=Path)
    check.add_argument("actual")
    sent = sub.add_parser("submitted")
    sent.add_argument("folder", type=Path)
    sent.add_argument("actual")
    sent.add_argument("config")
    done = sub.add_parser("finish")
    done.add_argument("folder", type=Path)
    done.add_argument("status", choices=FINALS)
    done.add_argument("--note", default="")
    done.add_argument("--seconds", type=float)
    done.add_argument("--tokens-in", default="")
    done.add_argument("--tokens-out", default="")
    done.add_argument("--cost", default="")
    args = parser.parse_args()
    if args.command in ("prepare", "status"):
        batch = args.batch.resolve()
        check_batch(batch)
        if args.command == "prepare":
            prepare(batch, args)
    else:
        folder = args.folder.resolve()
        batch = folder.parent
        check_batch(batch)
        update(folder, args)
    summary(batch)


if __name__ == "__main__":
    main()
