from common import *
import ast,shutil
S=E/'bolt/test/X86';I=S/'Inputs';I.mkdir(parents=True,exist_ok=True)
tree=ast.parse((E/'scripts/exit_safety.py').read_text())
values={n.targets[0].id:ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str)}
assembly=values['assembly'].replace('.Lloop','csr_loop').replace('jne csr_loop','csr_backedge:\njne csr_loop\ncsr_exit:')
assembly=assembly.replace('pxor %xmm1,%xmm1\ncsr_loop:', 'pxor %xmm1,%xmm1\ncsr_enter:\njmp csr_loop\ncsr_loop:')
old='movsd (%rsi,%rdx,8),%xmm0\nmulsd (%r8,%rax,8),%xmm0\naddq $1,%rax\naddsd %xmm0,%xmm1'
new='''.if FUSED
vmovsd (%r8,%rax,8),%xmm0
addq $1,%rax
vfmadd231sd (%rsi,%rdx,8),%xmm0,%xmm1
.else
'''+old+'''
.endif
.if BAD
movsd %xmm1,(%r9)
.endif'''
assert old in assembly
(I/'csr-grouped-loop.s').write_text(assembly.replace(old,new))
driver=values['driver'].replace('4096','65').replace('#include <stdint.h>','#include <stdint.h>\n#include <math.h>')
driver=driver.replace('int main(void){','int main(void){\n#ifdef FMA_REFERENCE\nif(!__builtin_cpu_supports("fma"))return 0;\n#endif\n')
driver=driver.replace('volatile double p=a[j]*x[ci[j]];ref+=p;','\n#ifdef FMA_REFERENCE\nref=fma(a[j],x[ci[j]],ref);\n#else\nvolatile double p=a[j]*x[ci[j]];ref+=p;\n#endif\n')
(I/'csr-grouped-main.c').write_text(driver)
helper='''import hashlib,json,pathlib,sys
binary,symbols,output=sys.argv[1:]
addresses={line.split()[2]:int(line.split()[0],16) for line in pathlib.Path(symbols).read_text().splitlines() if len(line.split())==3}
base=addresses['probe'];offset=addresses['csr_loop']-base;branch=addresses['csr_backedge']-base;end=addresses['csr_exit']-base;enter=addresses['csr_enter']-base
N=65;I=sum(range(1,N+1));longs=list(range(17,N+1));P=sum((n-1)//4*4 for n in longs)
counts=dict(entries=N,iterations=I,prefetch_iterations=P,plain_iterations=I-P,eligible_entries=len(longs),odd_long_entries=0,local_low=0,local_high=63)
counts.update({'long_tail_'+str(k):sum((n-1)%4+1==k for n in longs) for k in range(1,5)})
profile=dict(schema='bolt-group-u4-d0-m16-h2-v1',single_threaded_training=True,source_sha256=hashlib.sha256(pathlib.Path(binary).read_bytes()).hexdigest(),distance=0,unroll=4,loops=[dict(function='probe',offset=offset,selected=True,arithmetic='mul-add-separate',counts=counts)])
pathlib.Path(output+'.json').write_text(json.dumps(profile))
pathlib.Path(output+'.fdata').write_text(f'0 [unknown] 0 1 probe 0 0 {N}\\n1 probe {enter:x} 1 probe {offset:x} 0 {N}\\n1 probe {branch:x} 1 probe {offset:x} 0 {I-N}\\n1 probe {branch:x} 1 probe {end:x} 0 {N}\\n')
'''
(I/'csr-grouped-profile.py').write_text(helper)
for name,fma,dispatch,negative in [('nonfused',False,False,False),('fma',True,False,False),('dispatch',False,True,False),('negative',False,True,True)]:
    text='''# REQUIRES: system-linux, x86-registered-target
# RUN: llvm-mc -filetype=obj -triple=x86_64-unknown-linux-gnu --defsym=FUSED={fma} --defsym=BAD={bad} %S/Inputs/csr-grouped-loop.s -o %t.o
# RUN: %clang -O2 -ffp-contract=off -fno-pie -no-pie {macro} %S/Inputs/csr-grouped-main.c %t.o -Wl,--emit-relocs,--discard-all -lm -o %t.exe
# RUN: llvm-nm -an %t.o > %t.nm
# RUN: python3 %S/Inputs/csr-grouped-profile.py %t.exe %t.nm %t
# RUN: {negative}llvm-bolt %t.exe --data=%t.fdata --indirect-prefetch-mode=selected --grouped-scalar-mul-add --indirect-prefetch-profile=%t.json {flag} --reorder-blocks=ext-tsp -o %t.out 2>&1 | FileCheck %s
'''.format(fma=int(fma),bad=int(negative),macro='-DFMA_REFERENCE' if fma else '',negative='not --crash ' if negative else '',flag='--grouped-tail-dispatch' if dispatch else '--grouped-fma-peel-tail')
    if negative:text+='# CHECK: selected loop not recognized\n'
    else:text+='''# CHECK: TRIP-SELECT applied probe entries 65 iterations 2145
# RUN: %t.exe
# RUN: %t.out
# RUN: llvm-objdump -d %t.out | FileCheck %s --check-prefix=ASM
'''+('# ASM: vfmadd231sd\n' if fma else '# ASM: mulsd\n# ASM: addsd\n')
    (S/('csr-grouped-'+name+'.test')).write_text(text)

# Separate test source, tool overlay and execution roots protect user build trees.
testroot=R/'check-source/bolt/test';testroot.parent.mkdir(parents=True,exist_ok=True)
shutil.copytree('/home/jiji/llvm-project/bolt/test',testroot,dirs_exist_ok=True)
for f in S.rglob('*'):
    if f.is_file():
        dest=testroot/'X86'/f.relative_to(S);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,dest)
overlay=R/'check-tools';overlay.mkdir(exist_ok=True)
for f in pathlib.Path('/home/jiji/llvm-project/build-debug/bin').iterdir():
    dest=overlay/f.name
    if not dest.exists():dest.symlink_to(TOOL if f.name in ('llvm-bolt','perf2bolt','llvm-boltdiff','llvm-bolt-heatmap','llvm-bolt-binary-analysis') else f)
cfg=pathlib.Path('/home/jiji/llvm-project/build-debug/tools/bolt/test/lit.site.cfg.py').read_text()
cfg=cfg.replace('config.bolt_obj_root = "/home/jiji/llvm-project/build-debug/tools/bolt"','config.bolt_obj_root = "'+str(R/'check-build')+'"')
cfg=cfg.replace('config.llvm_tools_dir = lit_config.substitute("/home/jiji/llvm-project/build-debug/./bin")','config.llvm_tools_dir = "'+str(overlay)+'"')
cfg=cfg.replace('/home/jiji/llvm-project/bolt/test/lit.cfg.py',str(testroot/'lit.cfg.py'))
dest=R/'check-build/test';dest.mkdir(parents=True,exist_ok=True);(dest/'lit.site.cfg.py').write_text(cfg)
unit_cfg=pathlib.Path('/home/jiji/llvm-project/build-debug/tools/bolt/test/Unit/lit.site.cfg.py').read_text()
unit_cfg=unit_cfg.replace('/home/jiji/llvm-project/bolt/test/Unit/lit.cfg.py',str(testroot/'Unit/lit.cfg.py'))
unit_cfg=unit_cfg.replace('config.bolt_obj_root = "/home/jiji/llvm-project/build-debug/tools/bolt"','config.bolt_obj_root = "'+str(R/'check-build')+'"')
(testroot/'Unit/lit.site.cfg.py').write_text(unit_cfg)
for binary in pathlib.Path('/home/jiji/llvm-project/build-debug/tools/bolt/unittests').rglob('*Tests'):
    target=R/'check-build/unittests'/binary.relative_to('/home/jiji/llvm-project/build-debug/tools/bolt/unittests')
    target.parent.mkdir(parents=True,exist_ok=True)
    if not target.exists():target.symlink_to(binary)
cmake=R/'check-cmake';cmake.mkdir(exist_ok=True)
(cmake/'CMakeLists.txt').write_text('''cmake_minimum_required(VERSION 3.16)
project(BOLTExternalCandidateChecks NONE)
add_custom_target(check-bolt
  COMMAND ${CMAKE_COMMAND} -E env PYTHONPATH='''+str(R/'test-python')+''' /usr/bin/python3 /home/jiji/llvm-project/llvm/utils/lit/lit.py -v -j 2 --timeout 120 --output '''+str(E/'evidence/check-bolt.json')+' '+str(dest)+'''
  USES_TERMINAL VERBATIM)
''')
run(['cmake','-G','Ninja','-S',cmake,'-B',R/'check-build'],E/'evidence/check-configure.log')
print('Isolated upstream BOLT suite and four new lit tests prepared')
