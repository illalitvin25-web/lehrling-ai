"""Lehrling backend: FastAPI app, all routes of TZ 6.6–6.9."""
from __future__ import annotations

from fastapi import FastAPI

from app import domain
from app.logs import RequestLogMiddleware, log
from app.logs import router as logs_router

app = FastAPI(title="Lehrling")
app.add_middleware(RequestLogMiddleware)
app.include_router(logs_router)
app.include_router(domain.router)

log.info("api", "server.start", f"Lehrling up, domain={domain.get()['name']}", log_file=log.rel_path)
