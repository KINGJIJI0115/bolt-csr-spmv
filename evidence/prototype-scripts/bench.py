"""Frozen small pilot: original, ordinary BOLT, grouped, and peeled tail."""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import pathlib
import random
import statistics
import struct
import subprocess
import time
from datetime import datetime, timezone

ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--bin',required=True);ap.add_argument('--data',required=True)
ap.add_argument('--out',required=True);ap.add_argument('--acceptance',required=True)
ap.add_argument('--cpu',type=int,default=2)
a=ap.parse_args()
B=pathlib.Path(a.bin);D=pathlib.Path(a.data);O=pathlib.Path(a.out)
O.mkdir(parents=True,exist_ok=False)
assert a.cpu in os.sched_getaffinity(0)
spec=importlib.util.spec_from_file_location('acceptance',a.acceptance)
acceptance=importlib.util.module_from_spec(spec);spec.loader.exec_module(acceptance)
names=['bcsstk13','bcsstk14','bcsstk17','s1rmt3m1','s2rmt3m1','s3rmt3m1']
variants={'original':'original','pgo':'pgo','old':'grouped','tail':'tail'}
protocol={'created_utc':datetime.now(timezone.utc).isoformat(),
 'stage_seeds':{'a':86028121,'b':104395301,'validation':122949829},
 'matrices':names,'selection_rationale':'Three established structural matrices and three established triangular-mesh matrices; old development set only, not the four frozen independent holdouts.',
 'rounds':12,'target_seconds':.15,'max_reps':30000,'cpu':a.cpu,
 'baseline_gate':[2.,1.],'incremental_gate':[1.,.5],
 'validation':'Frozen choices; every selected optimization CI lower > 0; tail also vs frozen baseline.',
 'variants':variants,'v11_equals_pgo':'Executable sections independently checked before timing.',
 'binary_sha256':{k:hashlib.sha256((B/v).read_bytes()).hexdigest() for k,v in variants.items()},
 'data_sha256':{n:hashlib.sha256((D/(n+'.csr')).read_bytes()).hexdigest() for n in names}}
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
(O/'environment.txt').write_text(subprocess.check_output(['lscpu'],text=True)+'\n'+subprocess.check_output(['uptime'],text=True))
scope=[]
for n in names:
    with (D/(n+'.csr')).open('rb') as f:
        magic,rows,cols,nnz=struct.unpack('<4Q',f.read(32))
        ptr=struct.unpack('<'+str(rows+1)+'Q',f.read(8*(rows+1)))
    lengths=sorted(ptr[i+1]-ptr[i] for i in range(rows))
    def q(p):
        x=(rows-1)*p;i=int(x)
        return lengths[i]+(lengths[min(i+1,rows-1)]-lengths[i])*(x-i)
    med=q(.5);p99=q(.99);frac=sum(x>16 for x in lengths)/rows
    eligible=24<=med<=64 and p99<=128 and frac>=.8 and cols*8<=262144
    assert eligible,n
    scope.append({'matrix':n,'median':med,'p99':p99,'long_fraction':frac,'vector_bytes':cols*8,'eligible':eligible})
(O/'structural-screen.json').write_text(json.dumps(scope,indent=2))

def execute(v,n,reps,seed):
    result=json.loads(subprocess.check_output(['taskset','-c',str(a.cpu),str(B/variants[v]),str(D/(n+'.csr')),str(reps),str(seed)],text=True))
    assert math.isfinite(result['seconds']) and result['seconds']>0
    return result

def stats(ratios):
    logs=list(map(math.log,ratios));rng=random.Random(8128)
    boot=sorted(100*(1-math.exp(statistics.mean(rng.choices(logs,k=len(logs))))) for _ in range(4000))
    return {'gain_pct':100*(1-math.exp(statistics.mean(logs))),'ci95':[boot[100],boot[3900]]}

results={};frozen={}
for stage,seed in protocol['stage_seeds'].items():
    for n in names:
        start=time.perf_counter()
        probes=[execute('pgo',n,1,seed)['seconds'] for _ in range(3)]
        reps=min(protocol['max_reps'],max(2,math.ceil(protocol['target_seconds']/statistics.median(probes))))
        records=[]
        for i in range(protocol['rounds']):
            order=list(variants);random.Random(seed+977*i).shuffle(order)
            output={v:execute(v,n,reps,seed) for v in order}
            assert len({x['output_hash'] for x in output.values()})==1
            records.append({'round':i,'order':order,'outputs':output})
        pair={v:{base:stats([r['outputs'][v]['seconds']/r['outputs'][base]['seconds'] for r in records])
                 for base in ('original','pgo','old')} for v in ('pgo','old','tail')}
        pair.update(records=records,reps=reps,wall_seconds=time.perf_counter()-start)
        results.setdefault(n,{})[stage]=pair
        if stage=='b':
            def passes(v,base,gain,lower):
                return all(results[n][s][v][base]['gain_pct']>=gain and results[n][s][v][base]['ci95'][0]>lower for s in ('a','b'))
            baseline='old' if passes('old','pgo',2,1) else 'pgo'
            chosen='tail' if passes('tail','pgo',2,1) and passes('tail',baseline,1,.5) else baseline
            frozen[n]={'baseline_policy':baseline,'new_policy':chosen}
        (O/'results.json').write_text(json.dumps(results,indent=2))
        print(stage,n,'grouped vs pgo',round(pair['old']['pgo']['gain_pct'],3),'tail vs pgo',round(pair['tail']['pgo']['gain_pct'],3),flush=True)
    if stage=='b':(O/'frozen-decisions.json').write_text(json.dumps(frozen,indent=2))
evaluated=acceptance.evaluate(results,frozen)
summary=acceptance.status(evaluated)
(O/'evaluation.json').write_text(json.dumps(evaluated,indent=2))
(O/'status.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary),flush=True)
raise SystemExit(1 if summary['needs_review'] else 0)
