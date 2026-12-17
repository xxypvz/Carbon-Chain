#!/usr/bin/env bash
# Launcher for Carbon Chain on macOS / Linux.
cd "$(dirname "$0")" || exit 1
if [ -x ".venv/bin/python" ]; then
    PY=".venv/bin/python"
elif [ -x ".venv/Scripts/python.exe" ]; then
    PY=".venv/Scripts/python.exe"
else
    PY="python3"
fi
exec "$PY" -m src.main "$@"
