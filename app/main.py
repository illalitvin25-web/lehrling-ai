"""Lehrling backend: FastAPI app, all routes of TZ 6.6–6.9. Run: uvicorn app.main:app --port 8000"""
from __future__ import annotations

import importlib
import re
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route

from app import db, domain, events, store, trust
from app.config import settings
from app.logs import RequestLogMiddleware, log
from app.logs import router as logs_router

STATIC_DIR = settings.ROOT / "static"


def _optional_module(name: str):
    """Dev B modules may not exist yet: a missing file is a warning, a crash inside it is an error."""
    try:
        return importlib.import_module(f"app.{name}")
    except ModuleNotFoundError as e:
        if e.name == f"app.{name}":
            log.warn("api", "module.missing", f"app/{name}.py not available yet")
            return None
        log.error("api", "module.import_failed", f"app/{name}.py failed to import: {e}", exc=e)
        return None
    except Exception as e:
        log.error("api", "module.import_failed", f"app/{name}.py failed to import: {e}", exc=e)
        return None


executor = _optional_module("executor")
tools = _optional_module("tools")
voice_relay = _optional_module("voice_relay")
mcp_server = _optional_module("mcp_server")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    log.info("api", "server.start", f"Lehrling up, domain={domain.get()['name']}", log_file=log.rel_path,
             grok_model=settings.GROK_MODEL, fast_model=settings.GROK_MODEL_FAST, voice=settings.VOICE_PROVIDER,
             key_set=bool(settings.XAI_API_KEY))
    if not settings.XAI_API_KEY:
        log.error("api", "config.no_key", "XAI_API_KEY is empty in .env: Grok calls will fail")
    if executor is not None and hasattr(executor, "start"):
        try:
            await executor.start()
            log.info("api", "executor.started", "agent window open")
        except Exception as e:
            log.error("api", "executor.start_failed", f"agent window did not start: {e}", exc=e)
    async with AsyncExitStack() as stack:
        if mcp_server is not None:
            await stack.enter_async_context(mcp_server.session_manager.run())
            log.info("api", "mcp.started", "MCP on /mcp", tools=len(mcp_server.TOOLS))
        yield
    if executor is not None and hasattr(executor, "shutdown"):
        try:
            await executor.shutdown()
        except Exception as e:
            log.error("api", "executor.shutdown_failed", str(e), exc=e)
    log.info("api", "server.stop", "Lehrling down")


app = FastAPI(title="Lehrling", lifespan=lifespan)
app.add_middleware(RequestLogMiddleware)
app.include_router(logs_router)
app.include_router(domain.router)
app.include_router(events.router)
for _mod in (tools, voice_relay):
    if _mod is not None and hasattr(_mod, "router"):
        app.include_router(_mod.router)
if mcp_server is not None:
    # Raw ASGI route at exactly /mcp (a Mount would answer /mcp with a 307 to /mcp/).
    app.router.routes.append(Route("/mcp", endpoint=mcp_server.mcp_asgi, methods=["GET", "POST", "DELETE"]))


# ---------------------------------------------------------------- pages

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _page(name: str):
    path = STATIC_DIR / f"{name}.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"static/{name}.html not found")
    return FileResponse(path, headers={"Cache-Control": "no-store"})


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    return Response(status_code=204)


@app.get("/")
async def root():
    return RedirectResponse("/coach")


@app.get("/coach")
async def coach_page():
    return _page("coach")


@app.get(domain.get()["app_path"])
async def app_page():
    return _page(domain.app_name())


@app.get("/golden/{name}_phrases.json")
async def golden_phrases(name: str):
    """Only the hint phrases are public; the rest of golden/ (exam, expected answers) never leaves the server."""
    if not re.fullmatch(r"[a-z0-9-]+", name):
        raise HTTPException(status_code=404, detail="not found")
    path = settings.ROOT / "golden" / f"{name}_phrases.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="not found")
    return FileResponse(path, media_type="application/json", headers={"Cache-Control": "no-store"})


# ---------------------------------------------------------------- state

@app.get("/api/state")
async def api_state():
    return store.get_state()


@app.get("/api/skill")
async def api_skill():
    return store.load_skill() or {}


@app.get("/api/exam/last")
async def api_exam_last():
    return store.read_json(store.EXAM_PATH) or {}


@app.get("/api/trace")
async def api_trace():
    return {"events": store.load_trace()}


# ---------------------------------------------------------------- lesson

@app.post("/api/lesson/start")
async def api_lesson_start():
    store.lesson_start()
    events.emit("open", "Lesson started. I'm watching.", component="store")
    return {"ok": True, **store.lesson_status()}


@app.post("/api/lesson/stop")
async def api_lesson_stop():
    store.lesson_stop()
    return {"ok": True, **store.lesson_status()}


@app.get("/api/lesson/status")
async def api_lesson_status():
    return store.lesson_status()


@app.post("/api/lesson/event")
async def api_lesson_event(request: Request):
    body = await request.json()
    if not isinstance(body, dict) or body.get("op") not in ("fill", "click", "say"):
        raise HTTPException(status_code=400, detail="event must be {op: fill|click|say, …}")
    added = store.lesson_add(body)
    return {"ok": added, **store.lesson_status()}


# ---------------------------------------------------------------- the business app (FinanzDesk)

def _actor_mode(request: Request, body: dict) -> tuple[str, str]:
    actor = request.query_params.get("actor") or body.get("actor") or "human"
    mode = request.query_params.get("mode") or body.get("mode") or "live"
    return str(actor), str(mode)


@app.post("/api/apps/{app_name}/commit")
async def api_commit(app_name: str, request: Request):
    body = await request.json()
    if not isinstance(body, dict) or not body.get("action"):
        raise HTTPException(status_code=400, detail="commit needs a JSON object with action")
    actor, mode = _actor_mode(request, body)
    state = {k: v for k, v in body.items() if k not in ("actor", "mode")}
    record_id, log_id = db.commit_record(app_name, mode, actor, state)
    return {"ok": True, "record_id": record_id, "log_id": log_id, "state": state}


@app.post("/api/apps/{app_name}/log")
async def api_app_log(app_name: str, request: Request):
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="log needs a JSON object")
    actor, mode = _actor_mode(request, body)
    action = str(body.get("action") or body.get("result") or "log")
    detail = {k: v for k, v in body.items() if k not in ("actor", "mode")}
    log_id = db.add_log(app_name, mode, actor, action, detail)
    log.info("store", "app.log", f"{app_name}/{mode} {actor}: {action}", log_id=log_id, detail=detail)
    return {"ok": True, "log_id": log_id}


@app.get("/api/log")
async def api_log(mode: str | None = None):
    return {"log": db.list_log(mode)}


@app.post("/api/log/{log_id}/undo")
async def api_undo(log_id: int):
    try:
        result = db.undo(log_id)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))
    entry = result["entry"]
    if not result.get("already"):
        ticket = domain.ticket_of(entry["detail"])
        events.emit("result", f"Undone: {domain.button_for(entry['action']) or entry['action']} on {domain.noun()} {ticket}".strip(), component="store")
        if entry["actor"] == "agent" and entry["mode"] == "live":
            trust.on_undo()
    return {k: v for k, v in result.items() if k != "entry"}


# ---------------------------------------------------------------- reset

@app.post("/api/reset")
async def api_reset():
    """Everything except the Grok cache and the logs."""
    from app import impact
    db.reset()
    store.reset()
    trust.reset()
    domain.reset_custom()
    impact._pending = None
    events.clear()
    events.emit("open", "Demo reset. I'm a Lehrling again.", component="store")
    return {"ok": True, "state": store.get_state()}


@app.post("/api/reset/cache")
async def api_reset_cache():
    cache_dir = settings.DATA_DIR / "grok_cache"
    removed = 0
    if cache_dir.exists():
        for f in cache_dir.glob("*.json"):
            f.unlink()
            removed += 1
    log.info("store", "cache.reset", f"removed {removed} cached Grok answers", removed=removed)
    return {"ok": True, "removed": removed}
