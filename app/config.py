"""Settings from .env. Keys stay on the server and are never logged."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _int(name: str, default: int) -> int:
    raw = (os.getenv(name) or "").split("#")[0].strip()
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


def _str(name: str, default: str = "") -> str:
    # allow inline comments in .env ("VALUE   # comment")
    raw = os.getenv(name)
    if raw is None:
        return default
    raw = raw.split(" #")[0].strip()
    return raw or default


def _window(raw: str) -> tuple[int, int, int, int]:
    try:
        x, y, w, h = (int(p) for p in raw.split(","))
        return x, y, w, h
    except ValueError:
        return 960, 0, 960, 1040


class Settings:
    ROOT: Path = ROOT
    DATA_DIR: Path = ROOT / "data"
    LOG_DIR: Path = ROOT / "data" / "logs"

    XAI_API_KEY: str = _str("XAI_API_KEY")
    GROK_MODEL: str = _str("GROK_MODEL")
    GROK_MODEL_FAST: str = _str("GROK_MODEL_FAST") or _str("GROK_MODEL")
    VOICE_MODEL: str = _str("VOICE_MODEL", "grok-voice-latest")
    VOICE_ID: str = _str("VOICE_ID", "eve")
    VOICE_PROVIDER: str = _str("VOICE_PROVIDER", "grok")
    MAZED_API_KEY: str = _str("MAZED_API_KEY")
    MAZED_BASE_URL: str = _str("MAZED_BASE_URL")
    LIVEKIT_URL: str = _str("LIVEKIT_URL")
    LIVEKIT_API_KEY: str = _str("LIVEKIT_API_KEY")
    LIVEKIT_API_SECRET: str = _str("LIVEKIT_API_SECRET")
    DOMAIN: str = _str("DOMAIN", "erp")
    AGENT_WINDOW: tuple[int, int, int, int] = _window(_str("AGENT_WINDOW", "960,0,960,1040"))
    LIVE_STEP_MS: int = _int("LIVE_STEP_MS", 600)
    EXAM_FIRST_STEP_MS: int = _int("EXAM_FIRST_STEP_MS", 500)
    EXAM_STEP_MS: int = _int("EXAM_STEP_MS", 150)
    GESELLE_LIMIT_EUR: int = _int("GESELLE_LIMIT_EUR", 500)
    MEISTER_AFTER: int = _int("MEISTER_AFTER", 5)

    def secrets(self) -> list[str]:
        """Values that must never appear in logs."""
        return [s for s in (self.XAI_API_KEY, self.MAZED_API_KEY, self.LIVEKIT_API_KEY, self.LIVEKIT_API_SECRET) if s and len(s) >= 6]


settings = Settings()
settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
settings.LOG_DIR.mkdir(parents=True, exist_ok=True)
