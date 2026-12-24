#!/usr/bin/env python3
"""Compare two binary-judge runs item by item.

    python3 compare_binary_runs.py --a results/full-gpt-6.1-sol \
        --b results/full-claude-opus-5-5 --out analysis/judge-compare

Only trials present and fully scored in both runs are compared. Reports, per
item: the full 0/0.5/1 cross-tabulation and each judge's two-pass agreement. No score is
imputed, and a model whose run is incomplete is reported as such rather than
compared on a shrunken sample without saying so.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ITEM_IDS = tuple(f'C{i:02d}' for i in range(1, 8)) + tuple(f'Q{i:02d}' for i in range(1, 30))
SCORE_VALUES = (0, 0.5, 1)


def load(results: Path):
    out = {}
    for f in sorted(results.glob('*/*/result.json')):
        raw = f.read_bytes()
        r = json.loads(raw)
        if 'scores' not in r or r.get('status') != 'reviewed':
            continue
        items, pass_scores = {}, {}
        for group in ('C', 'Q'):
            for iid, v in ((r['scores'].get(group) or {}).get('per_item') or {}).items():
                if v.get('mean_0_1') is not None:
                    items[iid] = v['mean_0_1']
                    pass_scores[iid] = v.get('pass_scores', [])
        if set(items) != set(ITEM_IDS):
            raise ValueError(f'{f}: reviewed record must contain all 36 scored items')
        for iid, mean in items.items():
            votes = pass_scores[iid]
            if (len(votes) != 2 or any(type(v) not in (int, float) or v not in (0, 1) for v in votes)
                    or mean not in SCORE_VALUES or mean != sum(votes) / 2):
                raise ValueError(f'{f}: {iid} must contain two binary passes and their unchanged mean')
        for group in ('C', 'Q'):
            if r['scores'][group].get('total') != sum(v for i, v in items.items() if i.startswith(group)):
                raise ValueError(f'{f}: {group} total does not match item means')
        if r['trial_id'] in out:
            raise ValueError(f'{f}: duplicate trial_id {r["trial_id"]}')
        out[r['trial_id']] = {'model': r['model'], 'task': r.get('task'),
                              'rubric_version': r.get('rubric_version'),
                              'case_id': r.get('case_id'), 'items': items,
                              'pass_scores': pass_scores, 'sha256': hashlib.sha256(raw).hexdigest(),
                              'C': (r['scores']['C'] or {}).get('total'),
                              'Q': (r['scores']['Q'] or {}).get('total')}
    return out


def cross_summary(pairs, label_a, label_b):
    """Keep all nine cells; agreement is the diagonal, including (0.5, 0.5)."""
    counts = Counter(pairs)
    if any(a not in SCORE_VALUES or b not in SCORE_VALUES for a, b in counts):
        raise ValueError('Expected two-pass means in {0, 0.5, 1}')
    n = sum(counts.values())
    return {'n': n, 'both_1': counts[1, 1], 'both_0': counts[0, 0],
            'both_0_5': counts[0.5, 0.5],
            f'{label_a}_1_{label_b}_0': counts[1, 0],
            f'{label_a}_0_{label_b}_1': counts[0, 1],
            'one_judge_split': sum(v for (a, b), v in counts.items() if (a == 0.5) != (b == 0.5)),
            'matrix': {str(a): {str(b): counts[a, b] for b in SCORE_VALUES} for a in SCORE_VALUES},
            'agreement': sum(counts[v, v] for v in SCORE_VALUES) / n if n else None}


def repeat_summary(run, trial_ids):
    """Use the same shared trials as the cross-judge comparison."""
    def count(ids):
        counts = Counter(tuple(run[t]['pass_scores'][i]) for t in trial_ids for i in ids)
        n = sum(counts.values())
        split = counts[0, 1] + counts[1, 0]
        return {'n': n, 'agree': n - split, 'disagree': split,
                'agreement': (n - split) / n if n else None,
                'matrix': {str(a): {str(b): counts[a, b] for b in (0, 1)} for a in (0, 1)}}
    return {'trials': len(trial_ids),
            'trials_with_disagreement': sum(any(len(set(run[t]['pass_scores'][i])) > 1 for i in ITEM_IDS)
                                            for t in trial_ids),
            'overall': count(ITEM_IDS),
            'groups': {g: count([i for i in ITEM_IDS if i.startswith(g)]) for g in ('C', 'Q')},
            'per_item': {i: count([i]) for i in ITEM_IDS}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--a', required=True, help='results dir of judge A')
    ap.add_argument('--b', required=True, help='results dir of judge B')
    ap.add_argument('--label-a', default='A')
    ap.add_argument('--label-b', default='B')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    if args.label_a == args.label_b:
        ap.error('judge labels must be distinct')
    A, B = load(Path(args.a)), load(Path(args.b))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    common = sorted(set(A) & set(B))
    only_a, only_b = sorted(set(A) - set(B)), sorted(set(B) - set(A))
    for trial in common:
        for field in ('case_id', 'model', 'task', 'rubric_version'):
            if A[trial][field] != B[trial][field]:
                raise ValueError(f'{trial}: mismatched {field}; do not compare different units or rubric versions')

    def coverage(path):
        counts = Counter(json.loads(f.read_bytes()).get('status', 'unknown')
                         for f in Path(path).glob('*/*/result.json'))
        return dict(counts)

    item_ids = sorted({i for t in common for i in A[t]['items'] if i in B[t]['items']})
    per_item = {}
    for iid in item_ids:
        per_item[iid] = cross_summary(((A[t]['items'][iid], B[t]['items'][iid]) for t in common),
                                      args.label_a, args.label_b)

    rows = []
    for t in common:
        a, b = A[t], B[t]
        ids = set(a['items']) & set(b['items'])
        diffs = [i for i in sorted(ids) if abs(a['items'][i] - b['items'][i]) > 1e-9]
        rows.append({'trial_id': t, 'task': a['task'], 'case_id': a['case_id'],
                     f'C_{args.label_a}': a['C'], f'C_{args.label_b}': b['C'],
                     f'Q_{args.label_a}': a['Q'], f'Q_{args.label_b}': b['Q'],
                     'items_compared': len(ids), 'items_differ': len(diffs),
                     'item_agreement': round((len(ids) - len(diffs)) / len(ids), 4) if ids else None,
                     'differing_items': ' '.join(diffs)})

    def summary(key):
        vals = [r[key] for r in rows if r[key] is not None]
        return {'n': len(vals), 'mean': sum(vals) / len(vals) if vals else None,
                'exact_match_trials': sum(1 for v in vals if abs(v) < 1e-9),
                'within_1_item': sum(1 for v in vals if v <= 1 + 1e-9),
                'differ_ge_2_items': sum(1 for v in vals if v >= 2 - 1e-9)}

    payload = {'label_a': args.label_a, 'label_b': args.label_b,
               'comparison_version': 'pass_mean_3x3.v1',
               'comparison_script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               'source_status_counts': {args.label_a: coverage(args.a), args.label_b: coverage(args.b)},
               'source_result_sha256': {label: {t: r['sha256'] for t, r in run.items()}
                                        for label, run in ((args.label_a, A), (args.label_b, B))},
               'trials_a': len(A), 'trials_b': len(B), 'trials_compared': len(common),
               'only_in_a': only_a, 'only_in_b': only_b,
               'C_totals': {args.label_a: sorted({r[f'C_{args.label_a}'] for r in rows}),
                            args.label_b: sorted({r[f'C_{args.label_b}'] for r in rows})},
               'C_mean': {args.label_a: (sum(r[f'C_{args.label_a}'] for r in rows) / len(rows)) if rows else None,
                          args.label_b: (sum(r[f'C_{args.label_b}'] for r in rows) / len(rows)) if rows else None},
               'Q_mean': {args.label_a: (sum(r[f'Q_{args.label_a}'] for r in rows) / len(rows)) if rows else None,
                          args.label_b: (sum(r[f'Q_{args.label_b}'] for r in rows) / len(rows)) if rows else None},
               'per_item': per_item,
               'cross_judge': cross_summary(((A[t]['items'][i], B[t]['items'][i])
                                             for t in common for i in item_ids), args.label_a, args.label_b),
               'within_judge': {args.label_a: repeat_summary(A, common),
                                args.label_b: repeat_summary(B, common)},
               'item_diff_count': summary('items_differ'),
               'note': 'Pass-averaged verdicts are compared; 0.5 means the two passes split. '
                       'Within-judge agreement compares the two raw binary passes on the same shared trials. '
                       'A mean of 0.5 denotes split votes, not partial correctness or a calibrated probability. '
                       'Agreement is descriptive, not accuracy; item comparisons are not independent samples. '
                       'Only trials fully scored in both runs are compared.'}
    (out / 'compare.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    with (out / 'per_trial.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]) if rows else ['trial_id'])
        w.writeheader()
        w.writerows(rows)
    with (out / 'per_item_matrix.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['item', f'{args.label_a}_mean', f'{args.label_b}_mean', 'count'])
        for iid, v in per_item.items():
            for a in SCORE_VALUES:
                for b in SCORE_VALUES:
                    w.writerow([iid, a, b, v['matrix'][str(a)][str(b)]])

    a_lab, b_lab = args.label_a, args.label_b
    lines = ['# 两判对比', '',
             f'A = {a_lab}（{len(A)} reviewed），B = {b_lab}（{len(B)} reviewed），共同可比 {len(common)} 条。', '']
    if only_a:
        lines.append(f'仅 A 有：{len(only_a)} 条')
    if only_b:
        lines.append(f'仅 B 有：{len(only_b)} 条')
    lines += ['来源状态计数：`' + json.dumps(payload['source_status_counts'], ensure_ascii=False) + '`。',
              '待复核及失败记录保留在来源状态计数中，不补分，也不进入完整轨迹的一致性比较。']
    lines += ['', '## 同一 judge 两遍一致性', '',
              '以下均使用两种 judge 共有且完整评分的轨迹。逐项比较两次原始 0/1 判定；不改变任何分数。', '',
              '| Judge | 条目比较数 | 相同 | 分歧 | 一致率 | 至少一项分歧的轨迹 |',
              '|---|---:|---:|---:|---:|---:|']
    for label in (a_lab, b_lab):
        r = payload['within_judge'][label]
        v = r['overall']
        ag = '—' if v['agreement'] is None else f"{v['agreement']:.4%}"
        lines.append(f"| {label} | {v['n']} | {v['agree']} | {v['disagree']} | {ag} | "
                     f"{r['trials_with_disagreement']}/{r['trials']} |")
    cross = payload['cross_judge']
    ag = '—' if cross['agreement'] is None else f"{cross['agreement']:.4%}"
    lines += ['', '## 不同 judge 两遍均值对比', '',
              f"共有 {cross['n']} 个条目比较，平均分完全相同的比例为 {ag}。", '',
              '0.5 表示一个 judge 的两遍判定分歧；双方均为 0.5 计作均值一致，但不代表两遍均稳定。',
              '一致率是描述性统计，不等同于准确率；同一轨迹及相关 case 的条目不能视为独立样本。', '',
              f'| {a_lab} 均值 \\ {b_lab} 均值 | 0 | 0.5 | 1 |',
              '|---|---:|---:|---:|']
    for a in SCORE_VALUES:
        lines.append(f"| {a} | " + ' | '.join(str(cross['matrix'][str(a)][str(b)]) for b in SCORE_VALUES) + ' |')
    if payload['C_mean'][a_lab] is not None:
        lines += ['', '| 维度 | A 均分 | B 均分 |', '|---|---:|---:|',
                  f"| C（满分 7） | {payload['C_mean'][a_lab]:.3f} | {payload['C_mean'][b_lab]:.3f} |",
                  f"| Q（满分 29） | {payload['Q_mean'][a_lab]:.3f} | {payload['Q_mean'][b_lab]:.3f} |"]
    d = payload['item_diff_count']
    lines += ['', '## 逐条差异', '',
              f'- 36 项完全一致：{d["exact_match_trials"]}/{d["n"]} 条',
              f'- 差 1 项以内：{d["within_1_item"]}/{d["n"]} 条',
              f'- 差 2 项及以上：{d["differ_ge_2_items"]}/{d["n"]} 条', '',
              '## 逐项一致率', '',
              f'| 项 | 可比 | 都为1 | 都为0 | 都为0.5 | {a_lab}=1 / {b_lab}=0 | {a_lab}=0 / {b_lab}=1 | 单方为0.5 | 均值一致率 |',
              '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for iid in item_ids:
        v = per_item[iid]
        ag = '—' if v['agreement'] is None else f"{v['agreement']:.3f}"
        lines.append(f"| {iid} | {v['n']} | {v['both_1']} | {v['both_0']} | {v['both_0_5']} | "
                     f"{v[f'{a_lab}_1_{b_lab}_0']} | {v[f'{a_lab}_0_{b_lab}_1']} | {v['one_judge_split']} | {ag} |")
    lines += ['', '差异最大的项：', '']
    ranked = sorted((i for i in item_ids if per_item[i]['agreement'] is not None),
                    key=lambda i: per_item[i]['agreement'])
    for iid in ranked[:8]:
        v = per_item[iid]
        lines.append(f"- {iid}：均值一致率 {v['agreement']:.3f}（都为1 {v['both_1']}、都为0 {v['both_0']}、都为0.5 {v['both_0_5']}、"
                     f"单方为0.5 {v['one_judge_split']}、"
                     f"{a_lab}=1/{b_lab}=0 {v[f'{a_lab}_1_{b_lab}_0']}、{a_lab}=0/{b_lab}=1 {v[f'{a_lab}_0_{b_lab}_1']}）")
    (out / 'compare.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'compared {len(common)} trials -> {out}')


if __name__ == '__main__':
    main()
