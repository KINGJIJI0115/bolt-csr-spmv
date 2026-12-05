"""Measure every frozen candidate without choosing an optimization policy."""
import argparse
import json
import math
import os
import pathlib
import random
import statistics
import subprocess
from calibration import POLICY, VARIANTS, sha, stats
from run import ROOT, verify, verify_manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cohort', choices=['regression', 'independent'], default='independent')
    parser.add_argument('--matrix', action='append', help='Matrix stem; repeat to select several')
    parser.add_argument('--cpu', type=int, default=min(os.sched_getaffinity(0)))
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    if args.cpu not in os.sched_getaffinity(0):
        parser.error('CPU is outside the allowed affinity')
    paths = sorted((ROOT/'data'/args.cohort).glob('*.csr'))
    if args.matrix:
        unknown = set(args.matrix) - {p.stem for p in paths}
        if unknown:
            parser.error('Unknown matrices: ' + ', '.join(sorted(unknown)))
        paths = [p for p in paths if p.stem in args.matrix]
    verify_manifest()
    output = pathlib.Path(args.out).resolve()
    binary_dir = verify(output, args.cpu, args.cohort)
    seed = POLICY['stage_seeds']['validation']
    protocol = {'mode':'fixed-review', 'selection_performed':False, 'cpu':args.cpu,
                'seed':seed, 'rounds':POLICY['rounds'], 'target_seconds':POLICY['target_seconds'],
                'matrices':{p.stem:sha(p) for p in paths},
                'binaries':{v:sha(binary_dir/v) for v in VARIANTS}}
    (output/'protocol.json').write_text(json.dumps(protocol,indent=2))

    def execute(v, path, reps):
        result = json.loads(subprocess.check_output(['taskset','-c',str(args.cpu),str(binary_dir/v),str(path),str(reps),str(seed)],text=True))
        if not math.isfinite(result['seconds']) or result['seconds'] <= 0:
            raise ValueError('Invalid timing')
        return result

    results = {}
    for path in paths:
        probes = [execute('pgo',path,1)['seconds'] for _ in range(3)]
        reps = min(POLICY['max_reps'], max(2,math.ceil(POLICY['target_seconds']/statistics.median(probes))))
        records = []
        for i in range(POLICY['rounds']):
            order = list(VARIANTS)
            random.Random(seed+977*i).shuffle(order)
            outputs = {v:execute(v,path,reps) for v in order}
            if len({r['output_hash'] for r in outputs.values()}) != 1:
                raise RuntimeError('Output mismatch: '+path.stem)
            records.append({'round':i,'order':order,'outputs':outputs})
        results[path.stem] = {'reps':reps,'records':records,
            'comparisons':{v:{b:stats([r['outputs'][v]['seconds']/r['outputs'][b]['seconds'] for r in records])
                              for b in ('original','pgo')} for v in ('pgo','old','tail')}}
        (output/'fixed-results.json').write_text(json.dumps(results,indent=2))
        print(path.stem,json.dumps(results[path.stem]['comparisons']),flush=True)


if __name__ == '__main__':
    main()
