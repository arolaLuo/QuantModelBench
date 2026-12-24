"""Rebuild baseline tables from an authorized, extracted reproduction archive."""
import argparse
import csv, glob, json, os
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", type=Path, required=True)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
ROOT = args.root.resolve()
out = args.out.resolve()
BASE = ROOT / "baselines"
if not (BASE / "task_b/raw").is_dir() or not (BASE / "task_c/raw").is_dir():
    parser.error("Extract the baseline archive into the reproduction root first")
out.mkdir(parents=True, exist_ok=False)
rel = lambda p: os.path.relpath(p, ROOT)

# case -> Harbor task names / anchor metadata (213 cases are packaged as Harbor tasks)
index = json.loads((ROOT / "data/index.json").read_text())
harbor = {}
for t in index["tasks"]:
    h = harbor.setdefault(
        t["case_id"],
        {
            "anchor_month": t.get("anchor_month", ""),
            "history_window": t.get("history_window", ""),
            "original_split": t.get("original_split", ""),
            "harbor_task_numeric": "",
            "harbor_task_semantic": "",
        },
    )
    h["harbor_task_" + ("numeric" if t["track"] == "numeric_only" else "semantic")] = t["name"]


def meta(cid):
    return harbor.get(
        cid,
        {
            "anchor_month": "",
            "history_window": "",
            "original_split": "",
            "harbor_task_numeric": "",
            "harbor_task_semantic": "",
        },
    )


def dig(d, *keys):
    for k in keys:
        if not isinstance(d, dict):
            return None
        d = d.get(k)
    return d


def write(path, rows, cols):
    rows.sort(key=lambda r: (r["case_id"], r["baseline_set"], r["method"]))
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(
        rel(path),
        len(rows),
        "rows,",
        len({r["case_id"] for r in rows}),
        "cases,",
        len({r["method"] for r in rows}),
        "methods",
    )


ID = [
    "family",
    "case_id",
    "harbor_task_numeric",
    "harbor_task_semantic",
    "anchor_month",
    "history_window",
    "original_split",
    "baseline_set",
    "method",
    "completion",
]

# ---- Task B: 14 methods x (dev 84 + test 210); cost_frontier["10"] = the 10 bps net view models are scored on
rows = []
for split_dir in sorted((BASE / "task_b/raw").glob("*/results.jsonl")):
    for line in split_dir.read_text().splitlines():
        if not line.strip():
            continue
        b = json.loads(line)
        fr = dig(b, "portfolio", "cost_frontier", "10") or {}
        rows.append(
            dict(
                family="B",
                case_id=b["case_id"],
                **meta(b["case_id"]),
                baseline_set="b_frozen_v3_14",
                method=b["method"],
                completion=1.0 if b.get("complete") else 0.0,
                rank_ic=b.get("rank_ic_mean"),
                top3_hit_rate=b.get("top3_hit_rate_mean"),
                accuracy=b.get("accuracy_mean"),
                net_annual_return=fr.get("annualized_return"),
                sharpe=fr.get("sharpe"),
                max_drawdown=fr.get("max_drawdown"),
                source=rel(split_dir),
            )
        )
write(
    out / "task_b.csv",
    rows,
    ID
    + [
        "rank_ic",
        "top3_hit_rate",
        "accuracy",
        "net_annual_return",
        "sharpe",
        "max_drawdown",
        "source",
    ],
)

# ---- Task C
C = BASE / "task_c/raw"
# OOS rank IC of the frozen 6: server-computed tsv first, then the 2026-10-26 local recompute
ic = {}
for fn in ("taskc_baseline_ic_test.tsv", "taskc_baseline_ic_dev.tsv"):
    for r in csv.DictReader(open(C / "oos_rank_ic" / fn), delimiter="\t"):
        ic.setdefault(
            (r["case_id"], r["method"]),
            (r["rank_ic"], r.get("oos_label_coverage", ""), "server_tsv:" + fn),
        )
for r in csv.DictReader(open(C / "oos_rank_ic" / "taskc_baseline_ic_local_20261026.csv")):
    tag = (
        "local_rerun_20261026"
        if "missing23" in r["source"]
        else "local_recompute_frozen_predictions"
    )
    ic.setdefault((r["case_id"], r["method"]), (r["rank_ic"], r["oos_label_coverage"], tag))
rows = []
for p in sorted(
    glob.glob(str(C / "dev_*/*/*/c_case_*/summary.json"))
    + glob.glob(str(C / "test_20260930_*/*/*/c_case_*/summary.json"))
):
    s = json.load(open(p))
    cid = s["case_id"]
    bt = s.get("backtest") or {}
    net = bt.get("net") or {}
    v = ic.get((cid, s["method"]), ("", "", "missing"))
    rows.append(
        dict(
            family="C",
            case_id=cid,
            **meta(cid),
            baseline_set="c_frozen_v1_6",
            method=s["method"],
            completion=1.0 if bt.get("tradable_months") == bt.get("formation_months") else 0.0,
            rank_ic=v[0],
            net_annual_return=net.get("annualized_return"),
            sharpe=net.get("sharpe"),
            max_drawdown=net.get("max_drawdown"),
            coverage=bt.get("average_coverage_min"),
            oos_label_coverage=v[1],
            rank_ic_source=v[2],
            source=rel(p),
        )
    )
for d in sorted(glob.glob(str(C / "rank_20261026_harbor/rolling_*_rank/qmb-c-*"))):
    r = json.load(open(f"{d}/reward.json"))
    s = json.load(open(f"{d}/summary.json"))["summary"]
    cid = "c_case_" + os.path.basename(d).split("-")[2]
    rows.append(
        dict(
            family="C",
            case_id=cid,
            **meta(cid),
            baseline_set="c_rank_v1_harbor",
            method=d.split("/")[-2],
            completion=r.get("completion"),
            rank_ic=r.get("rank_ic"),
            net_annual_return=r.get("net_annual_return"),
            sharpe=r.get("sharpe"),
            max_drawdown=r.get("max_drawdown"),
            coverage=s.get("average_coverage_min"),
            oos_label_coverage=r.get("oos_label_coverage"),
            rank_ic_source="harbor_verifier",
            source=rel(d),
        )
    )
write(
    out / "task_c.csv",
    rows,
    ID
    + [
        "rank_ic",
        "net_annual_return",
        "sharpe",
        "max_drawdown",
        "coverage",
        "oos_label_coverage",
        "rank_ic_source",
        "source",
    ],
)
