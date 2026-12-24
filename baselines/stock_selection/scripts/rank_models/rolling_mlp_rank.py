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
from sklearn.neural_network import MLPRegressor

_MAX_EPOCHS = 20


def _network(seed):
    return MLPRegressor(
        hidden_layer_sizes=(64, 32), activation="relu", solver="adam",
        alpha=1e-4, batch_size=256, learning_rate_init=1e-3,
        shuffle=True, random_state=seed,
    )


def fit_and_predict(train_df, valid_df, predict_df, metadata):
    # The epoch count is the only selected quantity: train on the training
    # window, score each epoch by monthly rank IC on the validation block
    # (ties keep the earlier, less fitted epoch), then refit a fresh network
    # on train + validation for that many epochs.  Wall-clock guards keep the
    # whole call inside the executor timeout.
    started = time.time()
    timeout = float(metadata.get("timeout_seconds", 120.0))
    seed = int(metadata.get("seed", 1))
    features = _features(predict_df)
    x_train, y_train, _ = _labelled(train_df, features)
    x_valid, y_valid, month_valid = _labelled(valid_df, features)

    model = _network(seed)
    best_ic, best_epoch = float("-inf"), 1
    for epoch in range(1, _MAX_EPOCHS + 1):
        tick = time.time()
        model.partial_fit(x_train, y_train)
        ic = _monthly_rank_ic(y_valid, model.predict(x_valid), month_valid)
        if ic > best_ic:
            best_ic, best_epoch = ic, epoch
        # Stop before an epoch that would overrun the selection budget.
        if time.time() - started + (time.time() - tick) > 0.3 * timeout:
            break

    x_all = np.vstack([x_train, x_valid])
    y_all = np.concatenate([y_train, y_valid])
    final = _network(seed)
    for _ in range(best_epoch):
        tick = time.time()
        final.partial_fit(x_all, y_all)
        if time.time() - started + (time.time() - tick) > 0.75 * timeout:
            break
    return _output(predict_df, final.predict(_rank_features(predict_df, features)))
