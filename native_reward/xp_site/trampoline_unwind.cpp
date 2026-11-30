#include "trampoline_unwind.hpp"
#ifdef _WIN32
#include <cstring>
#include <limits>
#include <algorithm>
#include <cstdlib>
namespace {
using u8=unsigned char;
using addr=std::uintptr_t;
bool readable(const void* p,std::size_t n) {
    if(!p||!n)return false;
    MEMORY_BASIC_INFORMATION m{};
    if(!VirtualQuery(p,&m,sizeof(m))||m.State!=MEM_COMMIT||
       (m.Protect&(PAGE_GUARD|PAGE_NOACCESS)))return false;
    const auto prot=m.Protect&0xff;
    if(prot!=PAGE_READONLY&&prot!=PAGE_READWRITE&&prot!=PAGE_WRITECOPY&&
       prot!=PAGE_EXECUTE_READ&&prot!=PAGE_EXECUTE_READWRITE&&prot!=PAGE_EXECUTE_WRITECOPY)return false;
    const auto offset=reinterpret_cast<addr>(p)-reinterpret_cast<addr>(m.BaseAddress);
    return offset<m.RegionSize && n<=m.RegionSize-offset;
}
bool nonvolatile(unsigned r) {return r==3||r==5||r==6||r==7||r>=12;}
bool fits(addr a,addr b) {return (a>b?a-b:b-a)<=0xffff0000ULL;}
void* nearby(addr code) {
    // Bounded attempt to allocate metadata within the same 32-bit RVA span.
    auto p=VirtualAlloc(nullptr,4096,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE);
    if(p&&fits(code,reinterpret_cast<addr>(p)))return p;
    if(p)VirtualFree(p,0,MEM_RELEASE);
    SYSTEM_INFO si{};GetSystemInfo(&si);const auto g=static_cast<addr>(si.dwAllocationGranularity);
    const auto aligned=code-code%g;
    for(addr d=g;d<=0x1000000;d+=g) {
        for(int sign:{-1,1}) {
            if(sign<0&&d>aligned)continue;
            auto a=sign<0?aligned-d:aligned+d;
            if(a<reinterpret_cast<addr>(si.lpMinimumApplicationAddress)||a>reinterpret_cast<addr>(si.lpMaximumApplicationAddress))continue;
            p=VirtualAlloc(reinterpret_cast<void*>(a),4096,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE);
            if(p)return p;
        }
    }
    return nullptr;
}
}
bool inspect_push_prefix(const void* target,const void* trampoline,PushPrefix& out) {
    out={};
    if(target==trampoline||!readable(target,16)||!readable(trampoline,32))return false;
    DWORD64 base=0;
    auto fn=RtlLookupFunctionEntry(reinterpret_cast<DWORD64>(target),&base,nullptr);
    if(!fn||base+fn->BeginAddress!=reinterpret_cast<DWORD64>(target)||fn->EndAddress<=fn->BeginAddress)return false;
    const auto* info=reinterpret_cast<const u8*>(base+fn->UnwindData);
    if(!readable(info,4)||info[0]!=1||info[3]!=0||!readable(info,4+2*info[2]))return false;
    // Only v1, no exception handler/chaining/frame pointer, and only PUSH_NONVOL
    // or ALLOC_SMALL unwind records. Unknown forms deliberately refuse.
    const auto* t=static_cast<const u8*>(target);const auto* b=static_cast<const u8*>(trampoline);
    PushPrefix p{};unsigned seen=0;
    while(p.length<5) {
        unsigned reg=0;
        if(t[p.length]==0x41){reg=8;++p.length;}
        if(t[p.length]<0x50||t[p.length]>0x57)return false;
        reg+=t[p.length++]-0x50;
        if(!nonvolatile(reg)||(seen&(1u<<reg))||p.count>=p.ends.size())return false;
        seen|=1u<<reg;p.ends[p.count]=static_cast<u8>(p.length);p.registers[p.count++]=static_cast<u8>(reg);
    }
    if(p.length>info[1]||p.length>=fn->EndAddress-fn->BeginAddress||std::memcmp(t,b,p.length))return false;
    unsigned matched=0,last=256;
    for(unsigned i=0;i<info[2];++i) {
        const unsigned offset=info[4+2*i],op=info[5+2*i]&15,reg=info[5+2*i]>>4;
        if(!offset||offset>=last||offset>info[1]||(op!=0&&op!=2))return false;
        last=offset;
        if(offset<=p.length) {
            if(op!=0||matched>=p.count)return false;
            const auto idx=p.count-1-matched++;
            if(offset!=p.ends[idx]||reg!=p.registers[idx])return false;
        }
    }
    if(matched!=p.count)return false;
    const u8 jump[]={0xff,0x25,0,0,0,0};
    if(std::memcmp(b+p.length,jump,sizeof(jump)))return false;
    addr destination=0;std::memcpy(&destination,b+p.length+sizeof(jump),sizeof(destination));
    if(destination!=reinterpret_cast<addr>(target)+p.length)return false;
    // The relay and pointer literal are not executable instructions in this table.
    out=p;return true;
}
TrampolineUnwind::~TrampolineUnwind() { if(registered_||metadata_)std::abort(); }
bool TrampolineUnwind::install(const void* target,const void* trampoline) {
    if(registered_||metadata_)return false;
    PushPrefix p{};if(!inspect_push_prefix(target,trampoline,p))return false;
    const auto code=reinterpret_cast<addr>(trampoline);
    DWORD64 prior=0;if(RtlLookupFunctionEntry(code,&prior,nullptr))return false;
    metadata_=nearby(code);if(!metadata_)return false;
    const auto data=reinterpret_cast<addr>(metadata_);
    base_=std::min(code,data);
    auto* m=static_cast<u8*>(metadata_);
    // Include the continuation jump in the relocated prologue region: it
    // changes no stack state, and must not be mistaken for a return epilogue.
    m[0]=1;m[1]=static_cast<u8>(p.length+6);m[2]=static_cast<u8>(p.count);m[3]=0;
    for(unsigned i=0;i<p.count;++i) {
        const auto j=p.count-1-i;m[4+2*i]=p.ends[j];m[5+2*i]=static_cast<u8>(p.registers[j]<<4);
    }
    function_.BeginAddress=static_cast<DWORD>(code-base_);
    function_.EndAddress=static_cast<DWORD>(code-base_+p.length+6);
    function_.UnwindData=static_cast<DWORD>(data-base_);
    DWORD old=0;
    if(!VirtualProtect(metadata_,4096,PAGE_READONLY,&old)||!RtlAddFunctionTable(&function_,1,base_)) {
        VirtualFree(metadata_,0,MEM_RELEASE);metadata_=nullptr;return false;
    }
    registered_=true;return true;
}
bool TrampolineUnwind::release_after_quiescence() {
    if(!registered_)return metadata_==nullptr;
    if(!RtlDeleteFunctionTable(&function_))return false;
    registered_=false;
    if(!VirtualFree(metadata_,0,MEM_RELEASE))return false;
    metadata_=nullptr;return true;
}
#endif
