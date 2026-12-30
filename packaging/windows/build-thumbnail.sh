#!/bin/sh
# Compila o provedor de miniaturas do Windows Explorer (SilkDrawThumb.dll).
# Requer o cross-compilador MinGW-w64 x86-64 (x86_64-w64-mingw32-g++-posix)
# e gera a DLL ao lado deste script.
set -eu
cd "$(dirname "$0")"
CXX="${MINGW_CXX:-x86_64-w64-mingw32-g++-posix}"
"$CXX" -O2 -shared -static -o SilkDrawThumb.dll SilkDrawThumb.cpp \
  -lgdiplus -lgdi32 -lole32 -loleaut32 -luuid -lshlwapi -ladvapi32
