#!/usr/bin/env python3
"""Aggregate binary-judge results: per model, per Task B/C, per item.

    python3 aggregate_binary.py --results results/<tag> --out analysis/<tag>

Reports coverage and failures next to every mean. A model's C or Q total is
only reported when all 36 items of that group are scored for that trial.
Trial-level totals are case-macro averaged, never mixed across task types.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

GROUPS = ('C', 'Q')
ITEM_IDS = [f'C{i:02d}' for i in range(1, 8)] + [f'Q{i:02d}' for i in range(1, 30)]


def rows_from(results: Path):
    rows = []
    for f in sorted(results.glob('*/*/result.json')):
        r = json.loads(f.read_text(encoding='utf-8'))
        if 'model' not in r:      # attempts/round-* copies
            continue
        row = {'model': r['model'], 'task': r.get('task'), 'trial_id': r['trial_id'],
               'rubric_version': r.get('rubric_version'),
               'case_id': r.get('case_id'), 'status': r['status'],
               'coverage': r.get('coverage'), 'passes_valid': r.get('passes_valid'),
               'needs_human_review': r.get('needs_human_review'),
               'temporal_clue_count': r.get('temporal_clue_count')}
        scores = r.get('scores') or {}
        for g in GROUPS:
            block = scores.get(g) or {}
            row[f'{g}_total'] = block.get('total')
            row[f'{g}_denom'] = block.get('denominator', 7 if g == 'C' else 29)
            row[f'{g}_scored_items'] = block.get('scored_items', 0)
            for item_id in (i for i in ITEM_IDS if i.startswith(g)):
                row[item_id] = ((block.get('per_item') or {}).get(item_id) or {}).get('mean_0_1')
        row['other_error_count'] = len(r.get('other_errors') or [])
        rows.append(row)
    return rows


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def summarize(rows, key, label):
    bucket = defaultdict(list)
    for r in rows:
        bucket[key(r)].append(r)
    out = []
    for k, group in sorted(bucket.items(), key=lambda kv: str(kv[0])):
        entry = {label: k, 'trials': len(group),
                 'reviewed': sum(r['status'] == 'reviewed' for r in group),
                 'reviewed_incomplete': sum(r['status'] == 'reviewed_incomplete' for r in group),
                 'review_failed': sum(r['status'] not in ('reviewed', 'reviewed_incomplete') for r in group),
                 'partial_evidence': sum(r['coverage'] == 'partial' for r in group),
                 'needs_human_review': sum(bool(r['needs_human_review']) for r in group)}
        for g in GROUPS:
            scored = [r for r in group if r[f'{g}_total'] is not None]
            entry[f'{g}_mean'] = mean(r[f'{g}_total'] for r in scored)
            entry[f'{g}_denom'] = scored[0][f'{g}_denom'] if scored else None
            entry[f'{g}_n'] = len(scored)
            entry[f'{g}_coverage'] = f'{len(scored)}/{len(group)}'
        out.append(entry)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--results', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    results, out = Path(args.results), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = rows_from(results)
    if not rows:
        raise SystemExit('no result.json with a model field found under ' + str(results))

    if len({r['rubric_version'] for r in rows}) > 1:
        raise SystemExit('Mixed rubric versions must not be pooled')
    item_ids = ITEM_IDS
    with (out / 'per_trial.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    by_model = summarize(rows, lambda r: r['model'], 'model')
    by_model_task = summarize(rows, lambda r: (r['model'], r['task']), 'model_task')
    by_task = summarize(rows, lambda r: r['task'], 'task')

    per_item = {}
    for iid in item_ids:
        per_item[iid] = {'n': sum(r[iid] is not None for r in rows),
                         'mean': mean(r[iid] for r in rows)}

    payload = {'n_trials': len(rows), 'results_dir': str(results.resolve()),
              'denominators': {g: rows[0][f'{g}_denom'] for g in GROUPS},
              'by_model': by_model, 'by_model_task': by_model_task, 'by_task': by_task,
              'per_item': per_item,
              'score_1_means': 'no_defect',
              'note': 'Trial totals are case-macro means over trials with all items scored. '
                      'Coverage and failures are reported alongside every mean; no missing score is imputed.'}
    (out / 'summary.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    lines = ['# 固定36项 0/1 评分汇总', '',
             f'轨迹数：{len(rows)}。1 分表示无该缺陷。分母 C/{rows[0]["C_denom"]}、Q/{rows[0]["Q_denom"]}。', '',
             '| 模型 | 轨迹 | reviewed | 待复核 | 失败 | 部分证据 | C 均分 | C 覆盖 | Q 均分 | Q 覆盖 |',
             '|---|---:|---:|---:|---:|---:|---:|---|---:|---|']
    for e in by_model:
        fmt = lambda m, d: '—' if m is None else f'{m:.3f}/{d}'
        lines.append(f"| {e['model']} | {e['trials']} | {e['reviewed']} | {e['reviewed_incomplete']} | {e['review_failed']} | "
                     f"{e['partial_evidence']} | {fmt(e['C_mean'], e['C_denom'])} | {e['C_coverage']} | "
                     f"{fmt(e['Q_mean'], e['Q_denom'])} | {e['Q_coverage']} |")
    lines += ['', '## 按模型 × 任务', '',
              '| 模型 | 任务 | 轨迹 | reviewed | C 均分 | C 覆盖 | Q 均分 | Q 覆盖 |',
              '|---|---|---:|---:|---:|---|---:|---|']
    for e in by_model_task:
        fmt = lambda m, d: '—' if m is None else f'{m:.3f}/{d}'
        model, task = e['model_task']
        lines.append(f"| {model} | {task} | {e['trials']} | {e['reviewed']} | "
                     f"{fmt(e['C_mean'], e['C_denom'])} | {e['C_coverage']} | "
                     f"{fmt(e['Q_mean'], e['Q_denom'])} | {e['Q_coverage']} |")
    lines += ['', '## 逐项通过率', '', '| 项 | 有分数 | 均值 |', '|---|---:|---:|']
    for iid, v in per_item.items():
        m = '—' if v['mean'] is None else f"{v['mean']:.3f}"
        lines.append(f'| {iid} | {v["n"]} | {m} |')
    (out / 'summary.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'trials {len(rows)} -> {out}/summary.json')


if __name__ == '__main__':
    main()
