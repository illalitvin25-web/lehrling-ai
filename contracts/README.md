# Contracts — Lehrling

TZ.md section 6 is the law. Files in this folder are examples of every JSON shape.
Change only with 👍 from Dev A and Dev B, after Frontend has read it (TZ rule 0.4).

| File | What |
|---|---|
| `lesson_event.json` | `POST /api/lesson/event` bodies (6.2) |
| `skill.json` | `data/skill.json` (6.3) |
| `exam_case.json` | one case of `golden/erp_exam.json` (6.4) |
| `exam_result.json` | `GET /api/exam/last` (6.4 + summary) |
| `stream_event.json` | one SSE event of `GET /api/stream` (6.5) |
| `state.json` | `GET /api/state` (6.6) |
| `tool_result.json` | `POST /api/tools/{name}` → always has `say` (6.7) |
| `voice_ws.json` | `WS /ws/voice` messages (6.8) |
| `invoice.json` | `GET/POST /api/finanzdesk/invoices…` (6.9) — record keys are the field labels |
| `commit.json` | `POST /api/apps/{app}/commit`, `/log`, `GET /api/log`, undo (6.9) |
| `log_line.json` | one technical log line (6.10) |
| `health.json` | `GET /api/health` (6.10) |

`domains/erp.json` = 6.1 plus helper keys the engine needs to stay domain-free:
`input_options` (select values), `intermediate_flags` (`Check UID` → `uid_checked` in the commit state),
`spending_actions` (outcomes the money limit applies to), `amount_field`, `over_limit_outcome`, `custom_ticket_start`.

---

## Python signatures (Dev A modules, for Dev B)

All in package `app`. `async` marked explicitly; everything else is sync and fast (safe inside the event loop).

### app.logs — use everywhere, no `print`
```python
from app.logs import log, run_context, new_id
log.info(component, event, msg, **data)        # request_id/run_id/case/duration_ms in data go to the top level of the line
log.warn(component, event, msg, **data)
log.error(component, event, msg, exc=None, **data)   # exc → data.traceback
with run_context(run_id="a1b2", case="C9"): ...  # every log line inside carries run_id/case
new_id("r") -> "r-7f3a"
```

### app.config
```python
from app.config import settings   # XAI_API_KEY, GROK_MODEL, GROK_MODEL_FAST, VOICE_MODEL, VOICE_ID, VOICE_PROVIDER,
                                  # MAZED_API_KEY, MAZED_BASE_URL, DOMAIN, AGENT_WINDOW (x, y, w, h), LIVE_STEP_MS,
                                  # EXAM_FIRST_STEP_MS, EXAM_STEP_MS, GESELLE_LIMIT_EUR, MEISTER_AFTER, ROOT, DATA_DIR
```

### app.domain
```python
domain.get() -> dict                       # domains/$DOMAIN.json
domain.noun(plural=False) -> "request" | "invoice"   # ticket_noun / ticket_noun_plural: use in every spoken text
domain.ticket_key() -> "request_no"        # commit body key from ticket_field; domain.ticket_of(detail) -> "7001"
domain.get_record(no: str) -> dict | None  # label-keyed record (golden + judge's own cases 9xxx)
domain.ticket_inputs(ticket: str) -> dict | None   # inputs for run_ticket: from golden/erp_live.json or a judge's own case
domain.outcome(button: str) -> str | None  # "Book" -> "booked"
domain.button_for(outcome: str) -> str | None      # "pending_approval" -> "Send to approval"
```

### app.events
```python
events.emit(kind, text, speak=False, **extra) -> dict   # extra: case=, run_id=, …; also writes a log line "stream.<kind>"
events.subscribe() -> asyncio.Queue                       # every new event dict is put into the queue
events.unsubscribe(q) -> None
```

### app.store — state, conversation mode, lesson trace
```python
store.get_mode() -> str                  # idle | lesson | answering | teaching | confirming_rule | deciding
store.set_mode(mode, **ctx) -> None      # ctx: question=, case= (replaces conversation context)
store.get_conversation() -> dict         # {"mode", "question", "case"}
store.set_pending(p: dict | None)        # {"run_id", "ticket", "action", "because"}
store.get_pending() -> dict | None
store.set_proposal(p: dict | None) ; store.get_proposal()
store.set_voice(session=None, speaking=None)   # for voice_relay: "connected|disconnected|fallback"
store.get_state() -> dict                # GET /api/state (6.6)
store.load_skill() -> dict | None ; store.save_skill(skill) -> None
store.lesson_start() ; store.lesson_stop() ; store.lesson_status() -> {"active", "events"}
store.lesson_add(event: dict) -> bool    # 6.2 event; for STT/add_comment: {"op": "say", "text": …, "source": "stt|webspeech|chip"}
store.load_trace() -> list
# names tools.py / executor.py call: store.start_lesson(), store.add_comment(text), store.add_lesson_event(event),
# store.ticket_inputs(ticket), store.get_skill(); db.undo_last(); exam.done (asyncio.Event, set when idle)
```

### app.rules
```python
rules.validate(cond: str) -> list[str]                 # [] = valid
rules.evaluate(cond: str, snapshot: dict) -> bool      # raises rules.RuleError
rules.decide(skill: dict, snapshot: dict, domain: dict, mode: str) -> dict
# snapshot = {"fields": {label: value}, "status": [texts]}; mode = "live" | "sandbox"
# -> {"actions": [{"op": "click", "name": "Check UID"}, {"op": "click", "name": "Book"}],  # intermediate (rule order, no dups), terminal last
#     "terminal": "Book",              # button name, or None
#     "outcome": "booked",             # extra: domain.terminal_buttons[terminal]
#     "terminal_rule": "R2",           # or "default"
#     "applied": ["R2", "R3"],         # every matching rule, in order
#     "explanation": ["R2: New supplier: check the UID first, then book"],
#     "uncertain": False, "uncertain_reason": None}   # uncertain only in mode="live"
```

### app.policy (M7) — executor calls it before the terminal click
```python
policy.check(level: str, terminal: str, snapshot: dict, mode: str | None = None, record: bool = True) -> dict
# -> {"allow": bool, "needs_confirm": bool, "redirect": "<button to press instead>" | None, "reason": str,
#     "terminal", "limit_eur", "level", "mode"}
# mode None → policy.mode_var (exam.py sets "sandbox" around executor.run) → "live". sandbox: always allow.
# Lehrling live: allow False. Geselle: allow + needs_confirm. Book above the limit: allow False + redirect "Send to approval".
# Limit only for domain.spending_actions (booked); pending_approval / rejected are never blocked by it.
# A block / redirect is written to the journal here; the executor emits the "policy" event (no second emit here).
```

### app.trust (M8)
```python
trust.get() -> {"level", "streak", "meister_after", "limit_eur"}
trust.on_exam(passed: int, total: int) -> dict   # all passed → Geselle (emit level, speak)
trust.on_confirm() -> dict                        # decide(true): streak+1, ≥ MEISTER_AFTER → Meister
trust.on_reject() -> dict                         # decide(false): streak 0, Meister → Geselle
trust.on_undo() -> dict                           # same as on_reject
```

### app.learner (M4) + app.impact (M5) — they set conversation.mode themselves (table 6.5)
```python
await learner.learn() -> {"say", "skill", "questions"}            # stop_and_learn: data/trace.json → Grok → skill
await learner.answer(text) -> {"say", "skill", "questions"}       # answer_question
await learner.teach(text, case=None) -> {"say", "skill", "rule", "rerun": ticket | None}
#   case = exam case id ("C9") or live ticket ("3001"); None → conversation.case.
#   rerun: if the lesson came from a live "I don't know" → tools.py calls run_ticket(rerun) right away.
await learner.add_rule(text) -> {"ok", "say", "question"}                       # ambiguous rule: ask back
                             | {"ok", "say", "proposal", "changes", "live_changes"}  # say: "Your rule changes one exam decision: C12 from Approve refill to Send to doctor. Should I adopt it?"
#   proposal = {"rule", "changes", "live_changes", "text"}; also in state.proposal; mode confirming_rule.
#   The judge rule is placed by code right after the leading rules whose outcome is in domain.priority_outcomes
#   (reject), before all others (TZ 5M.6). No emit here: tools.add_rule emits "impact" speak=True.
impact.confirm_rule(approve: bool) -> {"ok", "say", "adopted", "changed", "recheck"}   # learner.confirm_rule = same
#   approve: save skill, data/golden_overrides.json for changed cases, exam.start_recheck(changed); else discard.
impact.impact(old_skill, new_skill, cases) -> [{"case", "from", "to", "from_button", "to_button", "rule"}]
impact.live_impact(old_skill, new_skill) -> [{"ticket", "from", "to", "from_button", "to_button"}]
```

### app.exam (M8)
```python
exam.start() -> {"ok", "say", "run_id"}      # start_exam: background asyncio task, returns at once
exam.start_recheck(cases: list[str]) -> {"ok", "say"}   # background; learner.teach (exam case) calls it itself
await exam.run() -> dict                      # full exam in the browser (exam_result.json)
await exam.recheck(cases: list[str]) -> dict  # listed cases live, the rest via rules.decide on snapshot_fields
exam.last() -> dict | None                    # GET /api/exam/last
exam.is_running() -> bool
await exam.wait_done(timeout=30) -> bool      # run_ticket waits for the exam instead of 409 (emits "Finishing the exam first.")
```
Exam stream events (kind "exam") carry extra keys for the coach tiles: `case`, `pass` (bool), `rechecked` (bool);
the final one has `final: true`, `passed`, `total`, `failed` and `speak: true`. Only the first case and the result speak.

### app.db
```python
db.commit_record(app, mode, actor, state) -> (record_id, log_id)
db.add_log(app, mode, actor, action, detail, record_id=None) -> log_id
db.list_log(mode=None) -> list[dict]
db.undo(log_id) -> dict                         # record → "reverted", log.undone = 1
db.last_log(actor="agent", mode="live") -> dict | None   # for undo_last
db.reset(mode=None)
```

---

## What Dev A needs from Dev B (signatures Dev A codes against)
```python
# app/grok.py
await grok.chat_json(kind: str, system: str, payload: dict, fast: bool = False) -> dict   # raises grok.GrokUnavailable
await grok.transcribe(wav_bytes: bytes) -> str
await grok.tts(text: str) -> bytes
await grok.health_text() / health_stt() / health_tts() -> "ok" | "error: …"   # /api/health, cached 60 s inside

# app/executor.py (as built in b/dev-b)
await executor.start() ; await executor.shutdown() ; executor.window_status() -> "open" | "closed"
await executor.run(inputs: dict, mode: str, step_ms: int, stop_before_terminal: bool) -> dict
# -> {"run_id", "status": "done|pending_confirm|uncertain|blocked", "terminal", "action", "applied", "explanation",
#     "snapshot": {"fields", "status"}, "commit": <POST /commit response: {"ok", "record_id", "log_id", "state"}>, "say"?}
# exam.py grades commit.state (action, uid_checked).
await executor.confirm(run_id: str, approve: bool) -> dict   # same shape

# app/tools.py and app/voice_relay.py
tools.router        # FastAPI APIRouter: POST /api/tools/{name}, POST /api/voice/transcribe|tts|fallback
voice_relay.router  # FastAPI APIRouter: WS /ws/voice
voice_relay.health() -> "ok" | "untested" | "error: …"
```

### Added at 14:40 (coach run-through)
- `state.conversation` in mode `teaching` always has `question` (exam: "Why is C9 Reject, not Approve refill?"; live: "I don't know what to do with request 7001. What should I do, and why?") — the coach shows the answer box on `mode == "teaching"`.
- `state.pending.because_text`: rule texts for `because` ids, or "nothing special applies" for the default.
- exam case results (`/api/exam/last` → `cases[]`): `expected_button`, `actual_button` (button names, not outcome codes).
- `state.proposal`: `changes[]` with `from_button` / `to_button`, plus `live_changes[]` `{ticket, from_button, to_button}`.
- `domains/*.json` `safe_outcomes` (med: rejected, to_doctor, appointment; erp: rejected, pending_approval): an unseen value does not make the agent ask when its decision is one of these. The question names up to two unseen values. A `teaching` question for a live/own ticket is the agent's own `uncertain_reason`.
