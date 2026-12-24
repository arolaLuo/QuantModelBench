"""Reproduce numeric-r5 Q_uplift using frozen server baseline tables.

No models or baselines are rerun. The main references are B t_stat_12 and
C rolling_mlp_rank. Metrics are equally weighted within each task; coverage
is not a scoring metric.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
import pandas as pd

MET = {
    'B': ['rank_ic', 'top3_hit_rate', 'accuracy', 'net_annual_return', 'sharpe', 'max_drawdown'],
    'C': ['rank_ic', 'net_annual_return', 'sharpe', 'max_drawdown'],
}
WEIGHTS = {
    family: {metric: 1 / len(metrics) for metric in metrics} for family, metrics in MET.items()
}
MODELS = ['gpt', 'claude', 'glm', 'deepseek', 'kimi']
MAIN_VARIANT = 'main'
MAIN_REFERENCES = {'B': 't_stat_12', 'C': 'rolling_mlp_rank'}
MAIN_SCALE_POOL = {'B': 'b_frozen_v3_14', 'C': 'c_frozen_v1_6'}
POLICY_VERSION = 'qmb_numeric_r5_uplift_equal_weight_strong_references.v3'
REFERENCE_SELECTION = {
    'cohort': 'The same 126 factor-timing and 87 stock-selection evaluation cases used to report scores.',
    'ranking': 'For each metric, rank the candidate means over cases with a finite value for every candidate. Higher is better, with average ranks for ties.',
    'eligibility': 'A candidate must rank in the top half (rounded down) on more than half of the scored metrics.',
    'comparison': 'Choose the eligible method that scores above 50 against every alternative. Apply the main scales, clipping and equal metric weights on the same common cases per metric, then average the case scores.',
    'evidence': 'results/outcome-uplift/reference_selection.json',
}


def check_reference_selection(base, metrics, scales, reference):
    """Verify the fixed reference against all frozen candidates on common support."""
    by_method = {
        method: rows.set_index('case_id')[metrics].sort_index()
        for method, rows in base.groupby('method')
    }
    case_index = by_method[reference].index
    assert case_index.is_unique and all(
        rows.index.equals(case_index) for rows in by_method.values()
    )
    common = np.logical_and.reduce([np.isfinite(rows.to_numpy()) for rows in by_method.values()])
    assert common.any(axis=0).all()
    matched = {method: rows.where(common) for method, rows in by_method.items()}
    means = pd.DataFrame({method: rows.mean() for method, rows in matched.items()}).T
    ranks = means.rank(ascending=False, method='average')
    cutoff = len(matched) // 2
    top_half_counts = ranks.le(cutoff).sum(axis=1)
    eligible = top_half_counts[top_half_counts > len(metrics) / 2].index.tolist()
    assert reference in eligible, (reference, eligible)

    pairwise_scores = {}
    for other, rows in matched.items():
        if other == reference:
            continue
        scaled_delta = (matched[reference] - rows).div(pd.Series(scales))
        case_scores = ((1 + scaled_delta.clip(-1, 1)) / 2).mean(axis=1)
        pairwise_scores[other] = 100 * float(case_scores.mean())
    assert all(score > 50 for score in pairwise_scores.values()), (reference, pairwise_scores)

    return {
        'reference': reference,
        'n_cases': len(case_index),
        'n_candidates': len(matched),
        'top_half_cutoff': cutoff,
        'common_cases_by_metric': dict(zip(metrics, common.sum(axis=0).tolist())),
        'eligible_candidates': eligible,
        'matched_case_means_by_candidate': means.to_dict(orient='index'),
        'metric_ranks_by_candidate': ranks.to_dict(orient='index'),
        'top_half_metric_counts': top_half_counts.to_dict(),
        'reference_q_vs_each_alternative': pairwise_scores,
    }


def bootstrap(x, label):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if not len(x):
        return (np.nan, np.nan)
    seed = 20261026 + int.from_bytes(hashlib.sha256(label.encode()).digest()[:4], 'big')
    rng = np.random.default_rng(seed)
    means = x[rng.integers(0, len(x), (2000, len(x)))].mean(axis=1)
    return np.percentile(means, [2.5, 97.5])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    root = args.root
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    models = pd.read_csv(root / 'results/outcome-uplift/model_metrics.csv', low_memory=False)
    assert len(models) == 5325 and models.groupby('model').size().to_dict() == {
        m: 1065 for m in MODELS
    }
    baselines = pd.concat(
        [pd.read_csv(root / f'data/baseline-metrics/task_{f}.csv') for f in ['b', 'c']],
        ignore_index=True,
    )
    baselines = baselines[baselines.case_id.isin(models.case_id.unique())].copy()
    baselines.to_csv(out / 'baselines_used.csv', index=False)
    variants = [
        (MAIN_VARIANT, family, reference, MAIN_SCALE_POOL[family])
        for family, reference in MAIN_REFERENCES.items()
    ]
    variants += [
        ('legacy_ridge', 'C', 'rolling_ridge', MAIN_SCALE_POOL['C']),
        ('sensitivity_pool9', 'C', MAIN_REFERENCES['C'], 'c_frozen_v1_6+c_rank_v1_harbor'),
    ]
    selection = {}
    scales = []
    all_trials = []
    all_cases = []
    summaries = []
    for variant, family, reference, scale_sets in variants:
        base = baselines[baselines.family == family].copy()
        metrics = MET[family]
        for key in metrics:
            base[key] = pd.to_numeric(base[key], errors='coerce')
        scale_base = base[base.baseline_set.isin(scale_sets.split('+'))]
        expected = 126 if family == 'B' else 87
        assert scale_base.case_id.nunique() == expected
        expected_methods = 14 if family == 'B' else (9 if '+' in scale_sets else 6)
        assert scale_base.groupby('case_id').size().eq(expected_methods).all()
        case_mean = scale_base.groupby('case_id')[metrics].mean()
        a = {
            key: float(np.nanpercentile(case_mean[key], 75) - np.nanpercentile(case_mean[key], 25))
            for key in metrics
        }
        assert all(np.isfinite(v) and v > 0 for v in a.values())
        if variant == MAIN_VARIANT:
            selection[family] = check_reference_selection(base, metrics, a, reference)
        for key in metrics:
            scales.append(
                dict(
                    variant=variant,
                    family=family,
                    reference=reference,
                    scale_pool=scale_sets,
                    metric=key,
                    a_m=a[key],
                    n_cases_for_scale=int(case_mean[key].notna().sum()),
                )
            )
        ref = base[base.method == reference].set_index('case_id')[metrics]
        assert len(ref) == expected and ref.index.is_unique
        assert ref.notna().all().all(), (family, reference, 'Missing primary baseline metric')
        t = models[models.family == family].copy()
        valid = t.completion == 1
        for key in metrics:
            t[key] = pd.to_numeric(t[key], errors='coerce')
            delta = (t[key] - t.case_id.map(ref[key])).where(valid)
            t['delta_' + key] = delta
            t['q_' + key] = ((delta / a[key]).clip(-1, 1) + 1) / 2
            t['improved_' + key] = np.where(
                delta.notna(), (delta > 0.1 * a[key]).astype(float), np.nan
            )
            t['clipped_' + key] = np.where(
                delta.notna(), ((delta / a[key]).abs() >= 1).astype(float), np.nan
            )
        q = t[['q_' + k for k in metrics]]
        t['Q_uplift'] = q.mean(axis=1)
        t['Q_uplift_100'] = 100 * t.Q_uplift
        t['variant'] = variant
        t['reference'] = reference
        t['scale_pool'] = scale_sets
        assert t.loc[~valid, 'Q_uplift'].isna().all()
        all_trials.append(t)
        columns = [p + k for k in metrics for p in ['q_', 'delta_', 'improved_', 'clipped_']] + [
            'Q_uplift'
        ]
        cases = t.groupby(['model', 'case_id', 'anchor_month'])[columns].mean().reset_index()
        counts = (
            t.assign(valid_attempt=valid.astype(int))
            .groupby(['model', 'case_id'])
            .valid_attempt.sum()
            .rename('n_valid_attempts')
        )
        cases = cases.merge(counts, left_on=['model', 'case_id'], right_index=True, how='left')
        cases['family'] = family
        cases['variant'] = variant
        cases['reference'] = reference
        cases['Q_uplift_100'] = 100 * cases.Q_uplift
        all_cases.append(cases)
        for model in MODELS:
            c = cases[cases.model == model]
            ntrials = len(t[t.model == model])
            ncomplete = int(t[(t.model == model) & valid].shape[0])
            for key in metrics + ['Q_uplift']:
                col = 'Q_uplift' if key == 'Q_uplift' else 'q_' + key
                x = c[col].dropna()
                # Share the main draws with the prior reference policy for a paired comparison.
                seed_variant = 'main_gbrt_rank' if variant == MAIN_VARIANT else variant
                lo, hi = bootstrap(x, f'{seed_variant}/{family}/{model}/{key}')
                row = dict(
                    variant=variant,
                    family=family,
                    reference=reference,
                    scale_pool=scale_sets,
                    model=model,
                    metric=key,
                    n_trials=ntrials,
                    n_complete_trials=ncomplete,
                    n_cases_total=expected,
                    n_cases_scored=len(x),
                    score_100=100 * x.mean(),
                    ci_lo_100=100 * lo,
                    ci_hi_100=100 * hi,
                    median_100=100 * x.median(),
                )
                if key != 'Q_uplift':
                    row.update(
                        mean_delta=c['delta_' + key].mean(),
                        median_delta=c['delta_' + key].median(),
                        improved_rate=c['improved_' + key].mean(),
                        clip_rate=c['clipped_' + key].mean(),
                    )
                summaries.append(row)
    trials = pd.concat(all_trials, ignore_index=True)
    cases = pd.concat(all_cases, ignore_index=True)
    summary = pd.DataFrame(summaries)
    trials.to_csv(out / 'uplift_per_trial.csv', index=False)
    cases.to_csv(out / 'uplift_per_case.csv', index=False)
    summary.to_csv(out / 'uplift_summary.csv', index=False)
    pd.DataFrame(scales).to_csv(out / 'a_m.csv', index=False)
    (out / 'reference_selection.json').write_text(
        json.dumps({**REFERENCE_SELECTION, 'tasks': selection}, indent=2, allow_nan=False) + '\n'
    )
    policy = {
        'version': POLICY_VERSION,
        'formula': 'q_m=(clip((model_m-reference_m)/a_m,-1,1)+1)/2; Q_uplift=100*mean(q_m over available scoring metrics).',
        'metrics': MET,
        'excluded_metrics': ['coverage'],
        'weights': WEIGHTS,
        'main_variant': MAIN_VARIANT,
        'main_references': MAIN_REFERENCES,
        'main_scale_pool': MAIN_SCALE_POOL,
        'reference_selection': REFERENCE_SELECTION,
        'scale_rule': 'IQR over per-case means of the fixed baseline pool, restricted to the 126 B / 87 C cohort cases. No model outcomes enter the scale.',
        'legacy_reference': 'C rolling_ridge, same six-method scale; separately labelled.',
        'sensitivity': 'C rolling_mlp_rank, nine-method IQR including the three rank baselines; separately labelled.',
        'missing_rule': 'Only completion=1 trials can have indicator scores. Take the equal-weight mean over available scoring metrics; no zero imputation. Trials and cases with no valid score remain missing and are excluded with n reported.',
        'aggregation': 'trial -> mean of valid attempts within each case -> unweighted mean across scored cases, separately for Task B and Task C.',
        'uncertainty': 'Plain case bootstrap, 2000 draws, reproducible SHA-256-derived substream of base seed 20261026. Main scores retain the prior main_gbrt_rank seed namespace so the before-and-after comparisons use the same draws. Not family block bootstrap.',
        'baseline_provenance': 'Existing server baseline tables are used as registered; no baselines are refitted. The old C six-method pool retains 69 missing MLP IC values on 23 cases, as disclosed in the baseline README.',
        'no_cross_family_composite': True,
    }
    (out / 'policy.json').write_text(json.dumps(policy, ensure_ascii=False, indent=2) + '\n')
    frozen = json.loads((root / 'results/numeric-r5/summary.json').read_text())
    master = []
    for model in MODELS:
        m = next(
            x for x in frozen['metric_summary'] if x['model'] == model and x['family'] == 'ALL'
        )
        p = next(
            x for x in frozen['process_summary'] if x['model'] == model and x['family'] == 'ALL'
        )
        row = {'model': model, 'n_trials': m['n_trials'], 'completion_rate': m['completion_rate']}
        for family, variant, label in [
            ('B', MAIN_VARIANT, 'B'),
            ('C', MAIN_VARIANT, 'C'),
            ('C', 'legacy_ridge', 'C_ridge_legacy'),
        ]:
            s = summary[
                (summary.model == model)
                & (summary.family == family)
                & (summary.variant == variant)
                & (summary.metric == 'Q_uplift')
            ].iloc[0]
            if variant == MAIN_VARIANT:
                row[label + '_reference'] = s['reference']
            for key, field in [
                ('score_100', 'Q_uplift_100'),
                ('ci_lo_100', 'CI_lo_100'),
                ('ci_hi_100', 'CI_hi_100'),
                ('n_cases_scored', 'n_cases'),
            ]:
                row[label + '_' + field] = s[key]
        row.update(
            process_C_mean_7=p['C_mean'],
            process_C_n=p['C_n'],
            process_Q_mean_29=p['Q_mean'],
            process_Q_n=p['Q_n'],
            process_C_mean_0_1=p['C_mean_0_1'],
            process_Q_mean_0_1=p['Q_mean_0_1'],
        )
        master.append(row)
    master = pd.DataFrame(master)
    master_root = (
        root / 'results' if out.resolve() == (root / 'results/outcome-uplift').resolve() else out
    )
    master.to_csv(master_root / 'five_model_scores.csv', index=False)
    lines = [
        '# 五模型两层评分汇总',
        '',
        f'指标层使用 {MAIN_REFERENCES["B"]} 作为 Task B 的参照，使用 {MAIN_REFERENCES["C"]} 作为 Task C 的参照。Q_uplift 为 0–100 分，50 表示与同题基线持平。Task B 的 6 个指标等权，Task C 的 4 个指标等权，coverage 不参与评分。先在题内对有效作答求均值，再对题求均值。过程层 C/7 与 Q/29 分开报告，1 表示无相应缺陷。',
        '',
        '| 模型 | 完成率 | 指标层 B Q_uplift / 100 | 指标层 C Q_uplift / 100 | 过程层 C / 7（n） | 过程层 Q / 29（n） |',
        '| --- | ---: | ---: | ---: | ---: | ---: |',
    ]
    for r in master.to_dict('records'):
        lines.append(
            f"| {r['model']} | {r['completion_rate']:.2%} | {r['B_Q_uplift_100']:.2f} | {r['C_Q_uplift_100']:.2f} | {r['process_C_mean_7']:.4f} ({int(r['process_C_n'])}) | {r['process_Q_mean_29']:.4f} ({int(r['process_Q_n'])}) |"
        )
    lines += [
        '',
        'Q_uplift 的有效题数及 95% 题级 bootstrap 区间见 `five_model_scores.csv`。完整逐指标、逐题、逐作答、尺度及参照选择记录见 `outcome-uplift/`。原始 IC、收益、Sharpe、回撤和 B/C 分表见 `numeric-r5/summary.md`。',
        '',
        'Task C 的旧 rolling_ridge 对照见 `legacy_ridge`，使用 rolling_mlp_rank 和 9 基线尺度的敏感性结果见 `sensitivity_pool9`。主口径标记为 `main`。',
        '',
        '完成率分母为全部作答；失败作答不补零。过程层缺失项保留空值，C/Q 有效分母分别报告。Q_uplift 是指标层结果，过程层的 Q 是另一套 29 项评分，二者含义不同。',
        '',
    ]
    (master_root / 'five_model_scores.md').write_text('\n'.join(lines))
    print(master.to_string(index=False))


if __name__ == '__main__':
    main()
