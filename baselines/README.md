# Baselines

| Benchmark | Methods | Results |
| --- | ---: | --- |
| Factor Timing | 14 | Case-level `baseline_results.json` in each numeric task and a [method summary](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/blob/60c91bcdc4d81d898b6a01c928e491018c695279/baselines/factor_timing/results/summary.csv) |
| Stock Selection | 9 | [Method summary](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/blob/60c91bcdc4d81d898b6a01c928e491018c695279/baselines/stock_selection/results/summary.csv), using the 87 selected cases |

The metric tables use the archived source results. A summary reports the mean, median, and available observation count for each metric across cases. `completion_1` counts the rows with a completion value of one in the source table. In the older stock runs, completion describes tradable-month coverage. In the three rank baselines, completion describes the verifier's rolling execution. Metric availability depends on the baseline and case.

## Factor Timing

The [rolling baseline runner](factor_timing/scripts/run_frozen_baselines.py) and the implementation in `factor_timing/factoropt/` implement the 14 archived methods, including `t_stat_12`. Its rolling evaluator takes the benchmark truth manifest from the controlled reproduction package. Case metrics on Hugging Face are the archived scores for the 126 base cases.

```bash
python baselines/factor_timing/scripts/run_frozen_baselines.py \
  --manifest /path/to/reproduction/manifest.jsonl \
  --output ../factor_timing_baselines.jsonl \
  --methods t_stat_12
```

## Stock Selection

The [rolling baseline runner](stock_selection/scripts/run_frozen_baselines.py) implements the six frozen stock references. The three rank model files in [`stock_selection/scripts/rank_models/`](stock_selection/scripts/rank_models) are the archived Ridge, gradient boosting, and MLP implementations. These rank model files use the `fit_and_predict` task interface. The full evaluation requires the authorized case directory, monthly panel, daily returns, cutoffs, and factor metadata. Public results are method-level aggregates of the archived scores. Source panel values and security-level outputs stay with the authorized reproduction package.

```bash
python -m pip install -r baselines/requirements.txt
python baselines/stock_selection/scripts/run_frozen_baselines.py --help
```

## Reproduction tools

[build_rank_jobs.py](stock_selection/scripts/build_rank_jobs.py) prepares Harbor oracle jobs for the three stock rank models. Supply `--task-root` with all 87 authorized stock tasks, including the original solution wrappers, and choose a fresh `--out` on the same filesystem. It hardlinks unmodified inputs and replaces the model file in each new copy. Keep the copies private.

[build_metrics.py](tools/build_metrics.py) converts the extracted baseline archive to method tables. It expects the controlled reproduction directory via `--root` and writes to a new `--out` directory. The original per-case result trees are required. Neither script is needed to browse the public summaries.
