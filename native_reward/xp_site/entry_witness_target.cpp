// Benign off-game target, not game code. Separately compiled to force real calls.
using u64 = unsigned long long;
#ifdef _MSC_VER
#define NOINLINE __declspec(noinline)
#else
#define NOINLINE __attribute__((noinline))
#endif
extern "C" {
u64 witness_calls=0, witness_delta=0, witness_owner=0, witness_identifier=0;
// Windows enters via a separately assembled, unwind-described push-prefix
// wrapper. Linux retains its original direct compiled fixture target.
#ifdef _WIN32
NOINLINE u64 witness_award_body(u64 owner,u64 identifier,u64 delta) {
#else
NOINLINE u64 witness_award(u64 owner,u64 identifier,u64 delta) {
#endif
    ++witness_calls; witness_owner=owner; witness_identifier=identifier;
    witness_delta=delta;
    // Original engine independently enforces a small cap and returns a witness.
    return delta>25?25:delta;
}
}
