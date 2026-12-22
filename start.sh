#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "Starting RailPulse AI backend on http://127.0.0.1:8000 ..."
(
  cd "$ROOT/backend"
  exec "$ROOT/backend/.venv/bin/uvicorn" main:app --host 127.0.0.1 --port 8000
) &
BACKEND_PID=$!

cleanup() {
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT

echo "Starting RailPulse AI frontend on http://localhost:5173 ..."
cd "$ROOT/frontend"
exec npm run dev
