.text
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
csr_enter:
jmp csr_loop
csr_loop:
movl (%rdi,%rax,4),%edx
.if FUSED
vmovsd (%r8,%rax,8),%xmm0
addq $1,%rax
vfmadd231sd (%rsi,%rdx,8),%xmm0,%xmm1
.else
movsd (%rsi,%rdx,8),%xmm0
mulsd (%r8,%rax,8),%xmm0
addq $1,%rax
addsd %xmm0,%xmm1
.endif
.if BAD
movsd %xmm1,(%r9)
.endif
cmpq %rax,%rcx
csr_backedge:
jne csr_loop
csr_exit:
ret
.cfi_endproc
.size probe,.-probe
.section .note.GNU-stack,"",@progbits
