from common import *

programs={
 'integer_hash': '#include <stdio.h>\nint main(void){unsigned long x=17;for(int i=0;i<10000;i++)x=(x^(x>>7))*6364136223846793005UL+1;printf("%lu\\n",x);}',
 'dense_polynomial':'#include <stdio.h>\nint main(void){double x[128],s=0;for(int i=0;i<128;i++)x[i]=i/129.;for(int k=0;k<500;k++)for(int i=0;i<128;i++)s+=x[i]*x[i]+x[i];printf("%.17g\\n",s);}',
 'sort_records':'#include <stdlib.h>\n#include <stdio.h>\nstatic int cmp(const void*a,const void*b){int x=*(const int*)a,y=*(const int*)b;return (x>y)-(x<y);}\nint main(void){int a[1024];for(int i=0;i<1024;i++)a[i]=(i*7919)%1009;qsort(a,1024,sizeof(int),cmp);printf("%d %d\\n",a[0],a[1023]);}'}
checks=[]
for name,source in programs.items():
    directory=R/'non-target'/name;directory.mkdir(parents=True,exist_ok=False)
    path=directory/'source.c';path.write_text(source)
    run(['gcc','-O3','-g','-fno-pie','-no-pie','-Wl,--emit-relocs',path,'-o',directory/'original'],directory/'compile.log')
    branch=directory/'branch.fdata'
    run([TOOL,directory/'original','-o',directory/'instrumented','--instrument','--instrumentation-file='+str(branch),'--runtime-instrumentation-lib='+RT],directory/'instrument.log')
    run([directory/'instrumented'],directory/'instrument-run.log')
    train=run([TOOL,directory/'original','-o',directory/'trained','--indirect-prefetch-mode=trip-train','--grouped-scalar-mul-add','--runtime-lib-init-hook=init'],directory/'train.log')
    assert 'TRIP-TRAIN ' not in train
    profile={'schema':'bolt-group-u4-d0-m16-h2-v1','distance':0,'unroll':4,'source_sha256':sha(directory/'original'),'loops':[]}
    (directory/'empty.json').write_text(json.dumps(profile))
    for variant,flags in [('pgo',[]),('enabled',['--indirect-prefetch-mode=selected','--grouped-scalar-mul-add','--grouped-fma-peel-tail','--indirect-prefetch-profile='+str(directory/'empty.json')])]:
        run([TOOL,directory/'original','-o',directory/variant,'--data='+str(branch),*LAYOUT,*flags],directory/(variant+'-rewrite.log'))
    assert sections(directory/'pgo')==sections(directory/'enabled')
    outputs=[subprocess.check_output([str(directory/v)]) for v in ('original','pgo','enabled')]
    assert len(set(outputs))==1
    checks.append({'program':name,'no_target_loops':True,'executable_sections_identical':True,'outputs_identical':True,'timed_separately':False})
(E/'evidence/non-target-tests.json').write_text(json.dumps(checks,indent=2))
print('3/3 non-target programs: identical executable sections and output',flush=True)
