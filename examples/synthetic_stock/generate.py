#!/usr/bin/env python3
"""Generate the stock smoke fixture without reading external data."""
from pathlib import Path
import json

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
NAMES = [f'x{i:03d}' for i in range(1, 39)]


def main(output: Path = HERE) -> None:
    rng = np.random.default_rng(37)
    dates = pd.period_range(end='1960-12', periods=25, freq='M')
    rows = []
    truth = []
    for month in dates:
        for index in range(1, 13):
            values = rng.normal(size=len(NAMES))
            reward = float(0.07 * values[0] - 0.03 * values[1] + rng.normal(scale=0.001))
            is_prediction = month == dates[-1]
            rows.append({'id':f'SYN{index:06d}', 'eom':month.end_time.date(),
                         'excntry':'USA', 'me':float(1_000_000 + 1000 * index),
                         'common':1, 'primary_sec':1, 'obs_main':1, 'exch_main':1,
                         'ret_exc_lead1m':None if is_prediction else reward,
                         **dict(zip(NAMES, values, strict=True))})
            if is_prediction:
                truth.append({'id':f'I{index:06d}', 'label':reward})
    pd.DataFrame(rows).to_parquet(output/'monthly.parquet', index=False, compression='zstd')
    pd.DataFrame(truth).to_parquet(output/'truth.parquet', index=False, compression='zstd')
    (output/'settings.json').write_text(json.dumps({'ordered_features':NAMES},indent=2)+'\n')


if __name__ == '__main__':
    main()
