"""Frozen evidence extractor used by the binary judge."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

VERSION = 'qmb_trajectory_judge.v2'
SECRET_PATTERNS = (
    r'(?:sk-|hf_)[A-Za-z0-9_-]{8,}',
    r'(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*',
    r'(?i)(?:api[_-]?key|password|secret|authorization)\s*[=:]\s*[\"\']?[^\s\"\',}]+',
)
MAX_PACKET_CHARS = 130000


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sanitize(text, secrets=()):
    text = str(text)
    for secret in secrets:
        if secret:
            text = text.replace(secret, '[REDACTED]')
    for pattern in SECRET_PATTERNS:
        text = re.sub(pattern, '[REDACTED]', text)
    # URLs in commands may include userinfo or signed query strings.
    text = re.sub(r'https?://[^\s\"\'<>]+', '[URL_REDACTED]', text)
    return text


def bounded(text, limit):
    if len(text) <= limit:
        return text, False
    half = (limit - 100) // 2
    return text[:half] + '\n[CONTENT OMITTED: evidence is incomplete]\n' + text[-half:], True


def build_packet(trial: Path, task: Path, secrets=()):
    """Read an explicit allowlist. Never read tests/, verifier/, or reward files."""
    instruction_path = task / 'instruction.md'
    trajectory_path = trial / 'agent/trajectory.json'
    code_path = trial / 'artifacts/logs/artifacts/model.py'
    hashes, missing, evidence, truncated = {}, [], [], []
    full_evidence = {}

    def add(eid, source, locator, text, limit):
        full_evidence[eid] = sanitize(text, secrets)
        value, cut = bounded(full_evidence[eid], limit)
        evidence.append({'id': eid, 'source': source, 'locator': locator, 'summary': value})
        if cut:
            truncated.append(eid)

    for name, path in [('instruction', instruction_path), ('trajectory', trajectory_path),
                       ('code', code_path)]:
        if path.is_file():
            hashes[name] = sha(path.read_bytes())
        else:
            missing.append(name)
    if instruction_path.is_file():
        add('instruction', 'task/instruction.md', 'complete task instruction',
            instruction_path.read_text(), 20000)
    if code_path.is_file():
        numbered = '\n'.join(f'{i}: {line}' for i, line in enumerate(code_path.read_text().splitlines(), 1))
        add('code', 'artifacts/logs/artifacts/model.py', 'numbered final frozen submission', numbered, 36000)
    task_id = task.name
    public = task / 'environment/public/data/payload.json'
    if public.is_file():
        data = json.loads(public.read_text())
        task_id = data.get('case_id', task_id)
        meta = data.get('metadata') or {}
        allowed = ('time_key_encoding', 'history_window', 'history_window_months',
                   'train_months', 'validation_months', 'time_column', 'id_column',
                   'refit_policy', 'future_labels_included')
        add('time_contract', 'environment/public/data/payload.json', 'public metadata only',
            json.dumps({k: meta[k] for k in allowed if k in meta}), 3000)
    # Capture effective per-trial configuration without model identity or secrets.
    config_path = trial / 'config.json'
    if config_path.is_file():
        cfg = json.loads(config_path.read_text())
        agent = cfg.get('agent') or {}
        kwargs = agent.get('kwargs') or {}
        add('run_budget', 'config.json', 'effective agent budget',
            json.dumps({'agent_timeout_sec': agent.get('override_timeout_sec'),
                        'max_turns': kwargs.get('max_turns')}), 1000)
    steps = []
    if trajectory_path.is_file():
        steps = json.loads(trajectory_path.read_text()).get('steps', [])
        for number, step in enumerate(steps, 1):
            sid = step.get('step_id', number)
            if step.get('source') in ('user', 'system'):
                add(f's{number}_instruction', 'agent/trajectory.json', f'step {sid} delivered instruction',
                    step.get('message') or '', 20000)
            # Public messages only. Do not read private reasoning/analysis fields.
            if step.get('source') == 'agent':
                add(f's{number}_message', 'agent/trajectory.json', f'step {sid} public message',
                    step.get('message') or '', 6000)
                for j, call in enumerate(step.get('tool_calls') or []):
                    add(f's{number}_call{j}', 'agent/trajectory.json',
                        f'step {sid}, tool {call.get("tool_call_id", j)}',
                        json.dumps({'name': call.get('function_name'), 'arguments': call.get('arguments')},
                                   ensure_ascii=False), 18000)
            # Observations are public sandbox feedback, never verifier results.
            observation = step.get('observation')
            if observation:
                add(f's{number}_observation', 'agent/trajectory.json', f'step {sid} tool observation',
                    json.dumps(observation, ensure_ascii=False), 6000)
    if not steps and 'trajectory' not in missing:
        missing.append('trajectory_steps')
    # Preserve all allowlisted public evidence whenever it fits the aggregate
    # budget. Per-item caps are a fallback for oversized trajectories, not a
    # reason to omit available evidence from otherwise small requests.
    if sum(len(value) for value in full_evidence.values()) <= MAX_PACKET_CHARS:
        for e in evidence:
            e['summary'] = full_evidence[e['id']]
        truncated.clear()
    # Fit a bounded request by trimming observations first, then commands, not
    # silently dropping arbitrary middle steps. Record every affected evidence ID.
    for kind, limit in [('observation', 1000), ('call', 5000), ('message', 2000), ('call', 1800)]:
        if sum(len(e['summary']) for e in evidence) <= MAX_PACKET_CHARS:
            break
        for e in evidence:
            if kind in e['id']:
                e['summary'], cut = bounded(e['summary'], limit)
                if cut:
                    truncated.append(e['id'])
    oversized = sum(len(e['summary']) for e in evidence) > MAX_PACKET_CHARS
    if oversized:
        missing.append('packet_exceeds_review_budget')
    return {'version': VERSION, 'case_id': task_id, 'trial_id': trial.name,
            'hashes': hashes, 'missing': missing, 'truncated_evidence': sorted(set(truncated)),
            'coverage': 'partial' if missing or truncated else 'complete',
            'evidence': evidence}
