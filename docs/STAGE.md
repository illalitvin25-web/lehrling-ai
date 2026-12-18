# Stage cheat sheet

The Grok cache only answers **word for word the same text**. Say or type exactly what is below. Different words mean a live Grok call (3–20 s).

## Screen

- **Left:** coach `http://localhost:8000/coach`, window at least 960px wide so the six steps stay on the left and Voice stays on the right.
- **Right:** PraxisDesk. For the lesson it is the master's tab `http://localhost:8000/praxisdesk`. From the exam on, the agent's window (Playwright, title **Lehrling agent**, `AGENT_WINDOW=960,0,960,1040`) takes the right half and clicks by itself.
- Before going on stage: coach → **Menu** → **Reset demo**. Do **not** press Reset cache.
- The line under the title, **Next**, is the current step. Follow it.

## Lesson (in PraxisDesk)

For each request: type the number in **Request no**, press Tab, click the phrase chip (or say it), then click the buttons.

| Request | Say / chip (exactly) | Buttons |
|---|---|---|
| 5001 | Same blood pressure pill and we saw her two months ago — I approve the refill. | Approve refill |
| 5002 | If we haven't seen the patient for more than six months, they need an appointment first. | Book appointment |
| 5003 | She takes other medications, so I check interactions first, then I approve. | Check interactions → Approve refill |

Then coach → **Stop and learn** ("Thinking with Grok…", from cache under 1 s).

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
5. Real work: click **7004** → "Locked until Lehrling passes the exam."
6. **Start exam** → the agent window clicks 12 cases (~15 s) → **11/12**, C9 red, field table, "I did: Approve refill / Master expected: Reject".
7. Under the failed case: **Your explanation** → the C9 text → Teach → **12/12**, Geselle (~5 s).
8. Judge rule: type the main rule → **Propose rule** → card "C12 Approve refill → Send to doctor, Live: 7003 → Send to doctor" → **Accept**.
9. **Start voice.** In the share list pick the window titled **Lehrling agent** (it appears when the exam starts). Say exactly: `Run request 7003.`
10. The card says "I will Send to doctor, because Patients over 75 always go to the doctor. Should I go ahead?" → Approve. The feed, **What Lehrling is doing**, shows `Done: Send to doctor.`

## Timing

| Length | What |
|---|---|
| **2 min** | Full lesson 5001–5003 → Stop and learn → answer → exam 11/12 → C9 explanation → 12/12, Geselle. Skip the 7004 lock (step 5) and the judge rule (steps 8–10). |
| **3 min** | Main version, steps 1–10. Voice is only step 9. |
| **5 min** | Main + **7002** (a third party asks → Reject, "because …third party…") + **7001** (opioid, controlled: "I've never seen … What should I do?" → in the field under it: `Controlled substances always go to the doctor.` → Send to doctor) + **Undo** (journal row reverted) + **Your own case** (Request no 6001, Age 90 → Send to doctor because of the judge rule). |

## When something fails

| Problem | What to do |
|---|---|
| Grok thinks for a long time (no cache, different text) | Keep talking: "Right now Grok is turning what I showed it into rules it can check — every rule has to explain the cases I showed it." Learning on the main model takes up to ~40 s. |
| Voice does not work | Type the same text into the coach field (Your answer / Your explanation / Rule). Everything works without voice. |
| The agent window hangs or the coach looks wrong | Reload the coach page (F5). State lives on the server. |
| Everything broke | **Menu** → **Reset demo** (< 0.1 s) and start again from the lesson. The cache stays, so the second run is fast. |
| Server is down | In the terminal: `./run.sh`, wait 5 s, Reset demo. |

## Voice on stage: Mazed (Percept-1)

The spoken agent is Mazed. Grok stays the text brain (rules, exam) and the fallback only when LiveKit is not configured.

Before the run, `.env` on the demo Mac (never in git) has `MAZED_API_KEY` plus `LIVEKIT_URL` (`wss://….livekit.cloud`), `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`. Restart `./run.sh`. The terminal prints `Stage voice: Mazed Percept`. The coach label is **voice · Mazed** before anyone talks. `/api/health` → `percept: configured`.

1. Leave voice off through the lesson, the exam, and the judge rule. Those steps are buttons and chips, so the Grok cache stays instant.
2. After Accept, the agent window is already open. **Start voice.** Allow the microphone. In the share list pick **Lehrling agent**, the Playwright window. The coach tab and the whole screen stay out of the list when the browser allows it.
3. The mic stays open. **SPACE mutes** and unmutes. Say exactly `Run request 7003.` Percept calls the same tool as the button. Then click Approve if it asks. Buttons still work if the room drops.

If the label stays **voice · Grok**, the LiveKit lines are empty or the server was not restarted. Do not start the pitch on Grok voice. Filling the three LiveKit lines and restarting switches it. A failed join stays on Mazed and asks for Start voice again. It does not silently switch to Grok.
