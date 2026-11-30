#!/bin/sh
# Cross-link the candidate without an SDK or a game install. Not an installer.
set -eu
cd "$(dirname "$0")"
out=${1:?absolute output directory required}
mkdir -p "$out"
for src in decision.cpp ../reward_core.cpp; do
    name=$(basename "$src" .cpp)
    clang++ --target=x86_64-pc-windows-msvc -std=c++17 -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -fno-stack-protector -mgeneral-regs-only -c "$src" -o "$out/$name.obj"
done
clang --target=x86_64-pc-windows-msvc -c gateway.S -o "$out/gateway.obj"
lld-link /dll /noentry /nodefaultlib /machine:x64 /timestamp:0 /export:bl4_xp_gateway /out:"$out/bl4_xp_candidate.dll" "$out/decision.obj" "$out/reward_core.obj" "$out/gateway.obj"
llvm-objdump -d "$out/bl4_xp_candidate.dll" > "$out/disassembly.txt"
if grep -Ei '\b(xmm|ymm|zmm|mm)[0-9]+\b|\b(fld|fst|fxsave|xsave)' "$out/disassembly.txt"; then
    echo 'Unexpected vector/FPU instructions; do not use gateway' >&2; exit 1
fi
