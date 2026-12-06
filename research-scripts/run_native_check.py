from common import *
import os,time,shutil
start=time.monotonic()
while True:
    try:
        if len(json.loads((E/'evidence/attribution-local/results.json').read_text()))==14:break
    except (OSError,ValueError):pass
    if time.monotonic()-start>10800:raise RuntimeError('Timed experiments did not finish')
    time.sleep(5)
build=R/'standard-build';source=R/'standard-source'
shutil.copy2(build/'test/Unit/lit.site.cfg.py',source/'bolt/test/Unit/lit.site.cfg.py')
(build/'unittests').mkdir(exist_ok=True)
env=dict(os.environ,PYTHONPATH=str(R/'test-python'))
with (E/'evidence/standard-check-bolt.log').open('w') as log:
    result=subprocess.run(['ninja','-C',str(build),'-j2','check-bolt'],stdout=log,stderr=subprocess.STDOUT,env=env)
print((E/'evidence/standard-check-bolt.log').read_text()[-3500:],flush=True)
if result.returncode:raise SystemExit(result.returncode)
tool=build/'bin/llvm-bolt';out=R/'standard-rewrite';out.mkdir(exist_ok=False)
equivalent={}
for name in ('O2','O3','guard','fp','rounding-sentinel'):
    case=R/name
    equivalent[name]={}
    for variant,flags in [('pgo',[]),('grouped',[]),('tail',['--grouped-fma-peel-tail']),('dispatch',['--grouped-tail-dispatch'])]:
        dest=out/(name+'-'+variant)
        args=[tool,case/'original','-o',dest,'--data='+str(case/'branch.fdata'),*LAYOUT]
        if variant!='pgo':args+=['--indirect-prefetch-mode=selected','--grouped-scalar-mul-add','--indirect-prefetch-profile='+str(case/'selected.json')]
        run(args+flags,out/(name+'-'+variant+'.log'))
        equivalent[name][variant]=sections(dest)==sections(case/variant)
        assert equivalent[name][variant],(name,variant)
(E/'evidence/standard-build-equivalence.json').write_text(json.dumps({'fresh_build_sha256':sha(tool),'delivery_tool_sha256':sha(TOOL),'executable_sections_equal':equivalent},indent=2))
print('Fresh source build and frozen delivery produce identical executable sections',flush=True)
