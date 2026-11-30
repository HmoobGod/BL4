#pragma once
#include <cstdint>
// Test-only ABI of the synthetic engine. Not the BL4 native ABI.
using U64 = unsigned long long;
using U32 = unsigned int;
enum class Source : U32 { earned=1, quantity=2, probability=3, purchase=4, preview=5 };
struct Request {
    U64 owner, epoch, value, cap;
    U32 lane;
    Source source;
    void (*during_original)();
    bool roll_quantity=false;
};
extern "C" U64 fixture_reward(const Request*) noexcept;
U64 dispatch(const Request*) noexcept;
U64 original_calls() noexcept;
U64 native_rolls() noexcept;
