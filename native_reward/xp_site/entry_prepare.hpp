#pragma once
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <cstdint>
// Preparation only: the target remains unpatched and the decision gate is
// never configured. Caller supplies the independently checked private receipt.
extern "C" __declspec(dllexport) std::uint32_t bl4_xp_prepare_entry(std::uint32_t begin, std::uint32_t end,
    const unsigned char* body, std::uint32_t body_size, std::uint32_t unwind,
    const unsigned char* unwind_bytes, std::uint32_t unwind_size);
extern "C" __declspec(dllexport) std::uint32_t bl4_xp_discard_prepared_entry();
#endif
