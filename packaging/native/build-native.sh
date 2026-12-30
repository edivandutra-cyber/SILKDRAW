#!/bin/sh
# Compila o nucleo nativo de rastreamento para Linux e Windows (x64).
# Linux: g++ com -static-libstdc++/-static-libgcc.
# Windows: MinGW-w64 x86-64 (MINGW_CXX, padrao x86_64-w64-mingw32-g++-posix).
set -eu
cd "$(dirname "$0")/../.."
mkdir -p app/assets/native/linux-x86_64 app/assets/native/windows-x64
g++ -O3 -std=c++17 -shared -fPIC -static-libstdc++ -static-libgcc \
  -o app/assets/native/linux-x86_64/libsilkdrawtrace.so \
  packaging/native/SilkDrawTrace.cpp
CXX="${MINGW_CXX:-x86_64-w64-mingw32-g++-posix}"
"$CXX" -O2 -std=c++17 -shared -static \
  -o app/assets/native/windows-x64/SilkDrawTrace.dll \
  packaging/native/SilkDrawTrace.cpp
