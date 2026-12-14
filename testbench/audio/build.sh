#!/usr/bin/env bash
# Build tone.exe, the private-audio self-test's Windows client (testbench/README.md,
# "Private audio"): a 32-bit console program, cross-compiled like the bench's other
# Windows parts (no CRT, import libraries from csdk/def/).
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
out="$here/build"
mkdir -p "$out"
exec 9>"$out/.build.lock"
flock 9

for lib in kernel32 winmm; do
    llvm-dlltool -m i386 --kill-at -d "$here/../../csdk/def/$lib.def" -l "$out/$lib.lib"
done
clang --target=i386-pc-windows-msvc -O2 -Wall -Wextra -ffreestanding -fno-builtin \
      -fno-stack-protector -mno-stack-arg-probe -c "$here/tone.c" -o "$out/tone.obj"
lld-link /subsystem:console /machine:x86 /nodefaultlib /entry:mainCRTStartup \
         /out:"$out/tone.exe" "$out/tone.obj" "$out/kernel32.lib" "$out/winmm.lib"
echo "built $out/tone.exe"
