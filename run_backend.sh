#!/usr/bin/env bash
# Start the FastAPI backend on http://localhost:8000
set -euo pipefail
cd "$(dirname "$0")/backend"
if [ -x .venv/bin/python ]; then PY=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then PY=.venv/Scripts/python.exe   # Git Bash on Windows
else echo "backend/.venv not found. Run ./setup.sh first." >&2; exit 1; fi
[ -f .env ] || cp .env.example .env
export PYTHONIOENCODING=utf-8
exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 "$@"
