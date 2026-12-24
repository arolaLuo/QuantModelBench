# Data access and reproduction

The [public snapshot](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/tree/60c91bcdc4d81d898b6a01c928e491018c695279) supplies 213 numeric tasks. The [quick start](README.md#quick-start) sets `QMB_DATA` to the snapshot directory. Without this variable the scripts look for `QuantModelBench-public` beside the Git checkout. Keep inputs and generated outputs separate.

| Activity | Required materials |
| --- | --- |
| Run the offline demo and judge tests | This repository and its Python dependencies |
| Restore the task layout, inspect factor histories and join public trajectories to judge records | The pinned public dataset and `zstd` |
| Prepare a stock workspace with your own features | The public dataset, a licensed monthly panel and the ordered feature list |
| Reproduce the rolling evaluation | Original matched model inputs, held-out cases, private evaluator files and a compatible Harbor environment |
| Reproduce the paper tables from archived records | The controlled reproduction snapshot with the original trial and baseline tables |

## Public inputs

**Factor Timing** uses U.S. monthly capped-value-weighted [Global Factor Data](https://jkpfactors.com/data) from December 2025. The histories, masked identifiers, return features and next-month labels derive from these data. The NYSE cutoff table is an upstream reference file. Retain the [attribution and component terms](LICENSE.md).

**Stock Selection** uses licensed data accessed through WRDS. The public task payloads describe the training and validation Parquet artifacts. Researchers supply their own authorized files at the descriptor paths under `environment/public/data/`. Follow your institution's agreements and the [WRDS Terms of Use](https://wrds-www.wharton.upenn.edu/users/tou/).

For an exploratory workspace, use `scripts/materialize_case.py` with `--stock-panel` pointing to a monthly Parquet panel and `--stock-settings` pointing to JSON with an `ordered_features` list. The list must match the case width. The [generator](examples/synthetic_stock/generate.py) illustrates the input schema, including the security ID, month end, screens and historical label. This path constructs a new workspace. Exact reproduction uses the original masked artifacts, feature ordering and checksums.

## Harbor evaluation

The [shared task files](code/harbor_task) are identical across all 213 public tasks. The archive provides each task's instructions, `task.toml`, `tests/config.json` and payload. The [verifier](code/verifier/adapters/harbor/verify.py) runs the submission on 12 successive monthly origins in a separate environment. The task contract allocates four CPUs, 16 GiB of memory, 1,800 seconds for the agent by default and 2,400 seconds for verification. A submitted program has 120 seconds per origin.

Full evaluation requires authorized copies of each task's `tests/case/` directory and the licensed Stock Selection inputs. The image build checks `panel.parquet`, `daily_ret.parquet` and `nyse_cutoffs.csv` against the [evaluator hashes](code/verifier/adapters/harbor/evaluator_checksums.json). Use an authorized local build context with those files under `data/evaluator/`. The verifier image embeds private data. Keep it on approved infrastructure and keep hidden tests out of the agent environment.

```bash
docker build -f code/docker/Dockerfile.runtime -t quantmodelbench-runtime:harbor-v1 .
docker build -f code/docker/Dockerfile.terminus -t quantmodelbench-runtime:terminus-v1 .
docker build -f code/docker/Dockerfile.verifier -t quantmodelbench-verifier:harbor-v1 .
```

### Generate a job

The [agent templates](configs/agents) retain the five paper systems' model identifiers, harness versions, reasoning settings, five attempts and 36,000-second job-level agent timeout override. That override takes precedence over the task default. The [job generator](scripts/make_job.py) defaults to two concurrent trials. Use `--concurrency 16` for the archived setting. The following command creates local configuration files only.

```bash
python scripts/make_job.py --task-root ../qmb-harbor/tasks \
  --model gpt --job-name numeric-gpt --api-base https://example.org/v1 \
  --out ../qmb-jobs/gpt.json
```

Replace the example endpoint with an approved HTTPS base. Use `--served-model` when the provider uses a different model identifier. The Codex templates use the Responses API with `OPENAI_API_KEY`. Claude Code uses `ANTHROPIC_API_KEY` and a matching `ANTHROPIC_BASE_URL`. Supply these through your deployment's secret management. Keep keys out of configuration files and logs.

The archived environment used Harbor 0.24.0 and task schema 1.4. Prepare the matching agent runtime and provider access in your authorized environment. After validating the tasks and verifying the job budget, use `harbor run -c ../qmb-jobs/gpt.json` there. One complete job schedules 1,065 attempts and can incur API charges. The distribution excludes deployment-specific routing, retries, credentials and host monitoring.

The [original selection tools](code/mini-harbor/tools) document the upstream conversion from 1,002 paired task records to 213 cases with two views each. They require the controlled source collection, original reference evidence and Linux utilities. The released job list uses only the 213 numeric views. Use `scripts/verify_release.py` to check the public snapshot.

## Reproduce the paper tables

The following scripts read the archived five-system cohort from the [controlled reproduction snapshot](https://huggingface.co/datasets/ArolaLuo/QuantModelBench) at revision `81565750a762be85752e56bb14d295daf6517a8f`. Access depends on data permissions. The public process scores and aggregate baseline summaries alone cannot reconstruct the financial tables.

```bash
python scripts/summarize_results.py --root "$QMB_REPRO" --out ../qmb-summary
python scripts/score_uplift.py --root "$QMB_REPRO" --out ../qmb-uplift
```

Set `QMB_REPRO` to the authorized snapshot root. Summary verification uses `results/numeric-r5/` and can also read extracted artifacts with `--from-artifacts`. Financial scoring reads `results/outcome-uplift/model_metrics.csv`, `data/baseline-metrics/task_{b,c}.csv` and `results/numeric-r5/summary.json`. It compares each completed trial with the reference for the same case, averages available metrics equally, then averages attempts within cases and cases within tasks. Missing outcomes stay missing. The score intervals use 2,000 case bootstrap draws. These tools read existing results without calling a model.

For the research process, see the [two-pass judge](code/judge/binary_v3/README.md) and the [public trace schema](TRAJECTORIES.md).
