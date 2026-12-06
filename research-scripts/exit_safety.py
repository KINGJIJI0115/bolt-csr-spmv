from common import *
import resource
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
case=R/'exit-safety';case.mkdir()
assembly=r'''.text
.globl probe_entry
.type probe_entry,@function
probe_entry:
.cfi_startproc
sub $8,%rsp
.cfi_adjust_cfa_offset 8
call probe
pushfq
pop %r10
mov %rax,0(%r9)
mov %rcx,8(%r9)
mov %rdx,16(%r9)
and $0x8d5,%r10
mov %r10,24(%r9)
movsd %xmm1,32(%r9)
add $8,%rsp
.cfi_adjust_cfa_offset -8
ret
.cfi_endproc
.size probe_entry,.-probe_entry
.globl probe
.type probe,@function
probe:
.cfi_startproc
mov %r8,%r9
mov %rcx,%r8
mov %rdi,%rcx
mov %rsi,%rdi
mov %rdx,%rsi
xor %eax,%eax
pxor %xmm1,%xmm1
.Lloop:
movl (%rdi,%rax,4),%edx
movsd (%rsi,%rdx,8),%xmm0
mulsd (%r8,%rax,8),%xmm0
addq $1,%rax
addsd %xmm0,%xmm1
cmpq %rax,%rcx
jne .Lloop
ret
.cfi_endproc
.size probe,.-probe
.section .note.GNU-stack,"",@progbits
'''
driver=r'''#include <stdint.h>
#include <stdio.h>
#include <string.h>
struct state {uint64_t j,end,column,flags;double sum;};
extern void probe_entry(uint64_t,const uint32_t*,const double*,const double*,struct state*);
int main(void){uint32_t ci[4096];double a[4096],x[64];uint64_t hash=0;
for(int k=0;k<64;k++)x[k]=(k-32)/17.0;
for(int k=0;k<4096;k++){ci[k]=(k*13+7)%64;a[k]=(k%37-18)/31.0;}
for(uint64_t n=1;n<=4096;n++){struct state s;memset(&s,0,sizeof s);probe_entry(n,ci,x,a,&s);
double ref=0;for(uint64_t j=0;j<n;j++){volatile double p=a[j]*x[ci[j]];ref+=p;}
if(s.j!=n||s.end!=n||s.column!=ci[n-1]||s.flags!=0x44||memcmp(&s.sum,&ref,8))return 1;
uint64_t bits;memcpy(&bits,&s.sum,8);hash=hash*31+bits;}
printf("{\"exit_lengths\":4096,\"flags\":68,\"hash\":\"%016lx\"}\n",hash);return 0;}
'''
(case/'probe.s').write_text(assembly);(case/'main.c').write_text(driver)
run(['gcc','-O2','-frounding-math','-ffp-contract=off','-no-pie','-Wl,--emit-relocs',case/'probe.s',case/'main.c','-o',case/'original'],case/'compile.log')
run([TOOL,case/'original','-o',case/'instrumented','--instrument','--instrumentation-file='+str(case/'branch.fdata'),
     '--runtime-instrumentation-lib=/home/jiji/runtime-div-pilot/standalone-20261105/build/bolt_rt-bins/lib/libbolt_rt_instr.a'],case/'instrument.log')
run([case/'instrumented'],case/'instrument-run.log')
run(['python3',M/'scripts/collect.py','--tool',TOOL,'--input',case/'original','--out',case/'trip','--single-threaded','--'],case/'collect.log')
profile=json.loads((case/'trip/trip-profile.json').read_text())
assert [x['function'] for x in profile['loops']]==['probe']
for row in profile['loops']:row.update(selected=True,arithmetic='mul-add-separate')
(case/'selected.json').write_text(json.dumps(profile,indent=2))
outputs=[run([case/'original'],case/'original-run.log')]
for variant,flags in [('pgo',[]),('tail',['--grouped-fma-peel-tail']),('dispatch',['--grouped-tail-dispatch'])]:
    command=[TOOL,case/'original','-o',case/variant,'--data='+str(case/'branch.fdata'),*LAYOUT]
    if variant!='pgo':command+=['--indirect-prefetch-mode=selected','--grouped-scalar-mul-add','--indirect-prefetch-profile='+str(case/'selected.json')]
    run(command+flags,case/(variant+'.log'));outputs.append(run([case/variant],case/(variant+'-run.log')))
assert len(set(outputs))==1
report={'exit_state':json.loads(outputs[0]),'negative_profiles':{}}
negative=M/'artifacts/negative'
for profile in sorted(negative.glob('bad_*.json')):
    command=[TOOL,negative/'original','-o',case/(profile.stem+'-out'),'--indirect-prefetch-mode=selected',
             '--grouped-scalar-mul-add','--grouped-tail-dispatch','--indirect-prefetch-profile='+str(profile)]
    result=subprocess.run(list(map(str,command)),capture_output=True,text=True)
    (case/(profile.stem+'.log')).write_text(result.stdout+result.stderr)
    assert result.returncode!=0 and 'selected loop not recognized' in result.stderr,profile
    report['negative_profiles'][profile.stem]=True
(E/'evidence/exit-safety.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
