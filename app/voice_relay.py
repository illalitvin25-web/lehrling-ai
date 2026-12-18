"""Browser voice websocket. The xAI key stays on the server.

Session audio fields follow the xAI cookbook voice-agent web example and the
speech-to-speech guide: audio.input/output.format = {type: audio/pcm, rate: 24000}.
turn_detection is null (push-to-talk), as required by the spec, not server VAD.
reasoning.effort is none, nested the same way the dotted session fields are.
"""

from __future__ import annotations

import asyncio
import base64
import inspect
import json
import os
import time

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import Response

from app.grok import GrokUnavailable, transcribe, tts
from app.tools import TOOL_SPECS, VOICE_CALL, call_tool

try:
    from app.logs import log
except ImportError:
    from app.grok import log

router = APIRouter()
_speak_suppress = 0
_voice_health = "untested"

def _who() -> str:
    """Who the agent is, from the domain: the GP practice on stage, accounting for erp."""
    try:
        from app import domain

        d = domain.get()
        role = str(d.get("agent_role") or "").strip()
        title = str(d.get("title") or "").strip()
        noun = str(d.get("ticket_noun_plural") or "cases").strip()
        medical = d.get("name") == "med"
    except Exception:
        role, title, noun, medical = "", "", "cases", False
    who = "You are Lehrling, an AI apprentice"
    if role:
        who += f", working as {role}"
    if title:
        who += f", in {title}"
    return who + f". You handle {noun}. " + ("You never diagnose. " if medical else "")


INSTRUCTIONS = (
    _who()
    + "You never invent facts about rules, exams, cases or decisions: you call a tool "
    "and say its `say` field, shortened if needed. Keep every answer under two sentences. "
    "Messages starting with EVENT: are notifications — say them in one short sentence. "
    'Before calling stop_and_learn, teach or add_rule, say "Give me a moment." '
    "When the human answers your question, call answer_question. "
    'When they explain a mistake or answer your "I don\'t know" question, call teach. '
    "When they propose a new company rule, call add_rule; when they confirm or reject it, "
    "call confirm_rule. When they say approve or reject, call decide."
)


class VoiceUnavailable(Exception):
    """The selected voice provider cannot open a session."""


def voice_provider() -> str:
    name = os.getenv("VOICE_PROVIDER", "grok").strip().lower()
    return name or "grok"


def health_voice() -> str:
    return _voice_health


class _VoiceBase:
    def __init__(self, on_message, run_tool):
        self.on_message = on_message
        self.run_tool = run_tool
        self.busy = False

    async def start(self, instructions: str, tools: list) -> None:
        raise NotImplementedError

    async def append_audio(self, b64: str) -> None:
        raise NotImplementedError

    async def clear_audio(self) -> None:
        return None

    async def commit(self) -> None:
        raise NotImplementedError

    async def send_event_text(self, text: str) -> None:
        raise NotImplementedError

    async def close(self) -> None:
        return None


class GrokVoice(_VoiceBase):
    """Server-side client for wss://api.x.ai/v1/realtime."""

    def __init__(self, on_message, run_tool):
        super().__init__(on_message, run_tool)
        self.ws = None
        self._reader: asyncio.Task | None = None
        self._send_lock = asyncio.Lock()
        self._batch: list[dict] = []
        self._flushing = False
        self._flush_token = 0
        self._tool_lock = asyncio.Lock()
        self._closed = False
        self._audio_out = 0
        self._audio_out_bytes = 0
        self._ready = False
        self._ready_event = asyncio.Event()
        self._reconnects = 0

    async def start(self, instructions: str, tools: list) -> None:
        key = os.getenv("XAI_API_KEY", "").strip()
        if not key:
            raise VoiceUnavailable("XAI_API_KEY is not set")
        model = os.getenv("VOICE_MODEL", "grok-voice-latest").strip() or "grok-voice-latest"
        import websockets

        url = f"wss://api.x.ai/v1/realtime?model={model}"
        try:
            self.ws = await websockets.connect(
                url,
                additional_headers={"Authorization": f"Bearer {key}"},
                max_size=8_000_000,
            )
        except Exception as exc:
            log.error("voice", "voice.session.error", "realtime connect failed", exc=exc, model=model)
            raise VoiceUnavailable(f"Grok Voice did not connect: {exc}") from exc
        log.info("voice", "voice.session.open", "realtime connected", model=model, provider="grok")
        self._reader = asyncio.create_task(self._read_loop())
        await self._send(self._session_update(instructions, tools))
        try:
            await asyncio.wait_for(self._ready_event.wait(), timeout=8)
        except asyncio.TimeoutError as exc:
            raise VoiceUnavailable("Grok Voice did not confirm the session") from exc

    def _session_update(self, instructions: str, tools: list) -> dict:
        voice = os.getenv("VOICE_ID", "eve").strip() or "eve"
        return {
            "type": "session.update",
            "session": {
                "instructions": instructions,
                "voice": voice,
                "turn_detection": None,
                "tools": tools,
                "reasoning": {"effort": "none"},
                "audio": {
                    "input": {"format": {"type": "audio/pcm", "rate": 24000}},
                    "output": {"format": {"type": "audio/pcm", "rate": 24000}},
                },
            },
        }

    async def _send(self, payload: dict) -> None:
        if self.ws is None:
            raise VoiceUnavailable("voice socket is closed")
        raw = json.dumps(payload)
        async with self._send_lock:
            await self.ws.send(raw)

    async def append_audio(self, b64: str) -> None:
        await self._send({"type": "input_audio_buffer.append", "audio": b64})

    async def clear_audio(self) -> None:
        await self._send({"type": "input_audio_buffer.clear"})

    async def _arm_flush(self) -> None:
        self._flush_token += 1
        token = self._flush_token
        await asyncio.sleep(1.2)
        if self._closed or token != self._flush_token or not self._batch:
            return
        log.warn("voice", "voice.tool.flush_timeout", "flushing tools without response.done")
        await self._flush_tools()

    async def commit(self) -> None:
        await self._send({"type": "input_audio_buffer.commit"})
        await self._send({"type": "response.create"})
        self.busy = True

    async def send_event_text(self, text: str) -> None:
        await self._send(
            {
                "type": "conversation.item.create",
                "item": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": f"EVENT: {text}"}],
                },
            }
        )
        await self._send({"type": "response.create"})
        self.busy = True

    async def close(self) -> None:
        self._closed = True
        if self._reader is not None:
            self._reader.cancel()
            self._reader = None
        if self.ws is not None:
            try:
                await self.ws.close()
            except Exception:
                pass
            self.ws = None
        log.info("voice", "voice.session.close", "realtime closed")

    async def _read_loop(self) -> None:
        try:
            async for raw in self.ws:
                if self._closed:
                    break
                try:
                    event = json.loads(raw)
                except json.JSONDecodeError:
                    log.warn("voice", "voice.message.bad", "non-json realtime frame")
                    continue
                await self._handle(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if self._closed:
                return
            log.error("voice", "voice.session.error", "realtime read failed", exc=exc)
            if self._reconnects < 1:
                self._reconnects += 1
                log.warn("voice", "voice.reconnect", "one reconnect after a dropped socket")
            await self.on_message("error", {"text": "The voice session dropped."})

    async def _handle(self, event: dict) -> None:
        kind = event.get("type")
        if kind == "session.updated":
            self._ready = True
            self._ready_event.set()
            log.info("voice", "voice.session.updated", "session ready")
            return
        if kind in {"response.output_audio.delta", "response.audio.delta"}:
            delta = event.get("delta") or ""
            if delta:
                self._audio_out += 1
                try:
                    self._audio_out_bytes += len(base64.b64decode(delta))
                except Exception:
                    pass
                self.busy = True
                await self.on_message("audio", {"pcm16": delta})
            return
        if kind in {"response.output_audio_transcript.done", "response.audio_transcript.done"}:
            text = event.get("transcript") or ""
            if text:
                await self.on_message("transcript", {"text": text})
            return
        if kind in {"response.output_audio_transcript.delta", "response.audio_transcript.delta"}:
            return
        if kind == "response.function_call_arguments.done":
            self._batch.append(event)
            self.busy = True
            asyncio.create_task(self._arm_flush())
            return
        if kind == "response.done":
            self._flush_token += 1
            continued = await self._flush_tools()
            log.info(
                "voice",
                "voice.audio.done",
                "response finished",
                chunks=self._audio_out,
                bytes=self._audio_out_bytes,
            )
            self._audio_out = 0
            self._audio_out_bytes = 0
            if continued:
                return
            self.busy = False
            await self.on_message("idle", {})
            return
        if kind == "error":
            message = ""
            detail = event.get("error")
            if isinstance(detail, dict):
                message = str(detail.get("message") or detail.get("code") or "")
            message = message or str(event.get("message") or "voice error")
            log.error("voice", "voice.error", message)
            await self.on_message("error", {"text": message})

    async def _flush_tools(self) -> bool:
        async with self._tool_lock:
            return await self._flush_tools_locked()

    async def _flush_tools_locked(self) -> bool:
        if self._flushing or not self._batch:
            return False
        self._flushing = True
        batch = self._batch
        self._batch = []
        outputs = []
        continued = False
        try:
            for event in batch:
                name = str(event.get("name") or "")
                call_id = event.get("call_id")
                raw_args = event.get("arguments") or "{}"
                if isinstance(raw_args, str):
                    try:
                        args = json.loads(raw_args or "{}")
                    except json.JSONDecodeError:
                        args = {}
                elif isinstance(raw_args, dict):
                    args = raw_args
                else:
                    args = {}
                started = time.perf_counter()
                result = await self.run_tool(name, args if isinstance(args, dict) else {})
                log.info(
                    "voice",
                    "voice.tool",
                    name,
                    name=name,
                    args=args,
                    say=(result or {}).get("say") if isinstance(result, dict) else "",
                    duration_ms=round((time.perf_counter() - started) * 1000),
                )
                outputs.append((call_id, result))
            for call_id, result in outputs:
                await self._send(
                    {
                        "type": "conversation.item.create",
                        "item": {
                            "type": "function_call_output",
                            "call_id": call_id,
                            "output": json.dumps(result if isinstance(result, dict) else {"say": str(result)}),
                        },
                    }
                )
            if outputs:
                await self._send({"type": "response.create"})
                self.busy = True
                continued = True
        finally:
            self._flushing = False
        return continued


class MazedVoice(_VoiceBase):
    """Same methods as GrokVoice. The Mazed variant is unknown until a base URL and docs exist.

    This class never sends the API key. A missing or undocumented base URL is a hard stop.
    """

    async def start(self, instructions: str, tools: list) -> None:
        has_key = bool(os.getenv("MAZED_API_KEY", "").strip())
        has_base = bool(os.getenv("MAZED_BASE_URL", "").strip())
        log.warn(
            "voice",
            "voice.mazed.unavailable",
            "Mazed variant unknown; key not sent",
            has_key=has_key,
            has_base_url=has_base,
            variant="unknown",
        )
        if not has_base:
            raise VoiceUnavailable(
                "Mazed variant unknown: MAZED_BASE_URL is missing, so the session stays on Grok."
            )
        raise VoiceUnavailable(
            "MAZED_BASE_URL is set but the repo has no Mazed API docs, so the key was not sent."
        )

    async def append_audio(self, b64: str) -> None:
        raise VoiceUnavailable("Mazed session is not open")

    async def commit(self) -> None:
        raise VoiceUnavailable("Mazed session is not open")

    async def send_event_text(self, text: str) -> None:
        raise VoiceUnavailable("Mazed session is not open")

    async def close(self) -> None:
        return None


def build_voice(on_message, run_tool) -> _VoiceBase:
    name = voice_provider()
    if name == "mazed":
        return MazedVoice(on_message, run_tool)
    if name != "grok":
        log.warn("voice", "voice.provider.unknown", "unknown provider, using grok", provider=name)
    return GrokVoice(on_message, run_tool)


async def _lesson_mode() -> bool:
    try:
        from app import store
    except ImportError:
        return False
    fn = getattr(store, "get_mode", None)
    if not callable(fn):
        return False
    mode = fn()
    if inspect.isawaitable(mode):
        mode = await mode
    return str(mode or "") == "lesson"


async def _record_say(text: str) -> bool:
    event = {"t": int(time.time() * 1000), "op": "say", "text": text, "source": "stt"}
    try:
        from app import store
    except ImportError:
        log.warn("voice", "lesson.say.dropped", "store.py missing; say not recorded", text=text)
        return False
    for name in ("record_lesson_event", "add_lesson_event", "add_comment"):
        fn = getattr(store, name, None)
        if not callable(fn):
            continue
        result = fn(event if name != "add_comment" else text)
        if inspect.isawaitable(result):
            await result
        return True
    log.warn("voice", "lesson.say.dropped", "no lesson recorder on store", text=text)
    return False


class BrowserSession:
    def __init__(self, websocket: WebSocket):
        self.websocket = websocket
        self.voice: _VoiceBase | None = None
        self.closed = False
        self.speaking = False
        self._events: asyncio.Task | None = None
        self._queue: list[str] = []
        self._event_inflight = False
        self._in_chunks = 0

    async def _send(self, payload: dict) -> None:
        if self.closed:
            return
        await self.websocket.send_json(payload)

    async def _on_message(self, kind: str, payload: dict) -> None:
        if kind == "audio":
            self.speaking = True
            await self._send({"type": "status", "session": "connected", "speaking": True})
            await self._send({"type": "audio", "pcm16": payload.get("pcm16") or ""})
        elif kind == "transcript":
            await self._send({"type": "agent_text", "text": payload.get("text") or ""})
        elif kind == "error":
            await self._send({"type": "error", "text": payload.get("text") or "voice error"})
        elif kind == "idle":
            self.speaking = False
            self._event_inflight = False
            await self._send({"type": "status", "session": "connected", "speaking": False})
            await self._drain_event()

    async def _run_tool(self, name: str, args: dict) -> dict:
        global _speak_suppress
        _speak_suppress += 1
        token = VOICE_CALL.set(True)
        try:
            result = await call_tool(name, args)
        finally:
            VOICE_CALL.reset(token)
            _speak_suppress -= 1
        await self._send({"type": "tool", "name": name, "say": (result or {}).get("say", "")})
        return result

    async def _drain_event(self) -> None:
        if self._event_inflight or self.speaking or not self._queue or self.voice is None:
            return
        if getattr(self.voice, "busy", False) or _speak_suppress:
            return
        text = self._queue.pop(0)
        self._event_inflight = True
        try:
            await self.voice.send_event_text(text)
        except VoiceUnavailable as exc:
            self._event_inflight = False
            await self._send({"type": "error", "text": str(exc)})

    async def _pump_events(self) -> None:
        try:
            from app.events import subscribe
        except ImportError:
            log.warn("voice", "events.missing", "events.subscribe missing")
            return
        sub = subscribe()
        if inspect.isawaitable(sub):
            sub = await sub
        while not self.closed:
            if hasattr(sub, "get"):
                event = await sub.get()
            else:
                event = await anext(sub)
            if not isinstance(event, dict) or not event.get("speak"):
                continue
            if event.get("voiced"):  # emitted inside our own tool call: the model already says it
                continue
            text = str(event.get("text") or "")
            if not text:
                continue
            if _speak_suppress or self.speaking or self._event_inflight or (self.voice and self.voice.busy):
                self._queue.append(text)
            else:
                self._queue.append(text)
                await self._drain_event()

    async def start(self) -> None:
        global _voice_health
        self.voice = build_voice(self._on_message, self._run_tool)
        provider = voice_provider()
        try:
            await self.voice.start(INSTRUCTIONS, TOOL_SPECS)
        except VoiceUnavailable as exc:
            _voice_health = f"error: {exc}"
            log.error("voice", "voice.session.error", str(exc), provider=provider)
            await self._send({"type": "error", "text": str(exc)})
            await self._send({"type": "status", "session": "fallback", "speaking": False})
            return
        _voice_health = "ok"
        await self._send({"type": "status", "session": "connected", "speaking": False})
        self._events = asyncio.create_task(self._pump_events())

    async def handle(self, message: dict) -> None:
        kind = message.get("type")
        if kind == "start":
            await self.start()
        elif kind == "ptt_down":
            self._in_chunks = 0
            log.info("voice", "voice.ptt_down", "ptt down")
            if await _lesson_mode():
                return
            if self.voice is not None and hasattr(self.voice, "clear_audio"):
                try:
                    await self.voice.clear_audio()
                except VoiceUnavailable as exc:
                    await self._send({"type": "error", "text": str(exc)})
        elif kind == "audio":
            if await _lesson_mode():
                return
            pcm = message.get("pcm16") or ""
            if not pcm or self.voice is None:
                return
            self._in_chunks += 1
            try:
                await self.voice.append_audio(pcm)
            except VoiceUnavailable as exc:
                await self._send({"type": "error", "text": str(exc)})
        elif kind == "ptt_up":
            chunks = self._in_chunks
            self._in_chunks = 0
            log.info("voice", "voice.ptt_up", "ptt up", chunks=chunks)
            if await _lesson_mode() or self.voice is None:
                return
            try:
                await self.voice.commit()
            except VoiceUnavailable as exc:
                await self._send({"type": "error", "text": str(exc)})
        elif kind == "stop":
            await self.close()

    async def run(self) -> None:
        while not self.closed:
            raw = await self.websocket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                await self._send({"type": "error", "text": "expected a JSON text frame"})
                continue
            if isinstance(message, dict):
                await self.handle(message)

    async def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        if self._events is not None:
            self._events.cancel()
        if self.voice is not None:
            await self.voice.close()


@router.get("/api/voice/livekit_token")
async def livekit_token():
    """Room token for Percept-1. Missing credentials leave /ws/voice on Grok."""
    from app.percept_agent import PerceptNotConfigured, issue_browser_token, missing

    absent = missing()
    if absent:
        raise HTTPException(
            503,
            "LiveKit credentials are not set ("
            + ", ".join(absent)
            + "). Grok voice on /ws/voice is unchanged.",
        )
    try:
        payload = await issue_browser_token()
    except PerceptNotConfigured as exc:
        log.error("voice", "livekit.not_configured", str(exc))
        raise HTTPException(503, "Percept-1 is not configured. Grok voice on /ws/voice is unchanged.") from exc
    except Exception as exc:
        log.error("voice", "livekit.token_failed", "Percept-1 did not start", exc=exc)
        raise HTTPException(503, "Percept-1 did not start. Grok voice on /ws/voice is unchanged.") from exc
    log.info("voice", "livekit.token", "issued room token", room=payload.get("room"))
    return payload


@router.websocket("/ws/voice")
async def ws_voice(websocket: WebSocket):
    await websocket.accept()
    session = BrowserSession(websocket)
    try:
        await session.run()
    except WebSocketDisconnect:
        pass
    finally:
        await session.close()


@router.post("/api/voice/transcribe")
async def voice_transcribe(request: Request):
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("file") or form.get("audio")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(400, "multipart upload needs a file field")
        wav = await upload.read()
    else:
        wav = await request.body()
    if not wav:
        raise HTTPException(400, "empty audio")
    try:
        text = await transcribe(wav)
    except GrokUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    recorded = await _record_say(text)
    return {"text": text, "recorded": recorded}


@router.post("/api/voice/tts")
async def voice_tts(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(400, "body must be JSON") from exc
    text = ""
    if isinstance(body, dict):
        text = str(body.get("text") or "")
    if not text:
        raise HTTPException(400, "text is required")
    try:
        audio = await tts(text)
    except GrokUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    return Response(content=audio, media_type="audio/mpeg")


@router.post("/api/voice/fallback")
async def voice_fallback(request: Request):
    try:
        body = await request.json()
    except Exception as exc:
        raise HTTPException(400, "body must be JSON") from exc
    text = str(body.get("text") or "") if isinstance(body, dict) else ""
    from app.voice_intents import resolve

    return await resolve(text)
