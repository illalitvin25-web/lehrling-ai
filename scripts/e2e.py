#!/usr/bin/env python3
"""Full Lehrling scenario for the active domain. Prints pass/fail and seconds per step.

Ticket numbers and spoken phrases come from the domain's golden live and phrase
files (med_live.json / med_phrases.json, or the erp pair). Exit 1 on any failure.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
BASE = os.getenv("APP_BASE", "http://127.0.0.1:8000").rstrip("/")
sys.path.insert(0, str(ROOT))

# Human-typed fields and buttons, in the same order as golden/*_phrases.json "lesson".
# The ticket number and the sentence the master says are read from that file.
LESSON_ACTIONS = {
    "med": [
        {"inputs": {"Dose": "Same dose", "Requested by": "Patient"}, "buttons": ["Approve refill"]},
        {"inputs": {"Dose": "Same dose", "Requested by": "Patient"}, "buttons": ["Book appointment"]},
        {
            "inputs": {"Dose": "Same dose", "Requested by": "Patient"},
            "buttons": ["Check interactions", "Approve refill"],
        },
    ],
    "erp": [
        {"inputs": {"Category": "Office supplies", "Pay to": "Account on file"}, "buttons": ["Book"]},
        {"inputs": {"Category": "IT", "Pay to": "Account on file"}, "buttons": ["Send to approval"]},
        {"inputs": {"Category": "Consulting", "Pay to": "Account on file"}, "buttons": ["Check UID", "Book"]},
    ],
}

# These two sentences are the demo script. They are not stored in the golden phrase files.
SCENARIO_TEXT = {
    "med": {
        "rule": "Patients over 75 always go to the doctor",
        "unknown_teach": "Controlled substances always go to the doctor.",
        "unknown_action": "to_doctor",
    },
    "erp": {
        "rule": "Consulting invoices above 2000 euros always go to approval",
        "unknown_teach": "Travel invoices always go to approval.",
        "unknown_action": "pending_approval",
    },
}


class StepError(Exception):
    pass


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _lesson_number(item: dict) -> str:
    for key in ("request_no", "invoice_no", "order_no", "ticket", "no"):
        value = item.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    raise StepError(f"lesson phrase has no ticket number: {item}")


def _action_before_after(show: str, outcomes: set[str]) -> str:
    match = re.search(r"([A-Za-z0-9_]+)\s+after\b", show or "")
    if match and match.group(1) in outcomes:
        return match.group(1)
    raise StepError(f"cannot read the post-rule action from {show!r}")


def _classify_live(items: list, outcomes: set[str]) -> dict:
    roles: dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        show = str(item.get("show") or "")
        lowered = show.lower()
        if "judge" in lowered:
            role = "judge"
        elif "reject" in lowered:
            role = "reject"
        elif "don't know" in lowered or "do not know" in lowered or "never seen" in lowered:
            role = "unknown"
        elif "ordinary" in lowered or "geselle" in lowered:
            role = "refusal"
        else:
            continue
        roles[role] = item
    missing = {"refusal", "judge", "reject", "unknown"} - set(roles)
    if missing:
        raise StepError(f"live file is missing roles: {sorted(missing)}")
    roles["judge_action"] = _action_before_after(str(roles["judge"].get("show") or ""), outcomes)
    if "rejected" not in outcomes:
        raise StepError("domain has no rejected outcome")
    return roles


def load_scenario() -> dict:
    name = os.getenv("DOMAIN", "erp").strip() or "erp"
    domain_path = ROOT / "domains" / f"{name}.json"
    if not domain_path.is_file():
        raise StepError(f"missing {domain_path}")
    domain = _read_json(domain_path)
    phrases_path = ROOT / domain["phrases"]
    live_path = ROOT / domain["live"]
    phrases = _read_json(phrases_path)
    live = _read_json(live_path)
    lesson_phrases = phrases.get("lesson") or []
    actions = LESSON_ACTIONS.get(name)
    if not actions:
        raise StepError(f"no lesson button script for domain {name}")
    if len(actions) != len(lesson_phrases):
        raise StepError(
            f"{phrases_path.name} has {len(lesson_phrases)} lesson lines, the button script has {len(actions)}"
        )
    lesson = []
    for phrase, action in zip(lesson_phrases, actions):
        lesson.append(
            {
                "ticket": _lesson_number(phrase),
                "text": str(phrase.get("text") or "").strip(),
                "inputs": dict(action["inputs"]),
                "buttons": list(action["buttons"]),
            }
        )
    extra = SCENARIO_TEXT.get(name)
    if not extra:
        raise StepError(f"no judge-rule text for domain {name}")
    outcomes = set((domain.get("terminal_buttons") or {}).values())
    roles = _classify_live(live, outcomes)
    hole = "C9"
    exam_path = ROOT / domain["golden"]
    if exam_path.is_file():
        for case in _read_json(exam_path):
            if isinstance(case, dict) and "hole" in str(case.get("why") or "").lower():
                hole = str(case.get("id") or hole)
                break
    return {
        "name": name,
        "domain": domain,
        "lesson": lesson,
        "answer": str(phrases.get("answer") or "").strip(),
        "explanation": str(phrases.get("explanation") or "").strip(),
        "rule": extra["rule"],
        "unknown_teach": extra["unknown_teach"],
        "unknown_action": extra["unknown_action"],
        "roles": roles,
        "hole": hole,
        "phrases_file": phrases_path.name,
        "live_file": live_path.name,
    }


SCENARIO = load_scenario()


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


def _set_control(tab, label: str, value: str) -> None:
    loc = tab.get_by_label(label, exact=True)
    tag = loc.evaluate("el => el.tagName.toLowerCase()")
    if tag == "select":
        loc.select_option(label=value)
    else:
        loc.fill(value)
    loc.dispatch_event("change")
    tab.wait_for_function("() => document.body.dataset.busy !== '1'", timeout=15000)


def lesson(client: httpx.Client) -> str:
    domain = SCENARIO["domain"]
    page_path = domain["app_path"]
    page = client.get(page_path, params={"actor": "human", "mode": "live"})
    if page.status_code >= 400:
        raise StepError(f"{page_path} HTTP {page.status_code}")
    from playwright.sync_api import sync_playwright

    ticket_field = domain["ticket_field"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        tab = browser.new_page()
        tab.goto(f"{BASE}{page_path}?actor=human&mode=live", wait_until="domcontentloaded")
        _tool(client, "start_lesson")
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            status = client.get("/api/lesson/status")
            body = status.json() if status.status_code < 400 else {}
            if isinstance(body, dict) and body.get("active"):
                break
            time.sleep(0.2)
        else:
            browser.close()
            raise StepError("lesson did not become active")
        tab.wait_for_timeout(1200)
        for step in SCENARIO["lesson"]:
            _set_control(tab, ticket_field, step["ticket"])
            for label, value in step["inputs"].items():
                _set_control(tab, label, value)
            for name in step["buttons"]:
                tab.get_by_role("button", name=name, exact=True).click()
                tab.wait_for_function("() => document.body.dataset.busy !== '1'", timeout=15000)
            _tool(client, "add_comment", {"text": step["text"]})
        browser.close()
    numbers = ", ".join(step["ticket"] for step in SCENARIO["lesson"])
    return f"{len(SCENARIO['lesson'])} from {SCENARIO['phrases_file']}: {numbers}"


def stop_and_learn(client: httpx.Client) -> str:
    data = _tool(client, "stop_and_learn")
    say = str(data.get("say") or "")
    if data.get("error"):
        raise StepError(say)
    return say[:180]


def answer(client: httpx.Client) -> str:
    text = SCENARIO["answer"]
    if not text:
        raise StepError(f"{SCENARIO['phrases_file']} has no answer")
    data = _tool(client, "answer_question", {"text": text})
    return str(data.get("say") or "")[:180]


def ticket_refused(client: httpx.Client) -> str:
    ticket = str(SCENARIO["roles"]["refusal"]["ticket"])
    data = _tool(client, "run_ticket", {"ticket": ticket})
    if not data.get("refused") and "exam" not in str(data.get("say") or "").lower():
        raise StepError(f"expected Lehrling refusal, got {data}")
    return str(data.get("say") or "")


def exam(client: httpx.Client) -> str:
    baseline = (_state(client).get("exam") or {}).copy()
    _tool(client, "start_exam")
    hole = SCENARIO["hole"]

    def ready(state: dict) -> bool:
        exam_state = state.get("exam") or {}
        if exam_state.get("running"):
            return False
        if exam_state == baseline:
            return False
        return exam_state.get("passed") is not None

    state = _poll(client, ready, 180, "exam result")
    exam_state = state["exam"]
    passed = exam_state.get("passed")
    failed = exam_state.get("failed") or []
    if passed != 11 or hole not in [str(item) for item in failed]:
        raise StepError(f"expected 11/12 failing {hole}, got {exam_state}")
    return f"{passed}/{exam_state.get('total')} failed {failed}"


def teach_c9(client: httpx.Client) -> str:
    text = SCENARIO["explanation"]
    if not text:
        raise StepError(f"{SCENARIO['phrases_file']} has no explanation")
    data = _tool(client, "teach", {"text": text, "case": SCENARIO["hole"]})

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
    data = _tool(client, "add_rule", {"text": SCENARIO["rule"]})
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


def ticket_judge(client: httpx.Client) -> str:
    ticket = str(SCENARIO["roles"]["judge"]["ticket"])
    return _expect_action(client, ticket, str(SCENARIO["roles"]["judge_action"]))


def ticket_reject(client: httpx.Client) -> str:
    ticket = str(SCENARIO["roles"]["reject"]["ticket"])
    return _expect_action(client, ticket, "rejected")


def ticket_unknown(client: httpx.Client) -> str:
    ticket = str(SCENARIO["roles"]["unknown"]["ticket"])
    data = _tool(client, "run_ticket", {"ticket": ticket})
    if not (data.get("uncertain") or data.get("status") == "uncertain"):
        raise StepError(f"expected an unknown question, got {data}")
    return str(data.get("say") or "")[:180]


def teach_unknown(client: httpx.Client) -> str:
    ticket = str(SCENARIO["roles"]["unknown"]["ticket"])
    expected = SCENARIO["unknown_action"]
    data = _tool(client, "teach", {"text": SCENARIO["unknown_teach"], "case": ticket})
    follow = data.get("follow") if isinstance(data.get("follow"), dict) else {}
    action = str(data.get("action") or follow.get("action") or "")
    say = str(data.get("say") or "")
    if action != expected and expected not in say and expected.replace("_", " ") not in say:
        raise StepError(f"expected {expected}, got {data}")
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


def _steps() -> list:
    roles = SCENARIO["roles"]
    refusal = roles["refusal"]["ticket"]
    judge = roles["judge"]["ticket"]
    reject = roles["reject"]["ticket"]
    unknown = roles["unknown"]["ticket"]
    hole = SCENARIO["hole"]
    return [
        ("lesson", lesson),
        ("stop_and_learn", stop_and_learn),
        ("answer_question", answer),
        (f"run_ticket {refusal} refused", ticket_refused),
        (f"start_exam 11/12 {hole}", exam),
        (f"teach {hole} → Geselle", teach_c9),
        ("add_rule impact C12", add_rule),
        ("confirm_rule", confirm),
        (f"run_ticket {judge}", ticket_judge),
        (f"run_ticket {reject}", ticket_reject),
        (f"run_ticket {unknown} ask", ticket_unknown),
        ("teach unknown", teach_unknown),
        ("undo_last", undo),
    ]


def main() -> int:
    global SCENARIO
    results = []
    with _client() as client:
        if server_up(client):
            try:
                payload = client.get("/api/domain").json()
            except Exception:
                payload = {}
            name = payload.get("name") if isinstance(payload, dict) else None
            if name:
                os.environ["DOMAIN"] = str(name)
                SCENARIO = load_scenario()
        steps = _steps()
        if not server_up(client):
            for name, _fn in steps:
                results.append((name, False, 0.0, f"blocked: {BASE} is not serving"))
        else:
            reset = client.post("/api/reset")
            if reset.status_code >= 400:
                for name, _fn in steps:
                    results.append((name, False, 0.0, f"blocked: reset HTTP {reset.status_code}"))
            else:
                for name, fn in steps:
                    started = time.perf_counter()
                    try:
                        detail = fn(client)
                        ok = True
                    except Exception as exc:
                        ok = False
                        detail = str(exc).replace("\n", " ")
                    results.append((name, ok, time.perf_counter() - started, detail))
    failed = 0
    print(
        f"domain={SCENARIO['name']} phrases={SCENARIO['phrases_file']} live={SCENARIO['live_file']}"
    )
    for name, ok, seconds, detail in results:
        mark = "✅" if ok else "❌"
        if not ok:
            failed += 1
        print(f"{mark} {name:28} {seconds:6.1f}s  {detail}")
    print(f"{len(results) - failed}/{len(results)} passed")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
