#!/usr/bin/env bash
# Lanca o SilkDraw direto (usado pelo atalho da Area de trabalho).
cd "$(dirname "$0")" || exit 1

if [ ! -x ".venv/bin/python" ]; then
  exec ./run.sh
fi

# Biblioteca de cursor do X11 embarcada (necessaria em alguns Linux)
export LD_LIBRARY_PATH="$PWD/.local-libs/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

exec .venv/bin/python main.py "$@"
