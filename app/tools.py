"""Fourteen agent actions shared by voice, the coach buttons, and e2e."""

from __future__ import annotations

import asyncio
import importlib
import inspect
import json
import os
import time
from contextvars import ContextVar
from pathlib import Path

from dotenv import load_dotenv
from fastapi import APIRouter, HTTPException, Request

from app.executor import ExecutorBusy, confirm, current_pending, run

try:
    from app.logs import log
except ImportError:
    from app.grok import log

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
router = APIRouter()
_background: set[asyncio.Task] = set()
# True while the live voice session runs a tool: it speaks the tool's say itself,
# so events emitted in that call are marked and the relay does not voice them twice.
VOICE_CALL: ContextVar[bool] = ContextVar("voice_call", default=False)


class MissingDevA(Exception):
    """Dev A has not landed the module this action calls."""


def _bool(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}
    return bool(value)


async def _call(module: str, name: str, *args, **kwargs):
    try:
        mod = importlib.import_module(module)
    except ImportError as exc:
        raise MissingDevA(f"{module} is missing") from exc
    fn = getattr(mod, name, None)
    if not callable(fn):
        raise MissingDevA(f"{module}.{name} is missing")
    result = fn(*args, **kwargs)
    if inspect.isawaitable(result):
        return await result
    return result


async def _first(pairs: list[tuple[str, str]], *args, **kwargs):
    tried: list[str] = []
    for module, name in pairs:
        try:
            return await _call(module, name, *args, **kwargs)
        except MissingDevA:
            tried.append(f"{module}.{name}")
    raise MissingDevA("missing " + ", ".join(tried) if tried else "no Dev A function matched")


async def _emit(kind: str, text: str, speak: bool = False, **extra) -> None:
    try:
        from app.events import emit
    except ImportError:
        log.warn("tools", "emit.missing", "events.emit missing", kind=kind)
        return
    if speak and VOICE_CALL.get():
        extra.setdefault("voiced", True)
    result = emit(kind, text, speak=speak, **extra)
    if inspect.isawaitable(result):
        await result


async def _mode() -> str:
    try:
        mode = await _call("app.store", "get_mode")
    except MissingDevA:
        return "unknown"
    return str(mode or "idle")


async def _set_mode(mode: str, **ctx) -> None:
    await _call("app.store", "set_mode", mode, **ctx)


async def _state() -> dict:
    state = await _call("app.store", "get_state")
    if not isinstance(state, dict):
        raise MissingDevA("store.get_state did not return an object")
    return state


def _domain() -> dict:
    name = os.getenv("DOMAIN", "erp").strip() or "erp"
    try:
        mod = importlib.import_module("app.domain")
    except ImportError:
        mod = None
    if mod is not None:
        for attr in ("get_domain", "get", "load", "current"):
            fn = getattr(mod, attr, None)
            if callable(fn):
                value = fn()
                if isinstance(value, dict):
                    return value
    path = ROOT / "domains" / f"{name}.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    raise MissingDevA(f"domains/{name}.json is missing")


def ticket_noun(domain: dict | None = None) -> str:
    """First word of the domain's ticket field. Invoice no → invoice, Request no → request."""
    if domain is None:
        try:
            domain = _domain()
        except MissingDevA:
            domain = {}
    field = str((domain or {}).get("ticket_field") or "ticket").strip()
    word = field.split()[0].lower() if field else "ticket"
    return word or "ticket"


def _with_noun(text: str) -> str:
    """Speak the domain ticket noun. Erp stays 'invoice'; medicine says 'request'."""
    noun = ticket_noun()
    if not text or noun == "invoice" or "invoice" not in text.lower():
        return text
    text = text.replace("invoices", noun + "s").replace("Invoices", noun.capitalize() + "s")
    text = text.replace("an invoice", f"a {noun}").replace("An invoice", f"A {noun.capitalize()}")
    text = text.replace("invoice", noun).replace("Invoice", noun.capitalize())
    return text


def _find_ticket(rows, ticket: str) -> dict | None:
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        keys = [
            row.get("invoice"),
            row.get("invoice_no"),
            row.get("Invoice no"),
            row.get("ticket"),
            row.get("id"),
            (row.get("inputs") or {}).get("Invoice no") if isinstance(row.get("inputs"), dict) else None,
        ]
        if str(ticket) in {str(key) for key in keys if key is not None}:
            return row
    return None


def _inputs_from_row(row: dict, ticket: str) -> dict:
    if isinstance(row.get("inputs"), dict):
        return dict(row["inputs"])
    invoice = row.get("invoice") or row.get("invoice_no") or row.get("Invoice no") or ticket
    category = row.get("category") or row.get("Category")
    pay_to = row.get("pay_to") or row.get("Pay to")
    inputs = {"Invoice no": str(invoice)}
    if category:
        inputs["Category"] = category
    if pay_to:
        inputs["Pay to"] = pay_to
    return inputs


def _live_inputs(ticket: str) -> dict:
    domain = _domain()
    relative = domain.get("live") or "golden/erp_live.json"
    path = Path(relative)
    if not path.is_absolute():
        path = ROOT / path
    if not path.exists():
        raise MissingDevA(f"{path.name} is missing")
    data = json.loads(path.read_text(encoding="utf-8"))
    row = None
    if isinstance(data, dict):
        direct = data.get(str(ticket))
        if isinstance(direct, dict):
            row = direct
        else:
            for key in ("tickets", "cases", "invoices", "items"):
                if isinstance(data.get(key), list):
                    row = _find_ticket(data[key], ticket)
                    if row:
                        break
            if row is None:
                row = _find_ticket(list(data.values()), ticket)
    elif isinstance(data, list):
        row = _find_ticket(data, ticket)
    if not row:
        raise MissingDevA(f"live ticket {ticket} is not in {path.name}")
    return _inputs_from_row(row, ticket)


def _as_skill(result) -> dict:
    if isinstance(result, dict) and "rules" in result:
        return result
    if isinstance(result, dict) and isinstance(result.get("skill"), dict):
        return result["skill"]
    return result if isinstance(result, dict) else {}


def _questions(result, skill: dict) -> list:
    if isinstance(result, dict) and isinstance(result.get("questions"), list):
        return result["questions"]
    return list(skill.get("questions") or [])


def _changes(result) -> list:
    if not isinstance(result, dict):
        return []
    changes = result.get("changes") or result.get("impact") or []
    if not changes and isinstance(result.get("proposal"), dict):
        changes = result["proposal"].get("changes") or []
    return list(changes) if isinstance(changes, list) else []


def _say_state(state: dict) -> str:
    conversation = state.get("conversation") or {}
    mode = conversation.get("mode") or "idle"
    question = conversation.get("question")
    if mode == "lesson":
        return "The lesson is on. Show me what you do and tell me why."
    if mode == "answering" and question:
        return f"My question: {question}"
    if mode == "teaching":
        case = conversation.get("case") or "this case"
        return f"Please explain case {case}."
    if mode == "confirming_rule":
        return question or "Should I adopt this rule?"
    if mode == "deciding":
        pending = state.get("pending") or {}
        action = pending.get("action") or "the action"
        return f"I am waiting for you to approve {action}."
    return "I'm ready. What should we do?"


def _rule_blurb(skill: dict) -> str:
    rules = skill.get("rules") or []
    if not rules:
        return "I could not draw rules from that lesson."
    bits = []
    for rule in rules[:4]:
        if isinstance(rule, dict) and rule.get("description"):
            bits.append(str(rule["description"]))
    if not bits:
        return f"I learned {len(rules)} rules."
    return "I learned: " + "; ".join(bits) + "."


def _button_label(result: dict, pending: dict | None = None) -> str:
    """Human button name ("Approve refill") instead of the raw outcome code ("approved")."""
    code = result.get("action") or (pending or {}).get("action")
    try:
        from app import domain as domain_mod

        label = domain_mod.button_for(code) if code else None
    except Exception:
        label = None
    return str(label or result.get("terminal") or (pending or {}).get("button") or code or "that")


async def _summary(state: dict) -> str:
    """Level, rules with their texts, exam score: what "What did you learn?" should hear."""
    level = str((state.get("trust") or {}).get("level") or "Lehrling")
    parts = [f"I'm at level {level}."]
    rules: list = []
    try:
        skill = await _call("app.store", "get_skill")
        if isinstance(skill, dict):
            rules = list(skill.get("rules") or [])
    except MissingDevA:
        rules = []
    count = len(rules) or int((state.get("skill") or {}).get("rules") or 0)
    texts = [str(r["description"]).rstrip(".") for r in rules if isinstance(r, dict) and r.get("description")]
    if not count:
        parts.append("I haven't learned any rules yet.")
    elif texts:
        noun = "rule" if count == 1 else "rules"
        parts.append(f"I know {count} {noun}: " + "; ".join(texts[:3]) + ("; and more." if count > 3 else "."))
    else:
        parts.append(f"I know {count} rules.")
    exam = state.get("exam") or {}
    if exam.get("running"):
        parts.append("The exam is running.")
    elif exam.get("total") and (exam.get("passed") or exam.get("failed")):
        parts.append(f"Exam: {exam.get('passed', 0)} of {exam['total']} passed.")
    else:
        parts.append("I haven't taken the exam yet.")
    return " ".join(parts)


async def get_state() -> dict:
    try:
        state = await _state()
    except MissingDevA as exc:
        return {"say": "I can't read the app state yet.", "error": str(exc)}
    mode = (state.get("conversation") or {}).get("mode") or "idle"
    say = _say_state(state)
    if mode == "idle":
        say = await _summary(state) + " What should we do?"
    return {"say": say, "state": state}


async def start_lesson() -> dict:
    try:
        await _call("app.store", "start_lesson")
    except MissingDevA:
        pass
    try:
        await _set_mode("lesson")
    except MissingDevA as exc:
        return {"say": "I couldn't start the lesson.", "error": str(exc)}
    return {"say": f"Lesson started. Show me the {ticket_noun()}s and tell me why."}


async def add_comment(text: str = "") -> dict:
    phrase = (text or "").strip()
    if not phrase:
        return {"say": "I didn't hear a comment."}
    event = {"t": int(time.time() * 1000), "op": "say", "text": phrase, "source": "chip"}
    last_error: Exception | None = None
    for module, name, arg in (
        ("app.store", "add_comment", phrase),
        ("app.learner", "add_comment", phrase),
        ("app.store", "record_lesson_event", event),
        ("app.store", "add_lesson_event", event),
    ):
        try:
            await _call(module, name, arg)
            return {"say": "Noted.", "text": phrase, "recorded": True}
        except (MissingDevA, TypeError) as exc:
            last_error = exc
    return {
        "say": "I heard you, but the lesson log isn't ready.",
        "error": str(last_error),
        "text": phrase,
        "recorded": False,
    }


async def stop_and_learn() -> dict:
    try:
        result = await _call("app.learner", "learn")
    except MissingDevA as exc:
        return {"say": "I can't learn yet.", "error": str(exc)}
    if isinstance(result, dict) and result.get("ok") is False:
        say = _with_noun(str(result.get("say") or "I could not draw rules from that lesson."))
        return {"say": say, "error": say, "questions": [], "rules": 0}
    skill = _as_skill(result)
    questions = _questions(result, skill)
    try:
        if questions:
            await _set_mode("answering", question=str(questions[0]))
        else:
            await _set_mode("idle")
    except MissingDevA as exc:
        log.warn("tools", "mode.missing", str(exc))
    if isinstance(result, dict) and result.get("say"):
        say = _with_noun(str(result["say"]))
    else:
        say = _rule_blurb(skill)
        if questions:
            say = f"{say} My question: {questions[0]}"
    await _emit("rule", say, speak=True)
    return {"say": say, "questions": questions, "rules": len(skill.get("rules") or [])}


async def answer_question(text: str = "") -> dict:
    try:
        result = await _call("app.learner", "answer", text)
    except MissingDevA as exc:
        return {"say": "I can't update the rules yet.", "error": str(exc)}
    if isinstance(result, dict) and result.get("ok") is False:
        say = _with_noun(str(result.get("say") or "I can't update the rules yet."))
        return {"say": say, "error": say}
    skill = _as_skill(result)
    questions = _questions(result, skill)
    if isinstance(result, dict) and result.get("say"):
        say = _with_noun(str(result["say"]))
    elif questions:
        say = f"Got it. {questions[0]}"
    else:
        say = "Got it. I'll use that from now on."
    try:
        if questions:
            await _set_mode("answering", question=str(questions[0]))
        else:
            await _set_mode("idle")
    except MissingDevA as exc:
        return {"say": say, "error": str(exc)}
    return {"say": say, "questions": questions}


async def start_exam() -> dict:
    try:
        exam = importlib.import_module("app.exam")
    except ImportError as exc:
        return {"say": "The exam isn't ready yet.", "error": str(exc)}
    start = getattr(exam, "start", None)
    if callable(start):
        result = start()
        if inspect.isawaitable(result):
            result = await result
        if isinstance(result, dict) and result.get("ok") is False:
            say = _with_noun(str(result.get("say") or "The exam did not start."))
            return {"say": say, "error": say}
        say = _with_noun(str((result or {}).get("say") or "Starting the exam. I'll tell you the result."))
        return {"say": say}
    fn = getattr(exam, "run", None)
    if not callable(fn):
        return {"say": "The exam isn't ready yet.", "error": "exam.run is missing"}
    result = fn()
    if inspect.isawaitable(result):
        task = asyncio.create_task(result)
        _background.add(task)
        task.add_done_callback(_background.discard)
    return {"say": "Starting the exam. I'll tell you the result."}


async def exam_result() -> dict:
    last = None
    try:
        last = await _call("app.exam", "last")
    except MissingDevA:
        try:
            state = await _state()
            last = state.get("exam")
        except MissingDevA as exc:
            return {"say": "I don't have an exam result yet.", "error": str(exc)}
    if not isinstance(last, dict):
        return {"say": "I don't have an exam result yet.", "result": last}
    passed = last.get("passed")
    total = last.get("total")
    failed = last.get("failed") or []
    if passed is None and isinstance(last.get("summary"), dict):
        passed = last["summary"].get("passed")
        total = last["summary"].get("total")
        failed = last["summary"].get("failed") or failed
    if passed is None:
        return {"say": "The exam is still running.", "result": last}
    if failed:
        names = ", ".join(str(item) for item in failed)
        say = f"{passed} out of {total}. I failed {names}."
    else:
        say = f"{passed} out of {total}."
    return {"say": say, "result": last, "passed": passed, "total": total, "failed": failed}


def _explanation_from(last, case: str | None) -> str:
    if not isinstance(last, dict):
        return ""
    rows = last.get("cases") or last.get("results") or []
    if case and isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict) and str(row.get("id")) == str(case):
                lines = row.get("explanation") or []
                if isinstance(lines, list) and lines:
                    return " ".join(str(line) for line in lines)
                if row.get("why"):
                    return str(row["why"])
    lines = last.get("explanation") or []
    if isinstance(lines, list) and lines:
        return " ".join(str(line) for line in lines)
    if last.get("why"):
        return str(last["why"])
    return ""


async def explain(case: str | None = None) -> dict:
    last = None
    try:
        last = await _call("app.exam", "last")
    except MissingDevA:
        last = None
    if case is None:
        pending = current_pending() or {}
        text = _explanation_from(last, None)
        if not text and pending.get("explanation"):
            text = " ".join(str(line) for line in pending["explanation"])
    else:
        text = _explanation_from(last, case)
    if not text:
        return {"say": "I don't have an explanation for that yet.", "case": case}
    return {"say": text, "case": case}


async def teach(text: str = "", case: str | None = None) -> dict:
    try:
        state = await _state()
        conversation = state.get("conversation") or {}
    except MissingDevA:
        conversation = {}
    case = case or conversation.get("case")
    try:
        if case is None:
            result = await _call("app.learner", "teach", text)
        else:
            try:
                result = await _call("app.learner", "teach", text, case)
            except TypeError:
                result = await _call("app.learner", "teach", text, case=case)
    except MissingDevA as exc:
        return {"say": "I can't take that lesson yet.", "error": str(exc)}
    if isinstance(result, dict) and result.get("ok") is False:
        say = _with_noun(str(result.get("say") or "I can't take that lesson yet."))
        return {"say": say, "error": say, "case": case}
    try:
        await _set_mode("idle")
    except MissingDevA as exc:
        log.warn("tools", "mode.missing", str(exc))
    say = "I learned that."
    if isinstance(result, dict) and result.get("say"):
        say = _with_noun(str(result["say"]))
    if case is not None and str(case).isdigit():
        follow = await run_ticket(ticket=str(case))
        follow_say = follow.get("say") if isinstance(follow, dict) else ""
        say = f"{say} {follow_say}".strip()
        return {"say": say, "case": case, "follow": follow}
    return {"say": say, "case": case, "result": result if isinstance(result, dict) else None}


async def add_rule(text: str = "") -> dict:
    try:
        result = await _call("app.learner", "add_rule", text)
    except MissingDevA as exc:
        return {"say": "I can't take a new rule yet.", "error": str(exc)}
    if isinstance(result, dict) and result.get("question") and "rules" not in result and not _changes(result):
        question = str(result["question"])
        try:
            await _set_mode("idle", question=question)
        except MissingDevA as exc:
            log.warn("tools", "mode.missing", str(exc))
        return {"say": question, "question": question}
    changes = _changes(result)
    try:
        await _call("app.store", "set_proposal", result.get("proposal") or {"changes": changes, "text": text})
    except MissingDevA:
        pass
    try:
        await _set_mode("confirming_rule")
    except MissingDevA as exc:
        log.warn("tools", "mode.missing", str(exc))
    if len(changes) == 1 and isinstance(changes[0], dict):
        change = changes[0]
        say = (
            f"Your rule changes one exam decision: {change.get('case')} "
            f"from {change.get('from')} to {change.get('to')}. Should I adopt it?"
        )
    elif len(changes) == 0:
        say = "Your rule changes no exam decisions. Should I adopt it?"
    else:
        say = f"Your rule changes {len(changes)} exam decisions. Should I adopt it?"
    if isinstance(result, dict) and result.get("say"):
        say = str(result["say"])
    await _emit("impact", say, speak=True)
    return {"say": say, "changes": changes}


async def confirm_rule(approve: bool = False) -> dict:
    approve = _bool(approve)
    try:
        result = await _first(
            [
                ("app.impact", "confirm_rule"),
                ("app.learner", "confirm_rule"),
                ("app.store", "confirm_rule"),
            ],
            approve,
        )
    except MissingDevA as exc:
        return {"say": "I can't update that rule yet.", "error": str(exc)}
    try:
        await _set_mode("idle")
    except MissingDevA as exc:
        log.warn("tools", "mode.missing", str(exc))
    if isinstance(result, dict) and result.get("say"):
        say = str(result["say"])
    elif approve:
        say = "Adopted. I'll use that rule."
    else:
        say = "All right, I won't adopt that rule."
    return {"say": say, "approve": approve, "result": result if isinstance(result, dict) else None}


async def _exam_running() -> bool:
    try:
        state = await _state()
    except MissingDevA:
        return False
    exam = state.get("exam") or {}
    return bool(isinstance(exam, dict) and exam.get("running"))


async def _wait_exam() -> None:
    try:
        exam = importlib.import_module("app.exam")
    except ImportError:
        exam = None
    if exam is not None:
        done = getattr(exam, "done", None)
        if isinstance(done, asyncio.Event):
            await asyncio.wait_for(done.wait(), 30)
            return
        if inspect.isawaitable(done):
            await asyncio.wait_for(done, 30)
            return
    for _ in range(30):
        if not await _exam_running():
            return
        await asyncio.sleep(1)
    raise TimeoutError("exam did not finish within 30 seconds")


async def run_ticket(ticket: str = "") -> dict:
    number = str(ticket).strip()
    if not number:
        return {"say": f"Which {ticket_noun()} should I take?"}
    waited = False
    try:
        if await _exam_running():
            waited = True
            await _wait_exam()
    except MissingDevA:
        pass
    prefix = "Finishing the exam first. " if waited else ""
    try:
        state = await _state()
    except MissingDevA as exc:
        return {"say": "I can't read my level yet.", "error": str(exc), "ticket": number}
    level = str((state.get("trust") or {}).get("level") or "Lehrling")
    if level == "Lehrling":
        await _emit("policy", "I haven't passed the exam yet.", speak=True, ticket=number)
        return {
            "say": prefix + "I haven't passed the exam yet.",
            "refused": True,
            "status": "refused",
            "ticket": number,
        }
    try:
        try:
            inputs = await _call("app.store", "ticket_inputs", number)
            if not isinstance(inputs, dict):
                inputs = _live_inputs(number)
        except MissingDevA:
            inputs = _live_inputs(number)
    except MissingDevA as exc:
        return {"say": f"I can't find {ticket_noun()} {number}.", "error": str(exc), "ticket": number}
    step_ms = int(os.getenv("LIVE_STEP_MS", "600") or "600")
    stop = level != "Meister"
    try:
        result = await run(inputs, "live", step_ms, stop)
    except ExecutorBusy as exc:
        raise exc
    except MissingDevA as exc:
        return {"say": f"I can't work that {ticket_noun()} yet.", "error": str(exc), "ticket": number}
    status = result.get("status")
    if status == "uncertain":
        try:
            await _set_mode("teaching", case=number)
        except MissingDevA as exc:
            log.warn("tools", "mode.missing", str(exc))
        question = result.get("question") or "I haven't seen this before. What should I do?"
        return {
            "say": prefix + question,
            "status": "uncertain",
            "uncertain": True,
            "ticket": number,
            "run_id": result.get("run_id"),
        }
    if status == "pending_confirm":
        try:
            await _set_mode("deciding")
        except MissingDevA as exc:
            log.warn("tools", "mode.missing", str(exc))
        say = result.get("say") or f"I will {result.get('terminal')}. Should I go ahead?"
        await _emit("decision", say, speak=True, ticket=number, run_id=result.get("run_id"))
        return {
            "say": prefix + say,
            "status": "pending_confirm",
            "action": result.get("action"),
            "terminal": result.get("terminal"),
            "ticket": number,
            "run_id": result.get("run_id"),
        }
    if status == "blocked":
        try:
            await _set_mode("idle")
        except MissingDevA:
            pass
        reason = result.get("reason") or "I'm not allowed to do that."
        await _emit("policy", reason, speak=True, ticket=number)
        return {"say": prefix + reason, "status": "blocked", "ticket": number, "action": result.get("action")}
    try:
        await _set_mode("idle")
    except MissingDevA:
        pass
    action = result.get("action") or "done"
    return {
        "say": prefix + f"Done. The {ticket_noun()} is {action}.",
        "status": status or "done",
        "action": action,
        "ticket": number,
        "run_id": result.get("run_id"),
    }


async def decide(approve: bool = False) -> dict:
    approve = _bool(approve)
    pending = current_pending() or {}
    run_id = pending.get("run_id")
    if not run_id:
        try:
            state = await _state()
            run_id = (state.get("pending") or {}).get("run_id")
        except MissingDevA:
            run_id = None
    if not run_id:
        return {"say": "There is nothing waiting for confirmation."}
    try:
        result = await confirm(str(run_id), approve)
    except MissingDevA as exc:
        return {"say": "That confirmation is no longer waiting.", "error": str(exc)}
    hook = "on_confirm" if approve else "on_reject"
    try:
        await _call("app.trust", hook)
    except MissingDevA:
        log.warn("tools", "trust.missing", f"trust.{hook} missing")
    try:
        await _set_mode("idle")
    except MissingDevA as exc:
        log.warn("tools", "mode.missing", str(exc))
    if not approve:
        say = "All right, I won't do that."
    else:
        say = f"Done: {_button_label(result, pending)}."
    return {"say": say, "approve": approve, "run_id": run_id, "action": result.get("action"), "status": result.get("status")}


async def undo_last() -> dict:
    try:
        result = await _first([("app.db", "undo_last"), ("app.store", "undo_last")])
    except MissingDevA as exc:
        return {"say": "I can't undo yet.", "error": str(exc)}
    try:
        await _call("app.trust", "on_undo")
    except MissingDevA:
        log.warn("tools", "trust.missing", "trust.on_undo missing")
    return {"say": "I undid the last action.", "result": result if isinstance(result, dict) else None}


TOOL_FUNCS = {
    "get_state": get_state,
    "start_lesson": start_lesson,
    "add_comment": add_comment,
    "stop_and_learn": stop_and_learn,
    "answer_question": answer_question,
    "start_exam": start_exam,
    "exam_result": exam_result,
    "explain": explain,
    "teach": teach,
    "add_rule": add_rule,
    "confirm_rule": confirm_rule,
    "run_ticket": run_ticket,
    "decide": decide,
    "undo_last": undo_last,
}

TOOL_SPECS = [
    {
        "type": "function",
        "name": "get_state",
        "description": "Read the current lesson, skill, exam, trust level, and what Lehrling is waiting for.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "type": "function",
        "name": "start_lesson",
        "description": f"Start a lesson. The human will demonstrate {ticket_noun()}s and explain why.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "type": "function",
        "name": "add_comment",
        "description": "Add the human's spoken reason to the active lesson.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "stop_and_learn",
        "description": "End the lesson and infer rules from what the human showed and said.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "type": "function",
        "name": "answer_question",
        "description": "Answer Lehrling's current question and update the rules.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "start_exam",
        "description": "Start the exam in the background. The result is spoken when it finishes.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "type": "function",
        "name": "exam_result",
        "description": "Read the latest exam score.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "type": "function",
        "name": "explain",
        "description": "Explain why Lehrling decided an exam case or the latest action.",
        "parameters": {
            "type": "object",
            "properties": {"case": {"type": "string"}},
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "teach",
        "description": f"Learn from the human's correction of a mistake or an unknown {ticket_noun()}.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "case": {"type": "string"}},
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "add_rule",
        "description": "Take a new company rule from the human and report which exam decisions it changes.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "confirm_rule",
        "description": "Adopt or reject the proposed company rule.",
        "parameters": {
            "type": "object",
            "properties": {"approve": {"type": "boolean"}},
            "required": ["approve"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "run_ticket",
        "description": f"Handle one live {ticket_noun()} by its number.",
        "parameters": {
            "type": "object",
            "properties": {"ticket": {"type": "string"}},
            "required": ["ticket"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "decide",
        "description": "Approve or reject the action Lehrling is waiting to perform.",
        "parameters": {
            "type": "object",
            "properties": {"approve": {"type": "boolean"}},
            "required": ["approve"],
            "additionalProperties": False,
        },
    },
    {
        "type": "function",
        "name": "undo_last",
        "description": "Undo the last agent action.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


def _accept(fn, args: dict) -> dict:
    signature = inspect.signature(fn)
    if any(param.kind == inspect.Parameter.VAR_KEYWORD for param in signature.parameters.values()):
        return args
    allowed = set(signature.parameters)
    return {key: value for key, value in args.items() if key in allowed}


async def call_tool(name: str, args: dict | None = None) -> dict:
    fn = TOOL_FUNCS.get(name)
    if fn is None:
        return {"say": f"I don't have an action called {name}.", "error": "unknown tool"}
    payload = _accept(fn, args or {})
    mode_from = await _mode()
    try:
        result = await fn(**payload)
    except ExecutorBusy:
        raise
    except MissingDevA as exc:
        result = {"say": "That part isn't ready yet.", "error": str(exc)}
    except Exception as exc:
        log.error("tools", "tools.error", str(exc), exc=exc, name=name)
        result = {"say": "I couldn't do that.", "error": str(exc)}
    if not isinstance(result, dict):
        result = {"say": "Done.", "result": result}
    result.setdefault("say", "Done.")
    mode_to = await _mode()
    log.info(
        "tools",
        "tools.call",
        name,
        name=name,
        args=payload,
        say=result.get("say"),
        mode_from=mode_from,
        mode_to=mode_to,
    )
    return result


@router.post("/api/tools/{name}")
async def post_tool(name: str, request: Request):
    raw = await request.body()
    body: dict = {}
    if raw:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise HTTPException(400, "body must be JSON") from exc
        if not isinstance(parsed, dict):
            raise HTTPException(400, "body must be a JSON object")
        body = parsed
    try:
        return await call_tool(name, body)
    except ExecutorBusy as exc:
        raise HTTPException(409, str(exc)) from exc
