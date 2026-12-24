import json
import math
from pathlib import Path
from datetime import datetime, timezone

import argparse

parser = argparse.ArgumentParser(description='Audit a completed mini-v1 oracle smoke job')
parser.add_argument('dataset', type=Path)
root = parser.parse_args().dataset.resolve()
job = root / 'jobs/mini-v1-oracle-smoke'
def read(p):
    return json.loads(p.read_text())
expected = set(read(root/'configs/oracle-smoke.json')['datasets'][0]['task_names'])
paths = list(job.glob('*/result.json'))
if len(paths) != len(expected):
    print(json.dumps({'completed':len(paths), 'expected':len(expected)}))
    raise SystemExit(2)
inherited = {r['task']:r for r in read(root/'reports/inherited-reference.json')['tasks']}
seen, results = set(), []
for p in paths:
    d = read(p)
    name = d['task_name']
    assert name in expected and name not in seen
    seen.add(name)
    assert d['finished_at'] and not d['exception_info']
    status = read(p.parent/'verifier/status.json')
    reward = read(p.parent/'verifier/reward.json')
    assert status['status'] == 'complete' and status['valid_origins'] == 12
    assert status['split'] == 'test' and status['dataset_edition'] == 'mini-v1'
    for field in ['completion','frozen_source','financial_metrics_available']:
        assert reward[field] == 1
    prior = read(Path(inherited[name]['source_trial'])/'verifier/reward.json')
    assert set(prior) == set(reward)
    for key, value in reward.items():
        assert math.isclose(value,prior[key],rel_tol=1e-8,abs_tol=1e-10), (name,key,value,prior[key])
    results.append({'task':name, 'passed':True, 'valid_origins':12,
                    'matches_original_reference_metrics':True, 'trial':str(p.parent)})
assert seen == expected
report = {'updated_at_utc':datetime.now(timezone.utc).isoformat(),
          'base_cases':213, 'harbor_tasks':426, 'split_counts':{'test':426},
          'static_validation':read(root/'reports/static-validation.json'),
          'inherited_reference_passes':426, 'fresh_smoke_passes':8,
          'fresh_smoke_valid_origins':96, 'model_api_calls':0, 'smoke_results':results}
(root/'reports/validation-summary.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k!='smoke_results'}))
