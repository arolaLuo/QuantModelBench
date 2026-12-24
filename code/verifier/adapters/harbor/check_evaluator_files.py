"""Fail an image build if copied evaluator data is missing or corrupted."""
import hashlib
import json
from pathlib import Path

checks = json.loads(Path(__file__).with_name('evaluator_checksums.json').read_text())
for name, expected in checks.items():
    with (Path('/private') / name).open('rb') as handle:
        actual = hashlib.file_digest(handle, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'Evaluator data integrity failure: {name}')
    print(f'Verified {name}', flush=True)
