// Native installation preparation, not activation. No game-specific bytes.
#include "entry_prepare.hpp"
#ifdef _WIN32
#include <MinHook.h>
#include "trampoline_unwind.hpp"
#include <array>
#include <cstring>
#include <new>
extern "C" unsigned long long bl4_xp_entry_gateway(unsigned long long,unsigned long long,unsigned long long);
extern "C" BOOL WINAPI BL4_MH_SetVerifiedContinuation(LPVOID,LPVOID,UINT);
namespace {
using u32=std::uint32_t; using addr=std::uintptr_t;
// Process-lifetime singleton; no DllMain work. Never expose a live hook.
SRWLOCK lock=SRWLOCK_INIT;
struct Guard { Guard(){AcquireSRWLockExclusive(&lock);} ~Guard(){ReleaseSRWLockExclusive(&lock);} };
struct Preparation {
    void* target=nullptr;
    bool initialized=false, created=false;
    TrampolineUnwind continuation;
};
Preparation* state=nullptr;
// Checked module-backed, committed image reads. Never dereference a supplied
// game address blindly; compare through the OS's bounded same-process read.
bool matches(addr base,u32 rva,const unsigned char* expected,u32 size,bool executable) {
    if(!expected||!size||size>4096||rva>UINT32_MAX-size||base>UINTPTR_MAX-rva-size)return false;
    const auto* p=reinterpret_cast<const void*>(base+rva);
    MEMORY_BASIC_INFORMATION m{};
    if(!VirtualQuery(p,&m,sizeof(m))||m.State!=MEM_COMMIT||m.Type!=MEM_IMAGE||
        reinterpret_cast<addr>(m.AllocationBase)!=base||(m.Protect&(PAGE_GUARD|PAGE_NOACCESS)))return false;
    const auto protection=m.Protect&0xff;
    if(executable&&protection!=PAGE_EXECUTE_READ&&protection!=PAGE_EXECUTE_WRITECOPY&&protection!=PAGE_EXECUTE_READWRITE)return false;
    const auto offset=reinterpret_cast<addr>(p)-reinterpret_cast<addr>(m.BaseAddress);
    if(offset>=m.RegionSize||size>m.RegionSize-offset)return false;
    std::array<unsigned char,4096> actual{}; SIZE_T got=0;
    return ReadProcessMemory(GetCurrentProcess(),p,actual.data(),size,&got)&&got==size&&
        std::memcmp(actual.data(),expected,size)==0;
}
bool clear() {
    if(!state)return true;
    // No activation API in this translation unit: the hook was never enabled.
    // Remove first so the library no longer references the owned continuation.
    if(state->created){if(MH_RemoveHook(state->target)!=MH_OK)return false;state->created=false;}
    if(!state->continuation.release_after_quiescence())return false;
    if(state->initialized){if(MH_Uninitialize()!=MH_OK)return false;state->initialized=false;}
    delete state;state=nullptr;return true;
}
u32 fail(){return clear()?0u:2u;} // 2: retained fault; do not unload.
}
extern "C" __declspec(dllexport) u32 bl4_xp_prepare_entry(u32 begin,u32 end,
    const unsigned char* body,u32 body_size,u32 unwind,const unsigned char* unwind_bytes,u32 unwind_size) {
    Guard g;
    if(state||!begin||end<=begin||end-begin!=body_size||body_size<16||body_size>4096||unwind_size<4||unwind_size>512)return 0;
    const addr base=reinterpret_cast<addr>(GetModuleHandleW(nullptr));
    if(!base||!matches(base,begin,body,body_size,true)||!matches(base,unwind,unwind_bytes,unwind_size,false))return 0;
    const auto target=reinterpret_cast<void*>(base+begin);
    DWORD64 fn_base=0;
    auto fn=RtlLookupFunctionEntry(reinterpret_cast<DWORD64>(target),&fn_base,nullptr);
    if(!fn||fn_base!=base||fn->BeginAddress!=begin||fn->EndAddress!=end||fn->UnwindData!=unwind)return 0;
    // Own the library lifetime even if rollback itself fails. The explicitly
    // pinned module is not unloaded by Python or a mod reload.
    HMODULE self=nullptr;
    if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_PIN,
        reinterpret_cast<LPCWSTR>(&bl4_xp_prepare_entry),&self))return 0;
    state=new(std::nothrow) Preparation;if(!state)return 0;
    state->target=target;
    if(MH_Initialize()!=MH_OK)return fail();
    state->initialized=true;
    void* trampoline=nullptr;
    if(MH_CreateHook(target,reinterpret_cast<void*>(&bl4_xp_entry_gateway),&trampoline)!=MH_OK)return fail();
    state->created=true;
    PushPrefix prefix{};
    if(!inspect_push_prefix(target,trampoline,prefix)||!state->continuation.install_owned(target,trampoline)||
        !BL4_MH_SetVerifiedContinuation(target,state->continuation.owned_code(),prefix.length))return fail();
    // Detect unexpected target change before publishing readiness.
    if(!matches(base,begin,body,body_size,true)||!matches(base,unwind,unwind_bytes,unwind_size,false))return fail();
    return 1; // prepared, NOT enabled or configured
}
extern "C" __declspec(dllexport) u32 bl4_xp_discard_prepared_entry() {
    Guard g;
    return clear()?1u:2u;
}
#endif
