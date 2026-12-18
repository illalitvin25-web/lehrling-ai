"""Percept-1 via LiveKit (Mazed), TZ M9a.

Install when proving a room (not required for Grok voice):
pip install "livekit-plugins-mazed @ https://percept.mazed.ai/downloads/livekit_plugins_mazed-0.1.0-py3-none-any.whl"


PerceptSession is the whole agent. The 14 tools are the same functions as
app/tools.py. The coach and the lesson page join this room with a microphone
and a screen share. /ws/voice stays the Grok fallback when the room token
fails. A Percept room starts only when LiveKit and Mazed credentials are
present and something asks for a room token.
"""

from __future__ import annotations

import asyncio
import json
import os

ROOM = "lehrling"
_REQUIRED = ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "MAZED_API_KEY")

_lock = asyncio.Lock()
_room = None
_session = None
_speak_task: asyncio.Task | None = None


class PerceptNotConfigured(Exception):
    """Credentials or the LiveKit plugin are missing. Grok voice is untouched."""


def missing() -> list[str]:
    """Names of required env vars that are empty. Never the values."""
    absent = []
    for name in _REQUIRED:
        if not os.getenv(name, "").strip():
            absent.append(name)
    return absent


def _gone() -> bool:
    """Percept left the room or its session ended (the plugin closes the connection)."""
    conn = getattr(_session, "_conn", None)
    return bool(getattr(conn, "closed", False))


def percept_status() -> str:
    """ready when Percept is in the room, configured when credentials exist, else missing."""
    if missing():
        return "missing"
    if _session is not None and not _gone():
        return "ready"
    return "configured"


async def _drop_dead_session() -> None:
    """Forget a session whose Percept has left, so the next Start voice starts a fresh one."""
    global _room, _session, _speak_task
    if _speak_task is not None:
        _speak_task.cancel()
    room, _room, _session, _speak_task = _room, None, None, None
    if room is not None:
        try:
            await room.disconnect()
        except Exception:
            pass


def _voice() -> str:
    name = os.getenv("PERCEPT_VOICE", "derek").strip().lower() or "derek"
    if name not in {"derek", "sophie"}:
        return "derek"
    return name


def _instructions() -> str:
    from app.voice_relay import INSTRUCTIONS

    return INSTRUCTIONS


def _fit(result: dict) -> dict:
    """Percept truncates tool results past about 14 KB. Keep the spoken line."""
    try:
        raw = json.dumps(result, ensure_ascii=False, default=str)
    except TypeError:
        raw = str(result)
    if len(raw.encode("utf-8")) <= 14_000:
        return result
    return {"say": str(result.get("say") or "")[:2000]}


async def _call(name: str, args: dict | None = None) -> dict:
    from app.tools import VOICE_CALL, call_tool

    # Percept speaks this tool's say itself; events emitted inside the call are marked voiced
    # so _speak_loop does not say them a second time (the "I will … Should I go ahead?" line).
    token = VOICE_CALL.set(True)
    try:
        result = await call_tool(name, args or {})
    finally:
        VOICE_CALL.reset(token)
    if not isinstance(result, dict):
        return {"say": str(result)}
    return _fit(result)


def build_tools() -> list:
    """The 14 agent actions as LiveKit function tools. They call tools.py."""
    from livekit.agents import function_tool

    from app.tools import TOOL_SPECS

    descriptions = {spec["name"]: spec["description"] for spec in TOOL_SPECS}

    @function_tool(description=descriptions["get_state"])
    async def get_state() -> dict:
        """Read the current lesson, skill, exam, trust level, and what Lehrling is waiting for."""
        return await _call("get_state")

    @function_tool(description=descriptions["start_lesson"])
    async def start_lesson() -> dict:
        """Start a lesson. The human will demonstrate the work and explain why."""
        return await _call("start_lesson")

    @function_tool(description=descriptions["add_comment"])
    async def add_comment(text: str) -> dict:
        """Add the human's spoken reason to the active lesson.

        Args:
            text: The sentence the human said.
        """
        return await _call("add_comment", {"text": text})

    @function_tool(description=descriptions["stop_and_learn"])
    async def stop_and_learn() -> dict:
        """End the lesson and infer rules from what the human showed and said."""
        return await _call("stop_and_learn")

    @function_tool(description=descriptions["answer_question"])
    async def answer_question(text: str) -> dict:
        """Answer Lehrling's current question and update the rules.

        Args:
            text: The human's answer.
        """
        return await _call("answer_question", {"text": text})

    @function_tool(description=descriptions["start_exam"])
    async def start_exam() -> dict:
        """Start the exam in the background. The result is spoken when it finishes."""
        return await _call("start_exam")

    @function_tool(description=descriptions["exam_result"])
    async def exam_result() -> dict:
        """Read the latest exam score."""
        return await _call("exam_result")

    @function_tool(description=descriptions["explain"])
    async def explain(case: str = "") -> dict:
        """Explain why Lehrling decided an exam case or the latest action.

        Args:
            case: Exam case id. Empty means the latest decision.
        """
        args = {"case": case} if case else {}
        return await _call("explain", args)

    @function_tool(description=descriptions["teach"])
    async def teach(text: str, case: str = "") -> dict:
        """Learn from the human's correction of a mistake or an unknown case.

        Args:
            text: The rule the human explained.
            case: Case or ticket id. Empty uses the case already in conversation.
        """
        args = {"text": text}
        if case:
            args["case"] = case
        return await _call("teach", args)

    @function_tool(description=descriptions["add_rule"])
    async def add_rule(text: str) -> dict:
        """Take a new company rule from the human and report which exam decisions it changes.

        Args:
            text: The rule in the human's words.
        """
        return await _call("add_rule", {"text": text})

    @function_tool(description=descriptions["confirm_rule"])
    async def confirm_rule(approve: bool) -> dict:
        """Adopt or reject the proposed company rule.

        Args:
            approve: True adopts the rule.
        """
        return await _call("confirm_rule", {"approve": approve})

    @function_tool(description=descriptions["run_ticket"])
    async def run_ticket(ticket: str) -> dict:
        """Handle one live ticket by its number.

        Args:
            ticket: The ticket number.
        """
        return await _call("run_ticket", {"ticket": ticket})

    @function_tool(description=descriptions["decide"])
    async def decide(approve: bool) -> dict:
        """Approve or reject the action Lehrling is waiting to perform.

        Args:
            approve: True performs the waiting action.
        """
        return await _call("decide", {"approve": approve})

    @function_tool(description=descriptions["undo_last"])
    async def undo_last() -> dict:
        """Undo the last agent action."""
        return await _call("undo_last")

    return [
        get_state,
        start_lesson,
        add_comment,
        stop_and_learn,
        answer_question,
        start_exam,
        exam_result,
        explain,
        teach,
        add_rule,
        confirm_rule,
        run_ticket,
        decide,
        undo_last,
    ]


def _mint(identity: str, name: str) -> str:
    from livekit.api import AccessToken, VideoGrants

    grants = VideoGrants(
        room_join=True,
        room=ROOM,
        can_publish=True,
        can_subscribe=True,
        can_publish_data=True,
    )
    token = AccessToken(os.environ["LIVEKIT_API_KEY"].strip(), os.environ["LIVEKIT_API_SECRET"].strip())
    token.with_identity(identity).with_name(name).with_grants(grants)
    return token.to_jwt()


async def _speak_loop(percept) -> None:
    from app.events import subscribe, unsubscribe

    try:
        from app.logs import log
    except ImportError:
        from app.grok import log

    queue = subscribe()
    try:
        while True:
            event = await queue.get()
            if not isinstance(event, dict) or not event.get("speak"):
                continue
            if event.get("voiced"):  # emitted inside Percept's own tool call: already spoken
                continue
            text = str(event.get("text") or "").strip()
            if not text:
                continue
            try:
                await percept.generate_reply(instructions=f"EVENT: {text}. Say this in one short sentence.")
            except Exception as exc:
                log.warn("voice", "percept.speak_failed", "generate_reply failed", exc=exc)
    finally:
        unsubscribe(queue)


async def ensure_session() -> None:
    """Join room `lehrling` and start Percept-1. No-op when a session is already up."""
    global _room, _session, _speak_task
    absent = missing()
    if absent:
        raise PerceptNotConfigured("missing " + ", ".join(absent))
    async with _lock:
        if _session is not None and _gone():
            try:
                from app.logs import log

                log.warn("voice", "percept.session.gone", "Percept left the room; starting a new session")
            except ImportError:
                pass
            await _drop_dead_session()
        if _session is not None:
            return
        try:
            from app.logs import log
        except ImportError:
            from app.grok import log
        try:
            from livekit import rtc
            from livekit.plugins import mazed
        except ImportError as exc:
            raise PerceptNotConfigured("livekit-plugins-mazed is not installed") from exc
        room = rtc.Room()
        try:
            await room.connect(os.environ["LIVEKIT_URL"].strip(), _mint("lehrling-agent", "Lehrling"))
            percept = mazed.PerceptSession(
                instructions=_instructions(),
                tools=build_tools(),
                voice=_voice(),
                greet=False,
                participant_identity="coach",
                keyterms=[
                    "Lehrling",
                    "Geselle",
                    "Meister",
                    "PraxisDesk",
                    "refill",
                    "to the doctor",
                ],
            )
            await percept.start(room)
        except Exception:
            try:
                await room.disconnect()
            except Exception:
                pass
            raise
        _room = room
        _session = percept
        _speak_task = asyncio.create_task(_speak_loop(percept))
        log.info("voice", "percept.session.open", "Percept-1 joined", room=ROOM, voice=_voice())


async def issue_browser_token() -> dict:
    """Short-lived join token for the coach. The LiveKit secret stays on the server."""
    absent = missing()
    if absent:
        raise PerceptNotConfigured("missing " + ", ".join(absent))
    await ensure_session()
    return {
        "url": os.environ["LIVEKIT_URL"].strip(),
        "token": _mint("coach", "Coach"),
        "room": ROOM,
        "identity": "coach",
    }
