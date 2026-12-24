"""A small fixed ridge baseline for the public model interface."""
from __future__ import annotations

import numpy as np
import pandas as pd


def fit_and_predict(train_df, valid_df, predict_df, metadata):
    """Fit only on supplied labeled observations and return one score per ID."""
    labeled = pd.concat([train_df, valid_df], ignore_index=True)
    fields = [c for c in predict_df.columns if c not in {'id', 'time_key'}]
    y = pd.to_numeric(labeled['label'], errors='coerce').to_numpy(dtype=float)
    finite = np.isfinite(y)
    if not finite.any() or not fields:
        raise ValueError('At least one finite label and feature are required')
    raw = labeled[fields].to_numpy(dtype=float)[finite]
    count = np.isfinite(raw).sum(axis=0)
    summary = np.where(np.isfinite(raw), raw, 0.0).sum(axis=0)
    mean = np.divide(summary, count, out=np.zeros_like(summary), where=count > 0)
    centered = np.where(np.isfinite(raw), raw - mean, 0.0)
    scale = centered.std(axis=0)
    scale[scale < 1e-12] = 1.0
    x = centered / scale
    center = float(y[finite].mean())
    ridge = np.linalg.solve(x.T @ x + np.eye(len(fields)), x.T @ (y[finite] - center))
    incoming = predict_df[fields].to_numpy(dtype=float)
    prediction = np.where(np.isfinite(incoming), incoming - mean, 0.0) / scale
    return pd.DataFrame({'id': predict_df['id'].to_numpy(), 'score': center + prediction @ ridge})


def rank_ic(predictions: pd.DataFrame, truth: pd.DataFrame) -> float | None:
    """Compute one-period Spearman correlation after an exact ID join."""
    if len(predictions) != len(truth) or predictions['id'].duplicated().any() or truth['id'].duplicated().any():
        raise ValueError('Prediction and truth must each contain one row per ID')
    joined = truth.merge(predictions, on='id', how='left', validate='one_to_one')
    if not np.isfinite(joined['score']).all() or not np.isfinite(joined['label']).all():
        raise ValueError('Every observation needs a finite forecast and realized label')
    if len(joined) < 2 or min(joined['score'].nunique(), joined['label'].nunique()) < 2:
        return None
    return float(joined['score'].rank().corr(joined['label'].rank()))
