#!/usr/bin/env python3
"""Full Lehrling scenario. Prints pass/fail and seconds per step. Exit 1 on any failure.

This does not invent Grok replies. If the server or a Dev A module is missing,
the step is failed and the reason is printed.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
BASE = os.getenv("APP_BASE", "http://127.0.0.1:8000").rstrip("/")
sys.path.insert(0, str(ROOT))

LESSON = [
    ("1001", "Office supplies", "Account on file", ["Book"], "A known supplier and a normal amount — I just book it."),
    ("1002", "IT", "Account on file", ["Send to approval"], "Anything above five thousand euros goes to approval, no matter who sent it."),
    (
        "1003",
        "Consulting",
        "Account on file",
        ["Check UID", "Book"],
        "A new supplier — I always check the UID first, then I book it.",
    ),
]
ANSWER = "Only strictly more than five thousand goes to approval. Exactly five thousand I book."
TEACH_C9 = "We never pay to a new bank account taken from an invoice. That's classic invoice fraud — I reject it."
RULE = "Consulting invoices above 2000 euros always go to approval"
TEACH_TRAVEL = "Travel invoices always go to approval."


class StepError(Exception):
    pass


def _client() -> httpx.Client:
    return httpx.Client(base_url=BASE, timeout=180)


def _tool(client: httpx.Client, name: str, body: dict | None = None) -> dict:
    response = client.post(f"/api/tools/{name}", json=body or {})
    try:
        data = response.json()
    except Exception:
        data = {"say": response.text}
    if response.status_code == 409:
        raise StepError(f"409 {data}")
    if response.status_code >= 400:
        raise StepError(f"HTTP {response.status_code} {data}")
    if isinstance(data, dict) and data.get("error"):
        raise StepError(str(data.get("error")))
    return data if isinstance(data, dict) else {"say": str(data)}


def _state(client: httpx.Client) -> dict:
    response = client.get("/api/state")
    if response.status_code >= 400:
        raise StepError(f"/api/state HTTP {response.status_code}")
    data = response.json()
    if not isinstance(data, dict):
        raise StepError("state is not an object")
    return data


def _poll(client: httpx.Client, predicate, timeout: float, label: str) -> dict:
    deadline = time.monotonic() + timeout
    last = {}
    while time.monotonic() < deadline:
        last = _state(client)
        if predicate(last):
            return last
        time.sleep(1)
    raise StepError(f"timed out waiting for {label}: {last}")


def lesson(client: httpx.Client) -> str:
    page = client.get("/finanzdesk", params={"actor": "human", "mode": "live"})
    if page.status_code >= 400:
        raise StepError(f"/finanzdesk HTTP {page.status_code}")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        tab = browser.new_page()
        tab.goto(f"{BASE}/finanzdesk?actor=human&mode=live", wait_until="domcontentloaded")
        _tool(client, "start_lesson")
        for invoice, category, pay_to, buttons, phrase in LESSON:
            invoice_box = tab.get_by_label("Invoice no", exact=True)
            invoice_box.fill(invoice)
            invoice_box.dispatch_event("change")
            tab.wait_for_function("() => document.body.dataset.busy !== '1'", timeout=15000)
            tab.get_by_label("Category", exact=True).select_option(label=category)
            tab.get_by_label("Pay to", exact=True).select_option(label=pay_to)
            for name in buttons:
                tab.get_by_role("button", name=name, exact=True).click()
                tab.wait_for_function("() => document.body.dataset.busy !== '1'", timeout=15000)
            _tool(client, "add_comment", {"text": phrase})
        browser.close()
    return "3 invoices and phrases"


def stop_and_learn(client: httpx.Client) -> str:
    data = _tool(client, "stop_and_learn")
    say = str(data.get("say") or "")
    if data.get("error"):
        raise StepError(say)
    return say[:180]


def answer(client: httpx.Client) -> str:
    data = _tool(client, "answer_question", {"text": ANSWER})
    return str(data.get("say") or "")[:180]


def ticket_refused(client: httpx.Client) -> str:
    data = _tool(client, "run_ticket", {"ticket": "3004"})
    if not data.get("refused") and "exam" not in str(data.get("say") or "").lower():
        raise StepError(f"expected Lehrling refusal, got {data}")
    return str(data.get("say") or "")


def exam(client: httpx.Client) -> str:
    _tool(client, "start_exam")

    def ready(state: dict) -> bool:
        exam_state = state.get("exam") or {}
        if exam_state.get("running"):
            return False
        return exam_state.get("passed") is not None

    state = _poll(client, ready, 180, "exam result")
    exam_state = state["exam"]
    passed = exam_state.get("passed")
    failed = exam_state.get("failed") or []
    if passed != 11 or "C9" not in [str(item) for item in failed]:
        raise StepError(f"expected 11/12 failing C9, got {exam_state}")
    return f"{passed}/{exam_state.get('total')} failed {failed}"


def teach_c9(client: httpx.Client) -> str:
    data = _tool(client, "teach", {"text": TEACH_C9, "case": "C9"})

    def cleared(state: dict) -> bool:
        exam_state = state.get("exam") or {}
        trust = state.get("trust") or {}
        if exam_state.get("running"):
            return False
        return exam_state.get("passed") == exam_state.get("total") and trust.get("level") == "Geselle"

    try:
        state = _poll(client, cleared, 90, "12/12 Geselle")
    except StepError:
        if data.get("error"):
            raise
        raise
    exam_state = state["exam"]
    return f"{exam_state.get('passed')}/{exam_state.get('total')} {state['trust'].get('level')} {data.get('say', '')[:80]}"


def add_rule(client: httpx.Client) -> str:
    data = _tool(client, "add_rule", {"text": RULE})
    changes = data.get("changes") or []
    cases = {str(change.get("case")) for change in changes if isinstance(change, dict)}
    if "C12" not in cases and "C12" not in str(data.get("say") or ""):
        raise StepError(f"expected impact on C12, got {data}")
    return str(data.get("say") or "")[:180]


def confirm(client: httpx.Client) -> str:
    data = _tool(client, "confirm_rule", {"approve": True})
    return str(data.get("say") or "")[:180]


def _expect_action(client: httpx.Client, ticket: str, action: str) -> str:
    data = _tool(client, "run_ticket", {"ticket": ticket})
    got = str(data.get("action") or "")
    say = str(data.get("say") or "")
    if got != action and action not in say and action.replace("_", " ") not in say:
        raise StepError(f"{ticket}: expected {action}, got {data}")
    return f"{ticket} {got or action}"


def ticket_3003(client: httpx.Client) -> str:
    return _expect_action(client, "3003", "pending_approval")


def ticket_3002(client: httpx.Client) -> str:
    return _expect_action(client, "3002", "rejected")


def ticket_3001(client: httpx.Client) -> str:
    data = _tool(client, "run_ticket", {"ticket": "3001"})
    if not (data.get("uncertain") or data.get("status") == "uncertain"):
        raise StepError(f"expected an unknown-category question, got {data}")
    return str(data.get("say") or "")[:180]


def teach_travel(client: httpx.Client) -> str:
    data = _tool(client, "teach", {"text": TEACH_TRAVEL, "case": "3001"})
    action = str(data.get("action") or (data.get("follow") or {}).get("action") or "")
    say = str(data.get("say") or "")
    if action != "pending_approval" and "pending_approval" not in say and "approval" not in say.lower():
        raise StepError(f"expected travel to go to approval, got {data}")
    return say[:180]


def undo(client: httpx.Client) -> str:
    data = _tool(client, "undo_last")
    return str(data.get("say") or "")[:180]


def server_up(client: httpx.Client) -> bool:
    try:
        response = client.get("/api/health", timeout=3)
    except httpx.HTTPError:
        return False
    return response.status_code < 500


STEPS = [
    ("lesson", lesson),
    ("stop_and_learn", stop_and_learn),
    ("answer_question", answer),
    ("run_ticket 3004 refused", ticket_refused),
    ("start_exam 11/12 C9", exam),
    ("teach C9 → Geselle", teach_c9),
    ("add_rule impact C12", add_rule),
    ("confirm_rule", confirm),
    ("run_ticket 3003", ticket_3003),
    ("run_ticket 3002", ticket_3002),
    ("run_ticket 3001 ask", ticket_3001),
    ("teach travel", teach_travel),
    ("undo_last", undo),
]


def main() -> int:
    results = []
    with _client() as client:
        if not server_up(client):
            for name, _fn in STEPS:
                results.append((name, False, 0.0, f"blocked: {BASE} is not serving"))
        else:
            for name, fn in STEPS:
                started = time.perf_counter()
                try:
                    detail = fn(client)
                    ok = True
                except Exception as exc:
                    ok = False
                    detail = str(exc).replace("\n", " ")
                results.append((name, ok, time.perf_counter() - started, detail))
    failed = 0
    for name, ok, seconds, detail in results:
        mark = "✅" if ok else "❌"
        if not ok:
            failed += 1
        print(f"{mark} {name:24} {seconds:6.1f}s  {detail}")
    print(f"{len(results) - failed}/{len(results)} passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
