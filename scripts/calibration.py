"""Frozen structural gate, two calibration batches, one validation batch."""
import copy
import hashlib
import json
import math
import pathlib
import random
import statistics
import struct
import subprocess
import time
from datetime import datetime, timezone

from acceptance import evaluate, status

VARIANTS = ('original', 'pgo', 'old', 'tail')
POLICY = {
    'version': 'nonfused-full-v1',
    'stage_seeds': {'a': 86028121, 'b': 104395301, 'validation': 122949829},
    'rounds': 12, 'target_seconds': .25, 'max_reps': 30000,
    'baseline_gate': [2., 1.], 'incremental_gate': [1., .5],
    'structural_gate': {'median_min': 24, 'median_max': 64, 'p99_max': 128,
                        'long_threshold': 16, 'long_fraction_min': .8,
                        'vector_bytes_max': 262144},
    'bootstrap_samples': 4000, 'bootstrap_seed': 8128,
    'validation': 'all selected gains lower CI > 0; tail also vs frozen baseline',
    'excluded_policy': 'pgo; still measure all candidates as fixed diagnostics',
    'original': 'GCC -O3 scalar kernel, default ISA, separate multiply and add',
    'old': 'new non-fused grouping, not the old FMA executable',
    'tail': 'new non-fused grouping with tail peeling',
    'v11': 'executable sections identical to pgo for this input',
}


def sha(path):
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def structural_screen(path):
    with pathlib.Path(path).open('rb') as stream:
        header = stream.read(32)
        if len(header) != 32:
            raise ValueError('Truncated CSR header')
        magic, rows, cols, nnz = struct.unpack('<4Q', header)
        if magic != 0x3152434454455354 or not rows or not cols or rows > 100000000:
            raise ValueError('Invalid CSR header')
        raw = stream.read(8 * (rows + 1))
        if len(raw) != 8 * (rows + 1):
            raise ValueError('Truncated CSR row pointers')
        ptr = struct.unpack('<' + str(rows + 1) + 'Q', raw)
    if ptr[0] != 0 or ptr[-1] != nnz or any(a > b for a, b in zip(ptr, ptr[1:])):
        raise ValueError('Invalid CSR row pointers')
    lengths = sorted(b - a for a, b in zip(ptr, ptr[1:]))

    def quantile(p):
        position = (rows - 1) * p
        index = int(position)
        return lengths[index] + (lengths[min(index + 1, rows - 1)] - lengths[index]) * (position - index)

    median, p99 = quantile(.5), quantile(.99)
    fraction = sum(n > 16 for n in lengths) / rows
    eligible = 24 <= median <= 64 and p99 <= 128 and fraction >= .8 and cols * 8 <= 262144
    return {'matrix': pathlib.Path(path).stem, 'rows': rows, 'cols': cols, 'nnz': nnz,
            'median': median, 'p99': p99, 'long_fraction': fraction,
            'vector_bytes': cols * 8, 'eligible': eligible, 'sha256': sha(path)}


def choose(stages, eligible):
    if not eligible:
        return {'baseline_policy': 'pgo', 'new_policy': 'pgo',
                'selection_reason': 'structural_gate_rejected'}

    def passes(candidate, baseline, gain, lower):
        return all(stages[s][candidate][baseline]['gain_pct'] >= gain and
                   stages[s][candidate][baseline]['ci95'][0] > lower for s in ('a', 'b'))

    baseline = 'old' if passes('old', 'pgo', 2., 1.) else 'pgo'
    selected = 'tail' if passes('tail', 'pgo', 2., 1.) and passes('tail', baseline, 1., .5) else baseline
    return {'baseline_policy': baseline, 'new_policy': selected,
            'selection_reason': 'two_calibration_batches'}


def stats(ratios):
    if not ratios or not all(math.isfinite(x) and x > 0 for x in ratios):
        raise ValueError('Invalid timing ratios')
    logs = list(map(math.log, ratios))
    rng = random.Random(POLICY['bootstrap_seed'])
    bootstrap = sorted(100 * (1 - math.exp(statistics.mean(rng.choices(logs, k=len(logs)))))
                       for _ in range(POLICY['bootstrap_samples']))
    return {'gain_pct': 100 * (1 - math.exp(statistics.mean(logs))),
            'ci95': [bootstrap[100], bootstrap[3900]]}


def calibrate(binary_dir, data_dir, output, cpu, cohort, candidate_digest):
    binary_dir, data_dir, output = map(pathlib.Path, (binary_dir, data_dir, output))
    output.mkdir(parents=True, exist_ok=False)
    paths = sorted(data_dir.glob('*.csr'))
    if not paths:
        raise ValueError('Empty matrix cohort')
    scope = {p.stem: structural_screen(p) for p in paths}
    protocol = copy.deepcopy(POLICY)
    protocol.update(created_utc=datetime.now(timezone.utc).isoformat(), cohort=cohort,
                    matrices=list(scope), cpu=cpu, candidate_sha256=candidate_digest,
                    binary_sha256={v: sha(binary_dir / v) for v in VARIANTS},
                    data_sha256={n: s['sha256'] for n, s in scope.items()})
    (output / 'protocol.json').write_text(json.dumps(protocol, indent=2))
    (output / 'structural-screen.json').write_text(json.dumps(list(scope.values()), indent=2))
    (output / 'environment.txt').write_text(subprocess.check_output(['lscpu'], text=True) + '\n' +
                                            subprocess.check_output(['uptime'], text=True))

    def execute(variant, path, reps, seed):
        result = json.loads(subprocess.check_output([
            'taskset', '-c', str(cpu), str(binary_dir / variant), str(path), str(reps), str(seed)], text=True))
        if not math.isfinite(result['seconds']) or result['seconds'] <= 0:
            raise ValueError('Invalid measurement')
        return result

    results, frozen = {}, {}
    for stage, seed in POLICY['stage_seeds'].items():
        for path in paths:
            start = time.perf_counter()
            probes = [execute('pgo', path, 1, seed)['seconds'] for _ in range(3)]
            reps = min(POLICY['max_reps'], max(2, math.ceil(POLICY['target_seconds'] / statistics.median(probes))))
            records = []
            for i in range(POLICY['rounds']):
                order = list(VARIANTS)
                random.Random(seed + 977 * i).shuffle(order)
                outputs = {v: execute(v, path, reps, seed) for v in order}
                if len({r['output_hash'] for r in outputs.values()}) != 1:
                    raise RuntimeError('Output mismatch: ' + path.stem)
                records.append({'round': i, 'order': order, 'outputs': outputs})
            paired = {v: {base: stats([r['outputs'][v]['seconds'] / r['outputs'][base]['seconds']
                                      for r in records]) for base in ('original', 'pgo', 'old')}
                      for v in ('pgo', 'old', 'tail')}
            paired.update(records=records, reps=reps, wall_seconds=time.perf_counter() - start)
            results.setdefault(path.stem, {})[stage] = paired
            if stage == 'b':
                frozen[path.stem] = choose(results[path.stem], scope[path.stem]['eligible'])
            (output / 'results.json').write_text(json.dumps(results, indent=2))
            print(stage, path.stem, 'grouped', round(paired['old']['pgo']['gain_pct'], 3),
                  'tail', round(paired['tail']['pgo']['gain_pct'], 3), flush=True)
        if stage == 'b':
            (output / 'frozen-decisions.json').write_text(json.dumps(frozen, indent=2))
    evaluated = evaluate(results, frozen)
    summary = status(evaluated)
    summary['structurally_rejected'] = [n for n, s in scope.items() if not s['eligible']]
    summary['cohort'] = cohort
    summary['selected_grouped'] = [n for n, d in evaluated.items() if d['new_policy'] == 'old']
    (output / 'evaluation.json').write_text(json.dumps(evaluated, indent=2))
    (output / 'status.json').write_text(json.dumps(summary, indent=2))
    return summary, evaluated, scope
