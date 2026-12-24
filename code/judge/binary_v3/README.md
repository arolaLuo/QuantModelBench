# Research process judge

The [rubric](rubric/fixed_binary_rubric_v3.md) covers seven correctness items (C) and 29 research-practice items (Q). The paper uses `qmb_fixed_binary.v3` with prompt `qmb_binary_judge_prompt.v4`. The original Chinese rubric, renderer, scoring instructions and response schema are included here. [Published scores](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/tree/60c91bcdc4d81d898b6a01c928e491018c695279/results/llm_as_judge)

## Offline checks

Run the protocol, aggregation and portable configuration tests from the repository root.

```bash
python -B -m unittest discover -s code/judge/binary_v3 -p 'test_*.py'
```

The tests use local fixtures. The two-pass test substitutes an offline transport. No credentials are needed.

## Evidence and scoring

The [evidence extractor](../frozen/adapters/harbor/trajectory_judge.py) collects instructions, time metadata, visible trajectory steps, tool observations and submitted code. It excludes verifier rewards. The [temporal audit](../frozen/adapters/harbor/temporal_audit.py) supplies review flags separately. The paper's judge needs complete authorized trial records. Public trajectories omit raw tool replies and stock transcript text.

Each pass returns binary decisions, evidence IDs and rationales. An abstention remains missing. A valid pair of 0 and 1 gives 0.5. A group total requires every item in that group. Changes to evidence, prompt, rubric, judge or runner require a new output directory. The portable transport and path resolver differ from the original deployment, so the release creates its own run fingerprints.

## Authorized runs

Use a trusted JSON case map with a `cases` array. Each entry supplies a model label, unique trial ID, trial directory and task directory. Use absolute paths or paths relative to the working directory.

```json
{
  "cases": [{
    "model": "example",
    "trial_id": "qmb-b-example-01",
    "trial": "trials/qmb-b-example-01",
    "task": "tasks/qmb-b-35a92c1683fee132-numeric-only"
  }]
}
```

Use an approved Chat Completions endpoint that may receive the full evidence, including any licensed content. Set `QMB_JUDGE_API_BASE` to the approved HTTPS base and `QMB_API_KEY_FILE` to a mode-600 key file outside this checkout. The runner also accepts `--key-stdin`. The transport requires curl and a POSIX environment. Keep all output directories private.

```bash
python code/judge/binary_v3/run_binary_judge.py \
  --case-map "$CASE_MAP" --out ../judge-run --model "$JUDGE_MODEL" \
  --api-base "$QMB_JUDGE_API_BASE" --limit 1
python code/judge/binary_v3/aggregate_binary.py --results ../judge-run --out ../judge-summary
```

The first command sends evidence to the configured judge and incurs model charges. Use [compare_binary_runs.py](compare_binary_runs.py) for agreement analysis across two runs of the same rubric. Agreement alone does not establish accuracy.
