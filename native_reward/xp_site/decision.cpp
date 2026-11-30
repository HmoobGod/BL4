// Independent candidate-specific XP continuation. No hook installation or game writes.
// arm() must be called ONLY from an independently authenticated natural earned event.
// The Windows gateway uses this integer-only implementation and the unchanged core.
using u32 = unsigned int;
using u64 = unsigned long long;
static_assert(sizeof(u32)==4 && sizeof(u64)==8 && sizeof(void*)==8);
#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
static u64 current_thread() { u64 n; __asm__("movq %%gs:0x48, %0":"=r"(n)); return n; }
#else
#define EXPORT extern "C" __attribute__((visibility("default")))
// Only used for off-game unit testing; not a Linux game adapter.
static thread_local int thread_marker;
static u64 current_thread() { return reinterpret_cast<u64>(&thread_marker); }
#endif
struct Config { u32 abi, flags; u64 epoch, owner, thread; u32 scale[6]; };
struct Event { u32 abi,lane; u64 epoch,owner,thread,original,native_cap; u32 source,flags; };
static_assert(sizeof(Config)==56 && sizeof(Event)==56);
extern "C" u64 bl4_reward_calculate(const Config*,const Event*);
extern "C" { void* bl4_xp_resume=nullptr; }
// Only one bound game thread, one event, one exact track. Never transfer/rearm
// across threads. A caller must clear this gate before removing the trampoline.
static u64 binding_thread=0;
static u64 owner=0, slot=0, points=0, epoch=0;
static u32 lane=0, scale=0;
static u32 armed=0;
EXPORT u32 bl4_xp_configure(void* trampoline) {
    if (!trampoline || bl4_xp_resume || !current_thread()) return 0;
    binding_thread=current_thread(); bl4_xp_resume=trampoline; return 1;
}
EXPORT void bl4_xp_disarm() { __atomic_store_n(&armed,0,__ATOMIC_RELEASE); }
EXPORT u32 bl4_xp_arm(u64 event_epoch,u64 player,u64 track,u64 before,u32 track_lane,u32 factor) {
    if (current_thread()!=binding_thread || !bl4_xp_resume) return 0;
    // Duplicate arm invalidates rather than replaces an in-flight event.
    if (__atomic_exchange_n(&armed,0,__ATOMIC_ACQ_REL)) return 0;
    if (!event_epoch || event_epoch<=epoch || !player || !track || track>~0ULL-8 || (track&7) ||
        track_lane>1 || factor<=10 || factor>100) return 0;
    owner=player; slot=track; points=before; lane=track_lane; scale=factor; epoch=event_epoch;
    __atomic_store_n(&armed,1,__ATOMIC_RELEASE); return 1;
}
EXPORT u64 bl4_xp_decide(u64 player,u64 track,u64 delta,u64 total_cap) {
    const u64 tid=current_thread();
    if (!tid || tid!=binding_thread || !__atomic_load_n(&armed,__ATOMIC_ACQUIRE)) return delta;
    if (player!=owner || track!=slot) return delta;
    // Consume once even if a matching event is rejected. No repeated calculation.
    if (!__atomic_exchange_n(&armed,0,__ATOMIC_ACQ_REL)) return delta;
    // Read the same aligned uint64 that the verified original site reads.
    // The host must pin the slot's live identity throughout the synchronous event.
    // This is not safe to install on an unknown binary or with an unverified host.
    const u64 live=*reinterpret_cast<const volatile u64*>(track+8);
    if (live!=points || total_cap<=live) return delta;
    const u64 available=total_cap-live;
    const u64 limit=available>100000000ULL?100000000ULL:available;
    Config c={1,63,epoch,owner,tid,{10,10,10,10,10,10}};
    c.scale[lane]=scale;
    const Event e={1,lane,epoch,owner,tid,delta,limit,1,63};
    return bl4_reward_calculate(&c,&e);
}
