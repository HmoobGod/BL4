#pragma once
// Narrow Windows x64 registration for a verified MinHook push-only prefix.
// Caller must own the disabled hook and prove quiescence before release.
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <cstdint>
#include <array>
struct PushPrefix {
    unsigned length=0, count=0;
    std::array<unsigned char,8> ends{}, registers{};
};
bool inspect_push_prefix(const void* target,const void* trampoline,PushPrefix& out);
class TrampolineUnwind {
    void* metadata_=nullptr;
    RUNTIME_FUNCTION function_{};
    DWORD64 base_=0;
    bool registered_=false;
public:
    TrampolineUnwind()=default;
    ~TrampolineUnwind();
    TrampolineUnwind(const TrampolineUnwind&)=delete;
    TrampolineUnwind& operator=(const TrampolineUnwind&)=delete;
    // Explicit lifecycle: no implicit deletion of a live function table.
    // Object must remain alive until release_after_quiescence succeeds.
    bool install(const void* target,const void* trampoline);
    bool release_after_quiescence();
    bool registered() const {return registered_;}
};
#endif
