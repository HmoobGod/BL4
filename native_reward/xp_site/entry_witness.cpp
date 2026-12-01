// Actual native entry gateway over a harmless independently written original.
#include <cstdlib>
#include <iostream>
#include <thread>
#include <vector>
#include <string>
#include <cstring>
#include <atomic>
#ifdef _WIN32
#include <windows.h>
#include <MinHook.h>
#include "trampoline_unwind.hpp"
extern "C" BOOL WINAPI BL4_MH_SetVerifiedContinuation(LPVOID,LPVOID,UINT);
#endif
using u64=unsigned long long; using u32=unsigned int;
extern "C" u64 bl4_xp_entry_gateway(u64,u64,u64);
extern "C" u32 bl4_xp_configure_entry(void*);
extern "C" u32 bl4_xp_configure(void*);
extern "C" u32 bl4_xp_arm(u64,u64,u64,u64,u32,u32);
extern "C" u32 bl4_xp_arm_entry(u64,u64,u64,u64,u32,u32,u64);
extern "C" void bl4_xp_disarm();
extern "C" u64 bl4_xp_decide(u64,u64,u64,u64);
extern "C" u64 witness_award(u64,u64,u64);
extern "C" u64 witness_calls,witness_delta,witness_owner,witness_identifier;
static unsigned checks=0;
static void check(bool b) { ++checks; if(!b) { std::cerr<<"entry check failed: "<<checks<<'\n'; std::abort(); } }
static u64 dispatch(u64 owner,u64 id,u64 delta) {
#ifdef _WIN32
    return witness_award(owner,id,delta);
#else
    return bl4_xp_entry_gateway(owner,id,delta);
#endif
}
int main() {
    alignas(8) u64 slot[4]={0,1000,0,0};
    const u64 track=reinterpret_cast<u64>(slot), id=reinterpret_cast<u64>(slot+2);
    const u64 owner=0x1000;
    void* trampoline=reinterpret_cast<void*>(&witness_award);
#ifdef _WIN32
    // Check the actual linked gateway has Windows function-table coverage.
    DWORD64 base=0;
    auto entry=RtlLookupFunctionEntry(reinterpret_cast<DWORD64>(&bl4_xp_entry_gateway),&base,nullptr);
    check(entry!=nullptr && base+entry->BeginAddress==reinterpret_cast<DWORD64>(&bl4_xp_entry_gateway));
    // Exercise the actual separately built preparation DLL on the benign
    // main-image function. No executable code modification is permitted.
    wchar_t executable[32768]{};
    auto length=GetModuleFileNameW(nullptr,executable,32768);
    check(length>0 && length<32768);
    std::wstring dll_path(executable,length);
    dll_path.resize(dll_path.find_last_of(L"\\/")+1);
    dll_path+=L"bl4_xp_entry_preparation.dll";
    auto lib=LoadLibraryW(dll_path.c_str());check(lib!=nullptr);
    using Prepare=u32(*)(u32,u32,const unsigned char*,u32,u32,const unsigned char*,u32);
    using Discard=u32(*)();
    auto prepare=reinterpret_cast<Prepare>(GetProcAddress(lib,"bl4_xp_prepare_entry"));
    auto discard=reinterpret_cast<Discard>(GetProcAddress(lib,"bl4_xp_discard_prepared_entry"));
    auto enable_prepared=reinterpret_cast<Discard>(GetProcAddress(lib,"bl4_xp_enable_prepared_entry"));
    auto disable_prepared=reinterpret_cast<Discard>(GetProcAddress(lib,"bl4_xp_disable_prepared_entry"));
    using Arm=u32(*)(u64,u64,u64,u64,u32,u32,u64);
    auto arm_prepared=reinterpret_cast<Arm>(GetProcAddress(lib,"bl4_xp_arm_entry"));
    check(prepare&&discard&&enable_prepared&&disable_prepared&&arm_prepared);
    DWORD64 image=0;
    auto fn=RtlLookupFunctionEntry(reinterpret_cast<DWORD64>(&witness_award),&image,nullptr);
    check(fn&&image==reinterpret_cast<DWORD64>(GetModuleHandleW(nullptr)));
    auto* body=reinterpret_cast<const unsigned char*>(image+fn->BeginAddress);
    auto* meta=reinterpret_cast<const unsigned char*>(image+fn->UnwindData);
    const auto body_size=fn->EndAddress-fn->BeginAddress;
    const u32 meta_size=4+2*((meta[2]+1)&~1u);
    std::vector<unsigned char> original(body,body+body_size), wrong=original;
    wrong[0]^=1;
    check(prepare(fn->BeginAddress,fn->EndAddress,wrong.data(),body_size,fn->UnwindData,meta,meta_size)==0);
    check(prepare(fn->BeginAddress,fn->EndAddress,original.data(),body_size,fn->UnwindData,meta,meta_size)==1);
    check(std::memcmp(body,original.data(),body_size)==0);
    check(prepare(fn->BeginAddress,fn->EndAddress,original.data(),body_size,fn->UnwindData,meta,meta_size)==0);
    check(discard()==1);check(discard()==1);
    check(std::memcmp(body,original.data(),body_size)==0);
    check(prepare(fn->BeginAddress,fn->EndAddress,original.data(),body_size,fn->UnwindData,meta,meta_size)==1);
    check(discard()==1);
    check(std::memcmp(body,original.data(),body_size)==0);
    check(MH_Initialize()==MH_OK);
    const auto target=reinterpret_cast<void*>(&witness_award);
    check(MH_CreateHook(target,reinterpret_cast<void*>(&bl4_xp_entry_gateway),&trampoline)==MH_OK);
    check(trampoline && trampoline!=target);
    // Integrate the actual XP gateway with the *validated owned* continuation.
    // The library's original relocation is never configured as the XP resume.
    PushPrefix prefix{};
    check(inspect_push_prefix(target,trampoline,prefix));
    TrampolineUnwind continuation;
    check(!continuation.install(target,trampoline));
    check(continuation.install_owned(target,trampoline));
    auto* owned=continuation.owned_code();
    check(owned && owned!=trampoline && owned!=target);
    check(BL4_MH_SetVerifiedContinuation(target,owned,prefix.length));
    trampoline=owned;
#endif
    check(bl4_xp_configure_entry(trampoline)==1);
    check(bl4_xp_configure(trampoline)==0);
#ifdef _WIN32
    check(MH_EnableHook(target)==MH_OK);
#endif
    auto expect=[&](u64 o,u64 i,u64 d,u64 actual) {
        auto n=witness_calls;
        check(dispatch(o,i,d)==(actual>25?25:actual));
        check(witness_calls==n+1 && witness_owner==o && witness_identifier==i && witness_delta==actual);
    };
    u64 epoch=0;
    auto arm=[&](u32 factor=20){return bl4_xp_arm_entry(++epoch,owner,track,slot[1],0,factor,id);};
    expect(owner,id,10,10);
    check(bl4_xp_arm(1,owner,track,slot[1],0,20)==0);
    check(arm()==1);
    expect(owner+1,id,10,10); expect(owner,id+8,10,10);
    check(bl4_xp_decide(owner,track,10,2000)==10);
    std::thread other([&]{expect(owner,id,10,10);});other.join();
    expect(owner,id,10,20); expect(owner,id,10,10);
    check(arm(30)==1);expect(owner,id,10,30); // native cap preserved
    check(arm(15)==1);expect(owner,id,11,17);
    check(arm()==1);bl4_xp_disarm();expect(owner,id,10,10);
    check(arm()==1);++slot[1];expect(owner,id,10,10);--slot[1];
    check(arm()==1);check(arm()==0);expect(owner,id,10,10);
    check(arm(100)==1);expect(owner,id,100000001,100000001);
    check(arm()==1);expect(owner,id,0,0);
    check(arm()==1);check(bl4_xp_arm_entry(++epoch,owner,track,slot[1],0,20,id+1)==0);expect(owner,id,10,10);
    check(slot[1]==1000);
    bl4_xp_disarm();
#ifdef _WIN32
    check(MH_DisableHook(target)==MH_OK);
    expect(owner,id,10,10);
    // Single-threaded after the foreign-thread witness was joined. Disarm and
    // disable before removal; release owned metadata only after quiescence.
    check(MH_RemoveHook(target)==MH_OK);check(MH_Uninitialize()==MH_OK);
    expect(owner,id,10,10);
    check(continuation.release_after_quiescence());
    check(!continuation.registered());
    // Do not invoke the gateway directly after its process-lifetime resume
    // pointer is retired. This witness terminates with the DLL-equivalent core.
    expect(owner,id,10,10);
    // Exercise the actual production transition exports last: their native
    // continuation remains mapped until this disposable process terminates.
    check(prepare(fn->BeginAddress,fn->EndAddress,original.data(),body_size,fn->UnwindData,meta,meta_size)==1);
    u32 foreign_status=99;
    std::thread foreign([&]{foreign_status=enable_prepared();});foreign.join();
    check(foreign_status==0 && std::memcmp(body,original.data(),body_size)==0);
    // Only the worker invokes witness_award during transition; the main
    // thread does not read its non-atomic witness globals until join.
    auto transition_with_worker=[&](Discard action) {
        std::atomic<bool> stop{false},ready{false},good{true};
        std::thread worker([&]{
            do {
                if(dispatch(owner,id,10)!=10)good.store(false);
                ready.store(true);
            } while(!stop.load());
        });
        while(!ready.load())std::this_thread::yield();
        auto result=action();
        stop.store(true);worker.join();
        check(result==1 && good.load());
    };
    transition_with_worker(enable_prepared);
    check(std::memcmp(body,original.data(),body_size)!=0);
    expect(owner,id,10,10); // actual prepared DLL is initially disarmed
    check(arm_prepared(1,owner,track,slot[1],0,20,id)==1);
    expect(owner,id,10,20);expect(owner,id,10,10);
    transition_with_worker(disable_prepared);
    check(std::memcmp(body,original.data(),body_size)==0);
    expect(owner,id,10,10);
    check(arm_prepared(2,owner,track,slot[1],0,20,id)==0);
    check(disable_prepared()==1);check(enable_prepared()==0);check(discard()==2);
    std::cout<<checks<<" Windows MinHook entry gateway checks PASS\n";
#else
    std::cout<<checks<<" Linux compiled entry gateway checks PASS\n";
#endif
}
