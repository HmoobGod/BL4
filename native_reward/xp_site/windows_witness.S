// Off-game witness: actual candidate gateway entered via a MinHook interior detour.
// The synthetic original performs one ordinary accumulation; it is NOT the game.
.text
.globl xp_witness
.globl xp_witness_site
.globl xp_witness_thread
.p2align 4
xp_witness:
    pushq %rbx
    pushq %rdi
    pushq %r14
    pushq %r15
    pushq %r12
    movq %rsp, %r12
    movq 80(%rsp), %r15  // snapshot (5th argument)
    cmpq $0, 88(%rsp)    // choose either input stack alignment
    je 1f
    subq $8, %rsp
1:
    movq %rsp, 88(%r15)
    movq %rcx, %rdi
    movq %rdx, %r14
    movq %r8, %rbx
    movq %r9, %rax
    movq $101, %rcx
    movq $102, %rdx
    movq $103, %r8
    movq $104, %r9
    movq $105, %r10
    movq $106, %r11
    pcmpeqd %xmm0, %xmm0
    pcmpeqd %xmm5, %xmm5
    cmpq %rax, %rax
    stc
    std
xp_witness_site:
    .rept 16
    nop
    .endr
    movq %rax, 0(%r15)
    movq %rcx, 8(%r15)
    movq %rdx, 16(%r15)
    movq %r8, 24(%r15)
    movq %r9, 32(%r15)
    movq %r10, 40(%r15)
    movq %r11, 48(%r15)
    movq %rbx, 56(%r15)
    movq %rdi, 64(%r15)
    movq %r14, 72(%r15)
    pushfq
    popq 80(%r15)
    movq %rsp, 96(%r15)
    movdqu %xmm0, 104(%r15)
    movdqu %xmm5, 120(%r15)
    cld
    incq 136(%r15)
    addq %rbx, 8(%r14)
    movq 8(%r14), %rax
    movq %r12, %rsp
    popq %r12
    popq %r15
    popq %r14
    popq %rdi
    popq %rbx
    retq
xp_witness_thread:
    movq %gs:0x48, %rax
    retq
