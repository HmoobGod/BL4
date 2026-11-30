# Native original-call fixture (development only)
This executable links the existing reward core to a real compiled synthetic consumer. It is not a new reward formula, BL4 hook, loader, DLL injector or SDKMOD. No game address or ABI is assumed. The synthetic request and scope fields are not evidence of the actual game implementation.

Linux uses the linker `--wrap=fixture_reward` boundary to intercept external calls, bypassing UnrealSDK. Windows uses the independently licensed MinHook v1.3.4 dependency, pinned to commit `c3fcafdc10146beb5919319d0683e44e3c30d537`, to hook only the executable's own synthetic function. The original implementation is called exactly once with the unchanged pointer; nested calls pass through; scope, generation and thread are checked before and after the original. Purchases, previews, mismatches, stale scope and reentry preserve the original result. The quantity fixture counts one deterministic weighted-draw stand-in per original call, then scales the resolved integer through the existing core. No RNG replay. The fixture's scope and thread witnesses are deliberately synthetic; do not use them as BL4 authentication.

Build and run on either supported host:

```
cmake -S native_reward/fixture -B build-fixture
cmake --build build-fixture --config Release
ctest --test-dir build-fixture -C Release --output-on-failure -V
```

Linux Release and ASan/UBSan Debug: 73 checks PASS each. Windows requires a native x64 build; the MinHook backend has not yet been executed when this source was authored. No third-party source or binaries are redistributed here; FetchContent obtains the original upstream dependency with its license retained in its source tree. Credit: Tsuda Kageyu and contributors, https://github.com/TsudaKageyu/minhook/tree/c3fcafdc10146beb5919319d0683e44e3c30d537 (BSD-2-Clause, including separately credited disassembler portions).

Actual BL4 consumer, native calling convention, build identity, ownership, source attribution, cap and lifecycle still need independent current-build evidence. The Windows test only validates hook/trampoline behavior in the fixture executable, not the game's behavior. No runtime game adapter, F8 change or playable package is introduced. Original R63 SDKMOD and R5 remain untouched.
