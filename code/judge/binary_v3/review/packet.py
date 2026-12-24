"""Build the judge input from the bundled evidence extractor and temporal audit.

Set QMB_JUDGE_DIR to override the bundled extractor directory.
"""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_JUDGE_DIR = Path(__file__).resolve().parents[2] / 'frozen'
KEEP_KEYS = ('version', 'case_id', 'trial_id', 'hashes', 'missing',
             'truncated_evidence', 'coverage', 'evidence')
MAX_PACKET_CHARS = 130000


def judge_dir() -> Path:
    path = Path(os.environ.get('QMB_JUDGE_DIR', DEFAULT_JUDGE_DIR)).resolve()
    if not (path / 'adapters/harbor/trajectory_judge.py').is_file():
        raise SystemExit(f'QMB_JUDGE_DIR has no adapters/harbor/trajectory_judge.py: {path}')
    return path


_MODULES = {}


def frozen_modules():
    """Import trajectory_judge and temporal_audit from the frozen tree, once."""
    if _MODULES:
        return _MODULES['tj'], _MODULES['ta']
    root = judge_dir()
    harbor = str(root / 'adapters/harbor')
    if harbor not in sys.path:
        sys.path.insert(0, harbor)
    sys.dont_write_bytecode = True
    _MODULES['tj'] = importlib.import_module('trajectory_judge')
    _MODULES['ta'] = importlib.import_module('temporal_audit')
    return _MODULES['tj'], _MODULES['ta']


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_path(recorded: str, mirror: Path | None = None) -> Path:
    """Resolve a local path or a path relative to an archive mirror."""
    path = Path(recorded)
    if path.exists():
        return path
    if mirror is not None:
        alt = Path(mirror) / recorded.lstrip('/')
        if alt.exists():
            return alt
    return path


def redact(text, key=''):
    text = str(text)
    if key:
        text = text.replace(key, '[REDACTED]')
    text = re.sub(r'(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*', 'Bearer [REDACTED]', text)
    text = re.sub(r'(?:sk-|hf_)[A-Za-z0-9_-]{8,}', '[REDACTED]', text)
    text = re.sub(r'https?://[^\s"\'<>]+', '[URL_REDACTED]', text)
    return text


def build(trial: Path, task: Path, secrets=(), unbounded=False):
    """Return (packet, audit).

    unbounded=True raises the aggregate budget so no evidence is dropped. Every
    trajectory is scored; the budget is a request-size guard, not a reason to
    leave a trial unreviewed. Callers that split an oversized packet use this.
    """
    tj, ta = frozen_modules()
    saved = (tj.bounded, tj.MAX_PACKET_CHARS)
    if unbounded:
        tj.bounded = lambda text, limit: (text, False)
        tj.MAX_PACKET_CHARS = 10 ** 12
    try:
        packet = tj.build_packet(Path(trial), Path(task), secrets=secrets)
    finally:
        tj.bounded, tj.MAX_PACKET_CHARS = saved
    audit = ta.audit_temporal(packet)
    # The temporal probe is kept out of the judge prompt on purpose: C03 is judged
    # from code and observations, and a probe statement would anchor the verdict.
    slim = {k: packet[k] for k in KEEP_KEYS if k in packet}
    return slim, audit


def packet_bytes(packet) -> bytes:
    return (json.dumps(packet, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def evidence_chars(packet) -> int:
    """Total evidence length. Reported, never trimmed to fit a request."""
    return sum(len(e['summary']) for e in packet['evidence'])
