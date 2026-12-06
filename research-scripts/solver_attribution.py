"""Descriptive diagnostic runs after choices are frozen; no selection is modified."""
import argparse,json,pathlib,statistics,time
from end_to_end import invoke

ap=argparse.ArgumentParser();ap.add_argument('--root',type=pathlib.Path,required=True)
ap.add_argument('--experiment',type=pathlib.Path,required=True);ap.add_argument('--out',type=pathlib.Path,required=True)
ap.add_argument('--cpu',type=int,default=2);ap.add_argument('--after',type=pathlib.Path);a=ap.parse_args()
start=time.monotonic()
while not (a.experiment/'summary.json').exists() or (a.after and not a.after.exists()):
    if time.monotonic()-start>7200:raise RuntimeError('Solver experiment did not finish')
    time.sleep(5)
summary=json.loads((a.experiment/'summary.json').read_text());results=json.loads((a.experiment/'results.json').read_text())
a.out.mkdir(parents=True,exist_ok=False);report={}
for key,d in summary['decisions'].items():
    name,rhs=key.split('-rhs');rhs=int(rhs);chosen=d['new_policy']
    candidates=('pgo',chosen) if chosen!='pgo' else ('pgo',)
    runs={v:[invoke(a.root,name,v,rhs,61331,a.cpu,diagnostic=True) for _ in range(3)] for v in candidates}
    base=runs['pgo'];records=results[key]['validation']['records']
    fraction=statistics.median(r['spmv_seconds_diagnostic']/r['solve_seconds'] for r in base)
    primary_solve_fraction=statistics.median(r['outputs']['pgo']['solve_seconds']/r['outputs']['pgo']['process_wall_seconds'] for r in records)
    spmv_gain=1-statistics.median(r['spmv_seconds_diagnostic'] for r in runs[chosen])/statistics.median(r['spmv_seconds_diagnostic'] for r in base)
    report[key]=dict(diagnostic_records=runs,spmv_fraction_of_solve=fraction,estimated_spmv_fraction_of_process=fraction*primary_solve_fraction,
                     diagnostic_spmv_gain_pct=100*spmv_gain,amdahl_estimate_process_gain_pct=100*fraction*primary_solve_fraction*spmv_gain,
                     infinite_spmv_speedup_process_gain_ceiling_pct=100*fraction*primary_solve_fraction,
                     measured_process_gain_pct=d['validation_vs_pgo']['gain_pct'],needs_review=d['needs_review'])
    (a.out/'results.json').write_text(json.dumps(report,indent=2))
    print(key,'done',flush=True)
