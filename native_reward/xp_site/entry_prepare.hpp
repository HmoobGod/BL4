#pragma once
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <cstdint>
// Preparation leaves the target unpatched. Caller supplies the independently
// checked private receipt. Activation still requires external earned-source proof.
extern "C" __declspec(dllexport) std::uint32_t bl4_xp_prepare_entry(std::uint32_t begin, std::uint32_t end,
    const unsigned char* body, std::uint32_t body_size, std::uint32_t unwind,
    const unsigned char* unwind_bytes, std::uint32_t unwind_size);
extern "C" __declspec(dllexport) std::uint32_t bl4_xp_discard_prepared_entry();
extern "C" __declspec(dllexport) std::uint32_t bl4_xp_enable_prepared_entry();
extern "C" __declspec(dllexport) std::uint32_t bl4_xp_disable_prepared_entry();
#endif
