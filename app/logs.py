"""Technical logs (TZ 6.10): JSON Lines file per server start + short console copy.

Usage everywhere:  from app.logs import log;  log.info(component, event, msg, **data)
"""
from __future__ import annotations

import asyncio
import contextvars
import itertools
import json
import re
import sys
import threading
import time
import traceback
import uuid
from collections import deque
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request

from app.config import settings

MAX_STR = 2000
LEVELS = {"INFO": 0, "WARN": 1, "ERROR": 2}
TOP_LEVEL_KEYS = ("request_id", "run_id", "case", "duration_ms")
SECRET_KEYS = {"authorization", "api_key", "xai_api_key", "mazed_api_key", "password", "secret", "cookie"}
_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.I)
_XAI_KEY = re.compile(r"xai-[A-Za-z0-9]{16,}")

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
run_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("run_id", default=None)
case_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("case", default=None)


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:4]}"


@contextmanager
def run_context(run_id: str | None = None, case: str | None = None):
    """Every log line inside carries run_id / case."""
    tokens = []
    if run_id is not None:
        tokens.append((run_id_var, run_id_var.set(run_id)))
    if case is not None:
        tokens.append((case_var, case_var.set(case)))
    try:
        yield
    finally:
        for var, tok in reversed(tokens):
            var.reset(tok)


def _clean_str(s: str) -> str:
    for secret in settings.secrets():
        if secret in s:
            s = s.replace(secret, "***")
    s = _BEARER.sub(r"\1***", s)
    s = _XAI_KEY.sub("xai-***", s)
    if len(s) > MAX_STR:
        s = s[:MAX_STR] + f"…[+{len(s) - MAX_STR} chars]"
    return s


def sanitize(value: Any, depth: int = 0) -> Any:
    """Redact secrets, cut long strings, replace bytes by their size."""
    if depth > 8:
        return "…"
    if isinstance(value, str):
        return _clean_str(value)
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} bytes>"
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            key = str(k)
            if key.lower() in SECRET_KEYS or key.lower().endswith("_api_key"):
                out[key] = "***"
            else:
                out[key] = sanitize(v, depth + 1)
        return out
    if isinstance(value, (list, tuple, set)):
        return [sanitize(v, depth + 1) for v in value]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return _clean_str(repr(value))


class Logger:
    def __init__(self) -> None:
        self.dir: Path = settings.LOG_DIR
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.path: Path = self.dir / f"run-{stamp}.jsonl"
        self._seq = itertools.count(1)
        self._lock = threading.Lock()
        self._file = None
        self.recent: deque[dict] = deque(maxlen=5000)

    @property
    def rel_path(self) -> str:
        try:
            return str(self.path.relative_to(settings.ROOT))
        except ValueError:
            return str(self.path)

    def _write(self, level: str, component: str, event: str, msg: str, data: dict) -> dict:
        exc = data.pop("exc", None)
        top = {k: data.pop(k) for k in TOP_LEVEL_KEYS if k in data}
        if exc is not None:
            tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
            if len(tb) > MAX_STR:  # keep the tail: the innermost frame and the error line matter most
                tb = f"…[-{len(tb) - MAX_STR + 40} chars]\n" + tb[-(MAX_STR - 40):]
            data["traceback"] = tb
            data.setdefault("error", f"{type(exc).__name__}: {exc}")
        line = {
            "ts": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "seq": 0,
            "level": level,
            "component": component,
            "event": event,
            "msg": _clean_str(str(msg)),
            "request_id": top.get("request_id") or request_id_var.get(),
            "run_id": top.get("run_id") or run_id_var.get(),
            "case": top.get("case") or case_var.get(),
        }
        if "duration_ms" in top:
            line["duration_ms"] = top["duration_ms"]
        line["data"] = sanitize(data)
        with self._lock:
            line["seq"] = next(self._seq)
            try:
                if self._file is None:
                    self.dir.mkdir(parents=True, exist_ok=True)
                    self._file = open(self.path, "a", encoding="utf-8")
                self._file.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
                self._file.flush()
            except OSError as e:  # never let logging crash the app
                sys.stderr.write(f"log write failed: {e}\n")
            self.recent.append(line)
        self._console(line)
        return line

    @staticmethod
    def _console(line: dict) -> None:
        tags = " ".join(str(x) for x in (line.get("request_id"), line.get("run_id"), line.get("case")) if x)
        if "duration_ms" in line:
            tags = f"{tags} {line['duration_ms']}ms".strip()
        t = line["ts"][11:19]
        text = f"{t} {line['level']:<5} {line['component']:<8} {line['event']:<22} {line['msg'][:160]}"
        if tags:
            text += f"  [{tags}]"
        if line["level"] == "ERROR" and line["data"].get("error"):
            text += f"\n      {line['data']['error']}"
        sys.stderr.write(text + "\n")

    def info(self, component: str, event: str, msg: str = "", **data: Any) -> dict:
        return self._write("INFO", component, event, msg, data)

    def warn(self, component: str, event: str, msg: str = "", **data: Any) -> dict:
        return self._write("WARN", component, event, msg, data)

    def error(self, component: str, event: str, msg: str = "", exc: BaseException | None = None, **data: Any) -> dict:
        if exc is not None:
            data["exc"] = exc
        return self._write("ERROR", component, event, msg, data)

    def dump(self, subdir: str, name: str, obj: Any) -> str:
        """Write a full payload (e.g. Grok request/response) to data/logs/<subdir>/<name>. Returns the path."""
        folder = self.dir / subdir
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_text(json.dumps(sanitize_full(obj), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return str(path)

    def query(self, since: int = 0, level: str | None = None, component: str | None = None,
              request_id: str | None = None, run_id: str | None = None, limit: int = 200) -> list[dict]:
        min_level = LEVELS.get((level or "INFO").upper(), 0)
        comps = {c.strip() for c in component.split(",")} if component else None
        out = []
        for line in reversed(self.recent):
            if line["seq"] <= since:
                break
            if LEVELS.get(line["level"], 0) < min_level:
                continue
            if comps and line["component"] not in comps:
                continue
            if request_id and line.get("request_id") != request_id:
                continue
            if run_id and line.get("run_id") != run_id:
                continue
            out.append(line)
            if len(out) >= limit:
                break
        out.reverse()
        return out


def sanitize_full(value: Any) -> Any:
    """Like sanitize, but keeps long strings (full Grok payloads); secrets are still redacted."""
    if isinstance(value, str):
        for secret in settings.secrets():
            value = value.replace(secret, "***")
        return _XAI_KEY.sub("xai-***", _BEARER.sub(r"\1***", value))
    if isinstance(value, dict):
        return {k: ("***" if str(k).lower() in SECRET_KEYS else sanitize_full(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [sanitize_full(v) for v in value]
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} bytes>"
    return value


log = Logger()


# ---------------------------------------------------------------- middleware

# successful GETs that the UI polls every 1-2 s; logging them would drown everything else
QUIET_PATHS = {"/api/logs", "/api/lesson/status", "/api/health", "/api/state", "/api/stream"}


class RequestLogMiddleware:
    """Pure ASGI (safe for SSE/WebSocket): request_id, X-Request-ID header, one `api` line per request."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            if scope["type"] == "websocket":
                token = request_id_var.set(new_id("r"))
                try:
                    await self.app(scope, receive, send)
                finally:
                    request_id_var.reset(token)
                return
            await self.app(scope, receive, send)
            return

        rid = None
        for k, v in scope.get("headers") or []:
            if k == b"x-request-id":
                rid = v.decode()[:40]
        rid = rid or new_id("r")
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status = {"code": 500, "started": False}
        body_parts: list[bytes] = []

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
                status["started"] = True
                headers = list(message.get("headers") or [])
                headers.append((b"x-request-id", rid.encode()))
                message = {**message, "headers": headers}
            elif message["type"] == "http.response.body" and status["code"] >= 400:
                if sum(len(p) for p in body_parts) < MAX_STR:
                    body_parts.append(message.get("body", b""))
            await send(message)

        method, path = scope.get("method", ""), scope.get("path", "")
        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as e:  # unhandled error in a handler
            ms = int((time.perf_counter() - start) * 1000)
            log.error("api", "api.error", f"{method} {path} crashed: {type(e).__name__}: {e}", exc=e,
                      method=method, path=path, duration_ms=ms)
            if not status["started"]:
                payload = json.dumps({"error": f"{type(e).__name__}: {e}", "request_id": rid}).encode()
                await send({"type": "http.response.start", "status": 500,
                            "headers": [(b"content-type", b"application/json"), (b"x-request-id", rid.encode())]})
                await send({"type": "http.response.body", "body": payload})
            return
        finally:
            request_id_var.reset(token)

        ms = int((time.perf_counter() - start) * 1000)
        code = status["code"]
        if code < 400 and method == "GET" and (path in QUIET_PATHS or path.startswith("/static/")):
            return
        data = {"method": method, "path": path, "status": code, "duration_ms": ms, "request_id": rid}
        if scope.get("query_string"):
            data["query"] = scope["query_string"].decode(errors="replace")
        if code >= 500:
            data["body"] = b"".join(body_parts).decode(errors="replace")
            log.error("api", "api.request", f"{method} {path} → {code}", **data)
        elif code >= 400:
            data["body"] = b"".join(body_parts).decode(errors="replace")
            log.warn("api", "api.request", f"{method} {path} → {code}", **data)
        else:
            log.info("api", "api.request", f"{method} {path} → {code}", **data)


# ---------------------------------------------------------------- routes

router = APIRouter()


@router.get("/api/logs")
async def get_logs(since: int = 0, level: str | None = None, component: str | None = None,
                   request_id: str | None = None, run_id: str | None = None, limit: int = 200):
    limit = max(1, min(limit, 2000))
    return {"lines": log.query(since, level, component, request_id, run_id, limit), "log_file": log.rel_path}


@router.post("/api/logs/client")
async def post_client_log(request: Request):
    try:
        body = await request.json()
    except Exception as e:
        log.warn("client", "client.bad_body", f"unreadable client log: {e}")
        return {"ok": False}
    if not isinstance(body, dict):
        body = {"msg": str(body)}
    level = str(body.get("level") or "ERROR").upper()
    event = str(body.get("event") or "client.error")
    msg = str(body.get("msg") or "")
    data = body.get("data") if isinstance(body.get("data"), dict) else {}
    if body.get("request_id"):
        data["request_id"] = str(body["request_id"])
    data["page"] = request.headers.get("referer", "")
    if level == "ERROR":
        log.error("client", event, msg, **data)
    elif level == "WARN":
        log.warn("client", event, msg, **data)
    else:
        log.info("client", event, msg, **data)
    return {"ok": True}


# ---------------------------------------------------------------- health

_health_cache: dict[str, tuple[float, str]] = {}
HEALTH_TTL = 60.0


async def _cached_check(name: str, factory) -> str:
    now = time.monotonic()
    hit = _health_cache.get(name)
    if hit and now - hit[0] < HEALTH_TTL:
        return hit[1]
    if factory is None:
        result = "untested"
    else:
        try:
            result = await asyncio.wait_for(factory(), timeout=20)
            result = str(result) if result else "ok"
        except asyncio.TimeoutError:
            result = "error: timeout"
        except Exception as e:  # report, never crash /api/health
            result = f"error: {type(e).__name__}: {e}"
            log.warn("api", "health.check_failed", f"{name}: {result}")
    _health_cache[name] = (now, result)
    return result


def _optional(module: str, attr: str):
    try:
        mod = __import__(f"app.{module}", fromlist=[attr])
        return getattr(mod, attr, None)
    except Exception:
        return None


@router.get("/api/health")
async def health():
    from app import db, domain  # late import: avoid cycles

    grok_text, stt, tts, voice = await asyncio.gather(
        _cached_check("grok_text", _optional("grok", "health_text")),
        _cached_check("stt", _optional("grok", "health_stt")),
        _cached_check("tts", _optional("grok", "health_tts")),
        _cached_check("grok_voice", _async_wrap(_optional("voice_relay", "health")
                                                 or _optional("voice_relay", "health_voice"))),
    )
    is_open = _optional("executor", "is_open")
    window_status = _optional("executor", "window_status")
    try:
        if window_status:
            executor_window = str(window_status())
        else:
            executor_window = "open" if (is_open and is_open()) else "closed"
    except Exception as e:
        executor_window = f"error: {e}"
    try:
        db_status = db.ping()
    except Exception as e:
        db_status = f"error: {e}"
    try:
        golden_cases = len(domain.golden_cases())
        domain_name = domain.get()["name"]
    except Exception as e:
        golden_cases, domain_name = 0, f"error: {e}"
    cache_dir = settings.DATA_DIR / "grok_cache"
    cache_entries = len(list(cache_dir.glob("*.json"))) if cache_dir.exists() else 0
    ok = all(v == "ok" for v in (grok_text, db_status)) and golden_cases > 0
    return {
        "ok": ok, "grok_text": grok_text, "grok_voice": voice, "stt": stt, "tts": tts,
        "executor_window": executor_window, "db": db_status, "domain": domain_name,
        "golden_cases": golden_cases, "cache_entries": cache_entries, "log_file": log.rel_path,
        "voice_provider": settings.VOICE_PROVIDER,
        "percept": _percept_status(),
    }


def _percept_status() -> str:
    try:
        from app.percept_agent import percept_status

        return percept_status()
    except Exception as exc:
        return f"error: {exc}"


def _async_wrap(fn):
    if fn is None:
        return None
    if asyncio.iscoroutinefunction(fn):
        return fn

    async def wrapper():
        return fn()

    return wrapper
