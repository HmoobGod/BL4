// Benign, independently written native reward witness, not game code.
// Uses the same supported prologue *shape* as the unwind fixture, followed by
// the existing C++ reward body. No executable bytes from the game are used.
.text
.globl witness_award
.p2align 4
.seh_proc witness_award
witness_award:
    pushq %r12
    .seh_pushreg %r12
    pushq %r13
    .seh_pushreg %r13
    pushq %rbx
    .seh_pushreg %rbx
    subq $32,%rsp
    .seh_stackalloc 32
    .seh_endprologue
    callq witness_award_body
    addq $32,%rsp
    popq %rbx
    popq %r13
    popq %r12
    retq
.seh_endproc
