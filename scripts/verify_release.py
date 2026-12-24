#!/usr/bin/env python3
"""Verify the public numeric release and restore the original Harbor layout."""
import argparse
import csv
import os
from collections import Counter
import gzip
from hashlib import file_digest, sha256
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile

CODE = Path(__file__).resolve().parents[1]
ROOT = (
    Path(os.environ.get("QMB_DATA", CODE.parent / "QuantModelBench-public")).expanduser().resolve()
)
MANIFEST_HASH = "cea2d056307e459d466933727172814cd8801c3cd9dc2c82cb8754c5ddde7b60"


def check_revision():
    manifest = ROOT / "MANIFEST.sha256"
    if not manifest.is_file() or sha(manifest) != MANIFEST_HASH:
        raise ValueError(
            f"Set QMB_DATA to the pinned public dataset directory. Unexpected or missing manifest in {ROOT}"
        )


def sha(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def read_json(name):
    return json.loads((ROOT / name).read_text())


def check_manifest():
    check_revision()
    expected = dict(
        line.split('  ', 1)[::-1] for line in (ROOT / 'MANIFEST.sha256').read_text().splitlines()
    )
    actual = {
        p.relative_to(ROOT).as_posix()
        for p in ROOT.rglob('*')
        if p.is_file()
        and p.name != 'MANIFEST.sha256'
        and not ({'.git', '.cache', '__pycache__', 'tasks'} & set(p.relative_to(ROOT).parts[:1]))
        and '__pycache__' not in p.parts
    }
    if expected.keys() != actual:
        raise ValueError(f'File inventory differs {sorted(expected.keys() ^ actual)[:10]}')
    for name, checksum in expected.items():
        p = ROOT / name
        if p.is_symlink() or sha(p) != checksum:
            raise ValueError(f'File checksum differs {name}')
    return len(expected)


def catalog():
    return {x['name']: x for x in read_json('data/index.json')['tasks']}


def archive_tasks(destination: Path | None = None, task: str | None = None):
    check_revision()
    for filename in (
        "data/index.json",
        "data/task-archive-members.json",
        "data/task-large-files.json",
    ):
        if (
            f"{sha(ROOT / filename)}  {filename}"
            not in (ROOT / "MANIFEST.sha256").read_text().splitlines()
        ):
            raise ValueError(f"Index checksum differs {filename}")
    tasks = catalog()
    if task and task not in tasks:
        raise ValueError(f'Unknown original Harbor task {task}')
    small = {x['path']: x for x in read_json('data/task-archive-members.json')['files']}
    big = read_json('data/task-large-files.json')['files']
    found = set()

    def wanted(path):
        pp = PurePosixPath(path)
        if (
            len(pp.parts) < 3
            or pp.parts[0] != 'tasks'
            or pp.parts[1] not in tasks
            or '..' in pp.parts
        ):
            raise ValueError(f'Unexpected task path {path}')
        return destination is not None and (task is None or task == pp.parts[1])

    with subprocess.Popen(
        ['zstd', '-qdc', ROOT / 'data/tasks.tar.zst'], stdout=subprocess.PIPE
    ) as proc:
        with tarfile.open(fileobj=proc.stdout, mode='r|') as tar:
            for member in tar:
                meta = small[member.name]
                if not member.isfile() or member.name in found:
                    raise ValueError(f'Invalid archive member {member.name}')
                data = tar.extractfile(member).read()
                found.add(member.name)
                if len(data) != meta['bytes'] or sha256(data).hexdigest() != meta['sha256']:
                    raise ValueError(f'Bad member hash {member.name}')
                if wanted(member.name):
                    path = destination / member.name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                    path.chmod(member.mode)
        proc.stdout.read()
        if proc.wait() != 0:
            raise ValueError('Task archive decompression failed')
    if found != small.keys():
        raise ValueError('Task archive is incomplete')
    for meta in big:
        src = ROOT / meta['blob']
        if src.stat().st_size != meta['bytes'] or sha(src) != meta['sha256']:
            raise ValueError(f'Bad blob hash {src.name}')
        if wanted(meta['path']):
            path = destination / meta['path']
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, path)
    return len(small), len(big)


def read_code_json(name):
    return json.loads((CODE / name).read_text())


def check_catalog():
    counts = Counter()
    traces = Counter()
    names = catalog()
    if set(names) != set(read_code_json('configs/task_names.json')):
        raise ValueError('Job templates and dataset task names differ')
    if read_json('results/llm_as_judge/rubric.json') != read_code_json(
        'code/judge/binary_v3/rubric/fixed_binary_rubric_v3.json'
    ):
        raise ValueError('Judge rubric differs from public version')
    with (ROOT / 'results/llm_as_judge/per_trial.csv').open(newline='') as stream:
        records = list(csv.DictReader(stream))
    scores = {row['trace_id']: row for row in records}
    if len(scores) != 5325 or len(records) != len(scores):
        raise ValueError('Expected 5,325 distinct judge records')
    for row in map(json.loads, (ROOT / 'data/cases.jsonl').read_text().splitlines()):
        group = row['forecast_setting']
        counts[group] += 1
        if row['view'] != 'numeric' or row['harbor_task_name'] not in names:
            raise ValueError('Non-numeric task')
        with gzip.open(ROOT / row['trajectory_path'], 'rt') as f:
            events = list(map(json.loads, f))
        if len(events) != 25 or any(e['case_id'] != row['case_id'] for e in events):
            raise ValueError('Trajectory index mismatch')
        if group == 'stock_selection' and any(
            step['message'] is not None
            or any(
                call['command'] is not None or call['path'] is not None
                for call in step['tool_calls']
            )
            for e in events
            for step in e['steps']
        ):
            raise ValueError('Stock trace contains transcript text')
        for event in events:
            score = scores.pop(event['trace_id'], None)
            if not score or any(
                str(event[k]) != score[k]
                for k in ('model', 'attempt', 'task_id', 'case_id', 'forecast_setting')
            ):
                raise ValueError(f"Judge and trajectory records differ for {event['trace_id']}")
        traces[group] += len(events)
    if (
        scores
        or counts != {'factor_timing': 126, 'stock_selection': 87}
        or sum(traces.values()) != 5325
    ):
        raise ValueError('Unexpected case or trajectory count')
    for name, expected in read_json('data/verifier-source.json')['files'].items():
        if sha(CODE / name) != expected:
            raise ValueError(f'GitHub verifier differs from reference {name}')
    for entry in read_json('data/task-archive-members.json')['files']:
        rel = entry['path'].split('/', 2)[2]
        if rel in (
            'environment/Dockerfile',
            'environment/public/check_public.py',
            'tests/Dockerfile',
            'tests/test.sh',
        ):
            if sha(CODE / 'code/harbor_task' / rel) != entry['sha256']:
                raise ValueError(f'Harbor task source differs for {rel}')
    return counts, traces


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--extract', choices=['tasks'])
    p.add_argument('--output', type=Path, default=ROOT)
    p.add_argument('--task')
    a = p.parse_args()
    flat = check_manifest()
    counts, traces = check_catalog()
    if a.extract:
        output = a.output.resolve()
        output.mkdir(parents=True, exist_ok=True)
        if (output / 'tasks').exists():
            raise FileExistsError(output / 'tasks')
        with tempfile.TemporaryDirectory(prefix='.qmb-extract-', dir=output) as tmp:
            stage = Path(tmp)
            members, blobs = archive_tasks(stage, a.task)
            (stage / 'tasks').rename(output / 'tasks')
    else:
        members, blobs = archive_tasks()
    print(
        json.dumps(
            {
                'verified_files': flat,
                'cases': dict(counts),
                'traces': dict(traces),
                'archive_members': members,
                'blobs': blobs,
            },
            indent=2,
        )
    )
