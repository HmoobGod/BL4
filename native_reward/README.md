# Native reward core (development-only)
Independent calculation component; no game hook, patch, injector, save code or third-party bytes. The host must establish exact supported executable/build, authoritative local offline scope, current owner/epoch/thread, correct original native calculation and native cap. It must supply the same six required flags in both ABI structures; the library cannot establish these facts itself. Call once at the verified calculation boundary, not at delivery. Never install this DLL alone or infer a game ABI from this ABI. The integer rounding policy is provisional until actual award semantics are established. Loot quantity operates on an already resolved integer, not a weighted distribution; it does not reroll. Unknown or invalid contexts return the original value. No game execution performed.

`python native_reward/test_core.py` compiles and exercises the Linux library (625 checks). Windows x64 build using Clang and lld-link:

```
clang++ --target=x86_64-pc-windows-msvc -std=c++17 -O2 -ffreestanding -fno-exceptions -fno-rtti -fno-stack-protector -Wall -Wextra -Werror -c native_reward/reward_core.cpp -o reward_core.obj
lld-link /dll /noentry /nodefaultlib /machine:x64 /out:reward_core.dll reward_core.obj
```

The PE DLL was cross-linked and export/import tables inspected, not executed on Windows. The R63 SDKMOD remains unchanged. Next: independently establish a build-specific native calculation adapter and original-call semantics, exact source/owner/cap, lifecycle and cleanup; wire F8 only once that adapter is independently testable. Do not derive proprietary hook code from restricted packages or adopt their level cap/save conversion.
