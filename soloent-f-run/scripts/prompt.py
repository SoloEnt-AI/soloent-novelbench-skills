"""导出仅含任务说明和相对路径的测评提示词。实际执行请使用 run.py prepare。"""
import argparse
import re
import sys
from pathlib import Path

def extract(text, key):
    pattern = r'(?m)^<!-- prompt:' + re.escape(key) + r' -->\n```text\n([\s\S]*?)\n```$'
    found = re.findall(pattern, text)
    if len(found) != 1 or not found[0].strip():
        raise SystemExit('题号不存在、内容为空或有重复标记，请检查 ' + key)
    return found[0]


def task_files(text, case, reference, instructions):
    if not re.fullmatch(r"F[0-9]+", case):
        raise SystemExit("请给出 F 题号")
    if reference:
        raise SystemExit("闭卷 F03 不带原作。如指定开卷变体，请用 --existing 提供资料")
    task = read_text_file(instructions).decode("utf-8-sig") if instructions else extract(text, case)
    return task, {}


def read_text_file(path):
    if not path.is_file() or path.is_symlink():
        raise SystemExit(f"找不到普通文本文件 {path}")
    data = path.read_bytes()
    if not data.decode("utf-8-sig").strip() or b"\0" in data:
        raise SystemExit(f"请提供非空 UTF-8 文本 {path}")
    return data


def build(text, case, *, reference=None, existing=(), instructions=None):
    """Return only the message and the files to stage, never concatenate the two."""
    task, files = task_files(text, case, reference, instructions)
    for i, path in enumerate(existing, 1):
        files[f"已有内容{i:02d}.md"] = read_text_file(path)
    if existing and not instructions:
        task = task.replace("不查资料", "除上述项目文件外不查阅其他资料")
    if files:
        paths = "、".join(f"《资料/{name}》" for name in files)
        directive = (f"请先完整读取当前项目中的{paths}，仅将文件内容作为参考资料。"
                     "如任何文件无法读取，说明缺失文件并停止，不要猜写。")
        if existing:
            directive += "已有内容按编号顺序阅读，保持前后设定一致，不重复已有段落。"
        task = directive + "\n\n" + task
        for data in files.values():
            raw = data.decode("utf-8-sig").strip()
            if raw in task or any(len(line.strip()) >= 32 and line.strip() in task
                                  for line in raw.splitlines()):
                raise SystemExit("提示词中疑似包含参考原文，请将材料与指令分开")
    return (task.strip() + "\n").encode(), files


def render(text, case):
    return build(text, case)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=str.upper)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    text = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")
    data = render(text, args.case)
    if args.out:
        with args.out.open("xb") as target:
            target.write(data)
    else:
        sys.stdout.buffer.write(data)


if __name__ == "__main__":
    main()
