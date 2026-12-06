from common import *
import shutil,time
Q=R/'solver';Q.mkdir(exist_ok=False)
matrix=V/'data/regression/bcsstk14.csr'
report={'training_matrix':'bcsstk14','variants':{},'cost_seconds':{}}
RT='/home/jiji/runtime-div-pilot/standalone-20261105/build/bolt_rt-bins/lib/libbolt_rt_instr.a'
for name,flags in [('noinline',[]),('default-inline',['-DSPMV_DEFAULT_INLINE'])]:
    case=Q/name;case.mkdir();begin=time.perf_counter()
    command=['gcc','-O3','-g','-no-pie','-Wl,--emit-relocs',*flags,E/'src/solver.c','-lm','-o',case/'original']
    run(command,case/'compile.log');(case/'compile-command.json').write_text(json.dumps(list(map(str,command)),indent=2))
    run([TOOL,case/'original','-o',case/'instrumented','--instrument','--instrumentation-file='+str(case/'branch.fdata'),'--runtime-instrumentation-lib='+RT],case/'instrument.log')
    run([case/'instrumented',matrix,'1','61331','pcg'],case/'training-run.json')
    report['cost_seconds'][name+'_branch_training']=time.perf_counter()-begin
    begin=time.perf_counter()
    run(['python3',M/'scripts/collect.py','--tool',TOOL,'--input',case/'original','--out',case/'trip','--single-threaded','--',matrix,'1','61331','pcg'],case/'collect.log')
    profile=json.loads((case/'trip/trip-profile.json').read_text())
    report['variants'][name]={'matched_loops':[{k:r[k] for k in ('function','offset')} for r in profile['loops']]}
    # Inspect every match in the inline form before claiming zero false matches.
    if name=='noinline':assert [r['function'] for r in profile['loops']]==['spmv']
    for row in profile['loops']:row.update(selected=row['counts']['entries']>0,arithmetic='mul-add-separate')
    (case/'selected.json').write_text(json.dumps(profile,indent=2))
    report['cost_seconds'][name+'_trip_training']=time.perf_counter()-begin
    for variant,flags in [('pgo',[]),('old',[]),('tail',['--grouped-fma-peel-tail']),('dispatch',['--grouped-tail-dispatch'])]:
        begin=time.perf_counter()
        command=[TOOL,case/'original','-o',case/variant,'--data='+str(case/'branch.fdata'),*LAYOUT]
        if variant!='pgo':command+=['--indirect-prefetch-mode=selected','--grouped-scalar-mul-add','--indirect-prefetch-profile='+str(case/'selected.json')]
        run(command+flags,case/(variant+'-rewrite.log'));report['cost_seconds'][name+'_'+variant+'_rewrite']=time.perf_counter()-begin
        (case/(variant+'.asm')).write_text(subprocess.check_output(['objdump','-d',str(case/variant)],text=True))
        run([case/variant,matrix,'1','61331','pcg'],case/(variant+'-development.json'))
    reference=json.loads(run([case/'original',matrix,'1','61331','pcg'],case/'original-development.json'))
    for variant in ('pgo','old','tail','dispatch'):
        data=json.loads((case/(variant+'-development.json')).read_text())
        assert all(data[k]==reference[k] for k in ('iterations','solution_hash','residual_hash','trace_hash','converged'))
    report['variants'][name]['development_result']=reference
    (E/'evidence/solver-build.json').write_text(json.dumps(report,indent=2))
    print(name,report['variants'][name],flush=True)
