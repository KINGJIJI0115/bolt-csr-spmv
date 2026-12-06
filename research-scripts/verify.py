from common import *
import shutil
report={'legacy_sections_unchanged':{},'vectors':{},'safety':{}}
for name in ('O2','O3','guard','fp','rounding-sentinel'):
    base=M/'artifacts'/name;out=R/name;out.mkdir(exist_ok=False)
    for file in ('original','branch.fdata','selected.json'):
        shutil.copy2(base/file,out/file)
    for variant,flags in [('pgo',[]),('grouped',[]),('tail',['--grouped-fma-peel-tail']),('dispatch',['--grouped-tail-dispatch'])]:
        command=[TOOL,out/'original','-o',out/variant,'--data='+str(out/'branch.fdata'),*LAYOUT]
        if variant!='pgo':command+=['--indirect-prefetch-mode=selected','--grouped-scalar-mul-add','--indirect-prefetch-profile='+str(out/'selected.json')]
        command+=flags
        run(command,out/(variant+'-rewrite.log'))
        if variant!='dispatch':
            assert sections(out/variant)==sections(base/variant),(name,variant)
    report['legacy_sections_unchanged'][name]=True
    if name in ('O2','O3'):
        checks=[]
        # The independent data stay unused until final validation.
        for matrix in sorted((V/'data').rglob('*.csr')):
            hashes=[]
            for variant in ('original','pgo','grouped','tail','dispatch'):
                vector=out/'vector.y'
                run([out/variant,matrix,'1','61331',vector],out/(matrix.stem+'-'+variant+'.log'))
                hashes.append(sha(vector))
            assert len(set(hashes))==1,(name,matrix.stem)
            checks.append({'matrix':matrix.stem,'all_five_equal':True,'sha256':hashes[0]})
        report['vectors'][name]=checks
        (out/'dispatch.asm').write_text(subprocess.check_output(['objdump','-d','--disassemble=spmv',str(out/'dispatch')],text=True))
    else:
        outputs=[run([out/v],out/(v+'-run.log')) for v in ('original','pgo','grouped','tail','dispatch')]
        assert len(set(outputs))==1,name
        report['safety'][name]=json.loads(outputs[0])
    print(name,'passed',flush=True)

F=P/'tail-peel-20261127/v1.1.0-rc1/frozen'
out=R/'FMA';out.mkdir()
for variant,flags in [('pgo',[]),('old',[]),('tail',['--grouped-fma-peel-tail']),('dispatch',['--grouped-tail-dispatch'])]:
    command=[TOOL,F/'o3','-o',out/variant,'--data='+str(F/'branch.fdata'),*LAYOUT]
    if variant!='pgo':command+=['--indirect-prefetch-mode=selected','--indirect-prefetch-profile='+str(F/'selected.json')]
    run(command+flags,out/(variant+'-rewrite.log'))
    if variant!='dispatch':assert sections(out/variant)==sections(F/variant),variant
checks=[]
for matrix in sorted((V/'data').rglob('*.csr')):
    hashes=[]
    for variant in ('pgo','old','tail','dispatch'):
        vector=out/'vector.y';run([out/variant,matrix,'1','61331',vector],out/(matrix.stem+'-'+variant+'.log'));hashes.append(sha(vector))
    assert len(set(hashes))==1,matrix.stem
    checks.append({'matrix':matrix.stem,'all_four_equal':True,'sha256':hashes[0]})
report['vectors']['FMA']=checks;report['legacy_sections_unchanged']['FMA']=True
report['tool_sha256']=sha(TOOL)
(E/'evidence/correctness.json').write_text(json.dumps(report,indent=2))
print('All O2/O3/FMA vectors and safety tests passed',flush=True)
