#!/usr/bin/env python3
"""Check both materializers and run the baseline on a synthetic stock panel."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile

import pandas as pd

from example_baseline import fit_and_predict, rank_ic
from materialize_case import materialize, prepare_harbor

from verify_release import ROOT

FACTOR_TASK = 'factor-timing-35a92c1683fee132-numeric'
SYNTHETIC_STOCK_TASK = 'stock-selection-0910d58e580b14ac-numeric'


def run() -> dict:
    with tempfile.TemporaryDirectory(prefix='qmb-smoke-') as folder:
        path = Path(folder)
        materialize(FACTOR_TASK, path / 'factor')
        factor = json.loads((path / 'factor/data/payload.json').read_text())
        if not factor['train']['rows'] or not factor['validation']['rows']:
            raise ValueError('Case materialization did not load the historical rows')

        example = ROOT / 'examples/synthetic_stock'
        prepare_harbor(
            SYNTHETIC_STOCK_TASK,
            path / 'synthetic',
            example / 'monthly.parquet',
            example / 'settings.json',
        )
        data = path / 'synthetic/environment/public/data'
        payload = json.loads((data / 'payload.json').read_text())
        train = pd.read_parquet(data / payload['train']['artifact']['path'])
        valid = pd.read_parquet(data / payload['validation']['artifact']['path'])
        predict = pd.read_parquet(data / payload['predict']['artifact']['path'])
        if train['time_key'].nunique() != 12 or valid['time_key'].nunique() != 12:
            raise ValueError('Unexpected synthetic estimation or validation window')
        if set(predict['time_key']) != {'t-0'} or 'label' in predict:
            raise ValueError('Prediction rows contain a label or unexpected date')
        scored = fit_and_predict(train, valid, predict, payload['metadata'])
        truth = pd.read_parquet(example / 'truth.parquet')
        ic = rank_ic(scored, truth)
        if ic is None or ic < 0.5:
            raise ValueError(f'Unexpected smoke correlation {ic}')
        return {
            'dataset': 'deterministic synthetic stock example',
            'factor_payload_checked': True,
            'train_rows': len(train),
            'validation_rows': len(valid),
            'prediction_rows': len(predict),
            'synthetic_rank_ic': round(ic, 8),
        }


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
