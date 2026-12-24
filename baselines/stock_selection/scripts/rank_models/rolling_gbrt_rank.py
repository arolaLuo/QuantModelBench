import time

import numpy as np
import pandas as pd

_NON_FEATURES = ("id", "time_key", "label")


def _features(predict_df):
    return [column for column in predict_df.columns if column not in _NON_FEATURES]


def _month(frame):
    if "time_key" in frame.columns:
        return frame["time_key"].astype(str).to_numpy()
    return np.zeros(len(frame), dtype=int)


def _rank_features(frame, features):
    # Cross-sectional percentile rank within each month, centred on zero; a
    # missing characteristic sits at the cross-sectional median.
    values = frame[features].apply(pd.to_numeric, errors="coerce")
    values = values.replace([np.inf, -np.inf], np.nan)
    ranks = values.groupby(_month(frame)).rank(pct=True) - 0.5
    return ranks.fillna(0.0).to_numpy(dtype=float)


def _rank_label(frame):
    label = pd.to_numeric(frame["label"], errors="coerce").replace([np.inf, -np.inf], np.nan)
    return (label.groupby(_month(frame)).rank(pct=True) - 0.5).to_numpy(dtype=float)


def _labelled(frame, features):
    # Train and validation are ranked separately so their months never pool.
    x, y = _rank_features(frame, features), _rank_label(frame)
    keep = np.isfinite(y)
    return x[keep], y[keep], _month(frame)[keep]


def _monthly_rank_ic(y_true, score, month):
    frame = pd.DataFrame({"month": month, "y": y_true, "s": score})
    values = []
    for _, group in frame.groupby("month"):
        if group["s"].nunique() > 1 and group["y"].nunique() > 1:
            values.append(group["s"].corr(group["y"], method="spearman"))
    return float(np.mean(values)) if values else float("-inf")


def _output(predict_df, score):
    score = np.nan_to_num(np.asarray(score, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    return pd.DataFrame({"id": predict_df["id"].astype(str), "score": score})
from sklearn.ensemble import HistGradientBoostingRegressor


def fit_and_predict(train_df, valid_df, predict_df, metadata):
    # Shallow, heavily leaf-regularised boosted trees with fixed settings and
    # no early stopping, fit on train + validation.
    features = _features(predict_df)
    x_train, y_train, _ = _labelled(train_df, features)
    x_valid, y_valid, _ = _labelled(valid_df, features)
    model = HistGradientBoostingRegressor(
        max_iter=200, learning_rate=0.05, max_depth=3, min_samples_leaf=200,
        early_stopping=False, random_state=int(metadata.get("seed", 1)),
    )
    model.fit(np.vstack([x_train, x_valid]), np.concatenate([y_train, y_valid]))
    return _output(predict_df, model.predict(_rank_features(predict_df, features)))
