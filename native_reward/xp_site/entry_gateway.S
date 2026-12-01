// Conventional Windows x64 entry. The original trampoline is separately owned.
// Standard fixed prologue, unwind codes, and a memory-indirect tail jump.
.text
.globl bl4_xp_entry_gateway
.p2align 4
.seh_proc bl4_xp_entry_gateway
bl4_xp_entry_gateway:
    pushq %rsi
    .seh_pushreg %rsi
    pushq %rdi
    .seh_pushreg %rdi
    subq $40, %rsp
    .seh_stackalloc 40
    .seh_endprologue
    movq %rcx, %rdi
    movq %rdx, %rsi
    callq bl4_xp_entry_decide
    movq %rdi, %rcx
    movq %rsi, %rdx
    movq %rax, %r8
    addq $40, %rsp
    popq %rdi
    popq %rsi
    jmpq *bl4_xp_resume(%rip)
.seh_endproc
