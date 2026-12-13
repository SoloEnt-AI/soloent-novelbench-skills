"""读取同目录上级 SKILL.md，仅输出选中的题面。"""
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

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', type=str.upper)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    text = (Path(__file__).resolve().parents[1] / 'SKILL.md').read_text(encoding='utf-8')
    if not re.fullmatch('[WUF][0-9]+', args.case):
        parser.error('请给出题号')
    prompt = extract(text, args.case)
    if args.case.startswith('W'):
        head, rest = prompt.split('\n\n', 1)
        prompt = '\n\n'.join([head, extract(text, 'COMMON'), rest])
    data = (prompt + '\n').encode('utf-8')
    if args.out:
        with args.out.open('xb') as target:
            target.write(data)
    else:
        sys.stdout.buffer.write(data)

if __name__ == '__main__':
    main()
