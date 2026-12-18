"""Trust levels (TZ M8): Lehrling → Geselle (exam passed) → Meister (streak of confirmed decisions)."""
from __future__ import annotations

from app.config import settings
from app.logs import log
from app.store import read_json, write_json

PATH = settings.DATA_DIR / "trust.json"
LEVELS = ("Lehrling", "Geselle", "Meister")


def _load() -> dict:
    data = read_json(PATH) or {}
    return {"level": data.get("level", "Lehrling"), "streak": int(data.get("streak", 0))}


def _save(level: str, streak: int) -> None:
    write_json(PATH, {"level": level, "streak": streak})


def limit_for(level: str) -> int:
    if level == "Meister":
        return settings.GESELLE_LIMIT_EUR * 5
    if level == "Geselle":
        return settings.GESELLE_LIMIT_EUR
    return 0


def get() -> dict:
    t = _load()
    return {"level": t["level"], "streak": t["streak"], "meister_after": settings.MEISTER_AFTER,
            "limit_eur": limit_for(t["level"])}


def _change(level: str, streak: int, why: str) -> dict:
    from app import events

    old = _load()
    _save(level, streak)
    if old["level"] != level:
        log.info("trust", "trust.level", f"{old['level']} → {level}: {why}", old=old["level"], new=level, streak=streak)
        if LEVELS.index(level) > LEVELS.index(old["level"]):
            events.emit("level", f"Clearance granted: {level}", speak=True, level=level)
        else:
            events.emit("level", f"Back to {level}: {why}", speak=True, level=level)
    else:
        log.info("trust", "trust.streak", f"{level}, streak {streak}: {why}", level=level, streak=streak)
    return get()


def on_exam(passed: int, total: int) -> dict:
    t = _load()
    if total > 0 and passed == total and t["level"] == "Lehrling":
        return _change("Geselle", 0, f"exam {passed}/{total}")
    log.info("trust", "trust.exam", f"exam {passed}/{total}, level stays {t['level']}", passed=passed, total=total)
    return get()


def on_confirm() -> dict:
    t = _load()
    streak = t["streak"] + 1
    level = t["level"]
    if level == "Geselle" and streak >= settings.MEISTER_AFTER:
        return _change("Meister", streak, f"{streak} confirmed decisions in a row")
    return _change(level, streak, "decision confirmed")


def on_reject() -> dict:
    t = _load()
    level = "Geselle" if t["level"] == "Meister" else t["level"]
    return _change(level, 0, "human rejected or undid my action")


def on_undo() -> dict:
    return on_reject()


def reset() -> None:
    _save("Lehrling", 0)
    log.info("trust", "trust.reset", "level reset to Lehrling")
