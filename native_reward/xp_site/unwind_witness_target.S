// Independently written benign function, not game instructions.
.text
.globl unwind_witness_target
.p2align 4
.seh_proc unwind_witness_target
unwind_witness_target:
    pushq %r12
    .seh_pushreg %r12
    pushq %r13
    .seh_pushreg %r13
    pushq %rbx
    .seh_pushreg %rbx
    subq $32,%rsp
    .seh_stackalloc 32
    .seh_endprologue
    movq %r8,%rax
    addq $32,%rsp
    popq %rbx
    popq %r13
    popq %r12
    retq
.seh_endproc
