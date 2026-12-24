"""Build per-method oracle datasets for the Task C rank baselines.

Each method gets hardlink copies of the 87 numeric Task C tasks used by the r5
model run; only solution/model.py is replaced (unlinked first, so test/ is
never modified).  One Harbor job config per method runs the built-in oracle
agent, whose solve.sh copies model.py to /logs/artifacts for the verifier.
"""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--task-root', type=Path, required=True)
parser.add_argument('--out', type=Path, required=True)
parser.add_argument('--concurrency', type=int, default=5)
args = parser.parse_args()
ROOT = args.task_root.resolve()
JOB = args.out.resolve()
if JOB.exists() or JOB.is_relative_to(ROOT) or args.concurrency < 1:
    parser.error('Use a new output directory outside the task tree and positive concurrency')
METHODS = ("rolling_ridge_rank", "rolling_gbrt_rank", "rolling_mlp_rank")
CONCURRENCY = args.concurrency
names = json.loads((Path(__file__).resolve().parents[3] / 'configs/task_names.json').read_text())
tasks = [dict(name=n, path=n) for n in names if n.startswith('qmb-c-')]
assert len(tasks) == 87
for task in tasks:
    for rel in (
        'solution/model.py',
        'solution/solve.sh',
        'tests/case/rolling_truth.jsonl',
        'environment/public/data/artifacts/train.parquet',
        'environment/public/data/artifacts/validation.parquet',
    ):
        if not (ROOT / task['name'] / rel).is_file():
            parser.error('Complete authorized tasks required, missing ' + task['name'] + '/' + rel)
record = {
    "source_manifest": "configs/task_names.json",
    "task_count": len(tasks),
    "methods": {},
    "tasks": [t["name"] for t in tasks],
}
for method in METHODS:
    source = (Path(__file__).parent / "rank_models" / f"{method}.py").read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    base = JOB / "datasets" / method
    for task in tasks:
        src, dst = ROOT / task["path"], base / task["name"]
        if dst.exists():
            raise SystemExit(f"refusing to overwrite {dst}")
        shutil.copytree(src, dst, copy_function=os.link)
        target = dst / "solution" / "model.py"
        target.unlink()
        target.write_bytes(source)
    (JOB / "configs").mkdir(exist_ok=True)
    config = {
        "job_name": method,
        "jobs_dir": str(JOB / "runs"),
        "n_attempts": 1,
        "n_concurrent_trials": CONCURRENCY,
        "retry": {"max_retries": 0},
        "agents": [{"name": "oracle"}],
        "datasets": [{"path": str(base), "task_names": [t["name"] for t in tasks]}],
    }
    (JOB / "configs" / f"{method}.json").write_text(json.dumps(config, indent=2) + "\n")
    smoke = dict(
        config,
        job_name=f"smoke-{method}",
        n_concurrent_trials=1,
        datasets=[{"path": str(base), "task_names": [tasks[0]["name"]]}],
    )
    (JOB / "configs" / f"smoke-{method}.json").write_text(json.dumps(smoke, indent=2) + "\n")
    record["methods"][method] = {"model_py_sha256": digest, "dataset": str(base)}
(JOB / "task_manifest.json").write_text(json.dumps(record, indent=2) + "\n")
print(json.dumps(record["methods"], indent=2), tasks[0]["name"])
