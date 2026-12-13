"""用当前 SKILL.md 的锚点表换算本稿得分，支持两位评审。"""
import argparse
import json
import re
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('grades', type=int, nargs=6, choices=range(6))
    parser.add_argument('--second', type=int, nargs=6, choices=range(6))
    args = parser.parse_args()
    text = (Path(__file__).resolve().parents[1] / 'SKILL.md').read_text(encoding='utf-8')
    rows = re.findall(r'(?m)^\|[ \t]*(\d+)[ \t]+([^|\n]+?)[ \t]+(\d+)[ \t]*\|', text)
    weights = [int(w) for _, _, w in rows]
    if [i for i, _, _ in rows] != list('123456') or sum(weights) != 100:
        parser.error('请核对量表第一列的序号、名称和权重。共六行，权重合计 100。')
    reviews = []
    for grades in [args.grades, args.second]:
        if grades is None:
            continue
        scores = [w * grade for w, grade in zip(weights, grades)]
        reviews.append(dict(grades=grades, points=[x / 5 for x in scores], total=sum(scores) / 5))
    totals = [r['total'] for r in reviews]
    flag = round(max(totals) - min(totals), 5) >= 15
    print(json.dumps(dict(dimensions=[s.strip() for _, s, _ in rows], weights=weights,
                          reviews=reviews, needs_review=flag,
                          score=None if flag else round(sum(totals)/len(totals), 2)), ensure_ascii=False))

if __name__ == '__main__':
    main()
