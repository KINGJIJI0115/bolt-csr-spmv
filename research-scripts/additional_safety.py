from common import *
import shutil
RT='/home/jiji/runtime-div-pilot/standalone-20261105/build/bolt_rt-bins/lib/libbolt_rt_instr.a'
report={}
for name in ('guard','fp'):
    src=P/'tail-peel-20261127/v1.1.0-rc1/tests'/name;out=R/('fma-'+name);out.mkdir(exist_ok=False)
    shutil.copy2(src/'original',out/'original')
    run([TOOL,out/'original','-o',out/'instrumented','--instrument','--instrumentation-file='+str(out/'branch.fdata'),'--runtime-instrumentation-lib='+RT],out/'instrument.log')
    run([out/'instrumented'],out/'instrument-run.log')
    run(['python3',M/'scripts/collect.py','--tool',TOOL,'--input',out/'original','--out',out/'trip','--single-threaded','--'],out/'collect.log')
    profile=json.loads((out/'trip/trip-profile.json').read_text())
    for row in profile['loops']:row['selected']=row['counts']['entries']>0
    (out/'selected.json').write_text(json.dumps(profile,indent=2))
    outputs=[run([out/'original'],out/'original-run.log')]
    for variant,flags in [('pgo',[]),('old',[]),('tail',['--grouped-fma-peel-tail']),('dispatch',['--grouped-tail-dispatch'])]:
        command=[TOOL,out/'original','-o',out/variant,'--data='+str(out/'branch.fdata'),*LAYOUT]
        if variant!='pgo':command+=['--indirect-prefetch-mode=selected','--indirect-prefetch-profile='+str(out/'selected.json')]
        run(command+flags,out/(variant+'.log'));outputs.append(run([out/variant],out/(variant+'-run.log')))
    assert len(set(outputs))==1,name
    report['fma-'+name]=json.loads(outputs[0])
out=R/'O3'
run([TOOL,out/'original','-o',out/'dispatch-both-flags','--data='+str(out/'branch.fdata'),*LAYOUT,
     '--indirect-prefetch-mode=selected','--grouped-scalar-mul-add','--indirect-prefetch-profile='+str(out/'selected.json'),
     '--grouped-fma-peel-tail','--grouped-tail-dispatch'],out/'dispatch-both-flags.log')
assert sections(out/'dispatch-both-flags')==sections(out/'dispatch')
report['both_tail_flags_equal_dispatch']=True
for form in ('noinline','default-inline'):
    out=R/'solver'/form
    for v in ('pgo','old','tail'):
        command=[V/'frozen/llvm-bolt',out/'original','-o',out/('v12-'+v),'--data='+str(out/'branch.fdata'),*LAYOUT]
        if v!='pgo':command+=['--indirect-prefetch-mode=selected','--grouped-scalar-mul-add','--indirect-prefetch-profile='+str(out/'selected.json')]
        if v=='tail':command+=['--grouped-fma-peel-tail']
        run(command,out/('v12-'+v+'.log'))
        assert sections(out/('v12-'+v))==sections(out/v),(form,v)
    profile=json.loads((out/'selected.json').read_text())
    report[form]={'matches':[{'function':r['function'],'offset':r['offset'],'entries':r['counts']['entries'],'selected':r['selected']} for r in profile['loops']],
                  'v12_tool_sections_equal':True}
    if form=='default-inline':
        assert not any(r['selected'] for r in profile['loops'])
        assert sections(out/'pgo')==sections(out/'old')==sections(out/'tail')
(E/'evidence/additional-safety.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2))
