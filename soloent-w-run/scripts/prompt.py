"""读取题库目录、通用指令和所选章纲，输出一份完整题面。"""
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

def render(text, case):
    if not re.fullmatch(r'W[0-9]{2}', case):
        raise SystemExit('请给出 W 题号')
    pattern = (r'(?m)^\| \[' + case + r'\]\(references/' + case
               + r'\.md\) \| ([^|\n]+?) \| ([^|\n]+?) \|$')
    entries = re.findall(pattern, text)
    if len(entries) != 1:
        raise SystemExit('题号缺失或重复，请核对题库目录 ' + case)
    title, genre = entries[0]
    path = Path(__file__).resolve().parents[1] / 'references' / (case + '.md')
    outline = path.read_text(encoding='utf-8-sig').strip()
    parts = re.split(r'(?m)^第[ \t]*([0-9一二三四五六七八九十]+)[ \t]*[章节集]', outline)
    if parts[1::2] not in (list('123'), list('一二三')) or not all(x.strip() for x in parts[2::2]):
        raise SystemExit('请核对三章章纲及顺序 ' + case)
    head = f'# 正文｜{case}｜{genre}｜{title}'
    return ('\n\n'.join([head, extract(text, 'COMMON'), outline]) + '\n').encode('utf-8')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', type=str.upper)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    text = (Path(__file__).resolve().parents[1] / 'SKILL.md').read_text(encoding='utf-8')
    data = render(text, args.case)
    if args.out:
        with args.out.open('xb') as target:
            target.write(data)
    else:
        sys.stdout.buffer.write(data)

if __name__ == '__main__':
    main()
