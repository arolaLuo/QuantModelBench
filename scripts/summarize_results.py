"""Recompute reported five-model summaries without model API calls."""
import argparse
import csv
import importlib.util
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
MODELS = ['gpt', 'claude', 'glm', 'deepseek', 'kimi']
FIN = ['rank_ic', 'net_annual_return', 'sharpe', 'max_drawdown']


def numeric(x):
    if x is None or x == '' or isinstance(x, bool):
        return None
    y = float(x)
    return y if math.isfinite(y) else None


def read(root, name):
    with (root / 'results/numeric-r5' / name).open() as f:
        return list(csv.DictReader(f))


def write(p, rows):
    with p.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--from-artifacts', action='store_true')
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    root = a.root.resolve()
    spec = importlib.util.spec_from_file_location(
        'frozen', ROOT / 'code/judge/binary_v3/aggregate_binary.py'
    )
    agg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(agg)
    if a.from_artifacts:
        cases = json.loads((root / 'results/numeric-r5/case_map.json').read_text())['cases']
        mm = []
        for c in cases:
            raw = json.loads((root / c['trial'] / 'result.json').read_text())
            r = (raw.get('verifier_result') or {}).get('rewards') or {}
            mm.append(
                {
                    'model': c['model'],
                    'family': c.get('family')
                    or ('B' if Path(c['task']).name.startswith('qmb-b-') else 'C'),
                    'completion': numeric(r.get('completion')),
                    'origin_completion_rate': numeric(r.get('origin_completion_rate')),
                    'agent_exception': bool(raw.get('exception_info')),
                    **{k: numeric(r.get(k)) for k in FIN},
                }
            )
        pp = agg.rows_from(root / 'results/judges')
        assert len(mm) == len(pp) == 5325
    else:
        mm = read(root, 'metric_per_trial.csv')
        pp = read(root, 'process_per_trial.csv')
        for r in mm:
            for k in ['completion', 'origin_completion_rate', *FIN]:
                r[k] = numeric(r[k])
            r['agent_exception'] = r['agent_exception'] == 'True'
        for r in pp:
            for k in ['C_total', 'Q_total', 'C_denom', 'Q_denom']:
                r[k] = numeric(r[k])
            r['needs_human_review'] = r['needs_human_review'] == 'True'
    metrics = []
    process = []
    for model in MODELS:
        for family in ['ALL', 'B', 'C']:
            rows = [
                r for r in mm if r['model'] == model and (family == 'ALL' or r['family'] == family)
            ]
            completed = [r for r in rows if r['completion'] == 1]
            origins = [
                r['origin_completion_rate'] for r in rows if r['origin_completion_rate'] is not None
            ]
            out = {
                'model': model,
                'family': family,
                'n_trials': len(rows),
                'n_completion_1': len(completed),
                'completion_rate': len(completed) / len(rows),
                'mean_origin_completion_rate': statistics.fmean(origins) if origins else None,
                'source_agent_exceptions': sum(r['agent_exception'] for r in rows),
            }
            for k in FIN:
                values = [r[k] for r in completed if r[k] is not None]
                out.update(
                    {
                        k + '_mean': statistics.fmean(values) if values else None,
                        k + '_median': statistics.median(values) if values else None,
                        k + '_n': len(values),
                    }
                )
            metrics.append(out)
            group = [
                r for r in pp if r['model'] == model and (family == 'ALL' or r['task'] == family)
            ]
            s = agg.summarize(group, lambda _: model, 'model')[0]
            s['family'] = family
            s['C_mean_0_1'] = s['C_mean'] / 7 if s['C_mean'] is not None else None
            s['Q_mean_0_1'] = s['Q_mean'] / 29 if s['Q_mean'] is not None else None
            process.append(s)
    original = json.loads((root / 'results/numeric-r5/summary.json').read_text())
    for actual, expected in [
        (metrics, original['metric_summary']),
        (process, original['process_summary']),
    ]:
        for r, e in zip(actual, expected):
            for k, v in e.items():
                if isinstance(v, (int, float)):
                    assert math.isclose(r[k], v, rel_tol=1e-12, abs_tol=1e-12), (
                        r['model'],
                        r.get('family'),
                        k,
                    )
                else:
                    assert r[k] == v, (k, r[k], v)
    a.out.mkdir(parents=True, exist_ok=True)
    write(a.out / 'metrics_by_model_task.csv', metrics)
    write(a.out / 'process_by_model_task.csv', process)
    (a.out / 'verification.json').write_text(
        json.dumps(
            {
                'state': 'matched_frozen_summary',
                'from_artifacts': a.from_artifacts,
                'trials': len(mm),
            },
            indent=2,
        )
        + '\n'
    )
    print('Matched all five-model metric and process summaries.')


if __name__ == '__main__':
    main()
