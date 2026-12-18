# Lehrling — build summary

Grok Build Hackathon Vienna, 18.12.2026. Team of three: Dev A (core and integration), Dev B (Grok, executor, voice), Frontend (desks and coach).
Lehrling is an AI apprentice. A human does the work in an ordinary office app and explains it out loud. Grok turns that into rules and asks about the edge case. The agent takes an exam in a sandbox, learns from its mistakes, moves up from Lehrling to Geselle to Meister, and asks when it meets something it has never seen.

Detailed logs: [Dev A](buildlog/dev-a.md) · [Dev B](buildlog/dev-b.md) · [Frontend](buildlog/frontend.md). The spec is [TZ.md](../TZ.md).

## Timeline

| Time | What worked |
|---|---|
| **13:30** | Core on accounting (FinanzDesk, `DOMAIN=erp`): logs and health (M0), server, SSE and state (M1), rule engine with "unsure → ask" (M3), learning code with validation and self-check (M4), policy (M7), exam and re-check (M8). Golden check 11/12 → 12/12, offline. FinanzDesk and the lesson recorder merged (PR #1, #2). Dev B's Grok client, Playwright executor, voice relay and 14 agent tools were written on a branch, not yet in main. No xAI key yet. |
| **13:45** | **Domain change: accounting → medicine.** PraxisDesk, prescription refill requests (`domains/med.json`, golden set 11/12 → 12/12). TZ v5 at 13:55 made medicine the only domain. Because all domain logic was already in `domains/*.json` and `golden/*`, the core code did not change. Only the texts got a domain noun ("request" instead of "invoice"). |
| **14:20** | Dev B merged. Real Grok wired: `grok-4.5` for learning (grok-4.7 took 98–124 s per lesson, too slow for a stage), fast non-reasoning model first, main model as fallback. Learning verified three times on real Grok. Judge rule with impact (M5). PraxisDesk and coach merged (PR #4–#9). The whole medical flow ran in the visible agent browser: lesson → exam 11/12 → C9 → 12/12 → judge rule → live requests. |
| **14:50** | Stage run-through with the coach buttons; problems listed and sent to Frontend and Dev B; Dev A's share fixed (teaching question, readable exam tiles, undo text). Adaptivity tests passed (below). Cold start, `e2e.py` on an empty Grok cache: 13/13 in 52 s. |
| **15:05** (checkpoint 15:15) | Frontend's answer field and the explanation field under a failed exam case merged and checked in the coach. Voice checked end to end on `/ws/voice`. Reset demo ≤ 3 s, verified twice. Grok cache warmed on the stage lesson: Stop & Learn after reset 4 ms. |

## What changed and why

- **Accounting → medicine (decided at 13:40, TZ v5 at 13:55).** Medicine is the stronger case: a mistake is expensive, a doctor's signature is mandatory, and "I don't know, so I ask" is obviously the right behaviour. Accounting and support were removed completely from the spec. The erp files stay in the repo as proof that the core is domain-free.
- **Mazed postponed.** The Mazed key arrived, but the API was not published (docs "coming soon", no base URL). The TZ then described Mazed as Percept-1 via LiveKit. Dev B built `app/percept_agent.py` with the same 14 tools, but there are no LiveKit credentials, so it never started. The demo uses Grok Voice (`VOICE_PROVIDER=grok`). Mazed can be switched on by environment variables only.
- **Model choice.** The newest reasoning model was too slow. `grok-4.5` gives 15–70 s per lesson, the fast model about 5 s. The fast answer is accepted only if it passes validation, the self-check, asks a question, and uses a default action the master actually clicked. An early fast-only attempt produced overfitted rules (golden 8–10/12), which is why these checks exist.
- **Judge rules are placed by code, not by Grok:** right after the reject rules, so a judge's "always go to the doctor" cannot override a hard rejection.
- **Unseen values:** the agent asks about every value it has never seen, but not when its decision is already a cautious one (reject, doctor, appointment).
- **Learning takes ~39 s on a cold cache with the main model.** We kept it and fill the pause with the pitch; on stage it comes from the warmed cache.

## Results

**e2e (`scripts/e2e.py`, DOMAIN=med, real Grok, real Playwright clicks):**

| Run | Result | Time |
|---|---|---|
| cold cache | 13/13 | 52 s (learning 4.8 s on the fast model) |
| warm cache | 13/13 | 34 s |
| stage lesson after reset | all Grok calls from cache | Stop & Learn 4 ms, exam 13.2 s, live requests 2.5 s each |

**Adaptivity tests (TZ 16), all live:**

| Test | Result |
|---|---|
| Different lesson (5002 approved + "Cholesterol pills are fine without a visit") | different rules, no 180-day rule; exam 7/12, failed C2, C4, C6, C9, C10 |
| Judge rule not in the hints ("more than 3 other medications → doctor") | affects only C6; after accepting, re-check 12/12 |
| Judge's own case: 6001 with a dose change | the agent asks, naming both unseen values |
| Judge's own case: 6001 at age 90, after "over 75 → doctor" | Send to doctor, no question |
| Cold start (cache cleared) | e2e 13/13 |
| `grep` for case numbers and names in `app/` | only two docstrings; no rules or decisions for specific cases in code |

**Voice:** "What did you learn?" → `get_state` in 0.8 s and a spoken answer; "Approve." while the agent waits → `decide` in 2.4 s, the request is approved in the journal. The fallback (`/api/voice/fallback`) handles approve / reject / undo / answers; free questions like "What did you learn?" are not covered there.

**Reset demo:** 31–112 ms. After it: Lehrling, empty journal, no rules, no overrides, no exam, conversation idle, Grok cache kept (`scripts/reset_check.py`).

## Known gaps (as of 15:05)

- Dev B: Lehrling's refusal and "I will … Should I go ahead?" are not yet shown in the coach stream without voice; executor messages are noisy.
- Frontend: the failed case and the judge-rule card still show raw codes; the "Agent · live" stream keeps old lines after reset until the page is reloaded.
- The fallback voice does not understand free questions.
