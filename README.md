# Lehrling — an AI apprentice in a GP practice

Grok Build Hackathon Vienna, 18.12.2026. Full spec: [TZ.md](TZ.md). Stage script: [docs/STAGE.md](docs/STAGE.md).

A practice assistant handles prescription refill requests in an old table-based program (PraxisDesk, no API) and explains why out loud.
Grok infers if → then rules, asks about the edge case, and the agent sits an exam in a sandbox.
It learns from the one case it missed, then earns trust: Lehrling → Geselle → Meister.
It does not diagnose. The doctor signs the prescription.

On stage, Mazed Percept-1 sees the agent window and speaks. Grok stays the text brain (rules and the exam).
Buttons work if the room is down. The spoken line is exactly `Run request 7003.`

## Run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
cp .env.example .env   # XAI_API_KEY, GROK_MODEL, GROK_MODEL_FAST, DOMAIN=med
# Stage voice: also MAZED_API_KEY, LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET
./run.sh               # http://localhost:8000/coach and /praxisdesk
```

Before a demo: coach → Menu → Reset demo. Do not press Reset cache.

## Check without a browser

```bash
DOMAIN=med .venv/bin/python scripts/golden_check.py golden/checks/med_lesson_rules.json
.venv/bin/python scripts/tail_logs.py --follow --level WARN
```

## Layout

- `app/` — FastAPI backend (Dev A: core; Dev B: grok, executor, voice, tools)
- `static/` — PraxisDesk, recorder, coach (Frontend), voice.js (Dev B)
- `domains/`, `golden/` — medicine config, refill requests, exam cases
- `contracts/` — JSON shapes and Python signatures
- `docs/buildlog/` — build journal per role
