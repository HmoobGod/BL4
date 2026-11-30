// Benign off-game target, not game code. Separately compiled to force real calls.
using u64 = unsigned long long;
#ifdef _MSC_VER
#define NOINLINE __declspec(noinline)
#else
#define NOINLINE __attribute__((noinline))
#endif
extern "C" {
u64 witness_calls=0, witness_delta=0, witness_owner=0, witness_identifier=0;
NOINLINE u64 witness_award(u64 owner,u64 identifier,u64 delta) {
    ++witness_calls; witness_owner=owner; witness_identifier=identifier;
    witness_delta=delta;
    // Original engine independently enforces a small cap and returns a witness.
    return delta>25?25:delta;
}
}
