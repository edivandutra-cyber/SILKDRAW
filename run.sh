#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r requirements.txt

# O plugin Qt "xcb" precisa da libxcb-cursor0, que falta em alguns Linux
# (ex.: Mint/Ubuntu). Se ela nao estiver no sistema, baixamos o pacote e
# extraimos SOMENTE dentro deste projeto (sem precisar de sudo).
if command -v ldconfig >/dev/null 2>&1 && ! ldconfig -p 2>/dev/null | grep -q libxcb-cursor; then
  mkdir -p .local-libs
  if [ ! -f .local-libs/usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0 ]; then
    (cd .local-libs && apt-get download libxcb-cursor0 >/dev/null 2>&1 && dpkg-deb -x libxcb-cursor0_*.deb .) || true
  fi
  export LD_LIBRARY_PATH="$PWD/.local-libs/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

python main.py
