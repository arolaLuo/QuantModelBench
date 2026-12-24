"""Validate every converted task with the pinned Harbor schema and public allowlist."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

from harbor.models.task.config import TaskConfig, NetworkMode, VerifierEnvironmentMode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    args = parser.parse_args()
    index = json.loads((args.dataset / 'index.json').read_text())
    records = index['tasks']
    hashes = {}

    def digest(path):
        info = path.stat()
        key = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
        if key not in hashes:
            with path.open('rb') as handle:
                hashes[key] = hashlib.file_digest(handle, 'sha256').hexdigest()
        return hashes[key]

    assert len(records) == index['task_count']
    assert len({r['name'] for r in records}) == len(records)
    for row in records:
        task = args.dataset / row['path']
        config = TaskConfig.model_validate_toml((task / 'task.toml').read_text())
        assert config.schema_version == '1.4'
        assert config.environment.network_mode == NetworkMode.NO_NETWORK
        assert config.verifier.environment_mode == VerifierEnvironmentMode.SEPARATE
        assert config.verifier.environment.network_mode == NetworkMode.NO_NETWORK
        for required in ('instruction.md', 'environment/Dockerfile', 'tests/test.sh', 'tests/Dockerfile', 'solution/solve.sh'):
            assert (task / required).is_file(), (row['name'], required)
        public = task / 'environment/public'
        allowed = {'check_public.py', 'data/payload.json', 'data/artifacts/train.parquet', 'data/artifacts/validation.parquet'}
        for path in public.rglob('*'):
            if path.is_file():
                assert str(path.relative_to(public)) in allowed, path
        payload = json.loads((public / 'data/payload.json').read_text())
        assert digest(public / 'data/payload.json') == row['delivered_payload_sha256'], row['name']
        for part in ('train', 'validation'):
            artifact = payload[part].get('artifact')
            if artifact:
                relative = Path(artifact['path'])
                assert not relative.is_absolute() and '..' not in relative.parts
                path = public / 'data' / relative
                assert path.stat().st_size == artifact['bytes'], path
                assert digest(path) == artifact['sha256'], path
        assert payload['track'] == row['track']
        assert row['track'] != 'numeric_only' or not payload.get('factor_cards')
        assert not payload['predict'].get('label_included', False)
        assert len((task / 'tests/case/rolling_truth.jsonl').read_text().splitlines()) == 12
    counts = dict(Counter(r['split'] for r in records))
    assert counts == index['counts']
    if index.get('edition') == 'mini-v1':
        assert not index['pilot'] and len(records) == 426
        assert counts == {'test': 426} and index['base_case_count'] == 213
        assert not (args.dataset / 'dev').exists()
        assert Counter(r['family'] for r in records) == {'b': 252, 'c': 174}
        assert Counter(r['original_split'] for r in records) == {'dev': 144, 'test': 282}
        pairs, windows, blocks = defaultdict(list), defaultdict(list), Counter()
        for row in records:
            assert row['path'] == 'test/' + row['name']
            task = args.dataset / row['path']
            cfg = json.loads((task / 'tests/config.json').read_text())
            assert cfg['split'] == 'test' and cfg['original_split'] == row['original_split']
            assert (task/'environment/Dockerfile').read_text().splitlines()[0] == 'FROM ' + index['runtime_image']
            pairs[(row['family'], row['case_id'])].append(row)
            assert row['subset_index'] in {38: [1,2,3], 76: [1,2], 153: [1]}[row['sample_size']]
            if row['track'] == 'numeric_only':
                windows[(row['family'],row['anchor_month'],row['sample_size'],row['subset_index'])].append(row)
                blocks[(row['family'],row['anchor_month'])] += 1
        assert len(pairs) == 213 and len(blocks) == 12
        for pair in pairs.values():
            assert len(pair) == 2 and {r['track'] for r in pair} == {'numeric_only','semantic'}
            payloads = [json.loads((args.dataset/r['path']/'environment/public/data/payload.json').read_text()) for r in pair]
            for field in ('feature_columns','train','validation','predict'):
                assert payloads[0][field] == payloads[1][field]
        for group in windows.values():
            assert len(group) == 3 and {r['history_window'] for r in group} == {'2Y','3Y','5Y'}
            dims = []
            for row in group:
                m = json.loads((args.dataset/row['path']/'tests/case/manifest.json').read_text())
                dims.append(m.get('selected_factor_ids',m.get('selected_feature_ids')))
            assert dims[0] == dims[1] == dims[2]
        for key, count in blocks.items():
            assert count == (15 if key == ('c','1960-12') else 18)
    elif index['pilot']:
        assert len(records) == 4
    else:
        assert len(records) == 1002
        assert counts == {'dev': 336, 'test': 666}
        assert Counter(r['family'] for r in records) == {'b': 588, 'c': 414}
    print(json.dumps({'schema': 'Harbor 0.24.0 / 1.4', 'validated_tasks': len(records),
        'by_split': counts, 'unique_files_sha256_checked': len(hashes)}))


if __name__ == '__main__':
    main()
