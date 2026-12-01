// Off-game Linux equivalent of the Windows entry gateway. Development only.
// The original caller's return address and return value are preserved by a
// mandatory tail call. No game installer or guessed target address here.
using u64 = unsigned long long;
extern "C" void* bl4_xp_resume;
extern "C" u64 bl4_xp_entry_decide(u64,u64,u64);
#ifdef _WIN32
#error Use entry_gateway.S for Windows
#endif
#define EXPORT extern "C" __attribute__((visibility("default")))
using Original = u64(*)(u64,u64,u64);
EXPORT u64 bl4_xp_entry_gateway(u64 owner,u64 identifier,u64 delta) {
    const auto adjusted=bl4_xp_entry_decide(owner,identifier,delta);
    auto original=reinterpret_cast<Original>(bl4_xp_resume);
    // Configuration is required before any dispatch. This is never a callable
    // game API until a verified original trampoline has been installed.
#ifdef __clang__
    [[clang::musttail]]
#endif
    return original(owner,identifier,adjusted);
}
