#!/usr/bin/env bash
# Start Lehrling on http://localhost:8000 (no --reload on stage).
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  echo "No .venv. Run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/playwright install chromium" >&2
  exit 1
fi
source .venv/bin/activate
if [ ! -f .env ]; then
  echo "No .env. Copy .env.example to .env and set XAI_API_KEY." >&2
  exit 1
fi
if ! grep -qE '^XAI_API_KEY=.+' .env; then
  echo "XAI_API_KEY is empty in .env." >&2
  exit 1
fi
if grep -qE '^MAZED_API_KEY=.+' .env && grep -qE '^LIVEKIT_URL=wss://' .env && grep -qE '^LIVEKIT_API_KEY=.+' .env && grep -qE '^LIVEKIT_API_SECRET=.+' .env; then
  echo "Stage voice: Mazed Percept"
else
  echo "Stage voice: Grok. Mazed needs MAZED_API_KEY and LIVEKIT_URL / LIVEKIT_API_KEY / LIVEKIT_API_SECRET in .env." >&2
fi
echo "Coach:      http://localhost:8000/coach"
echo "FinanzDesk: http://localhost:8000/finanzdesk"
echo "Health:     http://localhost:8000/api/health"
exec uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
