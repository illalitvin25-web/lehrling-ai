"""Agent state: conversation mode (TZ 6.5), pending decision, rule proposal, lesson trace, skill, /api/state."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.logs import log

SKILL_PATH = settings.DATA_DIR / "skill.json"
TRACE_PATH = settings.DATA_DIR / "trace.json"
EXAM_PATH = settings.DATA_DIR / "exam_last.json"
OVERRIDES_PATH = settings.DATA_DIR / "golden_overrides.json"

MODES = {"idle", "lesson", "answering", "teaching", "confirming_rule", "deciding"}

_lock = threading.Lock()
_state: dict[str, Any] = {
    "conversation": {"mode": "idle", "question": None, "case": None},
    "pending": None,
    "proposal": None,
    "voice": {"session": "disconnected", "speaking": False},
    "lesson_active": False,
}


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        log.warn("store", "json.read_failed", f"{path.name}: {e}")
        return default


def write_json(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------- conversation mode

def get_mode() -> str:
    return _state["conversation"]["mode"]


def _unsure_question(ticket: str) -> str:
    """The agent's own reason for not knowing (same rules.decide on the ticket), else a plain question."""
    from app import domain, rules
    try:
        record, inputs = domain.get_record(ticket), domain.ticket_inputs(ticket)
        if record is not None:
            snap = {"fields": {**record, **(inputs or {})}, "status": []}
            d = rules.decide(load_skill() or {}, snap, domain.get(), mode="live", quiet=True)
            if d.get("uncertain_reason"):
                return d["uncertain_reason"]
    except Exception as e:
        log.warn("store", "mode.question_failed", f"could not explain {ticket}: {e}", exc=e)
    return f"I don't know what to do with {domain.noun()} {ticket}. What should I do, and why?"


def set_mode(mode: str, **ctx: Any) -> None:
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    old = _state["conversation"]["mode"]
    if mode == "teaching" and ctx.get("case") and not ctx.get("question"):
        ctx["question"] = _unsure_question(str(ctx["case"]))
    _state["conversation"] = {"mode": mode, "question": ctx.get("question"), "case": ctx.get("case")}
    log.info("store", "mode.set", f"{old} → {mode}", old=old, new=mode, **{k: v for k, v in ctx.items() if k != "case"},
             **({"conv_case": ctx["case"]} if ctx.get("case") else {}))


def get_conversation() -> dict:
    return dict(_state["conversation"])


def set_pending(p: dict | None) -> None:
    if p is not None and "because_text" not in p:  # rule ids → the rule texts the coach can show
        rules_by_id = {r["id"]: r for r in (load_skill() or {}).get("rules", [])}
        ids = p.get("because") or []
        texts = [rules_by_id[i]["description"].rstrip(".") for i in ids if i in rules_by_id and rules_by_id[i]["description"]]
        p = {**p, "because_text": "; ".join(texts) if texts else "nothing special applies"}
    _state["pending"] = p
    log.info("store", "pending.set", "pending cleared" if p is None else f"pending {p.get('ticket')}: {p.get('action')}",
             pending=p)


def get_pending() -> dict | None:
    return _state["pending"]


def set_proposal(p: dict | None) -> None:
    _state["proposal"] = p


def get_proposal() -> dict | None:
    return _state["proposal"]


def set_voice(session: str | None = None, speaking: bool | None = None) -> None:
    if session is not None:
        _state["voice"]["session"] = session
    if speaking is not None:
        _state["voice"]["speaking"] = bool(speaking)


# ---------------------------------------------------------------- skill

def load_skill() -> dict | None:
    return read_json(SKILL_PATH)


def save_skill(skill: dict) -> None:
    write_json(SKILL_PATH, skill)
    log.info("store", "skill.saved", f"skill v{skill.get('version')} with {len(skill.get('rules', []))} rules",
             version=skill.get("version"), rules=[r.get("id") for r in skill.get("rules", [])])


# ---------------------------------------------------------------- lesson trace

def lesson_start() -> None:
    with _lock:
        write_json(TRACE_PATH, [])
        _state["lesson_active"] = True
    set_mode("lesson")


def lesson_stop() -> None:
    _state["lesson_active"] = False


def lesson_status() -> dict:
    return {"active": _state["lesson_active"], "events": len(load_trace())}


def load_trace() -> list:
    return read_json(TRACE_PATH, []) or []


def lesson_add(event: dict) -> bool:
    """Append a 6.2 event to data/trace.json while the lesson is active."""
    if not _state["lesson_active"]:
        log.warn("store", "lesson.event_ignored", f"lesson not active, {event.get('op')} ignored", op=event.get("op"))
        return False
    event = dict(event)
    event.setdefault("t", int(time.time() * 1000))
    with _lock:
        trace = load_trace()
        trace.append(event)
        write_json(TRACE_PATH, trace)
    what = event.get("label") or event.get("name") or event.get("text") or ""
    log.info("store", "lesson.event", f"{event.get('op')} {what}"[:200], op=event.get("op"), n=len(trace))
    return True


# ---------------------------------------------------------------- names tools.py / executor.py call (Dev B)

def start_lesson() -> None:
    lesson_start()


def add_comment(text: str) -> bool:
    return lesson_add({"op": "say", "text": str(text), "source": "chip"})


def add_lesson_event(event: dict) -> bool:
    return lesson_add(event)


def ticket_inputs(ticket: str) -> dict | None:
    from app import domain
    return domain.ticket_inputs(ticket)


def get_skill() -> dict | None:
    return load_skill()


# ---------------------------------------------------------------- reset

def reset() -> None:
    for path in (SKILL_PATH, TRACE_PATH, EXAM_PATH, OVERRIDES_PATH):
        if path.exists():
            path.unlink()
    _state.update({
        "conversation": {"mode": "idle", "question": None, "case": None},
        "pending": None, "proposal": None, "lesson_active": False,
    })
    log.info("store", "state.reset", "state reset")


# ---------------------------------------------------------------- /api/state

def get_state() -> dict:
    from app import domain, trust  # late import: avoid cycles

    d = domain.get()
    skill = load_skill() or {}
    exam = read_json(EXAM_PATH) or {}
    exam_running = False
    try:
        from app import exam as exam_mod
        exam_running = exam_mod.is_running()
    except ImportError:
        pass
    return {
        "domain": {"name": d["name"], "app_path": d["app_path"], "agent_role": d["agent_role"], "title": d.get("title")},
        "lesson": lesson_status(),
        "skill": {"version": skill.get("version", 0), "rules": len(skill.get("rules", [])),
                  "questions": len(skill.get("questions", []))},
        "exam": {"passed": exam.get("passed", 0), "total": exam.get("total", len(domain.golden_cases())),
                 "failed": exam.get("failed", []), "running": exam_running},
        "trust": trust.get(),
        "pending": _state["pending"],
        "proposal": _state["proposal"],
        "conversation": get_conversation(),
        "voice": dict(_state["voice"]),
    }
