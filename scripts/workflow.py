"""Tiered calibration and content-addressed reuse of independently validated choices."""
import argparse
import array
import hashlib
import json
import math
import os
import pathlib
import platform
import random
import statistics
import struct
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

import calibration as c
from acceptance import evaluate

ROOT = pathlib.Path(__file__).resolve().parents[1]
VARIANTS = ('original', 'pgo', 'old', 'tail')
HOLDOUT = ('bcsstk19', 'bcsstk22', 'bcsstk26', 'bcsstk32', 'bcsstk33')
POLICY = dict(c.POLICY, version='tiered-cache-v13-1',
              excluded_policy='valid CSR outside priority thresholds receives the same calibration gates',
              candidate_policy='dispatch is experimental and excluded from default selection',
              cache_policy='reuse only an intact independently validated result with every fingerprint equal')


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def screen(path):
    """Data validity is mandatory; the former performance filter sets only a tier."""
    path = pathlib.Path(path)
    with path.open('rb') as f:
        header = f.read(32)
        if len(header) != 32:
            raise ValueError('Truncated CSR header')
        magic, rows, cols, nnz = struct.unpack('<4Q', header)
        if (magic != 0x3152434454455354 or not rows or not cols or
                rows > 100000000 or cols > 0xffffffff or nnz > 1000000000 or
                path.stat().st_size != 32 + 8*(rows+1) + 12*nnz):
            raise ValueError('Invalid CSR dimensions or file length')
        pointers = array.array('Q', f.read(8*(rows+1)))
        columns = array.array('I', f.read(4*nnz))
        if sys.byteorder != 'little':
            pointers.byteswap(); columns.byteswap()
        if pointers[0] or pointers[-1] != nnz or any(a > b for a,b in zip(pointers,pointers[1:])):
            raise ValueError('Invalid CSR row pointers')
        if any(col >= cols for col in columns):
            raise ValueError('Out-of-bounds CSR column')
        for values in iter(lambda: f.read(8*65536), b''):
            if any(not math.isfinite(v[0]) for v in struct.iter_unpack('<d', values)):
                raise ValueError('Nonfinite matrix value')
    result = c.structural_screen(path)
    result.update(safe_input=True, tier='priority' if result['eligible'] else 'extended')
    return result


def machine(cpu):
    fields = None
    for block in pathlib.Path('/proc/cpuinfo').read_text().split('\n\n'):
        row = dict((k.strip(),v.strip()) for k,v in
                   (line.split(':',1) for line in block.splitlines() if ':' in line))
        if row.get('processor') == str(cpu):
            fields = {k:row.get(k,'') for k in ('vendor_id','cpu family','model','model name','stepping','microcode','flags')}
            break
    if fields is None or cpu not in os.sched_getaffinity(0):
        raise ValueError('CPU is unavailable')
    result = dict(cpu=cpu, processor=fields, hostname=platform.node(),
                  kernel=platform.release(), architecture=platform.machine(),
                  python=platform.python_version())
    for relative in ('topology/thread_siblings_list','cpufreq/scaling_governor',
                     'cpufreq/scaling_min_freq','cpufreq/scaling_max_freq'):
        path=pathlib.Path('/sys/devices/system/cpu/cpu'+str(cpu))/relative
        result[relative]=path.read_text().strip() if path.exists() else 'unavailable'
    identity=pathlib.Path('/etc/machine-id')
    result['host_id_digest']=c.sha(identity) if identity.exists() else 'unavailable'
    return result


def identity(root, cpu):
    return dict(schema='csr-calibration-key-v1', machine=machine(cpu), policy=POLICY,
                binaries={v:c.sha(root/'bin'/v) for v in VARIANTS},
                tool=c.sha(root/'llvm-bolt'),
                profiles={f:c.sha(root/'profiles'/f) for f in ('selected.json','branch.fdata')},
                implementation={f:c.sha(pathlib.Path(__file__).parent/f)
                                for f in ('workflow.py','calibration.py','acceptance.py')})


def decide(stages, scope):
    chosen=c.choose(stages, True)
    chosen.update(v12_policy=c.choose(stages,scope['eligible'])['new_policy'],
                  tier=scope['tier'],selection_reason='two_batches_same_gates_'+scope['tier'])
    return chosen


def validate_report(report):
    frozen=decide(report['stages'],report['scope'])
    if report['frozen'] != frozen:
        raise ValueError('Frozen selection inconsistent with calibration')
    evaluation=evaluate({'matrix':report['stages']},{'matrix':frozen})['matrix']
    if evaluation != report['evaluation'] or evaluation['needs_review']:
        raise ValueError('Selection has not passed independent validation')
    return evaluation


def read_cache(path, fingerprint):
    try:
        cached=json.loads(path.read_text())
        if cached['identity'] != fingerprint or cached['key'] != digest(fingerprint):
            raise ValueError('fingerprint changed')
        if cached['report_digest'] != digest(cached['report']):
            raise ValueError('cache payload changed')
        validate_report(cached['report'])
        return cached['report'],None
    except (OSError,ValueError,KeyError,TypeError) as error:
        return None,str(error)


def write_cache(path, fingerprint, report):
    validate_report(report)
    payload=dict(schema='csr-calibration-cache-v1',key=digest(fingerprint),identity=fingerprint,
                 report=report,report_digest=digest(report))
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as stream:
        json.dump(payload,stream,indent=2,allow_nan=False)
        stream.flush();os.fsync(stream.fileno());tmp=stream.name
    os.replace(tmp,path)


def sample(root, matrix, cpu, seed):
    def execute(variant,reps):
        raw=subprocess.check_output(['taskset','-c',str(cpu),str(root/'bin'/variant),str(matrix),str(reps),str(seed)],text=True)
        output=json.loads(raw)
        if not math.isfinite(output['seconds']) or output['seconds']<=0:
            raise ValueError('Invalid execution time')
        return output
    probe=statistics.median(execute('pgo',1)['seconds'] for _ in range(3))
    reps=min(POLICY['max_reps'],max(2,math.ceil(POLICY['target_seconds']/probe)))
    records=[];start=time.perf_counter()
    for i in range(POLICY['rounds']):
        order=list(VARIANTS);random.Random(seed+977*i).shuffle(order)
        outputs={v:execute(v,reps) for v in order}
        if len({row['output_hash'] for row in outputs.values()})!=1:
            raise RuntimeError('Calculation output mismatch: '+matrix.name)
        records.append(dict(round=i,order=order,outputs=outputs))
    paired={v:{b:c.stats([r['outputs'][v]['seconds']/r['outputs'][b]['seconds'] for r in records])
               for b in ('original','pgo','old')} for v in ('pgo','old','tail')}
    paired.update(records=records,reps=reps,wall_seconds=time.perf_counter()-start)
    return paired


def calibrate(root, paths, output, cache, cpu, force=False):
    started=time.perf_counter();output.mkdir(parents=True,exist_ok=False)
    base=identity(root,cpu);(output/'protocol.json').write_text(json.dumps(base,indent=2))
    (output/'environment.txt').write_text(subprocess.check_output(['lscpu'],text=True)+'\n'+subprocess.check_output(['uptime'],text=True))
    reports={};misses=[];lookups={};fingerprints={}
    for matrix in paths:
        begin=time.perf_counter();scope=screen(matrix)
        fingerprint=dict(base,matrix_sha256=scope['sha256']);fingerprints[matrix.stem]=fingerprint
        entry=cache/(digest(fingerprint)+'.json')
        report,error=read_cache(entry,fingerprint) if not force else (None,'forced recalibration')
        if report is None:
            misses.append(matrix);report=dict(scope=scope,stages={});hit=False
        else:
            hit=True
        reports[matrix.stem]=report
        lookups[matrix.stem]=dict(hit=hit,seconds=time.perf_counter()-begin,reason=error,key=digest(fingerprint))
    # Priority workloads run first; each tier receives the same registered budget.
    misses.sort(key=lambda p:(reports[p.stem]['scope']['tier']!='priority',p.stem))
    for stage,seed in POLICY['stage_seeds'].items():
        for matrix in misses:
            report=reports[matrix.stem];report['stages'][stage]=sample(root,matrix,cpu,seed)
            if stage=='b':report['frozen']=decide(report['stages'],report['scope'])
            if stage=='validation':
                report['evaluation']=evaluate({'matrix':report['stages']},{'matrix':report['frozen']})['matrix']
                report['validated_utc']=datetime.now(timezone.utc).isoformat()
                if not report['evaluation']['needs_review']:
                    fingerprint=fingerprints[matrix.stem]
                    write_cache(cache/(digest(fingerprint)+'.json'),fingerprint,report)
            (output/(matrix.stem+'.json')).write_text(json.dumps(report,indent=2))
            print(stage,matrix.stem,report['scope']['tier'],flush=True)
        if stage=='b':
            (output/'frozen-decisions.json').write_text(json.dumps({n:r['frozen'] for n,r in reports.items()},indent=2))
    for n,report in reports.items():(output/(n+'.json')).write_text(json.dumps(report,indent=2))
    decisions={n:r['evaluation'] for n,r in reports.items()}
    summary=dict(schema='csr-tiered-spmv-results-v1',status='needs_review' if any(d['needs_review'] for d in decisions.values()) else 'validated',
                 decisions=decisions,cache=lookups,wall_seconds=time.perf_counter()-started,
                 added=[n for n,d in decisions.items() if d['v12_policy']=='pgo' and d['new_policy']!='pgo' and not d['needs_review']],
                 selection_frozen_before_validation=True)
    (output/'summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k not in ('cache','decisions')},indent=2),flush=True)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=pathlib.Path,default=ROOT)
    parser.add_argument('--out',type=pathlib.Path,required=True)
    parser.add_argument('--cache',type=pathlib.Path,required=True)
    parser.add_argument('--cpu',type=int,default=2)
    parser.add_argument('--cohort',choices=('all','regression','holdout'),default='all')
    parser.add_argument('--force',action='store_true')
    args=parser.parse_args();root=args.root.resolve()
    paths=sorted((root/'data').glob('*.csr'))
    paths=[p for p in paths if args.cohort=='all' or (p.stem in HOLDOUT)==(args.cohort=='holdout')]
    if not paths:parser.error('No matrices')
    summary=calibrate(root,paths,args.out.resolve(),args.cache.resolve(),args.cpu,args.force)
    return int(summary['status']!='validated')


if __name__=='__main__':raise SystemExit(main())
