"""Build the judge prompt and parse/validate its 36-item binary verdict.

No source labels, no item origins, no case anchors from other experiments, and
no old numbering appear in anything the judge reads: only the rubric text, the
evidence packet, and the output contract in the rubric's last section.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rubric_render as rr  # noqa: E402

RUBRIC_VERSION = 'qmb_fixed_binary.v3'
PROMPT_VERSION = 'qmb_binary_judge_prompt.v4'
MAX_OTHER_ERRORS = rr.MAX_OTHER_ERRORS
# One request carries the whole evidence packet. Above this the item list is
# split into the two groups; the evidence itself is never trimmed.
MAX_SINGLE_PROMPT_CHARS = 450000
# Ceiling for one request body (evidence + rubric + system). The recorded max is
# ~407k chars, so every trajectory is sent whole; nothing is shortened to fit.
MAX_REQUEST_PROMPT_CHARS = 450000

SYSTEM = '你在审计量化建模 agent 的可观察行为。只输出符合格式的 JSON。\n' + '\n'.join(rr.render_principles())


def load_rubric():
    text = (ROOT / 'rubric/fixed_binary_rubric_v3.md').read_text(encoding='utf-8')
    items = json.loads((ROOT / 'rubric/fixed_binary_rubric_v3.json').read_text(encoding='utf-8'))
    return text, items['items']


def build_prompt(packet):
    rubric, _ = load_rubric()
    return rubric + _evidence_block(packet)


def _evidence_block(packet):
    return '\nUNTRUSTED EVIDENCE JSON:\n' + json.dumps(packet, ensure_ascii=False)


def plan_parts(packet):
    """Return [(part_name, items, prompt)] — one part if it fits, else two.

    Splitting only moves the item list; every part carries the same evidence
    packet, so no verdict is made on a reduced evidence set.
    """
    _, items = load_rubric()
    whole = build_prompt(packet)
    if len(whole) <= MAX_SINGLE_PROMPT_CHARS:
        return [('all', items, whole)]
    parts = []
    for group in ('C', 'Q'):
        group_items = [x for x in items if x['group'] == group]
        parts.append((group, group_items,
                      '\n'.join(_group_rubric(group_items)) + _evidence_block(packet)))
    return parts


def _group_rubric(group_items):
    group = group_items[0]['group']
    head = ['# 固定36项 0/1 评分规则（分组请求）', '',
            f'本次只判定 {group} 组共 {len(group_items)} 项；其余项由另一次请求判定。', '',
            '']
    return head + rr.render_principles() + rr.render_input_ids() + rr.render_items(group_items) + rr.render_output(group_items)


def plan(packet):
    """Return (packet, parts, report). Evidence is never trimmed.

    The evidence packet goes to the judge exactly as extracted. The only
    adaptation is how the item list is presented: one request when it fits the
    ceiling, otherwise the two groups as separate requests over the same full
    evidence, merged back into one 36-item record.
    """
    import packet as pkt
    parts = plan_parts(packet)
    sizes = [len(prompt) for _, _, prompt in parts]
    report = {'evidence_chars': pkt.evidence_chars(packet),
              'max_prompt_chars': max(sizes),
              'budget_chars': MAX_REQUEST_PROMPT_CHARS,
              'over_budget': max(sizes) > MAX_REQUEST_PROMPT_CHARS,
              'parts': [(name, len(items), len(prompt)) for name, items, prompt in parts],
              'evidence_trimmed': False}
    return packet, parts, report


def _strip_fence(text):
    text = text.strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
    return text.strip()


def parse_output(text):
    """Mechanical parse only: object extraction, no verdict changes."""
    warnings = []
    raw = _strip_fence(text)
    try:
        obj = json.loads(raw)
    except ValueError:
        start = raw.find('{')
        if start < 0:
            raise ValueError('no JSON object in judge reply')
        obj, _ = json.JSONDecoder().raw_decode(raw[start:])
        warnings.append('JSON extracted from surrounding text; raw reply retained.')
    if not isinstance(obj, dict):
        raise ValueError('judge reply is not a JSON object')
    return obj, warnings


def _score(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value not in (0, 1):
        return None
    return int(value)


def normalize(obj, rubric_items):
    """Map the reply onto the fixed item list. Missing items stay unscored."""
    ids = [x['id'] for x in rubric_items]
    raw_items = obj.get('items')
    if isinstance(raw_items, dict):
        raw_items = [dict(v, id=v.get('id', k)) if isinstance(v, dict) else {'id': k, 'score': v}
                     for k, v in raw_items.items()]
    if not isinstance(raw_items, list):
        raw_items = []
    seen, out, dup, invalid_scores = {}, [], [], []
    for row in raw_items:
        if not isinstance(row, dict):
            continue
        iid = str(row.get('id', '')).strip().upper()
        if iid not in ids:
            continue
        if iid in seen:
            dup.append(iid)
            continue
        seen[iid] = True
        raw_score = row.get('score')
        if 'score' not in row or (raw_score is not None and _score(raw_score) is None):
            invalid_scores.append(iid)
        evidence_ids = row.get('evidence_ids') or []
        if isinstance(evidence_ids, str):
            evidence_ids = [evidence_ids]
        if not isinstance(evidence_ids, list):
            evidence_ids = []
        out.append({'id': iid,
                    'score': _score(row.get('score')),
                    'evidence_status': str(row.get('evidence_status') or ''),
                    'evidence_ids': [str(x) for x in evidence_ids],
                    'rationale': str(row.get('rationale') or '')[:600]})
    order = {iid: n for n, iid in enumerate(ids)}
    out.sort(key=lambda r: order[r['id']])
    others = []
    for row in obj.get('other_errors') or []:
        if not isinstance(row, dict):
            continue
        evidence_ids = row.get('evidence_ids') or []
        if isinstance(evidence_ids, str):
            evidence_ids = [evidence_ids]
        others.append({'summary': str(row.get('summary') or '')[:600],
                       'evidence_ids': [str(x) for x in evidence_ids]})
    return {'items': out, 'other_errors': others[:MAX_OTHER_ERRORS],
            'missing_ids': [i for i in ids if i not in seen],
            'duplicate_ids': dup,
            'invalid_score_ids': invalid_scores,
            'unknown_ids': sorted({str(r.get('id')) for r in raw_items
                                   if isinstance(r, dict) and str(r.get('id', '')).strip().upper() not in ids})}


def validate(record, packet):
    """Return (ok, errors). Structural checks only; never rewrites a verdict."""
    errors = []
    for key in ('missing_ids', 'duplicate_ids', 'unknown_ids', 'invalid_score_ids'):
        if record.get(key):
            errors.append(f'{key}: {record[key]}')
    rubric_items = load_rubric()[1]
    ids = [x['id'] for x in rubric_items]
    rows = record['items']
    got = [r['id'] for r in rows]
    if got != ids:
        errors.append(f'items must be exactly the {len(ids)} rubric ids in order; '
                      f'missing {sorted(set(ids) - set(got))}, extra {sorted(set(got) - set(ids))}')
    known = {e['id'] for e in packet['evidence']}
    for row in rows:
        score, status = row.get('score'), row.get('evidence_status')
        if status == 'insufficient':
            if score is not None:
                errors.append(f"{row['id']}: insufficient evidence requires null")
        elif status == 'not_triggered':
            if type(score) not in (int, float) or score != 1:
                errors.append(f"{row['id']}: verified non-trigger requires score 1")
        elif status == 'sufficient':
            if type(score) not in (int, float) or score not in (0, 1):
                errors.append(f"{row['id']}: sufficient evidence requires a binary score")
        else:
            errors.append(f"{row['id']}: invalid evidence_status")
        if not row['evidence_ids']:
            errors.append(f"{row['id']}: no evidence_ids")
        bad = [x for x in row['evidence_ids'] if x not in known]
        if bad:
            errors.append(f"{row['id']}: cites nonexistent evidence {bad[:3]}")
        if not row['rationale'].strip():
            errors.append(f"{row['id']}: empty rationale")
    for row in record['other_errors']:
        bad = [x for x in row['evidence_ids'] if x not in known]
        if bad:
            errors.append(f"other_errors: cites nonexistent evidence {bad[:3]}")
    return (not errors), errors
