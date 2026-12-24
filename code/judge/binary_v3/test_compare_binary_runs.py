import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import compare_binary_runs as compare


def record(trial, q09):
    scores = {}
    for group, count in [('C', 7), ('Q', 29)]:
        per_item = {}
        for number in range(1, count + 1):
            iid = f'{group}{number:02d}'
            mean = q09 if iid == 'Q09' else 1
            votes = [0, 1] if mean == 0.5 else [int(mean)] * 2
            per_item[iid] = {'mean_0_1': mean, 'pass_scores': votes}
        scores[group] = {'per_item': per_item, 'total': sum(v['mean_0_1'] for v in per_item.values())}
    return {'status': 'reviewed', 'trial_id': trial, 'model': 'generator', 'task': 'B',
            'case_id': 'case-' + trial, 'scores': scores}


def save(root, value):
    path = root / 'generator' / value['trial_id'] / 'result.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')
    return path


class ComparisonRegressionTests(unittest.TestCase):
    def test_nine_cells_stay_distinct_and_split_tie_counts_as_agreement(self):
        result = compare.cross_summary(itertools.product((0, 0.5, 1), repeat=2), 'gpt', 'opus')
        self.assertEqual(result['n'], 9)
        self.assertEqual(result['gpt_0_opus_1'], 1)
        self.assertEqual(result['gpt_1_opus_0'], 1)
        self.assertEqual(result['both_0_5'], 1)
        self.assertEqual(result['one_judge_split'], 4)
        self.assertEqual(result['agreement'], 1 / 3)
        self.assertTrue(all(n == 1 for row in result['matrix'].values() for n in row.values()))

    def test_cli_preserves_scores_sources_and_shared_support(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for n, (a, b) in enumerate(itertools.product((0, 0.5, 1), repeat=2)):
                save(root / 'a', record(str(n), a))
                save(root / 'b', record(str(n), b))
            save(root / 'a', record('only-a', 0.5))
            before = {p: p.read_bytes() for p in root.rglob('result.json')}
            subprocess.run([sys.executable, str(Path(compare.__file__)), '--a', str(root / 'a'),
                            '--b', str(root / 'b'), '--label-a', 'gpt', '--label-b', 'opus',
                            '--out', str(root / 'out')], check=True, capture_output=True)
            report = json.loads((root / 'out/compare.json').read_text(encoding='utf-8'))
            self.assertEqual(report['only_in_a'], ['only-a'])
            self.assertEqual(report['trials_compared'], 9)
            self.assertEqual(report['C_mean'], {'gpt': 7, 'opus': 7})
            self.assertEqual(report['Q_mean'], {'gpt': 28.5, 'opus': 28.5})
            self.assertEqual(report['cross_judge']['n'], 324)
            self.assertEqual(report['cross_judge']['agreement'], 318 / 324)
            for judge in ('gpt', 'opus'):
                repeat = report['within_judge'][judge]
                self.assertEqual(repeat['overall']['disagree'], 3)
                self.assertEqual(repeat['per_item']['Q09']['agreement'], 2 / 3)
                self.assertEqual(repeat['trials_with_disagreement'], 3)
            self.assertEqual(before, {p: p.read_bytes() for p in before})
            self.assertEqual(len((root / 'out/per_item_matrix.csv').read_text().splitlines()), 325)

    def test_incomplete_or_inconsistent_reviewed_records_fail_explicitly(self):
        mutations = [lambda r: r['scores']['Q']['per_item'].pop('Q09'),
                     lambda r: r['scores']['Q']['per_item']['Q09'].update(pass_scores=[1]),
                     lambda r: r['scores']['Q']['per_item']['Q09'].update(pass_scores=[1, 1]),
                     lambda r: r['scores']['Q'].update(total=29)]
        for mutate in mutations:
            with self.subTest(mutation=mutate), tempfile.TemporaryDirectory() as folder:
                value = record('x', 0.5)
                mutate(value)
                save(Path(folder), value)
                with self.assertRaises(ValueError):
                    compare.load(Path(folder))

    def test_no_shared_trials_has_no_invented_agreement(self):
        self.assertIsNone(compare.cross_summary([], 'a', 'b')['agreement'])
        self.assertIsNone(compare.repeat_summary({}, [])['overall']['agreement'])


if __name__ == '__main__':
    unittest.main()
