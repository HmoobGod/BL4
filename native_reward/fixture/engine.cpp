#include "fixture.hpp"
#include <atomic>
static std::atomic<U64> count{0}, rolls{0};
#ifdef _MSC_VER
#define NOINLINE __declspec(noinline)
#else
#define NOINLINE __attribute__((noinline))
#endif
// Deliberately independent native consumer. No game data or game process.
extern "C" NOINLINE U64 fixture_reward(const Request* request) noexcept {
    count.fetch_add(1, std::memory_order_relaxed);
    if (!request) return 0;
    if (request->during_original) request->during_original();
    // Deterministic stand-in for a weighted native draw; count once per call.
    if (request->source==Source::quantity && request->roll_quantity)
        return rolls.fetch_add(1, std::memory_order_relaxed)%3==0?2:1;
    return request->value;
}
U64 original_calls() noexcept { return count.load(std::memory_order_relaxed); }
U64 native_rolls() noexcept { return rolls.load(std::memory_order_relaxed); }
