"""Offline protocol regression tests; these do not claim LLM/human agreement."""
import asyncio
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run_binary_judge as runner
from review import judge_binary as judge


def packet():
    return {'case_id': 'case1', 'trial_id': 'qmb-b-test', 'hashes': {'code': 'c', 'instruction': 'i'},
            'missing': [], 'truncated_evidence': [], 'coverage': 'complete',
            'evidence': [{'id': 'instruction', 'summary': 'Public contract'},
                         {'id': 'code', 'summary': 'def fit_and_predict(...): ...'}]}


def response():
    return {'items': [{'id': i['id'], 'score': 1, 'evidence_status': 'sufficient',
                       'evidence_ids': ['code'], 'rationale': '可观察代码支持该条件。'}
                      for i in judge.load_rubric()[1]], 'other_errors': []}


def normalized(value):
    return judge.normalize(value, judge.load_rubric()[1])


class JudgeProtocolTests(unittest.TestCase):
    def test_abstention_is_not_a_score_or_a_pass(self):
        obj = response()
        obj['items'][0].update(score=None, evidence_status='insufficient', rationale='缺少相关训练代码。')
        rec = normalized(obj)
        self.assertTrue(judge.validate(rec, packet())[0])
        result = runner.summarize({'model': 'm', 'trial_id': 'qmb-b-test'}, packet(),
                                  [rec, copy.deepcopy(rec)], [{'status': 'valid'}] * 2, {})
        self.assertEqual(result['status'], 'reviewed_incomplete')
        self.assertIsNone(result['scores']['C']['total'])
        self.assertEqual(result['scores']['C']['denominator'], 7)
        self.assertEqual(result['scores']['Q']['total'], 29)
        self.assertIsNone(result['scores']['C']['per_item']['C01']['agree'])
        self.assertTrue(result['needs_human_review'])

    def test_valid_disagreement_still_averages_to_half(self):
        first, second = response(), response()
        second['items'][0]['score'] = 0
        result = runner.summarize({'model': 'm', 'trial_id': 'qmb-b-test'}, packet(),
                                  [normalized(first), normalized(second)], [{'status': 'valid'}] * 2, {})
        self.assertEqual(result['scores']['C']['per_item']['C01']['mean_0_1'], .5)
        self.assertEqual(result['scores']['C']['total'], 6.5)
        self.assertEqual(result['status'], 'reviewed')

    def test_unknown_plus_known_is_not_averaged(self):
        first, second = response(), response()
        second['items'][0].update(score=None, evidence_status='insufficient')
        result = runner.summarize({'model': 'm', 'trial_id': 'qmb-b-test'}, packet(),
                                  [normalized(first), normalized(second)], [{'status': 'valid'}] * 2, {})
        self.assertIsNone(result['scores']['C']['per_item']['C01']['mean_0_1'])

    def test_invalid_outputs_are_not_silently_repaired_into_verdicts(self):
        changes = [lambda x: x['items'].append(copy.deepcopy(x['items'][0])),
                   lambda x: x['items'].append(dict(x['items'][0], id='Q99')),
                   lambda x: x['items'][0].update(score=.5),
                   lambda x: x['items'][0].update(score=True),
                   lambda x: x['items'][0].update(score='bad', evidence_status='insufficient'),
                   lambda x: x['items'][0].pop('score'),
                   lambda x: x['items'][0].update(score=None, evidence_status='sufficient'),
                   lambda x: x['items'][0].update(score=0, evidence_status='not_triggered'),
                   lambda x: x['items'][0].update(evidence_ids=['invented-id'])]
        for change in changes:
            with self.subTest(change=change):
                value = response()
                change(value)
                self.assertFalse(judge.validate(normalized(value), packet())[0])

    def test_split_requests_keep_policy_and_complete_evidence(self):
        data = packet()
        with patch.object(judge, 'MAX_SINGLE_PROMPT_CHARS', 1):
            parts = judge.plan_parts(data)
        self.assertEqual([len(items) for _, items, _ in parts], [7, 29])
        policy = '\n'.join(judge.rr.render_principles())
        for _, _, text in parts:
            self.assertIn(policy, text)
            self.assertEqual(json.loads(text.split('UNTRUSTED EVIDENCE JSON:\n')[1]), data)

    def test_partial_packet_triggers_review_even_without_truncation_list(self):
        data = packet()
        data['coverage'] = 'partial'
        result = runner.summarize({'model': 'm', 'trial_id': 'qmb-b-test'}, data,
                                  [normalized(response())] * 2, [{'status': 'valid'}] * 2, {})
        self.assertTrue(result['needs_human_review'])

    def test_end_to_end_two_passes_and_resume_without_new_calls(self):
        calls = []
        class FakeTransport:
            def __init__(self, *args):
                pass
            async def call(self, prompt, system):
                calls.append((prompt, system))
                return json.dumps(response()), {}
        case = {'model': 'generator', 'trial_id': 'qmb-b-test', 'trial': '/dummy', 'task': '/dummy'}
        with tempfile.TemporaryDirectory() as folder, patch.object(runner.pk, 'build', return_value=(packet(), {})), \
                patch.object(runner, 'ChatTransport', FakeTransport):
            for _ in range(2):
                result = asyncio.run(runner.review_one(case, Path(folder), 'judge', 'unused', (), lambda _: None))
                self.assertEqual(result['status'], 'reviewed')
            self.assertEqual(len(calls), 2)
            self.assertEqual(calls[0], calls[1])
            data = json.loads((Path(folder) / 'generator/qmb-b-test/pass-1.json').read_text(encoding='utf-8'))
            try:
                import jsonschema
            except ImportError:
                self.skipTest('jsonschema unavailable; runtime validation already exercised')
            schema = json.loads((runner.ROOT / 'config/fixed_binary_v3.schema.json').read_text(encoding='utf-8'))
            jsonschema.Draft202012Validator(schema).validate(data['record'])
            changed = packet()
            changed['evidence'][0]['summary'] = 'Changed contract'
            with patch.object(runner.pk, 'build', return_value=(changed, {})), self.assertRaises(ValueError):
                asyncio.run(runner.review_one(case, Path(folder), 'judge', 'unused', (), lambda _: None))


if __name__ == '__main__':
    unittest.main()
