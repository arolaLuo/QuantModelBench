"""Exercise the stock submission interface on generated data, entirely offline."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import pandas as pd

from generate import main as generate

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from example_baseline import fit_and_predict, rank_ic
from materialize_case import stock_frames


def main():
    case = {
        "anchor_month": "1960-12",
        "train_months": 12,
        "validation_months": 12,
        "feature_columns": [f"f{i:03d}" for i in range(1, 39)],
    }
    with TemporaryDirectory() as temp:
        path = Path(temp)
        generate(path)
        frames = stock_frames(case, path / "monthly.parquet", path / "settings.json")
        if "label" in frames["predict"] or set(frames["predict"]["time_key"]) != {"t-0"}:
            raise ValueError("Invalid prediction slice")
        scores = fit_and_predict(frames["train"], frames["validation"], frames["predict"], {})
        ic = rank_ic(scores, pd.read_parquet(path / "truth.parquet"))
        sizes = {k: len(v) for k, v in frames.items()}
        if sizes != {"train": 144, "validation": 144, "predict": 12} or ic is None or ic < 0.5:
            raise ValueError("Synthetic example failed")
        print(json.dumps({"synthetic_rows": sizes, "synthetic_rank_ic": round(ic, 8)}, indent=2))


if __name__ == "__main__":
    main()
