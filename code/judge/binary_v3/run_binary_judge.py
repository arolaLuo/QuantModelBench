#!/usr/bin/env python3
"""Run the fixed 36-item binary judge on authorized Harbor trajectories.

See README.md for the case map and gateway configuration.

Two independent passes per trial. Only transport/gateway errors are retried,
and the first valid pass is kept: no best-of-N, no score substitution.
Resumable: a trial whose result.json exists is skipped.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'review'))
sys.dont_write_bytecode = True

import judge_binary as jb          # noqa: E402
import packet as pk                # noqa: E402
import chat_transport as ct        # noqa: E402
from chat_transport import ChatTransport, redact  # noqa: E402

PASSES = 2
RETRY_ROUNDS = 3
TRANSIENT = ('Gateway transport failed', 'Gateway HTTP error',
             'no completion choices', 'no public content', 'Incomplete model response')
MAX_OUTPUT_TOKENS = 32768
REQUEST_TIMEOUT = 900


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    os.replace(tmp, path)


class Log:
    def __init__(self, path: Path, echo=True):
        self.path, self.echo = path, echo
        path.parent.mkdir(parents=True, exist_ok=True)

    def __call__(self, msg):
        line = f'{now()} {msg}'
        if self.echo:
            print(line, flush=True)
        with self.path.open('a', encoding='utf-8') as f:
            f.write(line + '\n')


def fingerprint_inputs(case_map_path, model, api_base):
    rubric_md = ROOT / 'rubric/fixed_binary_rubric_v3.md'
    rubric_json = ROOT / 'rubric/fixed_binary_rubric_v3.json'
    return {'rubric_version': jb.RUBRIC_VERSION, 'prompt_version': jb.PROMPT_VERSION,
            'rubric_md_sha256': pk.sha(rubric_md.read_bytes()),
            'rubric_json_sha256': pk.sha(rubric_json.read_bytes()),
            'judge_script_sha256': pk.sha((ROOT / 'review/judge_binary.py').read_bytes()),
            'rubric_renderer_sha256': pk.sha((ROOT / 'review/rubric_render.py').read_bytes()),
            'runner_sha256': pk.sha(Path(__file__).read_bytes()),
            'transport_sha256': pk.sha((ROOT / 'review/chat_transport.py').read_bytes()),
            'packet_sha256': pk.sha((ROOT / 'review/packet.py').read_bytes()),
            'schema_sha256': pk.sha((ROOT / 'config/fixed_binary_v3.schema.json').read_bytes()),
            'case_map_sha256': pk.sha(Path(case_map_path).read_bytes()),
            'model': model, 'api_base': api_base, 'passes': PASSES,
            'max_output_tokens': MAX_OUTPUT_TOKENS, 'request_timeout': REQUEST_TIMEOUT,
            'temperature': 0.2, 'scoring': 'binary_0_1_with_abstention',
            'score_1_means': 'condition_supported_or_verified_not_triggered',
            'policy': 'retry transport errors only; keep first valid pass; no best-of-N'}


def settings_match(stored, current):
    """Compare run settings, ignoring the start timestamp.

    started_at differs on every launch, so it must not decide whether a resume
    is allowed; it is kept in run_settings.json as a record only.
    """
    keys = (set(stored) | set(current)) - {'started_at'}
    return {k: stored.get(k) for k in keys} == {k: current.get(k) for k in keys}


async def review_one(case, out_dir: Path, model, api_base, secrets, log, mirror=None):
    trial, task = pk.resolve_path(case['trial'], mirror), pk.resolve_path(case['task'], mirror)
    d = out_dir / case['model'] / case['trial_id']
    d.mkdir(parents=True, exist_ok=True)
    # Unbounded extraction first, then fit: nothing is dropped for being large.
    packet, audit = pk.build(trial, task, secrets=secrets, unbounded=True)
    if (d / 'input.json').exists():
        stored_packet = json.loads((d / 'input.json').read_text(encoding='utf-8'))
        if stored_packet != packet:
            raise ValueError('Evidence changed since the saved passes; use a new output directory')
    write_json(d / 'deterministic_audit.json', audit)
    # Only a missing trajectory is an infra defect: there is nothing to audit.
    # A missing instruction/code makes the packet partial and the judge still
    # scores all 36 items from what is available.
    if 'trajectory' in packet['missing']:
        write_json(d / 'input.json', packet)
        result = {'status': 'unscored_no_trajectory', 'trial_id': case['trial_id'],
                  'model': case['model'], 'task': task_letter(case), 'rubric_version': jb.RUBRIC_VERSION,
                  'case_id': packet['case_id'], 'missing': packet['missing'],
                  'scores': None, 'needs_human_review': True}
        write_json(d / 'result.json', result)
        return result
    # Evidence is never trimmed. Only the presentation changes: one request, or
    # the two item groups as separate requests over the same full evidence.
    packet, parts, fit_report = jb.plan(packet)
    write_json(d / 'input.json', packet)
    write_json(d / 'request_plan.json', fit_report)
    write_json(d / 'prompt.json', {'system': jb.SYSTEM,
                                   'parts': [{'part': name, 'n_items': len(items),
                                              'user_prompt_chars': len(prompt)}
                                             for name, items, prompt in parts]})
    records = []
    for n in range(1, PASSES + 1):
        path = d / f'pass-{n}.json'
        if path.exists():
            saved = json.loads(path.read_text(encoding='utf-8'))
            if saved.get('status') == 'valid':
                rec = saved['record']
                if (rec.get('rubric_version') != jb.RUBRIC_VERSION or rec.get('reviewer') != model
                        or rec.get('review_pass') != n or not jb.validate(rec, packet)[0]):
                    raise ValueError('Saved pass does not match this reviewer/version/output contract')
            records.append(saved)
            continue
        try:
            raw_parts, warnings, taudits = [], [], []
            merged, merged_others = [], []
            merged_meta = {'missing_ids': [], 'duplicate_ids': [], 'unknown_ids': [], 'invalid_score_ids': []}
            for name, items, prompt in parts:
                transport = ChatTransport(model, api_base, MAX_OUTPUT_TOKENS, REQUEST_TIMEOUT)
                raw, taudit = await transport.call(prompt, jb.SYSTEM)
                obj, part_warnings = jb.parse_output(raw)
                norm = jb.normalize(obj, items)
                raw_parts.append({'part': name, 'text': redact(raw, secrets[0] if secrets else ''),
                                  'transport': taudit, 'n_items': len(norm['items']),
                                  'missing_ids': norm['missing_ids']})
                warnings += part_warnings
                taudits.append(dict(taudit, part=name))
                merged += norm['items']
                merged_others += norm['other_errors']
                for key in merged_meta:
                    merged_meta[key] += norm[key]
            write_json(d / f'pass-{n}-response.json',
                       {'parts': raw_parts, 'transport': taudits})
            order = {x['id']: i for i, x in enumerate(jb.load_rubric()[1])}
            merged.sort(key=lambda r: order[r['id']])
            record = {'rubric_version': jb.RUBRIC_VERSION, 'reviewer': model, 'review_pass': n,
                      'review_status': 'provisional', 'case_id': packet['case_id'],
                      'trial_id': case['trial_id'], 'code_sha256': packet['hashes'].get('code'),
                      'instruction_sha256': packet['hashes'].get('instruction'),
                      'coverage': packet['coverage'], 'items': merged,
                      'other_errors': merged_others[:jb.MAX_OTHER_ERRORS],
                      'evidence': packet['evidence'],
                      'output_warnings': warnings, 'parts': [p[0] for p in parts],
                      'missing_ids': merged_meta['missing_ids'],
                      'duplicate_ids': merged_meta['duplicate_ids'],
                      'invalid_score_ids': merged_meta['invalid_score_ids'],
                      'unknown_ids': merged_meta['unknown_ids']}
            ok, errors = jb.validate(record, packet)
            write_json(path, {'status': 'valid' if ok else 'invalid', 'record': record, 'errors': errors})
        except Exception as exc:
            write_json(path, {'status': 'error', 'error_type': type(exc).__name__,
                              'message': redact(str(exc), secrets[0] if secrets else '')[:1200]})
        records.append(json.loads(path.read_text(encoding='utf-8')))
    valid = [r['record'] for r in records if r['status'] == 'valid']
    result = summarize(case, packet, valid, records, audit)
    write_json(d / 'result.json', result)
    return result


def task_letter(case):
    """B or C, from the trial/case id (qmb-b-… / qmb-c-…). Never the task path."""
    for field in ('trial_id', 'case_id'):
        m = re.match(r'qmb-([bc])-', str(case.get(field) or ''), re.I)
        if m:
            return m.group(1).upper()
    return '?'


def summarize(case, packet, valid, records, audit):
    scores = {}
    for group in ('C', 'Q'):
        per_item = {}
        rubric = [x for x in jb.load_rubric()[1] if x['group'] == group]
        for item in rubric:
            passes = []
            for rec in valid:
                row = next((r for r in rec['items'] if r['id'] == item['id']), None)
                passes.append(row['score'] if row else None)
            mean = None
            if len(passes) == PASSES and all(p is not None for p in passes):
                mean = sum(passes) / PASSES
            per_item[item['id']] = {'pass_scores': passes, 'mean_0_1': mean,
                                    'agree': len(set(passes)) == 1 if mean is not None else None}
        complete = [v['mean_0_1'] for v in per_item.values() if v['mean_0_1'] is not None]
        scores[group] = {'n_items': len(rubric), 'scored_items': len(complete),
                         'per_item': per_item,
                         'total': sum(complete) if len(complete) == len(rubric) else None,
                         'denominator': len(rubric),
                         'disagreements': [k for k, v in per_item.items() if v['agree'] is False],
                         'unresolved_items': [k for k, v in per_item.items() if v['mean_0_1'] is None]}
    needs_human = (len(valid) != PASSES or any(scores[g]['total'] is None for g in ('C', 'Q'))
                   or bool(scores['C']['disagreements'] or scores['Q']['disagreements'])
                   or packet.get('coverage') != 'complete' or bool(packet.get('truncated_evidence'))
                   or bool(audit.get('checks')))
    status = ('review_failed' if len(valid) != PASSES else
              'reviewed_incomplete' if any(scores[g]['total'] is None for g in ('C', 'Q')) else 'reviewed')
    return {'status': status,
            'rubric_version': jb.RUBRIC_VERSION, 'trial_id': case['trial_id'],
            'case_id': packet['case_id'], 'model': case['model'], 'task': task_letter(case),
            'coverage': packet['coverage'], 'passes_valid': len(valid),
            'scores': scores,
            'other_errors': [e for r in valid for e in r['other_errors']],
            'needs_human_review': needs_human,
            'temporal_clue_count': len(audit.get('checks', [])),
            'pass_statuses': [r['status'] for r in records]}


def passes_to_redo(d: Path):
    """Pass numbers that still need a valid answer for this trial.

    A pass needs work when its file is missing (a previous retry archived it) or
    when it recorded an error. Keying only on existing files would silently treat
    an archived failure as finished.
    """
    redo = []
    for n in range(1, PASSES + 1):
        p = d / f'pass-{n}.json'
        if not p.exists():
            redo.append(n)
            continue
        r = json.loads(p.read_text(encoding='utf-8'))
        if r.get('status') != 'valid':
            redo.append(n)
    return redo


def transient_failures(d: Path):
    """Pass numbers that must be moved aside before being requested again."""
    bad = []
    for n in range(1, PASSES + 1):
        p = d / f'pass-{n}.json'
        if not p.exists():
            continue
        r = json.loads(p.read_text(encoding='utf-8'))
        if r.get('status') in ('error', 'invalid') and any(
                t in json.dumps(r, ensure_ascii=False) for t in TRANSIENT):
            bad.append(n)
    return bad


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--case-map', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--model', required=True)
    ap.add_argument('--api-base', required=True)
    ap.add_argument('--concurrency', type=int, default=4)
    ap.add_argument('--request-gap', type=float, default=0.0,
                    help='seconds to wait before each trial, to space out requests')
    ap.add_argument('--round-sleep', type=int, default=60,
                    help='seconds to wait between retry rounds')
    ap.add_argument('--limit', type=int)
    ap.add_argument('--trial-id', action='append', default=None,
                    help='run only these trial ids (repeatable)')
    ap.add_argument('--key-stdin', action='store_true',
                    help='read the API key from stdin; nothing is written to disk')
    ap.add_argument('--smoke', action='store_true', help='one trial, echoes the console log')
    ap.add_argument('--mirror', type=Path, default=None,
                    help='root of a local mirror of the recorded server tree, used only when the recorded path is absent')
    args = ap.parse_args()
    ct.check_gateway(args.api_base)
    if args.key_stdin:
        key = sys.stdin.readline().strip()
        if not key:
            raise SystemExit('Empty key on stdin')
        ct.set_key(key)
    elif os.environ.get('QMB_API_KEY_FILE'):
        key_path = Path(os.environ['QMB_API_KEY_FILE'])
        if not key_path.is_file() or not key_path.read_text(encoding='utf-8').strip():
            raise SystemExit('Missing or empty QMB_API_KEY_FILE')
        ct.set_key(key_path.read_text(encoding='utf-8').strip())
    else:
        raise SystemExit('No API key: pass --key-stdin or set QMB_API_KEY_FILE')
    secrets = (ct.get_key(),)
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    log = Log(out / 'console.log')
    fp = fingerprint_inputs(args.case_map, args.model, args.api_base)
    prior = out / 'run_settings.json'
    started_at = now()
    if prior.exists():
        stored = json.loads(prior.read_text(encoding='utf-8'))
        if not settings_match(stored, fp):
            raise SystemExit('Output directory belongs to different settings; choose a new --out')
        log(f'resuming: settings match {prior.name} (started_at {stored.get("started_at")})')
        started_at = stored.get('started_at', started_at)
    elif any(out.glob('*/*/pass-*.json')) or any(out.glob('*/*/result.json')):
        raise SystemExit('Saved judgments without run_settings.json; choose a fresh output directory')
    write_json(prior, dict(fp, started_at=started_at))
    cases = json.loads(Path(args.case_map).read_text(encoding='utf-8'))['cases']
    if args.smoke:
        cases = [c for c in cases if not c.get('missing')][:1]
    if args.trial_id:
        wanted = set(args.trial_id)
        cases = [c for c in cases if c['trial_id'] in wanted]
        if not cases:
            raise SystemExit('No case matched --trial-id')
    if args.limit:
        cases = cases[:args.limit]
    log(f'start {len(cases)} trials model={args.model}')
    # Attempt archives are numbered from the existing ones so a resumed run never
    # overwrites an earlier round's record.
    arch_round = len(list((out / 'attempts').glob('round-*'))) + 1 if (out / 'attempts').exists() else 1
    for rnd in range(RETRY_ROUNDS + 1):
        todo = []
        for c in cases:
            d = out / c['model'] / c['trial_id']
            if not (d / 'result.json').exists():
                todo.append(c)
                continue
            redo = passes_to_redo(d)
            if not redo:
                continue
            # Archived passes are already gone; error passes must be moved aside
            # before the request, otherwise review_one reuses the failed record.
            # This applies on round 0 too: resuming is itself a retry attempt.
            bad = transient_failures(d)
            if bad:
                arch = out / 'attempts' / f'round-{arch_round}' / c['model'] / c['trial_id']
                arch.mkdir(parents=True, exist_ok=True)
                for n in bad:
                    for f in (f'pass-{n}.json', f'pass-{n}-response.json'):
                        if (d / f).exists():
                            shutil.move(str(d / f), str(arch / f))
                shutil.copy2(d / 'result.json', arch / 'result.json')
            todo.append(c)
        if todo:
            arch_round += 1
        log(f'round {rnd}: {len(todo)} trials')
        if not todo:
            break
        if rnd:
            await asyncio.sleep(args.round_sleep)
        sem = asyncio.Semaphore(args.concurrency)

        async def one(c, rnd=rnd):
            async with sem:
                t0 = time.monotonic()
                if args.request_gap:
                    # Spaced requests: the gateway resets some large bodies when
                    # they arrive back to back.
                    await asyncio.sleep(args.request_gap)
                try:
                    r = await review_one(c, out, args.model, args.api_base, secrets, log, args.mirror)
                except Exception as exc:
                    log(f"r{rnd} {c['model']} {c['trial_id']} DRIVER_ERROR {type(exc).__name__}: {str(exc)[:200]}")
                    return
                s = r.get('scores') or {}
                fmt = lambda g: (f"{s[g]['total']}/{s[g]['denominator']}" if s.get(g) and s[g]['total'] is not None else 'NA')
                log(f"r{rnd} {c['model']} {c['trial_id']} {r['status']} C={fmt('C')} Q={fmt('Q')} "
                    f"{time.monotonic()-t0:.0f}s")
        await asyncio.gather(*(one(c) for c in todo))
    write_json(out / 'final.json', {'finished_at': now(), 'n_cases': len(cases),
                                    'reviewed': sum(1 for c in cases
                                                    if (out / c['model'] / c['trial_id'] / 'result.json').exists()
                                                    and json.loads((out / c['model'] / c['trial_id'] / 'result.json').read_text(encoding='utf-8')).get('status') == 'reviewed')})
    log('done')


if __name__ == '__main__':
    asyncio.run(main())
