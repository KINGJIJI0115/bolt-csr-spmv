from common import *
import copy

case=R/'negative'
case.mkdir(exist_ok=False)
body=['movl (%rdi,%rax,4),%edx','movsd (%rsi,%rdx,8),%xmm0',
      'mulsd (%r8,%rax,8),%xmm0','addq $1,%rax','addsd %xmm0,%xmm1',
      'cmpq %rax,%rcx','jne {loop}']
forms={
    'good':(body,[]),
    'good_swapped_cmp':(body[:5]+['cmpq %rcx,%rax',body[6]],[]),
    'good_renamed':([x.replace('%edx','%r10d').replace('%rdx','%r10') for x in body],[]),
    'bad_store':(body[:3]+['movsd %xmm0,(%r8)']+body[3:],[]),
    'bad_stride':([x.replace('addq $1','addq $2') for x in body],[]),
    'bad_alias':([x.replace('(%rsi,%rdx,8)','(%rdi,%rdx,8)') for x in body],[]),
    'bad_accumulator':([x.replace('addsd %xmm0,%xmm1','addsd %xmm0,%xmm0') for x in body],[]),
    'bad_liveout':(body,['movl %edx,%eax']),
    'bad_partial_column':([x.replace('movl (%rdi,%rax,4),%edx','movw (%rdi,%rax,4),%dx') for x in body],[]),
    'bad_flag_loop':(body[:5]+['subq $1,%rcx',body[6]],[]),
    'bad_signed_branch':(body[:6]+['jl {loop}'],[]),
    'bad_unknown_call':(body,['call external_stub'])}
assembly=['.text']
for name,(instructions,exit_code) in forms.items():
    loop='local_'+name+'_loop'
    assembly += ['.p2align 4','.globl '+name,'.type '+name+',@function',name+':',
                 '.cfi_startproc','xor %eax,%eax','mov $32,%ecx','pxor %xmm1,%xmm1',loop+':']
    assembly += [x.format(loop=loop) for x in instructions]+exit_code+['ret','.cfi_endproc','.size '+name+',.-'+name]
assembly += ['.globl external_stub','.type external_stub,@function','external_stub:','ret','.size external_stub,.-external_stub',
             '.section .note.GNU-stack,"",@progbits']
(case/'cases.s').write_text('\n'.join(assembly)+'\n')
(case/'main.c').write_text('int main(void){return 0;}\n')
run(['gcc','-no-pie','-Wl,--emit-relocs',case/'cases.s',case/'main.c','-o',case/'original'],case/'compile.log')
log=run([TOOL,case/'original','-o',case/'trained','--indirect-prefetch-mode=trip-train','--grouped-scalar-mul-add','--runtime-lib-init-hook=init'],case/'recognition.log')
found=[line.split(' function ')[1].split(' offset ')[0] for line in log.splitlines() if line.startswith('TRIP-TRAIN ')]
assert set(found)=={name for name in forms if name.startswith('good')},found
symbols={line.split()[2]:int(line.split()[0],16) for line in subprocess.check_output(['nm','-n',str(case/'original')],text=True).splitlines() if len(line.split())==3 and line.split()[0].isalnum()}
template=json.loads((R/'O3/selected.json').read_text())
rejections={}
for name in forms:
    if not name.startswith('bad'):continue
    profile=copy.deepcopy(template)
    profile['source_sha256']=sha(case/'original')
    row=copy.deepcopy(next(x for x in template['loops'] if x['selected']))
    row.update(function=name,offset=symbols['local_'+name+'_loop']-symbols[name],selected=True)
    profile['loops']=[row]
    path=case/(name+'.json');path.write_text(json.dumps(profile))
    result=subprocess.run([str(TOOL),str(case/'original'),'-o',str(case/(name+'-out')),
                           '--indirect-prefetch-mode=selected','--grouped-scalar-mul-add',
                           '--indirect-prefetch-profile='+str(path)],capture_output=True,text=True)
    (case/(name+'.log')).write_text(result.stdout+result.stderr)
    assert result.returncode!=0 and 'selected loop not recognized' in result.stderr,name
    rejections[name]={'not_instrumented':True,'selected_request_rejected':True}
extra={}
for name,mutate,enabled,expected in [
    ('wrong_hash',lambda q:q.update(source_sha256='0'*64),True,'input mismatch'),
    ('missing_arithmetic',lambda q:[x.pop('arithmetic',None) for x in q['loops']],True,'explicit arithmetic profile tag'),
    ('option_off',lambda q:None,False,'selected loop not recognized'),
    ('wrong_counts',lambda q:next(x for x in q['loops'] if x['selected'])['counts'].update(iterations=0),True,'inconsistent trip counters')]:
    profile=copy.deepcopy(template);mutate(profile)
    path=case/(name+'.json');path.write_text(json.dumps(profile))
    command=[str(TOOL),str(R/'O3/original'),'-o',str(case/(name+'-out')),'--data='+str(R/'O3/branch.fdata'),
             '--indirect-prefetch-mode=selected','--indirect-prefetch-profile='+str(path)]
    if enabled:command+=['--grouped-scalar-mul-add']
    result=subprocess.run(command,capture_output=True,text=True)
    (case/(name+'.log')).write_text(result.stdout+result.stderr)
    assert result.returncode!=0 and expected in result.stderr,name
    extra[name]={'rejected':True,'expected_reason':expected}
report={'positive_matches':found,'negative_cases':rejections,'profile_and_option_checks':extra}
(E/'evidence/negative-tests.json').write_text(json.dumps(report,indent=2))
print('3 positive matches,',len(rejections),'unsafe forms rejected, 4 profile/option failures rejected',flush=True)
