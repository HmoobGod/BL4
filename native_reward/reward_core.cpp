// Original BL4 Custom reward-only calculation core. No game attachment.
// The future native adapter supplies authenticated context and an original value.
using u32 = unsigned int;
using u64 = unsigned long long;
static_assert(sizeof(u32) == 4 && sizeof(u64) == 8);
#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
#endif
// Lanes: character XP, specialization XP, earned cash, earned Eridium,
// resolved loot quantity, loot probability (millionths).
// Flags: enabled, offline consent, sole local authority, build verified,
// native calculation proven, scope current. All must be supplied by adapter.
constexpr u32 required_flags = 63;
struct Config {
    u32 abi, flags;
    u64 epoch, owner, thread;
    u32 scale[6]; // tenths: 10 = 1x; 100 = 10x
};
struct Event {
    u32 abi, lane;
    u64 epoch, owner, thread;
    u64 original, native_cap;
    // Source proof is adapter-specific; 1 = ordinary earned calculation,
    // 2 = resolved quantity, 3 = eligible probability. No award delivery.
    u32 source, flags;
};
static_assert(sizeof(Config) == 56 && sizeof(Event) == 56);
EXPORT u32 bl4_reward_abi() { return 1; }
// Return original for all denied/invalid calls; no side effects or RNG.
// Caller must invoke once at the final calculation and use the return value.
EXPORT u64 bl4_reward_calculate(const Config* c, const Event* e) {
    if (!e) return 0;
    const u64 v = e->original;
    if (!c || c->abi != 1 || e->abi != 1 || e->lane >= 6 ||
        c->flags != required_flags || e->flags != required_flags ||
        !c->epoch || !c->owner || !c->thread || c->epoch != e->epoch ||
        c->owner != e->owner || c->thread != e->thread) return v;
    const u32 lane = e->lane;
    if (e->source != (lane < 4 ? 1u : lane == 4 ? 2u : 3u)) return v;
    const u32 factor = c->scale[lane];
    const u32 max_factor = lane < 4 ? 100u : 50u;
    if (factor <= 10 || factor > max_factor || !v || !e->native_cap || v > e->native_cap) return v;
    // Keep bounded arithmetic, reject unsupported large native values.
    constexpr u64 max_input = 100000000ULL;
    if (v > max_input || e->native_cap > max_input) return v;
    if (lane == 5 && e->native_cap != 1000000ULL) return v;
    // Integer results round half up; no fractional state crosses sessions.
    const u64 scaled = (v * factor + 5ULL) / 10ULL;
    // Never silently truncate earned currency/XP; native loot may saturate.
    if (scaled > e->native_cap) return lane >= 4 ? e->native_cap : v;
    return scaled;
}
