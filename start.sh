#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
echo "Starting Lakshmi Research Intelligence (Backend :8000 + Frontend :5173)..."
(cd "$ROOT_DIR/backend" && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000) &
BACK_PID=$!
trap 'kill $BACK_PID 2>/dev/null || true' EXIT
cd "$ROOT_DIR/frontend" && npm run dev
