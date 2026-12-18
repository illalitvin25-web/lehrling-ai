"""Keyword routing for the browser fallback voice. The live session uses tools, not this."""

from __future__ import annotations

import inspect
import re

try:
    from app.logs import log
except ImportError:
    from app.grok import log


def intent_for(text: str, mode: str) -> tuple[str, dict]:
    """Map a phrase to a tool name and arguments.

    yes/no follows confirming_rule and deciding, because those modes are defined
    as yes/no. Otherwise approve/yes and reject/no call decide, then the mode table.
    """
    raw = (text or "").strip()
    words = set(re.findall(r"[a-z']+", raw.lower()))
    mode = mode or "idle"
    yes = bool(words & {"approve", "yes", "yeah", "yep"}) or raw.lower() in {"ok", "okay", "do it"}
    no = bool(words & {"reject", "no", "nope"})

    if "undo" in words:
        return "undo_last", {}
    if "why" in words:
        return "explain", {}
    if mode == "confirming_rule":
        if yes and not no:
            return "confirm_rule", {"approve": True}
        if no and not yes:
            return "confirm_rule", {"approve": False}
    if mode == "idle" and "rule" in words:
        return "add_rule", {"text": raw}
    if mode == "deciding" or "approve" in words or "reject" in words or raw.lower() in {"yes", "no", "ok", "okay"}:
        if no and not yes:
            return "decide", {"approve": False}
        if yes and not no:
            return "decide", {"approve": True}
    lower = raw.lower()
    number = re.search(r"\d{3,}", raw)
    rule_talk = "rule" in words or mode in {"answering", "teaching", "lesson"}
    if number and not rule_talk and words & {"run", "take", "handle", "process", "open", "work", "do"}:
        return "run_ticket", {"ticket": number.group(0)}
    if ("exam" in words or "test" in words) and "rule" not in words:
        if words & {"result", "results", "score", "scores", "pass", "passed", "how"}:
            return "exam_result", {}
        if mode not in {"answering", "teaching", "lesson"} or words & {"start", "begin", "take", "run"}:
            return "start_exam", {}
    if "what did you learn" in lower or "what have you learned" in lower or "what do you know" in lower \
            or words & {"status", "state"} and mode != "lesson":
        return "get_state", {}
    if mode == "answering":
        return "answer_question", {"text": raw}
    if mode == "teaching":
        return "teach", {"text": raw}
    if mode == "idle" and "rule" in words:
        return "add_rule", {"text": raw}
    if mode == "lesson" and raw:
        return "add_comment", {"text": raw}
    return "none", {}


async def _mode() -> str:
    try:
        from app import store
    except ImportError:
        log.warn("tools", "store.missing", "store.get_mode missing for fallback voice")
        return "idle"
    fn = getattr(store, "get_mode", None)
    if not callable(fn):
        return "idle"
    mode = fn()
    if inspect.isawaitable(mode):
        mode = await mode
    return str(mode or "idle")


async def resolve(text: str) -> dict:
    mode = await _mode()
    name, args = intent_for(text, mode)
    log.info("voice", "voice.fallback", "fallback intent", mode=mode, intent=name, text=text)
    if name == "none":
        return {"say": "I didn't catch that. Please say it again.", "intent": None, "mode": mode}
    from app.tools import call_tool

    result = await call_tool(name, args)
    if isinstance(result, dict):
        result = dict(result)
        result["intent"] = name
        return result
    return {"say": "Done.", "intent": name}
