from common import *
import shutil

# Keep the kernel's ordinary compiler options; only the out-of-timing reference
# has an explicit intermediate rounding and fenv-aware compilation.
source=(F/'driver.c').read_text().replace('s=fma(a[j],x[ci[j]],s);','{volatile double product=a[j]*x[ci[j]];s=s+product;}')
(E/'src/driver.c').write_text(source)
collector=(F/'collect.py').read_text().replace("'--indirect-prefetch-mode=trip-train'","'--indirect-prefetch-mode=trip-train','--grouped-scalar-mul-add'")
(E/'scripts/collect.py').write_text(collector)
report={'vectors':{},'safety':{},'profile_counts':{},'v11_sections_equal_pgo':True}
for level in ('O2','O3'):
    case=R/level
    original=compile_program(case,E/'src/driver.c','-'+level)
    profile=train_and_rewrite(case,[D/'bcsstk17.csr','3','73013'])
    # Independently check all aggregate counters and all four long-row tails.
    with (D/'bcsstk17.csr').open('rb') as stream:
        _,rows,cols,nnz=struct.unpack('<4Q',stream.read(32))
        ptr=struct.unpack('<'+str(rows+1)+'Q',stream.read((rows+1)*8))
    lengths=[ptr[i+1]-ptr[i] for i in range(rows)];times=4
    counts=next(x['counts'] for x in profile['loops'] if x['selected'])
    grouped=sum(((x-1)//4)*4 for x in lengths if x>16)*times
    expected={'entries':sum(x>0 for x in lengths)*times,'iterations':nnz*times,
              'eligible_entries':sum(x>16 for x in lengths)*times,
              'prefetch_iterations':grouped,'plain_iterations':nnz*times-grouped}
    expected.update({'long_tail_'+str(k):sum(x>16 and (x-1)%4+1==k for x in lengths)*times for k in range(1,5)})
    assert all(counts[k]==v for k,v in expected.items())
    report['profile_counts'][level]=expected
    checks=[]
    for matrix in sorted(D.glob('*.csr')):
        hashes=[]
        for variant in ('original','pgo','v11','grouped','tail'):
            vector=case/(variant+'.vector')
            run([case/variant,matrix,'1','61331',vector],case/(matrix.stem+'-'+variant+'.log'))
            hashes.append(sha(vector))
        assert len(set(hashes))==1,(level,matrix.stem)
        checks.append({'matrix':matrix.stem,'all_five_equal':True,'sha256':hashes[0]})
    report['vectors'][level]=checks
    print(level,'all 19 vectors and independent trip counters passed',flush=True)
for name in ('guard','fp'):
    source=(F.parent/'tests'/name/(name+'_guard.c' if name=='fp' else 'guard.c')).read_text()
    source=source.replace('s=fma(a[j],x[ci[j]],s);','{volatile double product=a[j]*x[ci[j]];s=s+product;}')
    source=source.replace('s=fma(a[j],vals[ids[j]],s);','{volatile double product=a[j]*vals[ids[j]];s=s+product;}')
    source=source.replace('ref=fma(a[j],x[ci[j]],ref);','{volatile double product=a[j]*x[ci[j]];ref=ref+product;}')
    (E/'src'/(name+'.c')).write_text(source)
    case=R/name
    compile_program(case,E/'src'/(name+'.c'))
    expected=json.loads(run([case/'original'],case/'original-run.log'))
    train_and_rewrite(case)
    for variant in ('pgo','grouped','tail'):
        actual=json.loads(run([case/variant],case/(variant+'-run.log')))
        assert expected==actual,(name,variant)
    report['safety'][name]=expected
    print(name,'safety passed',flush=True)

# Refactoring must preserve the already delivered FMA instructions and layout.
checks={}
for label,flags in [('pgo',[]),('old',['--indirect-prefetch-mode=selected','--indirect-prefetch-profile='+str(F/'selected.json')]),
                    ('tail',['--indirect-prefetch-mode=selected','--indirect-prefetch-profile='+str(F/'selected.json'),'--grouped-fma-peel-tail'])]:
    output=R/('fma-'+label)
    run([TOOL,F/'o3','-o',output,'--data='+str(F/'branch.fdata'),*LAYOUT,*flags],E/'evidence'/('fma-'+label+'.log'))
    checks[label]=sections(output)==sections(F/label)
    assert checks[label],label
report['frozen_fma_sections_unchanged']=checks
report['tool_sha256']=sha(TOOL)
(E/'evidence/correctness.json').write_text(json.dumps(report,indent=2))
print('All correctness checks passed; frozen FMA executable sections unchanged',flush=True)
