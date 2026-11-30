// Independent Windows x64 interior-site continuation, NOT a function-entry detour.
// Candidate contract: RBX incoming delta, RAX total cap, RDI owner, R14 track.
// The original instruction stream is resumed once via an installed trampoline.
// The entire called chain must be built with -mgeneral-regs-only; no OS/API calls.
.text
.globl bl4_xp_gateway
.p2align 4
bl4_xp_gateway:
    pushfq
    cld  // Windows ABI requires DF clear at the C++ call boundary.
    pushq %rax
    pushq %rcx
    pushq %rdx
    pushq %r8
    pushq %r9
    pushq %r10
    pushq %r11
    movq %rsp, %r11
    andq $-16, %rsp
    subq $48, %rsp
    movq %r11, 32(%rsp)
    movq %rdi, %rcx
    movq %r14, %rdx
    movq %rbx, %r8
    movq %rax, %r9
    callq bl4_xp_decide
    movq %rax, %rbx
    movq 32(%rsp), %rsp
    popq %r11
    popq %r10
    popq %r9
    popq %r8
    popq %rdx
    popq %rcx
    popq %rax
    popfq
    jmpq *bl4_xp_resume(%rip)
