#include "fixture.hpp"
#include <array>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <thread>
#ifdef _WIN32
#include <MinHook.h>
#endif
// Match the existing development core's C ABI; no new reward math.
struct Config { U32 abi, flags; U64 epoch, owner, thread; U32 scale[6]; };
struct Event { U32 abi, lane; U64 epoch, owner, thread; U64 original, native_cap; U32 source, flags; };
static_assert(sizeof(Config)==56 && sizeof(Event)==56);
extern "C" U64 bl4_reward_calculate(const Config*, const Event*);
using Original = U64(*)(const Request*) noexcept;
static std::mutex gate;
struct Scope { U64 generation=0; Config config{}; std::thread::id thread{}; bool armed=false; };
static Scope scope;
static thread_local bool inside=false;
static unsigned checks=0;
static void check(bool ok) {
    ++checks;
    if (!ok) { std::cerr << "fixture check failed: " << checks << '\n'; std::abort(); }
}
static void arm(U64 owner=11, U64 epoch=9) {
    std::lock_guard<std::mutex> lock(gate);
    ++scope.generation;
    scope.config={1,63,epoch,owner,1,{20,30,40,50,20,30}};
    scope.thread=std::this_thread::get_id();
    scope.armed=true;
}
static void stop() {
    std::lock_guard<std::mutex> lock(gate);
    ++scope.generation; scope.armed=false;
}
static Scope snapshot() { std::lock_guard<std::mutex> lock(gate); return scope; }
static bool permitted(const Scope& s, const Request* r) {
    return s.armed && r && s.thread==std::this_thread::get_id() &&
        r->owner==s.config.owner && r->epoch==s.config.epoch && r->lane<6 &&
        static_cast<U32>(r->source)==(r->lane<4?1u:r->lane==4?2u:3u);
}
static U64 intercept(Original original, const Request* r) noexcept {
    // A nested native call gets its own original call, not a second bonus.
    if (inside) return original(r);
    struct Depth { Depth(){inside=true;} ~Depth(){inside=false;} } depth;
    const auto before=snapshot();
    const bool admit=permitted(before,r);
    const Request captured=admit?*r:Request{};
    const U64 value=original(r); // exactly one call, original argument pointer unchanged
    if (!admit) return value;
    std::lock_guard<std::mutex> lock(gate);
    if (scope.generation!=before.generation || !permitted(scope,r) ||
        r->owner!=captured.owner || r->epoch!=captured.epoch || r->lane!=captured.lane ||
        r->source!=captured.source || r->cap!=captured.cap || r->value!=captured.value ||
        r->during_original!=captured.during_original || r->roll_quantity!=captured.roll_quantity) return value;
    const Event event{1,captured.lane,captured.epoch,captured.owner,1,value,captured.cap,
                      static_cast<U32>(captured.source),63};
    return bl4_reward_calculate(&before.config,&event);
}
#ifdef _WIN32
static Original trampoline=nullptr;
static U64 detour(const Request* r) noexcept { return intercept(trampoline,r); }
#else
extern "C" U64 __real_fixture_reward(const Request*) noexcept;
extern "C" U64 __wrap_fixture_reward(const Request* r) noexcept { return intercept(__real_fixture_reward,r); }
#endif
// Calling from a translation unit separate from engine.cpp is important:
// the Linux linker wraps an external reference, not an internal engine call.
U64 dispatch(const Request* r) noexcept { return fixture_reward(r); }
static void expect(Request r, U64 expected) {
    const U64 old=original_calls();
    check(dispatch(&r)==expected); check(original_calls()==old+1);
}
static void rearm() { stop(); arm(); }
static void nested() {
    Request r{11,9,33,1000,0,Source::earned,nullptr};
    expect(r,33);
}
static Request* mutating=nullptr;
static void alter_cap() { mutating->cap=500; }
int main() {
    Request base{11,9,100,1000000,0,Source::earned,nullptr};
    expect(base,100);
#ifdef _WIN32
    check(MH_Initialize()==MH_OK);
    void* original=nullptr;
    auto target=reinterpret_cast<void*>(&fixture_reward);
    check(MH_CreateHook(target,reinterpret_cast<void*>(&detour),&original)==MH_OK);
    trampoline=reinterpret_cast<Original>(original);
    check(trampoline!=nullptr && trampoline!=&fixture_reward);
    check(MH_EnableHook(target)==MH_OK);
#endif
    expect(base,100); arm();
    for (U32 lane=0;lane<6;++lane) {
        auto r=base; r.lane=lane; r.source=lane<4?Source::earned:lane==4?Source::quantity:Source::probability;
        const std::array<U64,6> expected{200,300,400,500,200,300};
        expect(r,expected[lane]);
    }
    for (auto source:{Source::purchase,Source::preview,Source::quantity,Source::probability}) {
        auto r=base; r.source=source; expect(r,100);
    }
    auto r=base; r.owner=12; expect(r,100); r=base; r.epoch=10; expect(r,100);
    r=base; r.lane=6; expect(r,100);
    r=base; r.cap=150; expect(r,100);
    r=base; r.lane=4; r.source=Source::quantity; r.cap=150; expect(r,150);
    r=base; r.lane=5; r.source=Source::probability; r.value=900000; expect(r,1000000);
    r=base; r.value=0; expect(r,0);
    r=base; r.lane=4; r.source=Source::quantity; r.roll_quantity=true;
    const auto draws=native_rolls();
    for (const U64 amount:{4ULL,2ULL,2ULL,4ULL}) expect(r,amount);
    check(native_rolls()==draws+4);
    stop(); expect(r,1); check(native_rolls()==draws+5); arm();
    const U64 old=original_calls(); check(dispatch(nullptr)==0); check(original_calls()==old+1);
    std::thread wrong([&]{expect(base,100);}); wrong.join(); expect(base,200);
    r=base; r.during_original=stop; expect(r,100); expect(base,100);
    arm(); r=base; r.during_original=rearm; expect(r,100); expect(base,200);
    r=base; r.during_original=alter_cap; mutating=&r;
    auto before=original_calls(); check(dispatch(&r)==100); check(original_calls()==before+1);
    check(r.cap==500); mutating=nullptr;
    r=base; r.during_original=nested; before=original_calls();
    check(dispatch(&r)==200); check(original_calls()==before+2);
    stop(); expect(base,100);
#ifdef _WIN32
    check(MH_DisableHook(target)==MH_OK);
    // Arm the policy without an active hook: the original must remain vanilla.
    arm(); expect(base,100); stop();
    check(MH_RemoveHook(target)==MH_OK);
    check(MH_Uninitialize()==MH_OK);
    expect(base,100);
    std::cout << checks << " Windows MinHook native fixture checks PASS\n";
#else
    std::cout << checks << " Linux linker-wrapped native fixture checks PASS\n";
#endif
}
