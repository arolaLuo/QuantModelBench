"""Create a portable Harbor job for the 213 numeric tasks without launching it."""

import argparse
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

CONFIGS = Path(__file__).resolve().parents[1] / "configs"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model", required=True, choices=("gpt", "claude", "glm", "deepseek", "kimi")
    )
    parser.add_argument("--served-model", help="Override the provider's model identifier")
    parser.add_argument("--api-base", required=True, help="HTTPS base URL without credentials")
    parser.add_argument("--job-name", required=True)
    parser.add_argument(
        "--task-root", type=Path, required=True, help="Directory of extracted tasks"
    )
    parser.add_argument("--out", type=Path, required=True, help="New job JSON file")
    parser.add_argument("--concurrency", type=int, default=2)
    args = parser.parse_args()
    base = args.api_base.rstrip("/")
    url = urlsplit(base)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or any(c.isspace() for c in base)
    ):
        parser.error("Use an HTTPS API base without credentials, query parameters or fragments")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.job_name) or args.concurrency < 1:
        parser.error("Provide a simple job name and positive concurrency")

    tasks = json.loads((CONFIGS / "task_names.json").read_text())
    root = args.task_root.resolve()
    missing = [t for t in tasks if not (root / t / "task.toml").is_file()]
    if missing:
        parser.error(
            f"Extract all numeric tasks first. Missing {len(missing)} task(s), including {missing[0]}"
        )
    out = args.out.absolute()
    if out.suffix != ".json" or out.exists() or out.resolve().is_relative_to(root):
        parser.error("Choose a new JSON path outside the task tree")
    jobs = out.parent / "runs"
    if (jobs / args.job_name).exists():
        parser.error("Choose an unused job name")
    cfg = json.loads((CONFIGS / "agents" / f"{args.model}.json").read_text())
    cfg.update(
        job_name=args.job_name,
        jobs_dir=str(jobs),
        n_concurrent_trials=args.concurrency,
        datasets=[{"path": str(root), "task_names": tasks}],
    )
    agent = cfg["agents"][0]
    model = args.served_model or agent["model_name"]
    agent.update(model_name=model, extra_allowed_hosts=[url.hostname])
    out.parent.mkdir(parents=True, exist_ok=True)
    if agent["name"] == "codex":
        config = out.with_suffix(".codex.toml")
        with config.open("x", encoding="utf-8") as stream:
            stream.write(
                f"""model = {json.dumps(model)}
model_provider = "qmb"
model_reasoning_summary = "none"
web_search = "disabled"

[features]
multi_agent = false
goals = false

[model_providers.qmb]
name = "qmb"
base_url = {json.dumps(base)}
wire_api = "responses"
env_key = "OPENAI_API_KEY"
supports_websockets = false
"""
            )
        agent["kwargs"]["config"] = str(config)
    else:
        print("Supply ANTHROPIC_BASE_URL matching --api-base and ANTHROPIC_API_KEY to Harbor.")
    with out.open("x", encoding="utf-8") as stream:
        json.dump(cfg, stream, indent=2)
        stream.write("\n")
    print(
        f"Wrote {out}. No job started. Full evaluation requires authorized inputs and hidden tests."
    )


if __name__ == "__main__":
    main()
