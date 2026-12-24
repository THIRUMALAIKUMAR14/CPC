#!/usr/bin/env bash
# Start the React dashboard on http://localhost:5173
set -euo pipefail
cd "$(dirname "$0")/frontend"
[ -f .env ] || cp .env.example .env
[ -d node_modules ] || npm install
exec npm run dev -- --port 5173 --strictPort "$@"
