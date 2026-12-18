# Lehrling — an AI apprentice in a GP practice

Grok Build Hackathon Vienna, 18.12.2026. Full spec: [TZ.md](TZ.md). Stage script: [docs/STAGE.md](docs/STAGE.md).

A practice assistant handles prescription refill requests in an old table-based program (PraxisDesk, no API) and explains why out loud.
Grok infers if → then rules, asks about the edge case, and the agent sits an exam in a sandbox.
It learns from the one case it missed, then earns trust: Lehrling → Geselle → Meister.
It does not diagnose. The doctor signs the prescription.

On stage, Mazed Percept-1 sees the agent window and speaks. Grok stays the text brain (rules and the exam).
Buttons work if the room is down. The spoken line is exactly `Run request 7003.`

## Run

You need Python 3.12 or newer (we run 3.14; the macOS system Python 3.9 is too old) and an xAI API key
with access to the two models in `.env.example` (change `GROK_MODEL` / `GROK_MODEL_FAST` if yours differ).

```bash
python3 -m venv .venv  # or python3.12 / python3.13 / python3.14
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
cp .env.example .env   # set XAI_API_KEY; the rest can stay as it is
# Optional stage voice: MAZED_API_KEY, LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET
./run.sh               # http://localhost:8000/coach and /praxisdesk; another port: PORT=8010 ./run.sh
```

Checked on a fresh clone (Python 3.14, only `XAI_API_KEY` set): `pip install` about 20 s; `scripts/e2e.py` passes 13/13 in 96 s with an empty Grok cache.

## Try it (about 5 minutes)

1. Open the coach `http://localhost:8000/coach` on the left and PraxisDesk `http://localhost:8000/praxisdesk` on the right.
   A separate Chromium window titled **Lehrling agent** also opens: it is the agent's own browser, it clicks by itself.
2. Yellow hints show every step (press **H** to hide them). Coach → **Start lesson**. In PraxisDesk type `5001` in Request no,
   press Tab, click the phrase chip, click **Approve refill**; `5002` → **Book appointment**; `5003` → **Check interactions** → **Approve refill**.
3. Coach → **Stop and learn**. The first time this is a live Grok call (5–50 s). The same lesson later comes from `data/grok_cache`.
4. Answer Lehrling's question with the **Use:** button → **Answer**. **Start exam**: 11/12, C9 fails. Under it **Use:** → **Teach**: 12/12, Geselle.
5. Judge rule: **Use:** → **Propose rule** → the card shows that only C12 changes → **Accept**. Real work: click **7003** → Send to doctor → Approve.
6. Voice without LiveKit keys is Grok: coach → **Start voice**, allow the microphone, hold **SPACE** (or Hold to talk) and ask "What did you learn?".
   With the LiveKit keys set, the voice is Mazed Percept-1.

Start again any time: coach → Menu → **Reset demo**. Do not press Reset cache (it empties the Grok cache).
The full scenario without clicking: `.venv/bin/python scripts/e2e.py` (needs the server running; other port: `APP_BASE=http://127.0.0.1:8010`).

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
