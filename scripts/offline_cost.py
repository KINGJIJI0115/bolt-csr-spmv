"""Measure actual training/rewrite time and cache reuse, separately from workload timing."""
import argparse,json,pathlib,subprocess,time,shutil
import workflow as w

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,required=True)
    p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--cache',type=pathlib.Path,required=True)
    p.add_argument('--after',type=pathlib.Path);p.add_argument('--cpu',type=int,default=2)
    a=p.parse_args()
    if a.after:
        start=time.monotonic()
        while not a.after.exists():
            if time.monotonic()-start>7200:raise RuntimeError('Prior experiment did not finish')
            time.sleep(5)
    a.out.mkdir(parents=True,exist_ok=False);root=a.root.resolve()
    warm=w.calibrate(root,sorted((root/'data').glob('*.csr')),a.out/'cache-hit',a.cache,a.cpu)
    if not all(item['hit'] for item in warm['cache'].values()):raise RuntimeError('Expected 28 cache hits')
    tool=root/'llvm-bolt';case=a.out/'training';case.mkdir()
    source=root/'solver/noinline/original';matrix=root/'data/bcsstk14.csr';cost={}
    def run(name,cmd):
        start=time.perf_counter()
        with (case/(name+'.log')).open('w') as log:subprocess.run(list(map(str,cmd)),stdout=log,stderr=subprocess.STDOUT,check=True)
        cost[name]=time.perf_counter()-start
    run('branch_instrument',[tool,source,'-o',case/'instrumented','--instrument','--instrumentation-file='+str(case/'branch.fdata'),'--runtime-instrumentation-lib='+str(root/'lib/libbolt_rt_instr.a')])
    run('branch_training',['taskset','-c',str(a.cpu),case/'instrumented',matrix,'1','61331','pcg'])
    run('trip_collection',['taskset','-c',str(a.cpu),'python3',root/'scripts/collect.py','--tool',tool,'--input',source,'--out',case/'trip','--single-threaded','--',matrix,'1','61331','pcg'])
    profile=json.loads((case/'trip/trip-profile.json').read_text())
    assert [r['function'] for r in profile['loops']]==['spmv']
    for r in profile['loops']:r.update(selected=True,arithmetic='mul-add-separate')
    (case/'selected.json').write_text(json.dumps(profile,indent=2))
    for variant,flag in [('old',[]),('tail',['--grouped-fma-peel-tail'])]:
        run('rewrite_'+variant,[tool,source,'-o',case/variant,'--data='+str(case/'branch.fdata'),'--reorder-blocks=ext-tsp','--reorder-functions=hfsort','--split-functions','--indirect-prefetch-mode=selected','--grouped-scalar-mul-add','--indirect-prefetch-profile='+str(case/'selected.json'),*flag])
    summary=dict(schema='csr-offline-cost-v1',training_matrix='bcsstk14',cost_seconds=cost,
                 training_and_rewrite_seconds=sum(cost.values()),cache_hit_full_cohort_seconds=warm['wall_seconds'],cache_hits=sum(r['hit'] for r in warm['cache'].values()))
    (a.out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2),flush=True)
if __name__=='__main__':main()
