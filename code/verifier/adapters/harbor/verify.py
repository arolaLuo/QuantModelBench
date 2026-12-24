"""Trusted Harbor verifier; never import the submitted source in this process."""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path
import runpy
import stat
import sys
import traceback

import pandas as pd

from worker_boundary import WorkerSubprocess

ROOT = Path('/opt/qmb')
LOG = Path('/logs/verifier')


def json_write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def response(source, payload):
    def columns(name):
        part = payload[name]
        return list(part.get('schema') or part.get('columns') or (part.get('artifact') or {}).get('columns')
                    or (list(part['rows'][0]) if part.get('rows') else []))
    train, valid = columns('train'), columns('validation')
    prediction = columns('predict') or [c for c in train if c != 'label']
    return {'revision': 0, 'status': 'final', 'language': 'python', 'code': source,
        'entrypoint': 'fit_and_predict', 'requirements': [],
        'input_contract': {'train_columns': train, 'validation_columns': valid, 'predict_columns': prediction},
        'output_contract': {'columns': ['id', 'score'], 'one_row_per_id': True},
        'explanation': 'Frozen terminal submission', 'revision_summary': 'Harbor artifact handoff'}


def launch(family, *, isolated=True):
    sys.path.insert(0, str(ROOT / f'task_{family}/code'))
    if family == 'b':
        from factoropt.task_b_frozen import _load_task_c_runner_module
        runner = _load_task_c_runner_module()
    else:
        from factoropt import task_c_code_runner as runner
    if isolated:
        runner.subprocess = WorkerSubprocess()
    args = ['--frozen-response', str(LOG / 'response.json'), '--output-dir', str(LOG / 'rolling'), '--timeout-seconds', '120']
    if family == 'b':
        args += ['--rolling-truth', '/tests/case/rolling_truth.jsonl', '--payload', '/tests/case/payload.json',
                 '--scratch-root', str(LOG / 'scratch'), '--cost-bps', '0', '10', '25']
    else:
        args += ['--case-dir', '/tests/case', '--panel', '/private/panel.parquet',
                 '--daily', '/private/daily_ret.parquet', '--nyse-cutoffs', '/private/nyse_cutoffs.csv', '--cost-bps', '10']
    script = ROOT / f'task_{family}/code/scripts/run_task_{family}_rolling.py'
    # The legacy script parses arguments in main; loading it doesn't run main.
    namespace = runpy.run_path(str(script), run_name='qmb_legacy_rolling')
    return namespace['main'](args)


def metrics(family, digest):
    out = LOG / 'rolling'
    summary = json.loads((out / 'summary.json').read_text())
    audit = pd.read_parquet(out / 'rolling_audit.parquet')
    valid = int(audit['execution_valid'].fillna(False).astype(bool).sum())
    frozen = len(audit) == 12 and set(audit['code_hash']) == {digest}
    no_calls = 'llm_calls' not in audit or int(audit['llm_calls'].sum()) == 0
    complete = valid == 12 and frozen and no_calls
    result = {'completion': float(complete), 'origin_completion_rate': valid / 12,
              'frozen_source': float(frozen), 'llm_calls_during_rolling': 0.0}
    values = {}
    if family == 'b':
        frontier = summary.get('portfolio', {}).get('cost_frontier', {}).get('10', {})
        values['rank_ic'] = summary.get('prediction_metrics', {}).get('rank_ic_mean')
    else:
        frontier = summary['summary'].get('net', {})
        from factoropt.task_c_backtest import load_stock_panel
        pred = pd.read_parquet(out / 'predictions.parquet')
        if len(pred):
            panel = load_stock_panel('/private/panel.parquet', start=pred['formation_eom'].min(), end=pred['formation_eom'].max())
            pred['id'] = pred['id'].astype(str)
            panel['id'] = panel['id'].astype(str)
            pred['formation_eom'] = pd.to_datetime(pred['formation_eom'])
            panel['eom'] = pd.to_datetime(panel['eom'])
            merged = pred.merge(panel[['id', 'eom', 'ret_exc_lead1m']],
                                left_on=['id', 'formation_eom'], right_on=['id', 'eom'], validate='one_to_one', how='left')
            ic = [group['score'].corr(group['ret_exc_lead1m'], method='spearman')
                  for _, group in merged.groupby('formation_eom')]
            values['rank_ic'] = pd.Series(ic).mean()
            values['oos_label_coverage'] = merged['ret_exc_lead1m'].notna().mean()
    values.update(net_annual_return=frontier.get('annualized_return'), sharpe=frontier.get('sharpe'),
                  max_drawdown=frontier.get('max_drawdown'))
    finite = {k: float(v) for k, v in values.items() if v is not None and math.isfinite(float(v))}
    # Incomplete series must not look like comparable full-horizon returns.
    if complete:
        result.update(finite)
    result['financial_metrics_available'] = float(complete and all(k in finite for k in ('rank_ic', 'net_annual_return', 'sharpe')))
    return result, {'origin_count': len(audit), 'valid_origins': valid,
                    'status': 'complete' if complete else 'incomplete',
                    'missing_metrics': sorted(set(values) - set(result)),
                    'metrics_are_fractions_not_percentages': True}


def main():
    LOG.mkdir(parents=True, exist_ok=True)
    LOG.chmod(0o700)
    for path in (Path('/private'), Path('/tests'), ROOT):
        if path.exists():
            path.chmod(0o700)
    rewards = {'completion': 0.0, 'origin_completion_rate': 0.0, 'financial_metrics_available': 0.0}
    json_write(LOG / 'reward.json', rewards)
    status = {'status': 'verifier_error'}
    try:
        cfg = json.loads(Path('/tests/config.json').read_text())
        payload = json.loads(Path('/tests/case/payload.json').read_text())
        # Refuse symlinks/devices and bound size before reading an agent artifact.
        fd = os.open('/logs/artifacts/model.py', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > 120000:
                raise ValueError('Submission must be a regular Python file of at most 120000 bytes')
            source = handle.read(120001).decode('utf-8')
        digest = hashlib.sha256(source.encode()).hexdigest()
        json_write(LOG / 'response.json', response(source, payload))
        # Only a trusted diagnostic operator can enable this; never set in tasks.
        isolated = os.environ.get('QMB_TRUSTED_REFERENCE_PARITY') != '1'
        code = launch(cfg['family'], isolated=isolated)
        rewards, status = metrics(cfg['family'], digest)
        status.update(cfg, code_sha256=digest, legacy_exit_code=code, uid_isolation=isolated)
    except Exception as exc:
        status.update(error_type=type(exc).__name__, error=str(exc))
        (LOG / 'exception.txt').write_text(traceback.format_exc())
    json_write(LOG / 'reward.json', rewards)
    json_write(LOG / 'status.json', status)
    print(json.dumps({'status': status['status'], 'rewards': rewards}))


if __name__ == '__main__':
    main()
