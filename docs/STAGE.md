# Stage cheat sheet

The Grok cache only answers **word for word the same text**. Say or type exactly what is below. Different words mean a live Grok call (3–20 s).

## Screen

- **Left half:** coach `http://localhost:8000/coach`.
- **Right half:** PraxisDesk. For the lesson it is the master's tab `http://localhost:8000/praxisdesk`. From the exam on, the agent's own browser window (Playwright, `AGENT_WINDOW=960,0,960,1040`) takes the right half and clicks by itself.
- Before going on stage: coach → `Menu ⋯` → **Reset demo**. Do **not** press Reset cache.

## Lesson (in PraxisDesk)

For each request: type the number in **Request no**, press Tab, click the phrase chip (or say it), then click the buttons.

| Request | Say / chip (exactly) | Buttons |
|---|---|---|
| 5001 | Same blood pressure pill and we saw her two months ago — I approve the refill. | Approve refill |
| 5002 | If we haven't seen the patient for more than six months, they need an appointment first. | Book appointment |
| 5003 | She takes other medications, so I check interactions first, then I approve. | Check interactions → Approve refill |

Then coach → **Stop & Learn** ("Thinking with Grok…", from cache under 1 s).

## Answer to "exactly 180 days?" (field "Your answer")

> Only more than 180 days needs an appointment. Exactly 180 days is still fine.

## Explanation for C9 (field under the failed case)

> We only refill for the patient themselves. If someone else asks, I reject it — that's patient data protection.

## Judge rule (step 4, field "Rule")

| Rule | Changes in the exam | Live |
|---|---|---|
| **Patients over 75 always go to the doctor** (main) | only C12: Approve refill → Send to doctor | 7003 → Send to doctor |
| Patients under 40 need an appointment for every refill (spare) | only C11 | — |
| Controlled substances always go to the doctor (spare) | no exam case changes | 7001 → Send to doctor |

Only the main rule is warmed in the cache. A spare rule is a live Grok call (~3 s).

## Order of buttons (3-minute main version)

1. Coach: **Start lesson**.
2. PraxisDesk: 5001, 5002, 5003 as in the table.
3. Coach: **Stop & Learn** → 3 rules, "Otherwise: Approve refill", question about 180 days.
4. **Your answer** → the answer text → Answer.
5. Real work: click **7004** → "Locked: Lehrling has not passed the exam."
6. **Start exam** → the agent window clicks 12 cases (~15 s) → **11/12**, C9 red, field table, "I did: Approve refill / Master expected: Reject".
7. Under the failed case: **Your explanation** → the C9 text → Teach → **12/12**, Geselle (~5 s).
8. Judge rule: type the main rule → **Propose rule** → card "C12 Approve refill → Send to doctor, Live: 7003 → Send to doctor" → **Accept**.
9. **7003** → "I will: Send to doctor · because Patients over 75 always go to the doctor" → Approve.

## Timing

| Length | What |
|---|---|
| **2 min** | Full lesson 5001–5003 → Stop & Learn → answer → exam 11/12 → C9 explanation → 12/12, Geselle. Skip the 7004 lock (step 5) and the judge rule (steps 8–9). |
| **3 min** | Main version, steps 1–9. |
| **5 min** | Main + **7002** (a third party asks → Reject, "because …third party…") + **7001** (opioid, controlled: "I've never seen … What should I do?" → in the field under it: `Controlled substances always go to the doctor.` → Send to doctor) + **Undo** (journal row reverted) + **Your own case** (Request no 6001, Age 90 → Send to doctor because of the judge rule). |

## When something fails

| Problem | What to do |
|---|---|
| Grok thinks for a long time (no cache, different text) | Keep talking: "Right now Grok is turning what I showed it into rules it can check — every rule has to explain the cases I showed it." Learning on the main model takes up to ~40 s. |
| Voice does not work | Type the same text into the coach field (Your answer / Your explanation / Rule). Everything works without voice. |
| The agent window hangs or the coach looks wrong | Reload the coach page (F5). State lives on the server. |
| Everything broke | `Menu ⋯` → **Reset demo** (< 0.1 s) and start again from the lesson. The cache stays, so the second run is fast. |
| Server is down | In the terminal: `./run.sh`, wait 5 s, Reset demo. |

## Mazed (Percept-1 via LiveKit)

- **Default: off.** The demo runs on Grok voice. The coach shows `voice · Grok`; `/api/health` → `percept: missing`.
- **Switch on only if** `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` are in `.env` (never in git or chat) **and** the full check passed before 16:15: health `percept: configured`, Start voice → share the window, "What did you learn?" and "Run request 7004" answered by voice with a real click.
- **Which window to share:** the agent's browser window with PraxisDesk (right half, `AGENT_WINDOW`), not the coach and not the whole screen.
- **Switch off on stage:** clear the three `LIVEKIT_*` lines in `.env`, restart the server (`./run.sh`), reload the coach (F5). It is Grok again: `voice · Grok`, no screen picker. Then Menu ⋯ → Reset demo if needed; the Grok cache stays.
