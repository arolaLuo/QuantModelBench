"""Select the fixed 213-case Mini from an already validated full Harbor release.

No resampling, LLM calls, or financial-outcome-based selection. The destination
is independent of source inodes; only split metadata and runtime base may change.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess

LIMITS = {38: 3, 76: 2, 153: 1}

def read(path):
    return json.loads(path.read_text())

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--reference-job', type=Path, required=True)
    ap.add_argument('--runtime-image', default='quantmodelbench-runtime:terminus-v1')
    ap.add_argument('--pilot-job', type=Path)
    args = ap.parse_args()
    source, output = args.source.resolve(), args.output.resolve()
    stage = output.with_name(output.name + '.building')
    if output.exists() or stage.exists():
        raise ValueError('Refuse to overwrite output or unfinished staging directory')
    original = read(source / 'index.json')
    assert original['task_count'] == 1002
    selected, cases, groups = [], {}, defaultdict(list)
    for row in original['tasks']:
        m = read(source / row['path'] / 'tests/case/manifest.json')
        size, number = m['sample_size'], m['subset_index']
        if number > LIMITS[size]:
            continue
        window = m.get('history_window') or m['window']
        factors = m.get('selected_factor_ids', m.get('selected_feature_ids'))
        assert len(factors) == size and len(set(factors)) == size
        info = dict(case_id=row['case_id'], family=row['family'], anchor_month=m['anchor_month'],
                    history_window=window, sample_size=size, subset_index=number,
                    original_split=row['split'], split='test', selected_dimensions=factors)
        key = (row['family'], row['case_id'])
        if key in cases:
            assert cases[key] == info
        else:
            cases[key] = info
            groups[(row['family'], m['anchor_month'], size, number)].append((window, factors))
        selected.append((row, info))
    assert len(cases) == 213 and len(selected) == 426
    assert Counter(c['family'] for c in cases.values()) == {'b': 126, 'c': 87}
    assert Counter(c['original_split'] for c in cases.values()) == {'dev': 72, 'test': 141}
    for values in groups.values():
        assert {v[0] for v in values} == {'2Y', '3Y', '5Y'}
        assert all(v[1] == values[0][1] for v in values)
    blocks = Counter((c['family'], c['anchor_month']) for c in cases.values())
    assert len(blocks) == 12
    for (family, anchor), count in blocks.items():
        assert count == (15 if (family, anchor) == ('c', '1960-12') else 18)

    # Historical pilot use is recorded after selection and never changes it.
    pilot_tasks = set()
    if args.pilot_job:
        pilot_tasks = {read(p)['task_name'] for p in args.pilot_job.glob('*/result.json')}
    reference = {read(p)['task_name']: p.parent for p in args.reference_job.glob('*/result.json')}
    stage.mkdir()
    records, evidence, file_audit = [], [], []
    hash_cache = {}
    def digest(p):
        s = p.stat()
        key = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
        if key not in hash_cache:
            with p.open('rb') as f:
                hash_cache[key] = hashlib.file_digest(f, 'sha256').hexdigest()
        return hash_cache[key]

    for i, (row, info) in enumerate(selected, 1):
        src, dst = source / row['path'], stage / 'test' / row['name']
        dst.parent.mkdir(exist_ok=True)
        subprocess.run(['cp', '-a', '--reflink=auto', str(src), str(dst)], check=True)
        cfg = read(dst / 'tests/config.json')
        cfg.update(split='test', original_split=row['split'], dataset_edition='mini-v1')
        write(dst / 'tests/config.json', cfg)
        dockerfile = dst / 'environment/Dockerfile'
        lines = dockerfile.read_text().splitlines()
        assert lines[0] == 'FROM ' + original['runtime_image']
        lines[0] = 'FROM ' + args.runtime_image
        dockerfile.write_text('\n'.join(lines) + '\n')
        for p in sorted(src.rglob('*')):
            if not p.is_file():
                continue
            rel = p.relative_to(src)
            q = dst / rel
            assert not p.is_symlink() and not q.is_symlink()
            assert (p.stat().st_dev, p.stat().st_ino) != (q.stat().st_dev, q.stat().st_ino)
            before, after = digest(p), digest(q)
            allowed = str(rel) in {'tests/config.json', 'environment/Dockerfile'}
            assert allowed or before == after, (row['name'], str(rel))
            file_audit.append(dict(task=row['name'], file=str(rel), source_sha256=before,
                                   delivered_sha256=after, metadata_or_runtime_file=allowed))
        new = dict(row, split='test', original_split=row['split'], path='test/' + row['name'],
                   source_task_path=str(src), anchor_month=info['anchor_month'],
                   history_window=info['history_window'], sample_size=info['sample_size'],
                   subset_index=info['subset_index'], prior_llm_pilot=row['name'] in pilot_tasks)
        records.append(new)
        trial = reference[row['name']]
        result, status, reward = (read(trial / f) for f in
                                  ['result.json', 'verifier/status.json', 'verifier/reward.json'])
        assert not result.get('exception_info') and status['valid_origins'] == 12
        assert status['status'] == 'complete' and reward['completion'] == 1
        assert reward['frozen_source'] == 1 and reward['financial_metrics_available'] == 1
        evidence.append(dict(task=row['name'], source_trial=str(trial), valid_origins=12,
                             inherited_reference_pass=True, fresh_mini_run=False))
        if i % 50 == 0:
            print(f'Copied and hash-checked {i}/426 tasks', flush=True)

    index = dict(original, edition='mini-v1', pilot=False, runtime_image=args.runtime_image,
                 task_count=426, base_case_count=213, counts={'test': 426}, tasks=records,
                 source_dataset=str(source), source_index_sha256=digest(source/'index.json'),
                 selection_rule={'38': [1, 2, 3], '76': [1, 2], '153': [1]},
                 created_at_utc=datetime.now(timezone.utc).isoformat())
    write(stage/'index.json', index)
    write(stage/'selection.json', dict(selection_rule=index['selection_rule'], cases=list(cases.values()),
          by_family={'b':126,'c':87}, original_split_counts={'dev':72,'test':141},
          by_anchor=[dict(family=f, anchor=a, base_cases=n) for (f,a),n in sorted(blocks.items())]))
    write(stage/'reports/file-integrity.json', dict(checked_files=len(file_audit), files=file_audit))
    write(stage/'reports/inherited-reference.json', dict(passed_tasks=426, valid_origins=5112,
          scope='Inherited full-v1 reference results; not 426 fresh Mini executions', tasks=evidence))
    # Four representative base cases, both tracks: both families, all sizes,
    # all history lengths, and the exceptional early block.
    smoke_specs = {('b','1976-12','2Y',38,1), ('b','2024-12','5Y',153,1),
                   ('c','1960-12','3Y',76,1), ('c','2022-12','5Y',153,1)}
    smoke = [r['name'] for r in records if (r['family'],r['anchor_month'],r['history_window'],
                                            r['sample_size'],r['subset_index']) in smoke_specs]
    assert len(smoke) == 8
    for name, names in [('oracle-smoke', smoke), ('oracle-all', None)]:
        dataset = {'path': str(output/'test')}
        if names is not None:
            dataset['task_names'] = names
        write(stage/'configs'/f'{name}.json', dict(job_name='mini-v1-'+name,
              jobs_dir=str(output/'jobs'), n_attempts=1, n_concurrent_trials=8,
              retry={'max_retries':0}, agents=[{'name':'oracle'}], datasets=[dataset]))
    (stage/'README.txt').write_text(f'''QuantModelBench-Mini Harbor dataset (mini-v1)

213 base cases selected from the original 501: B=126, C=87.
Both information conditions are retained: 426 tasks, all in test/. No dev/.
Selection: subset_index 1-3 for size 38, 1-2 for size 76, 1 for size 153;
all original anchors and 2Y/3Y/5Y histories retained. C 1960 has no size 153.
No new factor subsets were sampled. No model results informed selection.
Numeric data, hidden truth, instructions, scoring, and reference code unchanged.
Per-case historical train/validation remains intact.

Use Harbor dataset path: {output}/test
Example (with Harbor on PATH):
  harbor run -c {output}/configs/oracle-smoke.json
For a model rollout, choose an installed agent/model and use -p {output}/test.
Runtime image {args.runtime_image} adds tmux for terminal agents.
Verifier image: {original['verifier_image']}.
Both images and Harbor are already installed on this machine.

index.json: 426 task records, original_split, source task path, pilot-use flags.
selection.json: 213 base-case records and selection metadata.
reports/file-integrity.json: source/destination SHA-256 for all copied files.
reports/inherited-reference.json: prior full-v1 reference passes for these tasks.
configs/oracle-smoke.json: 8 representative tasks, no model API required.
configs/oracle-all.json: optional full 426-task reference rerun.

This is an all-evaluation release; it is not a claim that every case was
previously unseen. Source dev/test assignments and known prior pilot use are retained.
The host task tree includes evaluator-only material: agents receive only their
public environment, never this entire directory. Source dataset: {source}
''')
    stage.rename(output)
    print(json.dumps(dict(output=str(output),base_cases=213,tasks=426,counts={'test':426},
                         checked_files=len(file_audit),smoke_tasks=smoke)), flush=True)

if __name__ == '__main__':
    main()
