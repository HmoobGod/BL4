// Run the actual candidate machine-code gateway in a harmless native host.
// Only the witness's own code and stack-owned fixture tracks are touched.
#include <MinHook.h>
#include <Windows.h>
#include <cstdio>
#include <cstdlib>
#include <thread>
using U64=unsigned long long;
using U32=unsigned int;
struct Snapshot { U64 rax,rcx,rdx,r8,r9,r10,r11,rbx,rdi,r14,flags,sp_before,sp_after,xmm0[2],xmm5[2],continuations; };
static_assert(sizeof(Snapshot)==144);
extern "C" U64 xp_witness(U64,U64,U64,U64,Snapshot*,U64);
extern "C" U64 xp_witness_thread();
extern "C" void xp_witness_site();
extern "C" void bl4_xp_gateway();
extern "C" U32 bl4_xp_configure(void*);
extern "C" U32 bl4_xp_arm(U64,U64,U64,U64,U32,U32);
extern "C" void bl4_xp_disarm();
extern "C" U64 bl4_xp_decide(U64,U64,U64,U64);
static unsigned checks=0;
static void check(bool ok) { ++checks; if(!ok) { std::fprintf(stderr,"XP native gateway check %u failed\n",checks); std::abort(); } }
static void run(U64 owner,U64* track,U64 delta,U64 expected,U64 cap,U64 align) {
    Snapshot s{}; const U64 p=reinterpret_cast<U64>(track); const U64 old=track[1];
    check(xp_witness(owner,p,delta,cap,&s,align)==old+expected);
    check(track[1]==old+expected);check(s.continuations==1);
    check(s.rax==cap);check(s.rcx==101);check(s.rdx==102);check(s.r8==103);
    check(s.r9==104);check(s.r10==105);check(s.r11==106);
    check(s.rbx==expected);check(s.rdi==owner);check(s.r14==p);
    check((s.flags & 0xcd5ULL)==0x445ULL); // arithmetic flags + DF; CMP equal, STC, STD
    check(s.sp_before==s.sp_after);check((s.sp_before&15)==(align?8ULL:0ULL));
    check(s.xmm0[0]==~0ULL && s.xmm0[1]==~0ULL);check(s.xmm5[0]==~0ULL && s.xmm5[1]==~0ULL);
}
int main() {
    U64 a[2]={0,1000},b[2]={0,2000};const U64 pa=reinterpret_cast<U64>(a);
    void* target=reinterpret_cast<void*>(&xp_witness_site);void* original=nullptr;
    check(xp_witness_thread()==GetCurrentThreadId());
    run(7,a,10,10,10000,0);run(7,a,10,10,10000,1);
    check(MH_Initialize()==MH_OK);
    check(MH_CreateHook(target,reinterpret_cast<void*>(&bl4_xp_gateway),&original)==MH_OK);
    check(original!=nullptr);check(bl4_xp_configure(original)==1);
    check(MH_EnableHook(target)==MH_OK);
    run(7,a,10,10,10000,0); // unarmed
    check(bl4_xp_arm(1,7,pa,a[1],0,20)==1);
    run(8,b,10,10,10000,0); // wrong track and owner
    run(7,a,10,20,10000,1);run(7,a,10,10,10000,0); // one token, no replay
    check(bl4_xp_arm(2,7,pa,a[1],1,30)==1);
    run(7,a,10,30,10000,0);
    check(bl4_xp_arm(3,7,pa,a[1],0,20)==1);
    std::thread foreign([&]{check(xp_witness_thread()==GetCurrentThreadId());run(7,b,10,10,10000,1);check(bl4_xp_decide(7,pa,10,10000)==10);check(bl4_xp_arm(4,7,pa,a[1],0,20)==0);});foreign.join();
    run(7,a,10,20,10000,1);
    check(bl4_xp_arm(4,7,pa,a[1],0,20)==1);bl4_xp_disarm();run(7,a,10,10,10000,0);
    check(bl4_xp_arm(5,7,pa,a[1],0,20)==1);run(7,a,10,10,a[1]+15,1); // cap hold
    bl4_xp_disarm();check(MH_DisableHook(target)==MH_OK);check(MH_RemoveHook(target)==MH_OK);
    run(7,a,10,10,10000,0);check(MH_Uninitialize()==MH_OK);
    std::printf("%u Windows native XP gateway checks PASS (off-game interior site)\n",checks);
}
