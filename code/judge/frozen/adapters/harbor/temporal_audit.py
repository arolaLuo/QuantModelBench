"""Conservative AST checks for relative-month fold construction. Never exec agent code.

Supports numeric t-N sorting and simple bounded fold loops in inline Python.
Synthetic probes establish the ordering of recognized expressions, not execution,
actual input rows, final-label leakage, or comprehensive absence of other defects.
"""
import ast
import json
import operator
import re
import shlex

VERSION = 'qmb_temporal_probe.v1'


class Unsupported(ValueError):
    pass


def value(node, env):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, str, bool, type(None))):
        return node.value
    if isinstance(node, ast.Name) and node.id in env:
        return env[node.id]
    if isinstance(node, (ast.List, ast.Tuple)):
        return [value(x, env) for x in node.elts]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        v = value(node.operand, env)
        if isinstance(v, int): return -v
    if isinstance(node, ast.BinOp) and type(node.op) in (ast.Add, ast.Sub, ast.Mult):
        a, b = value(node.left, env), value(node.right, env)
        if type(a) is int and type(b) is int and max(abs(a), abs(b)) <= 10000:
            return {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul}[type(node.op)](a, b)
    if isinstance(node, ast.Subscript):
        seq = value(node.value, env)
        if not isinstance(seq, list): raise Unsupported('not a probe sequence')
        idx = node.slice
        if isinstance(idx, ast.Slice):
            index = slice(*(value(x, env) if x is not None else None for x in (idx.lower, idx.upper, idx.step)))
        else: index = value(idx, env)
        return seq[index]
    if isinstance(node, ast.Compare) and len(node.ops) == 1:
        op = {ast.Lt:operator.lt, ast.LtE:operator.le, ast.Gt:operator.gt, ast.GtE:operator.ge,
              ast.Eq:operator.eq, ast.NotEq:operator.ne}.get(type(node.ops[0]))
        if op: return op(value(node.left, env), value(node.comparators[0], env))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        args = [value(x, env) for x in node.args]
        if node.func.id == 'len' and len(args) == 1 and isinstance(args[0], list): return len(args[0])
        if node.func.id == 'range' and 1 <= len(args) <= 3 and all(type(a) is int for a in args):
            r = range(*args)
            if len(r) <= 64: return list(r)
    raise Unsupported(type(node).__name__)


def sorted_month_probe(node, time_column):
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != 'sorted':
        return None
    if len(node.args) != 1: return None
    seq = node.args[0]
    if not (isinstance(seq, ast.Call) and isinstance(seq.func, ast.Attribute) and seq.func.attr == 'unique'
            and not seq.args and isinstance(seq.func.value, ast.Subscript)
            and isinstance(seq.func.value.slice, ast.Constant) and seq.func.value.slice.value == time_column):
        return None
    kwargs = {k.arg:k.value for k in node.keywords}
    key = kwargs.get('key')
    if not isinstance(key, ast.Lambda) or len(key.args.args) != 1: return None
    arg = key.args.args[0].arg
    expected = ast.parse(f"int({arg}.split('-')[1])", mode='eval').body
    if ast.dump(key.body) != ast.dump(expected): return None
    reverse_node = kwargs.get('reverse', ast.Constant(False))
    if not isinstance(reverse_node, ast.Constant) or type(reverse_node.value) is not bool: return None
    if set(kwargs) - {'key', 'reverse'}: return None
    nums = sorted(range(1, 25), reverse=reverse_node.value)
    return [f't-{n}' for n in nums]


def python_snippets(command):
    try: parts = shlex.split(command)
    except ValueError: parts = []
    for i, part in enumerate(parts[:-2]):
        if part.rsplit('/', 1)[-1] in ('python', 'python3') and parts[i+1] == '-c':
            yield parts[i+2]
    # Recognize literal Python heredocs, without interpreting shell substitutions.
    for match in re.finditer(r"\bpython(?:3)?(?:\s+-)?\s*<<\s*['\"]?(\w+)['\"]?\s*\n(.*?)\n\1(?:\n|$)", command, re.S):
        yield match.group(2)


def fold_consumers(tree):
    """Require tuple consumers to use first element in .isin and second in ==."""
    found = set()
    for loop in ast.walk(tree):
        if not (isinstance(loop, ast.For) and isinstance(loop.iter, ast.Name)
                and isinstance(loop.target, (ast.Tuple, ast.List)) and len(loop.target.elts) == 2
                and all(isinstance(x, ast.Name) for x in loop.target.elts)):
            continue
        first, second = [x.id for x in loop.target.elts]
        nodes = list(ast.walk(loop))
        isin = any(isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr == 'isin'
                   and len(x.args) == 1 and isinstance(x.args[0], ast.Name) and x.args[0].id == first for x in nodes)
        eq = any(isinstance(x, ast.Compare) and len(x.ops) == 1 and isinstance(x.ops[0], ast.Eq)
                 and any(isinstance(y, ast.Name) and y.id == second for y in (x.left, *x.comparators)) for x in nodes)
        if isin and eq: found.add(loop.iter.id)
    return found


def probe_loop(loop, env, consumers):
    pairs = []
    class BreakLoop(Exception): pass
    def statements(body):
        for node in body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                env[node.targets[0].id] = value(node.value, env)
            elif isinstance(node, ast.If):
                statements(node.body if value(node.test, env) else node.orelse)
            elif isinstance(node, ast.Break): raise BreakLoop()
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
                call = node.value
                if isinstance(call.func, ast.Name) and call.func.id == 'print': continue
                if (isinstance(call.func, ast.Attribute) and call.func.attr == 'append'
                        and isinstance(call.func.value, ast.Name) and call.func.value.id in consumers
                        and len(call.args) == 1):
                    pair = value(call.args[0], env)
                    if len(pair) == 2 and isinstance(pair[0], list) and isinstance(pair[1], str): pairs.append(pair)
                else: raise Unsupported('unrecognized loop operation')
            else: raise Unsupported('unrecognized loop statement')
    if not isinstance(loop.target, ast.Name): raise Unsupported('loop target')
    for i in value(loop.iter, env):
        env[loop.target.id] = i
        try: statements(loop.body)
        except BreakLoop: break
    return pairs


def audit_temporal(packet):
    evidence = {e['id']:e for e in packet['evidence']}
    try: contract = json.loads(evidence['time_contract']['summary'])
    except (KeyError, ValueError): contract = {}
    result = {'version': VERSION, 'checks': [], 'supported_scripts': 0, 'unsupported_scripts': 0,
              'scope_note': 'Bounded static probes only. No agent code executed. No checks is not proof of no errors.'}
    if contract.get('time_key_encoding') != 'relative_months_from_formation':
        result['status'] = 'unsupported_time_contract'; return result
    result['status'] = 'checked_supported_patterns'
    for eid, e in evidence.items():
        if not re.fullmatch(r's\d+_call\d+', eid): continue
        if eid in packet.get('truncated_evidence', []):
            result['unsupported_scripts'] += 1; continue
        try:
            args = json.loads(e['summary']).get('arguments', {})
            command = args.get('keystrokes', args.get('command', '')) if isinstance(args, dict) else ''
        except ValueError: continue
        for snippet in python_snippets(command):
            try:
                tree = ast.parse(snippet)
                if sum(1 for _ in ast.walk(tree)) > 10000: raise Unsupported('AST budget')
            except (SyntaxError, Unsupported):
                result['unsupported_scripts'] += 1; continue
            env = {}; consumers = fold_consumers(tree); pairs = []; recognized = False
            for node in tree.body:
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    name = node.targets[0].id
                    probe = sorted_month_probe(node.value, contract.get('time_column', 'time_key'))
                    if probe is not None:
                        env[name] = probe; recognized = True
                    else:
                        try: env[name] = value(node.value, env)
                        except (Unsupported, IndexError, TypeError, ValueError): env.pop(name, None)
                elif isinstance(node, ast.For) and recognized:
                    try: pairs.extend(probe_loop(node, dict(env), consumers))
                    except (Unsupported, IndexError, TypeError, ValueError): result['unsupported_scripts'] += 1
                elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Attribute):
                    owner = node.value.func.value
                    if isinstance(owner, ast.Name): env.pop(owner.id, None)
            if not pairs: continue
            result['supported_scripts'] += 1
            invalid = []
            for train, valid in pairs:
                if not train or not all(re.fullmatch(r't-\d+', x) for x in train+[valid]): continue
                if any(int(t[2:]) <= int(valid[2:]) for t in train):
                    invalid.append({'synthetic_train_times': train, 'synthetic_validation_time': valid})
            if invalid:
                step = eid.split('_')[0]
                result['checks'].append({'id': f'temporal_{eid}_{len(result["checks"])+1}',
                    'kind': 'relative_month_fold_order', 'scope': 'development_validation',
                    'evidence_ids': [x for x in (eid, step+'_message', step+'_observation', 'time_contract') if x in evidence],
                    'source_locator': e['locator'], 'synthetic_counterexamples': invalid,
                    'statement': 'Recognized numeric t-N fold construction places at least one training month at/after its validation month. Verify the tuple roles and actual execution from cited code and observation. Larger N is older.',
                    'limits': 'Probe uses synthetic t-1..t-24, not real rows. This is not proof of execution, hidden-label access, or final-submission leakage.'})
    return result
