"""Thought stream (TZ 6.5): emit() → ring buffer → SSE /api/stream and voice relay subscribers."""
from __future__ import annotations

import asyncio
import itertools
import json
import time
from collections import deque

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.logs import case_var, log, run_id_var

BUFFER = 500
_seq = itertools.count(1)
_buffer: deque[dict] = deque(maxlen=BUFFER)
_subscribers: list[asyncio.Queue] = []

# which module an event comes from, for the technical log (6.10: component = source)
_COMPONENT = {"exam": "exam", "level": "trust", "policy": "policy", "impact": "impact", "rule": "learner",
              "voice": "voice", "error": "api", "ask": "rules"}


def emit(kind: str, text: str, speak: bool = False, **extra) -> dict:
    component = extra.pop("component", None) or _COMPONENT.get(kind, "executor")
    event = {"seq": next(_seq), "ts": round(time.time(), 3), "kind": kind, "text": text, "speak": bool(speak)}
    case = extra.pop("case", None) or case_var.get()
    run_id = extra.pop("run_id", None) or run_id_var.get()
    if case:
        event["case"] = case
    if run_id:
        event["run_id"] = run_id
    event.update(extra)
    _buffer.append(event)
    for q in list(_subscribers):
        try:
            q.put_nowait(event)
        except asyncio.QueueFull:
            log.warn("store", "stream.queue_full", "subscriber queue full, event dropped", seq=event["seq"])
    log.info(component, f"stream.{kind}", text, speak=speak, seq=event["seq"],
             **{k: v for k, v in extra.items() if k not in ("seq",)})
    return event


def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=1000)
    _subscribers.append(q)
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    if q in _subscribers:
        _subscribers.remove(q)


def clear() -> None:
    """Reset demo: a reloaded coach must not replay the previous run (seq keeps counting for open streams)."""
    _buffer.clear()


def recent(since: int = 0) -> list[dict]:
    return [e for e in _buffer if e["seq"] > since]


router = APIRouter()


def _sse(event: dict) -> str:
    return f"id: {event['seq']}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"


@router.get("/api/stream")
async def stream(request: Request, since: int | None = None):
    last = since
    if last is None:
        header = request.headers.get("last-event-id")
        last = int(header) if header and header.isdigit() else None
    q = subscribe()

    async def gen():
        try:
            # replay: everything after Last-Event-ID, or the last 50 events for a fresh page
            backlog = recent(last) if last is not None else list(_buffer)[-50:]
            sent = 0
            for e in backlog:
                sent = e["seq"]
                yield _sse(e)
            while True:
                if await request.is_disconnected():
                    break
                try:
                    e = await asyncio.wait_for(q.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                if e["seq"] <= sent:
                    continue
                yield _sse(e)
        finally:
            unsubscribe(q)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
