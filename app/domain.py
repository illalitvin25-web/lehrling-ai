"""Domain config (domains/$DOMAIN.json) and its records. The engine never hard-codes domain facts."""
from __future__ import annotations

import json
import re
import threading
from functools import lru_cache
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.config import settings
from app.logs import log

_lock = threading.Lock()
CUSTOM_PATH = settings.DATA_DIR / "custom_records.json"


def _read_json(rel: str) -> Any:
    return json.loads((settings.ROOT / rel).read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def get() -> dict:
    return _read_json(f"domains/{settings.DOMAIN}.json")


def app_name() -> str:
    return get()["app_path"].strip("/")


def noun(plural: bool = False) -> str:
    """What one ticket is called in this domain (invoice, request, …), for spoken texts."""
    d = get()
    one = d.get("ticket_noun") or "item"
    return d.get("ticket_noun_plural") or f"{one}s" if plural else one


def ticket_key() -> str:
    """Key of the ticket in a commit body: "Invoice no" → invoice_no, "Request no" → request_no."""
    return re.sub(r"[^a-z0-9]+", "_", get()["ticket_field"].lower()).strip("_")


def ticket_of(detail: dict) -> str:
    """Ticket number from a commit / journal detail of any domain."""
    detail = detail or {}
    for key in (ticket_key(), "ticket", "invoice_no", "order_no", "request_no"):
        if detail.get(key):
            return str(detail[key])
    return ""


@lru_cache(maxsize=1)
def _golden_records() -> tuple:
    return tuple(_read_json(get()["records"]))


def golden_cases() -> list[dict]:
    return list(_read_json(get()["golden"]))


def live_items() -> list[dict]:
    return list(_read_json(get()["live"]))


def _custom() -> list[dict]:
    if not CUSTOM_PATH.exists():
        return []
    try:
        return json.loads(CUSTOM_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        log.warn("store", "custom.read_failed", str(e))
        return []


def list_records() -> list[dict]:
    return [dict(r) for r in _golden_records()] + [dict(c["record"]) for c in _custom()]


def get_record(no: str) -> dict | None:
    key = get()["ticket_field"]
    no = str(no).strip()
    for r in list_records():
        if str(r.get(key)) == no:
            return r
    return None


def ticket_inputs(ticket: str) -> dict | None:
    """Inputs the agent types for run_ticket: from the live file, a judge's own case, or any record + defaults."""
    ticket = str(ticket).strip()
    for item in live_items():
        if str(item.get("ticket")) == ticket:
            return dict(item["inputs"])
    for c in _custom():
        if str(c.get("ticket")) == ticket:
            return dict(c["inputs"])
    return None


def outcome(button: str | None) -> str | None:
    if not button:
        return None
    return get()["terminal_buttons"].get(button)


def button_for(outcome_name: str | None) -> str | None:
    for button, out in get()["terminal_buttons"].items():
        if out == outcome_name:
            return button
    return None


def known_labels() -> set[str]:
    d = get()
    labels = set(d["inputs"]) | set(d["categorical_fields"]) | set(d["numeric_fields"])
    for r in _golden_records():
        labels |= set(r.keys())
    return labels


def known_buttons() -> set[str]:
    d = get()
    return set(d["intermediate_buttons"]) | set(d["terminal_buttons"].keys())


def add_custom(body: dict) -> dict:
    """Judge's own case: start from a base record, override fields and inputs, store under a new ticket 9xxx."""
    d = get()
    key = d["ticket_field"]
    base_no = str(body.get("base") or body.get(key) or "").strip()
    base = get_record(base_no) if base_no else None
    if base is None:
        raise ValueError(f"unknown base {noun()} {base_no!r}")
    with _lock:
        custom = _custom()
        used = {int(c["ticket"]) for c in custom if str(c.get("ticket", "")).isdigit()}
        start = int(d.get("custom_ticket_start", 9001))
        ticket = str(max(used | {start - 1}) + 1)
        record = dict(base)
        record[key] = ticket
        input_labels = [label for label in d["inputs"] if label != key]
        for label, value in body.items():
            if label in ("base", key) or value is None or value == "":
                continue
            if label in input_labels:
                continue
            if label in record:
                record[label] = str(value)
        inputs = {key: ticket}
        base_live = ticket_inputs(base_no) or {}
        for label in input_labels:
            value = body.get(label) or base_live.get(label)
            if value is None:
                options = d.get("input_options", {}).get(label) or []
                value = options[0] if options else ""
            inputs[label] = str(value)
        entry = {"ticket": ticket, "base": base_no, "record": record, "inputs": inputs}
        custom.append(entry)
        CUSTOM_PATH.write_text(json.dumps(custom, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("store", "custom.created", f"own case {ticket} from {base_no}", ticket=ticket, record=record, inputs=inputs)
    return entry


def reset_custom() -> None:
    with _lock:
        if CUSTOM_PATH.exists():
            CUSTOM_PATH.unlink()


# ---------------------------------------------------------------- routes

router = APIRouter()


@router.get("/api/domain")
async def api_domain():
    return get()


async def api_list_records(mode: str = "live"):
    from app import db

    key = get()["ticket_field"]
    done = db.active_tickets(app_name(), mode)
    return {"invoices": [r for r in list_records() if str(r.get(key)) not in done]}


async def api_get_record(no: str):
    record = get_record(no)
    if record is None:
        raise HTTPException(status_code=404, detail=f"{get()['ticket_field']} {no} not found")
    return record


async def api_add_record(request: Request):
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError("body must be a JSON object")
        return add_custom(body)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


_api = get()["records_api"]
router.add_api_route(_api, api_list_records, methods=["GET"])
router.add_api_route(_api, api_add_record, methods=["POST"])
router.add_api_route(_api + "/{no}", api_get_record, methods=["GET"])
