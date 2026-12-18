# Hand-in (cursoraustria.com/submit)

Answers to paste into the form. Nothing left to fill in.

## One line

Lehrling is an AI apprentice for a GP practice: you show it a few prescription refill requests and say why, it turns that into rules, passes an exam in a sandbox, and only then works real requests, asking when it meets something it has never seen.

## What it does

- A practice assistant works refill requests in PraxisDesk, an old table program with no API, and explains each decision out loud.
- Grok turns the clicks and the spoken reasons into if → then rules and asks about the edge case ("exactly 180 days?").
- The agent sits an exam of 12 past requests in a sandbox browser. It fails one (C9, a neighbour asking for a patient's prescription), the human explains it once, and it passes 12/12.
- Trust is earned: Lehrling → Geselle (exam passed, asks before every action) → Meister (approvals in a row). It never diagnoses; the doctor signs.
- A judge can add a rule in plain words and sees which exam decisions it changes before accepting it.
- Everything it does is in a journal and can be undone.

## How it works

- FastAPI server; PraxisDesk and the coach are plain HTML.
- The agent clicks the real PraxisDesk page with Playwright, as a person would.
- Rules are checked by our own engine, not by the model, so every decision has a rule id and a sentence that explains it.
- Grok: `grok-4.5` learns the rules (with validation and a self-check against the shown cases). `grok-4.20-0309-non-reasoning` answers questions, teaches the missed case, and writes a judge rule. `grok-voice-latest` is the fallback voice.
- Stage voice: Mazed Percept-1 in a LiveKit room sees the agent window and calls the same 14 tools as the buttons. The same tools are also served as an MCP server on `/mcp`.

## How we built it with Grok Build

- `grok-4.5` learns the rules from the lesson. A rule is kept only if it validates and explains the cases we showed.
- `grok-4.20-0309-non-reasoning` answers the lesson question, learns the one exam case we got wrong, and turns a judge's sentence into one rule.
- `grok-voice-latest` speaks only if the LiveKit room is down. On stage, Mazed Percept-1 sees the agent window.
- Cursor agents wrote the coach, the voice path, and the integration. Of 116 commits, 47 are from Cursor agents, 18 from Claude, and the rest from the team. Each role merged through pull requests.
- At 13:45 the demo switched from accounting to a GP practice. The core did not change: every domain fact lives in `domains/*.json`, so the same engine ran medicine.

## Proof

- `scripts/e2e.py` on medicine with real Grok and real Playwright clicks: 13/13 on a cold Grok cache (53 s), then 13/13 twice more on the final main at 17:40. `scripts/reset_check.py` 11/11, reset in 32 ms.
- The 3-minute stage script ([STAGE.md](STAGE.md)) ran end to end with `scripts/stage_screens.py`; screenshots of each step are in [screens/](screens/).
- `scripts/golden_check.py`: 12/12. Adaptivity tests in [BUILD_SUMMARY.md](BUILD_SUMMARY.md).

## Demo

- Live demo, 5–7 minutes. Script: [STAGE.md](STAGE.md). We rehearse the 3-minute version. If the slot is longer, the 5-minute version adds requests 7002, 7001, Undo, and a judge's own case.
