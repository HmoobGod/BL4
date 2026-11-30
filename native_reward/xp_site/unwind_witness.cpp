// Windows runtime validation on a harmless off-game function.
#include "trampoline_unwind.hpp"
#include <MinHook.h>
#include <cstdlib>
#include <iostream>
#include <cstring>
#include <algorithm>
using u64=unsigned long long;
extern "C" u64 unwind_witness_target(u64,u64,u64);
using Fn=u64(*)(u64,u64,u64);
static Fn original=nullptr;
static unsigned calls=0,checks=0;
static void check(bool b) {++checks;if(!b){std::cerr<<"unwind check failed: "<<checks<<'\n';std::abort();}}
static u64 detour(u64 a,u64 b,u64 c){++calls;return original(a,b,c);}
int main(){
    auto target=reinterpret_cast<void*>(&unwind_witness_target);void* trampoline=nullptr;
    check(MH_Initialize()==MH_OK);
    check(MH_CreateHook(target,reinterpret_cast<void*>(&detour),&trampoline)==MH_OK);

    PushPrefix p{};check(inspect_push_prefix(target,trampoline,p));
    check(p.count==3&&p.length==5);
    // Negative: a fake copied prefix with a wrong continuation must not register.
    alignas(8) unsigned char bogus[32]{};std::memcpy(bogus,trampoline,19);bogus[11]^=1;
    PushPrefix bad{};check(!inspect_push_prefix(target,bogus,bad));
    TrampolineUnwind table;
    // Original MinHook jump must be rejected by the real OS boundary test.
    check(!table.install(target,trampoline));check(!table.registered());
    DWORD64 rejected_base=0;check(!RtlLookupFunctionEntry(reinterpret_cast<DWORD64>(trampoline),&rejected_base,nullptr));
    check(table.install_owned(target,trampoline));check(!table.install_owned(target,trampoline));
    check(table.owned_code()!=nullptr&&table.owned_code()!=trampoline);
    original=reinterpret_cast<Fn>(table.owned_code());
    const auto code=reinterpret_cast<DWORD64>(table.owned_code());
    const u64 saved[]={0x1234,0x5678,0x9abc};
    // Real Windows virtual unwind at every instruction boundary, including the
    // absolute continuation jump. Stack/register state modeled explicitly.
    for(unsigned n=0;n<=p.count+1;++n){
        const auto pushed=std::min(n,p.count);
        alignas(16) u64 stack[64]{};auto* top=stack+32;*top=0x12345678;
        CONTEXT ctx{};ctx.ContextFlags=CONTEXT_FULL;ctx.Rip=code+(n>p.count?p.length+7:(n?p.ends[n-1]:0));
        ctx.Rsp=reinterpret_cast<DWORD64>(top-pushed);
        ctx.R12=saved[0];ctx.R13=saved[1];ctx.Rbx=saved[2];
        for(unsigned i=0;i<pushed;++i)top[-static_cast<int>(i)-1]=saved[i];
        if(n>0)ctx.R12=0;if(n>1)ctx.R13=0;if(n>2)ctx.Rbx=0;
        DWORD64 base=0;auto f=RtlLookupFunctionEntry(ctx.Rip,&base,nullptr);check(f!=nullptr);
        PVOID handler=nullptr;DWORD64 frame=0;
        RtlVirtualUnwind(0,base,ctx.Rip,f,&ctx,&handler,&frame,nullptr);
        check(ctx.Rip==*top);check(ctx.Rsp==reinterpret_cast<DWORD64>(top+1));
        check(ctx.R12==saved[0]&&ctx.R13==saved[1]&&ctx.Rbx==saved[2]);
    }
    check(MH_EnableHook(target)==MH_OK);check(unwind_witness_target(1,2,42)==42&&calls==1);
    check(MH_DisableHook(target)==MH_OK);check(unwind_witness_target(1,2,43)==43&&calls==1);
    // Single-threaded witness has no in-flight trampoline calls or stack walk.
    check(table.release_after_quiescence());check(!table.registered());
    DWORD64 base=0;check(RtlLookupFunctionEntry(code,&base,nullptr)==nullptr);
    check(MH_RemoveHook(target)==MH_OK);check(MH_Uninitialize()==MH_OK);
    std::cout<<checks<<" Windows relocated prologue unwind checks PASS\n";
}
