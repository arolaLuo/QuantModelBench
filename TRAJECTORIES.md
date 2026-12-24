# Agent trajectories

In the [public dataset](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/tree/60c91bcdc4d81d898b6a01c928e491018c695279), the numeric task directory for each case contains its own `trajectories.jsonl.gz`. Each compressed JSON Lines file has 25 records, with five attempts for each of five evaluated models. All case directories in this release use the numeric view.

| Benchmark | Cases with trajectories | Trajectories | Text scope |
| --- | ---: | ---: | --- |
| Factor Timing | 126 | 3,150 | Screened visible agent text, tool types, selected commands and paths, and feedback metadata |
| Stock Selection | 87 | 2,175 | Ordered events, tool types, feedback metadata, and recorded token counts |

The catalog's `trajectory_path` gives the per-task file. Each row holds its `trace_id`, canonical `task_id`, `case_id`, short model name, attempt index, and ordered steps. The attempt index identifies a record inside a case-model group. A step can include token counts, tool invocations, tool feedback statistics, and released text. `tool_index` is the one-based invocation position for a matched observation within that step.

```python
import os
import gzip
import json
from pathlib import Path

case = Path(os.environ["QMB_DATA"]) / ("data/factor_timing/factor-timing-35a92c1683fee132-numeric")
with gzip.open(case / "trajectories.jsonl.gz", "rt", encoding="utf-8") as stream:
    trajectories = [json.loads(line) for line in stream]
```

The trajectories preserve the previously screened benchmark records and their original step order. References now use the Factor Timing and Stock Selection task names. Raw tool replies, model reasoning fields, evaluation inputs, and stock transcript text remain with the controlled reproduction materials. [Coverage summary](https://huggingface.co/datasets/ArolaLuo/QuantModelBench-public/blob/60c91bcdc4d81d898b6a01c928e491018c695279/data/trajectory_summary.json) · [Component terms](LICENSE.md)
