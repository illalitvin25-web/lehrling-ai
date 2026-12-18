#!/usr/bin/env bash
# Start Lehrling on http://localhost:8000 (no --reload on stage).
set -euo pipefail
cd "$(dirname "$0")"
PORT="${PORT:-8000}"
if [ ! -d .venv ]; then
  echo "No .venv. Run: python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/playwright install chromium" >&2
  exit 1
fi
source .venv/bin/activate
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then
  echo "Python 3.12 or newer is needed (.venv has $(python3 --version 2>&1)). Recreate it: rm -rf .venv && python3.12 -m venv .venv" >&2
  exit 1
fi
if [ ! -f .env ]; then
  echo "No .env. Copy .env.example to .env and set XAI_API_KEY." >&2
  exit 1
fi
if ! grep -qE '^[[:space:]]*(export[[:space:]]+)?XAI_API_KEY=.+' .env; then
  echo "XAI_API_KEY is empty in .env." >&2
  exit 1
fi

# The previous ./run.sh keeps port 8000 after a new start fails to bind.
if command -v lsof >/dev/null 2>&1; then
  old=$(lsof -t -nP -iTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)
  if [ -n "$old" ]; then
    echo "Stopping the previous Lehrling on port $PORT."
    # shellcheck disable=SC2086
    kill $old 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do
      if ! lsof -t -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
        break
      fi
      sleep 0.3
    done
    if lsof -t -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
      echo "The previous process did not exit. Forcing it off port $PORT."
      # shellcheck disable=SC2086
      kill -9 $old 2>/dev/null || true
      sleep 0.2
    fi
  fi
fi

voice_report=$(python3 - << 'PY'
from pathlib import Path

vals = {}
for raw in Path(".env").read_text(encoding="utf-8").splitlines():
    line = raw.strip()
    if not line or line.startswith("#"):
        continue
    if line.startswith("export "):
        line = line[7:].strip()
    if "=" not in line:
        continue
    key, val = line.split("=", 1)
    val = val.split(" #")[0].strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
        val = val[1:-1].strip()
    vals[key.strip()] = val

need = ("MAZED_API_KEY", "LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET")
bad = []
for name in need:
    val = vals.get(name, "")
    if not val:
        bad.append(f"  {name}: empty")
    elif name == "LIVEKIT_URL" and not val.startswith("wss://"):
        bad.append(f"  {name}: not wss")
if bad:
    print("GROK")
    print("\n".join(bad))
else:
    print("MAZED")
PY
)
if [ "${voice_report%%$'\n'*}" = "MAZED" ]; then
  echo "Stage voice: Mazed Percept"
else
  echo "Stage voice: Grok. These lines in .env are not usable (values are not printed):" >&2
  printf '%s\n' "${voice_report#*$'\n'}" >&2
fi
echo "Coach:      http://localhost:$PORT/coach"
echo "PraxisDesk: http://localhost:$PORT/praxisdesk"
echo "Health:     http://localhost:$PORT/api/health"
exec uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
