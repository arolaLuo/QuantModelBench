# QuantModelBench

**Can AI Agents Build Financial Models That Generalize?**

Jincen Luo, Rui Gao, Hao Liang, and Wentao Zhang

[Website](https://arolaluo.github.io/QuantModelBench/) · [Leaderboard](https://arolaluo.github.io/QuantModelBench/#leaderboard) · [Case study](https://arolaluo.github.io/QuantModelBench/#case-study) · [Paper](https://arxiv.org/abs/2612.22068) · [Dataset](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public) · [Quick start](#quick-start) · [Results](#reported-results) · [Reproduction guide](DATA_SOURCES.md) · [Citation](#citation)

QuantModelBench asks an agent to investigate past financial data in a terminal and submit a Python forecasting program. A separate verifier runs the same program over the next 12 months. The benchmark measures how the forecasts perform and how the agent conducted its research.

This repository contains the code for **213 numeric cases** across Factor Timing and Stock Selection. The [companion dataset](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public) contains the case catalog, public task archive, trajectories and process scores for **5,325 trials** across five systems.

## Quick start

Run the synthetic stock example with Python 3.11 or later. It generates its inputs in a temporary directory and needs no market data, Docker or API key.

```bash
git clone https://github.com/arolaLuo/QuantModelBench.git
cd QuantModelBench
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python examples/synthetic_stock/demo.py
python -B -m unittest discover -s code/judge/binary_v3 -p 'test_*.py'
```

The example fits a ridge regression on 144 training and 144 validation rows, then returns 12 predictions. Its Rank IC of about 0.993 is a check on generated data. The [paper results](#reported-results) use the full rolling protocol.

### Load the public benchmark

Install the `zstd` command-line utility. From this checkout, download the [pinned dataset revision](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/tree/60c91bcdc4d81d898b6a01c928e491018c695279) to a separate directory and verify it against the code.

```bash
python -m pip install -U huggingface_hub
export QMB_DATA="$PWD/../QuantModelBench-public"
hf download ArolaLuo/QuantModelBench-public --repo-type dataset \
  --revision 60c91bcdc4d81d898b6a01c928e491018c695279 --local-dir "$QMB_DATA"
python -B scripts/verify_release.py --extract tasks --output ../qmb-harbor
python -B scripts/smoke_example.py
```

The release checker validates the dataset manifest, matches the released verifier sources and rubric, and joins the 5,325 judge records to their trajectories. Extraction creates `../qmb-harbor/tasks/` and refuses to replace an existing task tree. Omit `--extract tasks --output ../qmb-harbor` to verify the files alone.

To inspect one Factor Timing case, run the following from the same shell.

```bash
python scripts/materialize_case.py --task factor-timing-35a92c1683fee132-numeric \
  --output ../qmb-factor-example
```

Open `../qmb-factor-example/instruction.md` and `data/payload.json` inside that workspace. Full evaluation requires held-out case files and licensed evaluator inputs. See [Data access and reproduction](DATA_SOURCES.md) before starting a Harbor job.

## Code guide

| Component | Entry points |
| --- | --- |
| Tasks and public inputs | [Catalog](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/blob/60c91bcdc4d81d898b6a01c928e491018c695279/data/cases.jsonl), [workspace builder](scripts/materialize_case.py), [shared Harbor task files](code/harbor_task), [case selection](code/mini-harbor/tools/build_mini.py) |
| Model runs | [Five agent templates](configs/agents), [job generator](scripts/make_job.py), [Docker recipes](code/docker) |
| Financial evaluation | [Harbor verifier](code/verifier/adapters/harbor/verify.py), [Factor Timing](code/verifier/task_b/code), [Stock Selection](code/verifier/task_c/code), [financial score and bootstrap](scripts/score_uplift.py) |
| Reference models | [14 Factor Timing and nine Stock Selection methods](baselines/README.md), [example submission interface](scripts/example_baseline.py) |
| Research process | [Judge protocol and tests](code/judge/binary_v3), [rubric](code/judge/binary_v3/rubric/fixed_binary_rubric_v3.md), [trajectory format](TRAJECTORIES.md), [published assessments](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/tree/60c91bcdc4d81d898b6a01c928e491018c695279/results/llm_as_judge) |
| Paper tables | [Summary verification](scripts/summarize_results.py), [required inputs](DATA_SOURCES.md#reproduce-the-paper-tables) |

## Benchmark tasks

| Task | Cases | Forecasting objective | Paper reference | Public inputs |
| --- | ---: | --- | --- | --- |
| Factor Timing | 126 | Rank U.S. factor portfolios by next-month excess return using their historical returns | 12-month return t-statistic | JKP-based historical inputs under CC BY-NC 4.0 |
| Stock Selection | 87 | Rank U.S. stocks by next-month excess return using point-in-time stock characteristics | Rolling rank-based MLP | Task specifications and input descriptors for use with authorized data |

Cases vary by historical anchor, lookback window (2, 3, or 5 years), and input breadth (38, 76, or 153 factor portfolios or characteristics, depending on availability). Both tasks use the `fit_and_predict(train_df, valid_df, predict_df, metadata)` interface and require a score for each row in the prediction set. [Dataset construction](https://arxiv.org/html/2612.22068v1#S3)

## Evaluation

The verifier freezes the submitted program and calls it at 12 consecutive monthly forecast origins. Each call starts fresh with the history available at that origin. Evaluation runs in a separate environment, with no model calls or hidden feedback during the test. [Evaluation protocol](https://arxiv.org/html/2612.22068v1#S4)

- **Completion** measures the share of trials that satisfy the submission constraints and execute successfully at all 12 origins.
- **Financial performance** uses rank information coefficient (Rank IC), net annualized return, Sharpe ratio, and maximum drawdown. Factor Timing also uses top-three hit rate and directional accuracy. Monthly portfolios follow fixed rules and apply a 10-basis-point turnover cost. The composite financial score, $Q_{\mathrm{uplift}}$, scales and clips each metric's difference from its reference before averaging. A score of **50** indicates reference parity, and higher is better. [Metrics and scaling](https://arxiv.org/html/2612.22068v1#S4)
- **Research process** uses seven correctness items (**C**) and 29 research-practice items (**Q**). The main judge, GPT-6.1-sol, scores the observable development record and submitted code in two independent passes without seeing the hidden financial outcomes. Each released item score averages the two valid binary judgments. Empty cells indicate missing evidence or incomplete item coverage. [Rubric and score schema](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/blob/60c91bcdc4d81d898b6a01c928e491018c695279/results/llm_as_judge/README.md)

## Reported results

The financial columns show $Q_{\mathrm{uplift}}$ with 95% case-bootstrap confidence intervals. Completion and mean C and Q scores pool both tasks. C and Q are rescaled to 0–100. [Paper results](https://arxiv.org/html/2612.22068v1#S5)

| Model (harness) | Completion | Factor Timing | Stock Selection | Correctness (C) | Research practice (Q) |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-6.1-sol-high (Codex) | 93.05% | 29.59 [26.31, 33.04] | **46.45** [42.45, 50.78] | **98.77** | **91.03** |
| Claude Sonnet 5.5 (Claude Code) | **95.87%** | 29.84 [26.10, 33.42] | 43.45 [40.59, 46.35] | 90.70 | 69.62 |
| GLM-5.3 (Codex) | 92.58% | 31.40 [27.89, 35.09] | 43.76 [40.86, 46.70] | 93.22 | 78.60 |
| DeepSeek-v4.1-flash (Codex) | 85.92% | **33.46** [29.58, 37.16] | 45.26 [42.16, 48.58] | 92.32 | 78.46 |
| Kimi-k3 (Codex) | 92.96% | 30.28 [26.98, 33.90] | 45.01 [42.05, 48.09] | 92.95 | 75.67 |

All five systems score below 50 on both tasks. Only GPT's Stock Selection interval reaches 50. In Stock Selection, all five systems beat the reference on Rank IC and trail it on net annualized return and maximum drawdown. Across both tasks, 422 trials (7.9%) fail to complete. Of these, 89.1% fail the verifier's implementation checks before execution. [Paper results and failure analysis](https://arxiv.org/html/2612.22068v1#S5)

## Citation

Please cite the paper and record the exact dataset revision used in your experiments.

```bibtex
@misc{luo2026quantmodelbench,
  title         = {{QuantModelBench}: Can {AI} Agents Build Financial Models That Generalize?},
  author        = {Luo, Jincen and Gao, Rui and Liang, Hao and Zhang, Wentao},
  year          = {2026},
  eprint        = {2612.22068},
  archivePrefix = {arXiv},
  primaryClass  = {cs.CL},
  url           = {https://arxiv.org/abs/2612.22068}
}
```

## License and attribution

The [component terms](LICENSE.md) preserve the rights applicable to project code, documentation and the separately hosted data. The JKP factor data are available under CC BY-NC 4.0. When using those data, cite Theis Ingerslev Jensen, Bryan Kelly, and Lasse Heje Pedersen (2023), *Is There a Replication Crisis in Finance?* [JKP paper](https://doi.org/10.1111/jofi.13249)
