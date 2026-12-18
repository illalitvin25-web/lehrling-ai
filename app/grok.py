"""Grok text, speech-to-text, and text-to-speech.

No mocks: every successful payload comes from the xAI API. Disk cache stores
only responses that parsed as JSON. Until app/logs.py exists, this module
provides the log.info/warn/error(component, event, msg, **data) shim the
other Dev B modules import.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import os
import re
import struct
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv
from openai import AsyncOpenAI

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

try:
    from zoneinfo import ZoneInfo

    BERLIN = ZoneInfo("Europe/Berlin")
except Exception:  # pragma: no cover - tzdata missing
    BERLIN = timezone(timedelta(hours=1))

_JSON_MODE = True
_SEQ = 0
_LOG_SEQ = 0
_LOG_FILE: Path | None = None
_HEALTH: dict[str, tuple[float, str]] = {}
_CLIENT: AsyncOpenAI | None = None


class GrokUnavailable(Exception):
    """The xAI API cannot answer. Callers should surface this, not invent a reply."""


def _now() -> str:
    return datetime.now(BERLIN).isoformat(timespec="milliseconds")


def _secret_values() -> list[str]:
    found = []
    for name, value in os.environ.items():
        if not value or len(value) < 12:
            continue
        upper = name.upper()
        if any(part in upper for part in ("KEY", "TOKEN", "SECRET", "PASSWORD", "AUTHORIZATION")):
            found.append(value)
    return found


def _scrub_str(text: str) -> str:
    for secret in _secret_values():
        if secret and secret in text:
            text = text.replace(secret, "[redacted]")
    text = re.sub(r"Bearer\s+\S+", "Bearer [redacted]", text)
    text = re.sub(r"mzd_[A-Za-z0-9]+", "[redacted]", text)
    text = re.sub(r"xai-[A-Za-z0-9_\-]+", "[redacted]", text)
    return text


def _scrub(value):
    if isinstance(value, str):
        return _cut(_scrub_str(value))
    if isinstance(value, dict):
        return {str(k): _scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    return value


def _cut(text: str) -> str:
    if len(text) > 2000:
        return text[:2000] + f"…[+{len(text) - 2000} chars]"
    return text


class _FallbackLog:
    """JSONL logger used only when app.logs is not importable. No print."""

    def _write(self, level: str, component: str, event: str, msg: str, **data) -> dict:
        global _LOG_SEQ, _LOG_FILE
        _LOG_SEQ += 1
        top = {}
        payload = {}
        for key, value in data.items():
            if key in {"request_id", "run_id", "case", "duration_ms"}:
                top[key] = value
            else:
                payload[key] = _scrub(value)
        record = {
            "ts": _now(),
            "seq": _LOG_SEQ,
            "level": level,
            "component": component,
            "event": event,
            "msg": _cut(_scrub_str(str(msg))),
            **top,
            "data": payload,
        }
        if _LOG_FILE is None:
            folder = ROOT / "data" / "logs"
            folder.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now(BERLIN).strftime("%Y%m%d-%H%M%S")
            _LOG_FILE = folder / f"run-{stamp}.jsonl"
        with _LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def info(self, component, event, msg, **data):
        return self._write("INFO", component, event, msg, **data)

    def warn(self, component, event, msg, **data):
        return self._write("WARN", component, event, msg, **data)

    def error(self, component, event, msg, exc=None, **data):
        if exc is not None:
            data = dict(data)
            data["traceback"] = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        return self._write("ERROR", component, event, msg, **data)


try:
    from app.logs import log
except ImportError:
    log = _FallbackLog()


def _require_key() -> str:
    key = os.getenv("XAI_API_KEY", "").strip()
    if not key:
        raise GrokUnavailable("XAI_API_KEY is not set")
    return key


def _model(fast: bool) -> str:
    if fast:
        name = os.getenv("GROK_MODEL_FAST", "").strip() or os.getenv("GROK_MODEL", "").strip()
    else:
        name = os.getenv("GROK_MODEL", "").strip()
    if not name:
        raise GrokUnavailable("GROK_MODEL is not set")
    return name


def _client() -> AsyncOpenAI:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = AsyncOpenAI(api_key=_require_key(), base_url="https://api.x.ai/v1")
    return _CLIENT


def _format_rejected(exc: Exception) -> bool:
    text = str(exc).lower()
    return "response_format" in text or "json_object" in text


def _extract_json(text: str) -> dict:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("no JSON object in model text")
        parsed = json.loads(raw[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("model JSON is not an object")
    return parsed


def _cache_id(kind: str, system: str, payload, model: str) -> str:
    blob = json.dumps(
        {"kind": kind, "system": system, "payload": payload, "model": model},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _safe_kind(kind: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]+", "_", kind or "call")
    return cleaned[:40] or "call"


def _cache_path(kind: str, digest: str) -> Path:
    return ROOT / "data" / "grok_cache" / f"{_safe_kind(kind)}_{digest}.json"


def _read_cache(kind: str, digest: str):
    path = _cache_path(kind, digest)
    if not path.exists():
        return None
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    response = saved.get("response") if isinstance(saved, dict) else None
    if isinstance(response, dict):
        return response
    return None


def _write_cache(kind: str, digest: str, response: dict) -> None:
    path = _cache_path(kind, digest)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"response": response, "kind": kind, "cached_at": _now()}, ensure_ascii=False),
        encoding="utf-8",
    )


def _dump_exchange(seq: int, kind: str, request: dict, response: dict) -> None:
    folder = ROOT / "data" / "logs" / "grok"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{seq}_{_safe_kind(kind)}.json"
    payload = {"request": _scrub(request), "response": _scrub(response)}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _next_seq() -> int:
    global _SEQ
    _SEQ += 1
    return _SEQ


async def _emit_read() -> None:
    try:
        from app.events import emit
    except ImportError:
        log.warn("grok", "emit.missing", "events.emit missing")
        return
    result = emit("read", "Thinking with Grok…")
    if inspect.isawaitable(result):
        await result


async def _complete(messages: list[dict], model: str) -> tuple[str, dict]:
    global _JSON_MODE
    client = _client()
    kwargs = {"model": model, "messages": messages, "temperature": 0}
    if _JSON_MODE:
        kwargs["response_format"] = {"type": "json_object"}
    try:
        response = await client.chat.completions.create(**kwargs)
    except Exception as exc:
        if kwargs.get("response_format") and _format_rejected(exc):
            _JSON_MODE = False
            log.warn(
                "grok",
                "grok.call.error",
                "response_format rejected, reading JSON from text",
                retry_reason=_scrub_str(str(exc))[:300],
            )
            kwargs.pop("response_format", None)
            response = await client.chat.completions.create(**kwargs)
        else:
            raise
    text = ""
    if response.choices:
        text = response.choices[0].message.content or ""
    usage = {"tokens_in": None, "tokens_out": None}
    if response.usage is not None:
        usage["tokens_in"] = response.usage.prompt_tokens
        usage["tokens_out"] = response.usage.completion_tokens
    finish = None
    if response.choices:
        finish = response.choices[0].finish_reason
    return text, {"usage": usage, "finish_reason": finish}


async def chat_json(kind: str, system: str, payload, fast: bool = False) -> dict:
    """Return a JSON object from Grok. One retry on invalid JSON. Cache real replies only."""
    try:
        _require_key()
        model = _model(fast)
    except GrokUnavailable as exc:
        log.error("grok", "grok.call.error", str(exc), kind=kind, cache_hit=False)
        raise
    digest = _cache_id(kind, system or "", payload, model)
    cached = _read_cache(kind, digest)
    if cached is not None:
        log.info(
            "grok",
            "grok.call.done",
            f"{kind} cache hit",
            kind=kind,
            model=model,
            cache_hit=True,
            duration_ms=0,
            tokens_in=0,
            tokens_out=0,
        )
        return cached

    await _emit_read()
    messages = [
        {"role": "system", "content": system or ""},
        {
            "role": "user",
            "content": json.dumps(payload if payload is not None else {}, ensure_ascii=False, sort_keys=True, default=str),
        },
    ]
    last_error: Exception | None = None
    for attempt in (1, 2):
        started = time.perf_counter()
        log.info(
            "grok",
            "grok.call.start",
            f"{kind} attempt {attempt}",
            kind=kind,
            model=model,
            cache_hit=False,
            attempt=attempt,
        )
        try:
            text, meta = await _complete(messages, model)
        except GrokUnavailable:
            raise
        except Exception as exc:
            duration_ms = round((time.perf_counter() - started) * 1000)
            log.error(
                "grok",
                "grok.call.error",
                "Grok request failed",
                exc=exc,
                kind=kind,
                model=model,
                cache_hit=False,
                duration_ms=duration_ms,
                attempt=attempt,
            )
            raise GrokUnavailable(f"Grok request failed: {exc}") from exc
        duration_ms = round((time.perf_counter() - started) * 1000)
        usage = meta.get("usage") or {}
        seq_record = log.info(
            "grok",
            "grok.call.done",
            f"{kind} response",
            kind=kind,
            model=model,
            cache_hit=False,
            duration_ms=duration_ms,
            tokens_in=usage.get("tokens_in"),
            tokens_out=usage.get("tokens_out"),
            attempt=attempt,
        )
        seq = seq_record.get("seq") if isinstance(seq_record, dict) else _next_seq()
        _dump_exchange(
            seq,
            kind,
            {"model": model, "temperature": 0, "messages": messages, "attempt": attempt},
            {"text": text, **meta},
        )
        try:
            parsed = _extract_json(text)
        except (ValueError, json.JSONDecodeError) as exc:
            last_error = exc
            log.warn(
                "grok",
                "grok.call.error",
                "invalid JSON from Grok",
                kind=kind,
                model=model,
                cache_hit=False,
                duration_ms=duration_ms,
                attempt=attempt,
                retry_reason=str(exc),
            )
            if attempt == 2:
                break
            messages = messages + [
                {
                    "role": "user",
                    "content": "Your previous reply was not a valid JSON object. Return only one JSON object.",
                }
            ]
            continue
        _write_cache(kind, digest, parsed)
        return parsed
    raise GrokUnavailable(f"Grok returned invalid JSON for {kind}: {last_error}")


async def transcribe(wav_bytes: bytes) -> str:
    """POST /v1/stt. Model and language fields are sent before the file."""
    if not wav_bytes:
        raise GrokUnavailable("STT received empty audio")
    key = _require_key()
    started = time.perf_counter()
    log.info("stt", "stt.call.start", "transcribe", bytes=len(wav_bytes))
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.x.ai/v1/stt",
                headers={"Authorization": f"Bearer {key}"},
                files=[
                    ("model", (None, "grok-voice-transcribe-2.0")),
                    ("language", (None, "en")),
                    ("file", ("speech.wav", wav_bytes, "audio/wav")),
                ],
            )
    except GrokUnavailable:
        raise
    except Exception as exc:
        log.error("stt", "stt.call.error", "STT request failed", exc=exc, bytes=len(wav_bytes))
        raise GrokUnavailable(f"STT request failed: {exc}") from exc
    duration_ms = round((time.perf_counter() - started) * 1000)
    if response.status_code >= 400:
        log.error(
            "stt",
            "stt.call.error",
            f"STT HTTP {response.status_code}",
            bytes=len(wav_bytes),
            duration_ms=duration_ms,
            status=response.status_code,
        )
        raise GrokUnavailable(f"STT failed with HTTP {response.status_code}")
    try:
        data = response.json()
    except json.JSONDecodeError as exc:
        log.error("stt", "stt.call.error", "STT returned non-JSON", exc=exc, bytes=len(wav_bytes))
        raise GrokUnavailable("STT returned non-JSON") from exc
    text = ""
    if isinstance(data, dict):
        text = str(data.get("text") or data.get("transcript") or "")
    log.info("stt", "stt.call.done", "transcribed", bytes=len(wav_bytes), duration_ms=duration_ms, text=text)
    return text


async def tts(text: str) -> bytes:
    """POST /v1/tts and return MP3 bytes."""
    spoken = text or ""
    key = _require_key()
    voice_id = os.getenv("VOICE_ID", "eve").strip() or "eve"
    started = time.perf_counter()
    log.info("tts", "tts.call.start", "tts", text_len=len(spoken), voice_id=voice_id)
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                "https://api.x.ai/v1/tts",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={"text": spoken, "voice_id": voice_id, "language": "en"},
            )
    except Exception as exc:
        log.error("tts", "tts.call.error", "TTS request failed", exc=exc, text_len=len(spoken))
        raise GrokUnavailable(f"TTS request failed: {exc}") from exc
    duration_ms = round((time.perf_counter() - started) * 1000)
    if response.status_code >= 400:
        log.error(
            "tts",
            "tts.call.error",
            f"TTS HTTP {response.status_code}",
            text_len=len(spoken),
            duration_ms=duration_ms,
            status=response.status_code,
        )
        raise GrokUnavailable(f"TTS failed with HTTP {response.status_code}")
    audio = response.content
    log.info(
        "tts",
        "tts.call.done",
        "tts audio",
        text_len=len(spoken),
        bytes=len(audio),
        duration_ms=duration_ms,
    )
    return audio


def _silent_wav(ms: int = 200, rate: int = 16000) -> bytes:
    count = int(rate * ms / 1000)
    data = b"\x00\x00" * count
    header = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt "
    header += struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    header += b"data" + struct.pack("<I", len(data))
    return header + data


def _looks_like_mp3(audio: bytes) -> bool:
    if len(audio) < 3:
        return False
    if audio.startswith(b"ID3"):
        return True
    return audio[0] == 0xFF and (audio[1] & 0xE0) == 0xE0


async def _cached_health(name: str, fn) -> str:
    now = time.monotonic()
    hit = _HEALTH.get(name)
    if hit and now - hit[0] < 60:
        return hit[1]
    try:
        result = await fn()
    except Exception as exc:
        result = f"error: {exc}"
    _HEALTH[name] = (now, result)
    return result


async def _health_text_call() -> str:
    _require_key()
    model = _model(False)
    text, _meta = await _complete(
        [
            {"role": "system", "content": 'Return {"ok":true}'},
            {"role": "user", "content": "{}"},
        ],
        model,
    )
    parsed = _extract_json(text)
    if parsed.get("ok") is True:
        return "ok"
    return "error: unexpected health payload"


async def _health_stt_call() -> str:
    text = await transcribe(_silent_wav())
    if isinstance(text, str):
        return "ok"
    return "error: empty STT result"


async def _health_tts_call() -> str:
    audio = await tts("ok")
    if _looks_like_mp3(audio):
        return "ok"
    return "error: TTS response is not mp3"


async def health_text() -> str:
    return await _cached_health("text", _health_text_call)


async def health_stt() -> str:
    return await _cached_health("stt", _health_stt_call)


async def health_tts() -> str:
    return await _cached_health("tts", _health_tts_call)


async def list_models() -> list[str]:
    """Live model ids from GET /v1/models. Used by the phase-0 key probe."""
    key = _require_key()
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            "https://api.x.ai/v1/models",
            headers={"Authorization": f"Bearer {key}"},
        )
    if response.status_code >= 400:
        raise GrokUnavailable(f"model list failed with HTTP {response.status_code}")
    data = response.json()
    rows = data.get("data") if isinstance(data, dict) else data
    names = []
    for row in rows or []:
        if isinstance(row, dict) and row.get("id"):
            names.append(str(row["id"]))
    return names
