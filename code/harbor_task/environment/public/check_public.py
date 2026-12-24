"""Check a submitted program using only the public train/validation data.

This helper is convenience code in the agent container, not the verifier.
It does not enforce an isolated execution boundary or expose hidden feedback.
"""
import argparse
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path)
    args = parser.parse_args()
    root = Path('/workspace/data')
    payload = json.loads((root / 'payload.json').read_text())

    def frame(name):
        part = payload[name]
        if part.get('artifact'):
            return pd.read_parquet(root / part['artifact']['path'])
        return pd.DataFrame(part['rows'])

    train, valid = frame('train'), frame('validation')
    # Use only the final public validation month as a pseudo prediction slice.
    # The candidate cannot train on the labels used for this diagnostic.
    last_time = min(valid['time_key'].unique(), key=lambda v: int(str(v).removeprefix('t-')))
    holdout = valid.loc[valid['time_key'] == last_time].copy()
    inner_valid = valid.loc[valid['time_key'] != last_time].copy()
    if inner_valid.empty:
        raise ValueError('Need at least two public validation months')
    spec = importlib.util.spec_from_file_location('submitted_model', args.model)
    model = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(model)
    metadata = dict(payload.get('metadata', {}))
    metadata.update(track=payload['track'], factor_cards=payload.get('factor_cards', []))
    result = model.fit_and_predict(train.copy(), inner_valid, holdout.drop(columns='label'), metadata)
    assert isinstance(result, pd.DataFrame) and {'id', 'score'} <= set(result.columns)
    assert len(result) == len(holdout) and result['id'].is_unique
    assert set(result['id'].astype(str)) == set(holdout['id'].astype(str))
    assert np.isfinite(pd.to_numeric(result['score'], errors='coerce')).all()
    merged = holdout[['id', 'label']].merge(result[['id', 'score']], on='id', validate='one_to_one')
    ic = merged['score'].corr(merged['label'], method='spearman')
    print(json.dumps({'contract_valid': True, 'public_holdout_rows': len(merged),
                      'public_holdout_rank_ic': float(ic) if np.isfinite(ic) else None,
                      'note': 'Public diagnostic only; not hidden rolling performance.'}))


if __name__ == '__main__':
    main()
