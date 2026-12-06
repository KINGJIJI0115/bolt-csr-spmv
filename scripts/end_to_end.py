"""Separate, pre-registered PCG process-wall experiment; never mix with SpMV timing."""
import argparse
import json
import pathlib
import random
import statistics
import subprocess
import time
import calibration as c
import workflow as w

NAMES=('bcsstk14','bcsstk15','bcsstk28','bcsstk34','bcsstk19','bcsstk22','bcsstk26')
RHS=(1,4)
VARIANTS=('original','pgo','old','tail')
SIGNATURE=('rhs','converged','iterations','relative_true_residual','solution_hash','trace_hash','residual_hash')


def invoke(root,name,v,rhs,seed,cpu,form='noinline',prefix=None,diagnostic=False,mode='pcg'):
    command=['taskset','-c',str(cpu),str(root/'solver'/form/v),str(root/'data'/(name+'.csr')),str(rhs),str(seed),mode]
    if prefix is not None or diagnostic:command.append(str(prefix) if prefix is not None else '-')
    if diagnostic:command.append('diagnostic')
    start=time.perf_counter();raw=subprocess.check_output(command,text=True);wall=time.perf_counter()-start
    result=json.loads(raw);result['process_wall_seconds']=wall
    return result


def correct(root,out,cpu):
    reports={}
    for form in ('noinline','default-inline'):
        reports[form]={}
        for name in NAMES:
            signatures=[];vectors=[];traces=[];rows=[]
            for v in VARIANTS:
                prefix=out/(form+'-'+name+'-'+v)
                row=invoke(root,name,v,1,61331,cpu,form,prefix)
                signatures.append({k:row[k] for k in SIGNATURE});rows.append(row)
                vectors.append(c.sha(str(prefix)+'.solution.f64'))
                traces.append(c.sha(str(prefix)+'.trace.bin'))
            if any(s!=signatures[0] for s in signatures) or len(set(vectors))!=1 or len(set(traces))!=1:
                raise RuntimeError('Solver trajectory mismatch: '+form+'/'+name)
            reports[form][name]=dict(signature=signatures[0],solution_sha256=vectors[0],trace_sha256=traces[0],all_four_equal=True)
            print('correctness',form,name,'iterations',rows[0]['iterations'],'converged',rows[0]['converged'],flush=True)
    # CG itself also has an exact trajectory check; PCG is the registered performance workload.
    reports['cg']={}
    for name in ('bcsstk14','bcsstk22'):
        rows=[invoke(root,name,v,1,61331,cpu,mode='cg') for v in VARIANTS]
        if any(any(r[k]!=rows[0][k] for k in SIGNATURE) for r in rows):raise RuntimeError('CG trajectory mismatch')
        reports['cg'][name]={k:rows[0][k] for k in SIGNATURE}
    (out/'correctness.json').write_text(json.dumps(reports,indent=2))
    return reports


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=pathlib.Path,required=True);ap.add_argument('--out',type=pathlib.Path,required=True)
    ap.add_argument('--cpu',type=int,default=2);ap.add_argument('--after',type=pathlib.Path)
    a=ap.parse_args()
    if a.after:
        start=time.monotonic()
        while not a.after.exists():
            if time.monotonic()-start>7200:raise RuntimeError('Prior SpMV experiment did not finish')
            time.sleep(5)
    a.out.mkdir(parents=True,exist_ok=False);started=time.perf_counter()
    protocol=dict(schema='csr-pcg-process-wall-v1',names=NAMES,rhs=RHS,rounds=12,seeds=c.POLICY['stage_seeds'],
                  primary_metric='subprocess wall time: launch, CSR file reading, setup, RHS generation, PCG, true residual check and output',
                  secondary_metric='solve_seconds: RHS generation and PCG, excluding input read/setup',
                  tolerance=1e-10,maxiter='min(50000,max(1000,20*n))',
                  policy='same 2/1 and 1/.5 calibration gates, third lower CI>0; no re-selection',
                  spmv_fraction='separate diagnostic runs; timing probes disabled in primary runs',
                  matrix_sources={n:'https://sparse.tamu.edu/'+('Boeing/' if n=='bcsstk34' else 'HB/')+n for n in NAMES},
                  cpu=w.machine(a.cpu),data={n:c.sha(a.root/'data'/(n+'.csr')) for n in NAMES},
                  binaries={form:{v:c.sha(a.root/'solver'/form/v) for v in VARIANTS} for form in ('noinline','default-inline')})
    (a.out/'protocol.json').write_text(json.dumps(protocol,indent=2))
    correctness=correct(a.root,a.out,a.cpu)
    failures=[n for n,r in correctness['noinline'].items() if r['signature']['converged']!=1]
    results={};frozen={};diagnostics={}
    for name in NAMES:
        diagnostics[name]=[invoke(a.root,name,'pgo',1,61331,a.cpu,diagnostic=True) for _ in range(3)]
    (a.out/'spmv-share-diagnostic.json').write_text(json.dumps(diagnostics,indent=2))
    for stage,seed in c.POLICY['stage_seeds'].items():
        for name in NAMES:
            if name in failures:continue
            for rhs in RHS:
                key=name+'-rhs'+str(rhs);records=[];start=time.perf_counter()
                for i in range(12):
                    order=list(VARIANTS);random.Random(seed+977*i).shuffle(order)
                    outputs={v:invoke(a.root,name,v,rhs,seed,a.cpu) for v in order}
                    reference=outputs['original']
                    if any(any(r[k]!=reference[k] for k in SIGNATURE) for r in outputs.values()):raise RuntimeError('PCG output mismatch: '+key)
                    if reference['converged']!=rhs:raise RuntimeError('PCG convergence failed in timing stage: '+key)
                    records.append(dict(round=i,order=order,outputs=outputs))
                paired={v:{b:c.stats([r['outputs'][v]['process_wall_seconds']/r['outputs'][b]['process_wall_seconds'] for r in records]) for b in ('original','pgo','old')}
                        for v in ('pgo','old','tail')}
                paired.update(records=records,wall_seconds=time.perf_counter()-start)
                results.setdefault(key,{})[stage]=paired
                if stage=='b':frozen[key]=w.decide(results[key],w.screen(a.root/'data'/(name+'.csr')))
                (a.out/'results.json').write_text(json.dumps(results,indent=2))
                print(stage,key,'group/pgo',round(paired['old']['pgo']['gain_pct'],2),'tail/pgo',round(paired['tail']['pgo']['gain_pct'],2),flush=True)
        if stage=='b':(a.out/'frozen-decisions.json').write_text(json.dumps(frozen,indent=2))
    evaluated=w.evaluate(results,frozen)
    summary=dict(schema='csr-pcg-process-wall-v1',decisions=evaluated,convergence_failures=failures,
                 status='needs_review' if failures or any(d['needs_review'] for d in evaluated.values()) else 'validated',
                 wall_seconds=time.perf_counter()-started)
    (a.out/'summary.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2),flush=True)
    return int(summary['status']!='validated')
if __name__=='__main__':raise SystemExit(main())
