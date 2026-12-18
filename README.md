# Lehrling — an AI apprentice for accounts payable

Grok Build Hackathon Vienna, 18.12.2026. Full spec: [TZ.md](TZ.md). Role prompts: [PROMPTS.md](PROMPTS.md). Contracts: [contracts/README.md](contracts/README.md).

The accountant processes incoming invoices in an old table-based program (FinanzDesk, no API) and explains *why* by voice.
Grok infers if → then rules, asks about edge cases, the agent passes an exam in a sandbox, learns from its mistake,
and earns trust step by step: Lehrling → Geselle → Meister.

## Run
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/playwright install chromium
cp .env.example .env   # set XAI_API_KEY, GROK_MODEL, GROK_MODEL_FAST
./run.sh               # http://localhost:8000/coach and /finanzdesk
```

## Check without a browser
```bash
.venv/bin/python scripts/golden_check.py data/skill.json   # rules engine on the 12 exam cases
.venv/bin/python scripts/tail_logs.py --follow --level WARN
```

## Layout
- `app/` — FastAPI backend (Dev A: core; Dev B: grok, executor, voice, tools)
- `static/` — FinanzDesk, recorder, coach (Frontend), voice.js (Dev B)
- `domains/`, `golden/` — domain config, invoices, exam cases, live invoices
- `contracts/` — JSON shapes and Python signatures
- `docs/buildlog/` — build journal per role
