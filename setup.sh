#!/usr/bin/env bash
# One-time setup: backend venv (Python 3.10/3.11) + packages, and frontend npm packages.
# Usage: ./setup.sh [python-executable]
set -euo pipefail
cd "$(dirname "$0")"

PY="${1:-}"
if [ -z "$PY" ]; then
  for cand in python3.11 python3.10 python3 python; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(0 if sys.version_info[:2] in ((3,10),(3,11)) else 1)'; then
      PY="$cand"; break
    fi
  done
fi
if [ -z "$PY" ]; then
  echo "Python 3.10 or 3.11 is required (PaddlePaddle 2.6.2 has no wheels for 3.12+)." >&2
  echo "Install it, or pass its path: ./setup.sh /path/to/python3.11" >&2
  exit 1
fi

[ -d backend/.venv ] || "$PY" -m venv backend/.venv
if [ -x backend/.venv/bin/python ]; then VPY=backend/.venv/bin/python; else VPY=backend/.venv/Scripts/python.exe; fi
"$VPY" -m pip install --upgrade pip setuptools wheel
"$VPY" -m pip install -r backend/requirements.txt
# paddleocr pulls extra OpenCV builds; keep exactly one (headless)
"$VPY" -m pip uninstall -y opencv-python opencv-contrib-python opencv-python-headless
"$VPY" -m pip install --no-deps opencv-python-headless==4.11.0.86
# optional extras: failures here do not stop the app (pyzbar also needs: sudo apt install libzbar0)
"$VPY" -m pip install reportlab==5.0.1 pyzbar==0.1.9 google-genai==2.25.0 || true
"$VPY" -m pip install protobuf==3.20.2
[ -f backend/.env ] || cp backend/.env.example backend/.env

(cd frontend && { [ -f .env ] || cp .env.example .env; } && npm install)
echo
echo "Setup complete. Start the app with ./run_backend.sh and ./run_frontend.sh"
