"""Learning (TZ M4): lesson trace → Grok → skill.json, with validation, a self-check on the lesson and code-computed `seen`.

The rules come only from Grok; this module checks them and never writes rules itself (TZ 0.7).
"""
from __future__ import annotations

import copy
import time
from typing import Any

from app import domain, events, prompts, rules, store
from app.logs import log


class LearnError(Exception):
    pass


def _grok():
    try:
        from app import grok
    except ImportError as e:
        raise LearnError("app/grok.py is not available yet (Dev B)") from e
    return grok


# ---------------------------------------------------------------- trace helpers

def _sorted_trace(trace: list[dict]) -> list[dict]:
    return sorted(trace, key=lambda e: e.get("t", 0))  # stable: equal t keep their order


def compact_trace(trace: list[dict]) -> list[dict]:
    """What Grok sees: fills, master's words, clicks with the page state (timestamps dropped: same lesson → same input)."""
    out = []
    for e in _sorted_trace(trace):
        op = e.get("op")
        if op == "fill":
            out.append({"op": "fill", "label": e.get("label"), "value": e.get("value")})
        elif op == "say" and str(e.get("text", "")).strip():
            out.append({"op": "say", "text": str(e["text"]).strip()})
        elif op == "click":
            snap = e.get("snapshot") or {}
            fields = {k: v for k, v in (snap.get("fields") or {}).items() if str(v).strip() != ""}
            out.append({"op": "click", "name": e.get("name"), "page": {"fields": fields, "status": snap.get("status") or []}})
    return out


def lesson_tickets(trace: list[dict], dom: dict) -> list[dict]:
    """One entry per terminal click: the page snapshot at that moment and the intermediate clicks before it."""
    terminal = set(dom["terminal_buttons"])
    intermediate_buttons = set(dom["intermediate_buttons"])
    tickets, pending = [], []
    for e in _sorted_trace(trace):
        if e.get("op") != "click":
            continue
        name = e.get("name")
        if name in intermediate_buttons:
            if name not in pending:
                pending.append(name)
        elif name in terminal:
            snap = e.get("snapshot") or {"fields": {}, "status": []}
            ticket = (snap.get("fields") or {}).get(dom["ticket_field"]) or f"#{len(tickets) + 1}"
            tickets.append({"ticket": str(ticket), "snapshot": snap, "terminal": name, "intermediate": pending})
            pending = []
    return tickets


def compute_seen(snapshots: list[dict], dom: dict) -> dict:
    categorical: dict[str, list[str]] = {}
    numeric: dict[str, list[float]] = {}
    for snap in snapshots:
        _merge_fields(categorical, numeric, (snap or {}).get("fields") or {}, dom)
    return {"categorical": categorical, "numeric": numeric}


def _merge_fields(categorical: dict, numeric: dict, fields: dict, dom: dict) -> None:
    for label in dom.get("categorical_fields", []):
        value = fields.get(label)
        if value is None or str(value).strip() == "":
            continue
        values = categorical.setdefault(label, [])
        if str(value) not in values:
            values.append(str(value))
    for label in dom.get("numeric_fields", []):
        n = rules.parse_number(fields.get(label))
        if n is None:
            continue
        rng = numeric.get(label)
        numeric[label] = [min(rng[0], n), max(rng[1], n)] if rng else [n, n]


def merge_seen(seen: dict | None, fields: dict, dom: dict) -> dict:
    seen = copy.deepcopy(seen or {"categorical": {}, "numeric": {}})
    _merge_fields(seen.setdefault("categorical", {}), seen.setdefault("numeric", {}), fields, dom)
    return seen


# ---------------------------------------------------------------- context for Grok and validation

def _known_values(dom: dict, extra_fields: list[dict]) -> dict[str, set[str]]:
    labels = (set(dom.get("categorical_fields", [])) | set(dom.get("inputs", []))) - {dom["ticket_field"]}
    values: dict[str, set[str]] = {label: set() for label in labels}
    for label, options in (dom.get("input_options") or {}).items():
        values.setdefault(label, set()).update(options)
    for rec in domain.list_records():
        for label in labels:
            if rec.get(label):
                values[label].add(str(rec[label]))
    for fields in extra_fields:
        for label in labels:
            if fields.get(label):
                values[label].add(str(fields[label]))
    return values


def app_context(dom: dict, extra_fields: list[dict] | None = None) -> dict:
    """Labels, buttons and the values a human sees: select options + values on the pages shown (not the whole database)."""
    values: dict[str, set[str]] = {k: set(v) for k, v in (dom.get("input_options") or {}).items()}
    for fields in extra_fields or []:
        for label in dom.get("categorical_fields", []):
            if fields.get(label):
                values.setdefault(label, set()).add(str(fields[label]))
    return {
        "fields": sorted(domain.known_labels()),
        "inputs": dom["inputs"],
        "categorical_fields": dom["categorical_fields"],
        "numeric_fields": dom["numeric_fields"],
        "intermediate_buttons": dom["intermediate_buttons"],
        "terminal_buttons": list(dom["terminal_buttons"]),
        "values": {k: sorted(v) for k, v in values.items() if v},
    }


def _click(a: Any) -> dict | None:
    if isinstance(a, str):
        return {"op": "click", "name": a}
    if isinstance(a, dict) and (a.get("name") or a.get("button")):
        return {"op": "click", "name": str(a.get("name") or a.get("button"))}
    return None


def normalize_skill(raw: dict, old: dict | None) -> dict:
    """Tolerate small format slips (actions as strings, missing ids); never invent rules."""
    dom = domain.get()
    skill = {
        "task": str(raw.get("task") or (old or {}).get("task") or dom.get("title", "")),
        "version": int((old or {}).get("version", 0)) + 1,
        "inputs": list(raw.get("inputs") or dom["inputs"]),
        "terminal_actions": list(raw.get("terminal_actions") or list(dom["terminal_buttons"])),
        "rules": [],
        "default_actions": [c for c in (_click(a) for a in raw.get("default_actions") or []) if c],
        "questions": [str(q) for q in (raw.get("questions") or []) if str(q).strip()],
        "seen": copy.deepcopy((old or {}).get("seen") or {"categorical": {}, "numeric": {}}),
        "history": list((old or {}).get("history") or []),
    }
    used: set[str] = set()
    for i, r in enumerate(raw.get("rules") or []):
        if not isinstance(r, dict):
            continue
        rid = str(r.get("id") or f"R{i + 1}")
        while rid in used:
            rid += "b"
        used.add(rid)
        skill["rules"].append({
            "id": rid,
            "description": str(r.get("description") or "").strip(),
            "condition": rules.normalize(str(r.get("condition") or "")),
            "actions": [c for c in (_click(a) for a in r.get("actions") or []) if c],
            "source": str(r.get("source") or "observed"),
        })
    return skill


def validate_skill(skill: dict, dom: dict, extra_fields: list[dict], strict_values: bool = True) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    labels = domain.known_labels() | {k for f in extra_fields for k in f}
    buttons = domain.known_buttons()
    terminal = set(dom["terminal_buttons"])
    values = {k: {v.lower() for v in vs} for k, vs in _known_values(dom, extra_fields).items()}
    if not skill["rules"]:
        errors.append("rules is empty")
    for r in skill["rules"]:
        rid = r["id"]
        for e in rules.validate(r["condition"]):
            errors.append(f"{rid}: condition {r['condition']!r}: {e}")
        for label in rules.labels_in(r["condition"]):
            if label not in labels:
                errors.append(f"{rid}: unknown field label {label!r}; use one of {sorted(labels)}")
        for label, value in rules.string_comparisons(r["condition"]):
            if label in values and values[label] and value.lower() not in values[label] \
                    and not any(value.lower() in v for v in values[label]):
                msg = f"{rid}: value {value!r} never appears in field {label!r}; known values: {sorted(values[label])}"
                (errors if strict_values else warnings).append(msg)
        if not r["actions"]:
            errors.append(f"{rid}: actions is empty")
        for a in r["actions"]:
            if a["name"] not in buttons:
                errors.append(f"{rid}: unknown button {a['name']!r}; use one of {sorted(buttons)}")
        if not r["description"]:
            warnings.append(f"{rid}: no description")
    if not any(a["name"] in terminal for a in skill["default_actions"]):
        errors.append(f"default_actions must contain one terminal button of {sorted(terminal)}")
    return errors, warnings


def self_check(skill: dict, tickets: list[dict], dom: dict) -> list[str]:
    """Replay the lesson: the rules must reproduce what the master clicked on every ticket."""
    problems = []
    for t in tickets:
        d = rules.decide(skill, t["snapshot"], dom, mode="sandbox", quiet=True)
        if d["terminal"] != t["terminal"]:
            problems.append(f"Your rules give {d['terminal'] or 'no terminal action'} for {dom['ticket_field']} "
                            f"{t['ticket']}, but the master clicked {t['terminal']}.")
        clicked = {a["name"] for a in d["actions"]}
        for b in t["intermediate"]:
            if b not in clicked:
                problems.append(f"Your rules do not click {b} for {dom['ticket_field']} {t['ticket']}, but the master did.")
        for b in clicked - set(t["intermediate"]) - {d["terminal"]}:
            problems.append(f"Your rules click {b} for {dom['ticket_field']} {t['ticket']}, but the master did not.")
    return problems


# ---------------------------------------------------------------- Grok round trip with one retry

async def _ask(kind: str, system: str, payload: dict, fast: bool, check) -> tuple[dict, list[str], list[str]]:
    """Call Grok, normalize, check; on problems retry once with the list of problems. Returns (raw, problems, warnings)."""
    grok = _grok()
    started = time.perf_counter()
    raw = await grok.chat_json(kind, system, payload, fast=fast)
    problems, warnings = check(raw)
    log.info("learner", f"{kind}.checked", f"{kind}: {len(problems)} problem(s) after first answer",
             problems=problems, warnings=warnings, duration_ms=int((time.perf_counter() - started) * 1000))
    if problems:
        retry_payload = {**payload, "previous_answer": raw, "problems": problems}
        raw = await grok.chat_json(kind, system, retry_payload, fast=fast)
        problems, warnings = check(raw)
        level = log.warn if problems else log.info
        level("learner", f"{kind}.retry", f"{kind} retry: {len(problems)} problem(s) left", problems=problems,
              warnings=warnings, duration_ms=int((time.perf_counter() - started) * 1000))
    return raw, problems, warnings


def _rules_line(skill: dict) -> str:
    parts = [r["description"].rstrip(".") for r in skill["rules"] if r["description"]]
    return "; ".join(parts)


def _number_word(n: int) -> str:
    words = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
    return words[n] if 0 <= n < len(words) else str(n)


def _fail(kind: str, e: Exception) -> dict:
    log.error("learner", f"{kind}.failed", f"{kind} failed: {e}", exc=e)
    events.emit("error", f"I could not learn that: {e}", speak=False, component="learner")
    return {"ok": False, "say": "Sorry, I could not learn that right now. Please try again.", "error": str(e)}


# ---------------------------------------------------------------- public API (6.7)

async def learn() -> dict:
    """stop_and_learn: data/trace.json → Grok LEARN → validated, self-checked skill → first question."""
    store.lesson_stop()
    dom = domain.get()
    trace = store.load_trace()
    tickets = lesson_tickets(trace, dom)
    if not trace or not tickets:
        say = f"I haven't seen you finish a {domain.noun()} yet. Please show me at least one."
        log.warn("learner", "learn.empty", say, events=len(trace))
        store.set_mode("idle")
        return {"ok": False, "say": say}
    old = store.load_skill()
    snapshots = [e.get("snapshot") or {} for e in trace if e.get("snapshot")]
    extra_fields = [s.get("fields") or {} for s in snapshots]
    payload = {"app": app_context(dom, extra_fields), "events": compact_trace(trace)}

    def check(raw):
        if not isinstance(raw, dict):
            return ["answer must be a JSON object"], []
        skill = normalize_skill(raw, old)
        errors, warnings = validate_skill(skill, dom, extra_fields)
        if not errors:
            errors = self_check(skill, tickets, dom)
        return errors, warnings

    def check_fast(raw):  # the fast model must also ask about an edge case, or the slow model takes over
        errors, warnings = check(raw)
        if errors:
            return errors, warnings
        skill = normalize_skill(raw, old)
        if not skill["questions"]:
            errors.append("ask at least one question about an edge case you are not sure of (e.g. an exact threshold)")
        clicked = {t["terminal"] for t in tickets}
        default = [a["name"] for a in skill["default_actions"] if a["name"] in dom["terminal_buttons"]]
        if default and default[0] not in clicked:  # a default the master never used = guessing, not learning
            errors.append(f"default_actions uses {default[0]!r}, which the master never clicked; "
                          f"the default must be one of the final buttons the master used: {sorted(clicked)}")
        return errors, warnings

    # fast model first (~2 s); the slow model only if its rules still fail validation / self-check after one retry
    raw, problems, model = None, ["not tried"], "fast"
    try:
        raw, problems, warnings = await _ask("learn", prompts.LEARN, payload, fast=True, check=check_fast)
    except Exception as e:
        log.warn("learner", "learn.fast_failed", f"fast model failed: {e}", exc=e)
    if problems:
        log.info("learner", "learn.fallback", "fast model did not pass the checks: asking the main model",
                 problems=problems)
        events.emit("read", "Let me think about that a bit longer…", component="learner")
        model = "main"
        try:
            raw, problems, warnings = await _ask("learn", prompts.LEARN, payload, fast=False, check=check)
        except Exception as e:
            return _fail("learn", e)
    skill = normalize_skill(raw, old)
    hard, _ = validate_skill(skill, dom, extra_fields)
    if hard:
        return _fail("learn", LearnError("; ".join(hard[:3])))
    skill["seen"] = compute_seen(snapshots, dom)
    skill["history"].append({"event": "learned", "events": len(trace), "tickets": len(tickets), "model": model,
                             "self_check": "ok" if not problems else problems})
    store.save_skill(skill)
    log.info("learner", "learn.done", f"v{skill['version']}: {len(skill['rules'])} rules, {len(skill['questions'])} question(s)",
             version_before=(old or {}).get("version"), version_after=skill["version"], questions=skill["questions"],
             self_check_problems=problems, model=model)

    say = f"I learned {_number_word(len(skill['rules']))} rules: {_rules_line(skill)}."
    if skill["questions"]:
        say += f" My question: {skill['questions'][0]}"
        store.set_mode("answering", question=skill["questions"][0])
    else:
        store.set_mode("idle")
    return {"ok": True, "say": say, "skill": skill, "questions": skill["questions"], "self_check": problems,
            "model": model}


async def answer(text: str) -> dict:
    """answer_question: the master's answer to the current question → updated skill → next question or idle."""
    dom = domain.get()
    old = store.load_skill()
    if not old:
        return {"ok": False, "say": "I haven't learned anything yet, so I have no question."}
    question = store.get_conversation().get("question") or (old.get("questions") or [None])[0]
    if not question:
        return {"ok": False, "say": "I have no open question right now."}
    trace = store.load_trace()
    tickets = lesson_tickets(trace, dom)
    extra_fields = [(e.get("snapshot") or {}).get("fields") or {} for e in trace if e.get("snapshot")]
    payload = {"app": app_context(dom, extra_fields), "skill": _for_grok(old), "question": question, "answer": text}

    def check(raw):
        if not isinstance(raw, dict):
            return ["answer must be a JSON object"], []
        skill = normalize_skill(raw, old)
        errors, warnings = validate_skill(skill, dom, extra_fields)
        if not errors:
            errors = self_check(skill, tickets, dom)
        return errors, warnings

    try:
        raw, problems, _ = await _ask("answer", prompts.ANSWER, payload, fast=True, check=check)
    except Exception as e:
        return _fail("answer", e)
    skill = normalize_skill(raw, old)
    hard, _ = validate_skill(skill, dom, extra_fields)
    if hard:
        return _fail("answer", LearnError("; ".join(hard[:3])))
    skill["questions"] = [q for q in skill["questions"] if q.strip() != question.strip()]
    skill["history"].append({"event": "answered", "question": question, "answer": text})
    store.save_skill(skill)
    changed = [r for r in skill["rules"] if r["source"] == "answer"]
    log.info("learner", "answer.done", f"v{old.get('version')} → v{skill['version']}, changed {[r['id'] for r in changed]}",
             version_before=old.get("version"), version_after=skill["version"], self_check_problems=problems)
    same = [(r["condition"], r["actions"]) for r in old.get("rules", [])] == [(r["condition"], r["actions"]) for r in skill["rules"]]
    say = "Got it. My rules already work that way." if same else "Got it, I updated my rules."
    if changed:
        say = f"Got it: {changed[0]['description'].rstrip('.')}."
    if skill["questions"]:
        say += f" Next question: {skill['questions'][0]}"
        store.set_mode("answering", question=skill["questions"][0])
    else:
        store.set_mode("idle")
    events.emit("rule", say, component="learner")
    return {"ok": True, "say": say, "skill": skill, "questions": skill["questions"]}


def _for_grok(skill: dict) -> dict:
    """The skill without bookkeeping Grok does not need."""
    return {k: v for k, v in skill.items() if k not in ("history", "seen", "version")}


def _case_context(case: str) -> dict | None:
    """An exam case (C9) or a live / own-case ticket (3001, 9001) → {kind, id, fields, did, expected}."""
    dom = domain.get()
    golden = {c["id"]: c for c in domain.golden_cases()}
    if case in golden:
        g = golden[case]
        last = store.read_json(store.EXAM_PATH) or {}
        result = next((c for c in last.get("cases", []) if c.get("id") == case), {})
        overrides = store.read_json(store.OVERRIDES_PATH) or {}
        return {"kind": "exam", "id": case, "inputs": g["inputs"], "fields": dict(g["snapshot_fields"]),
                "did": result.get("did"), "actual": result.get("actual"), "applied": result.get("applied"),
                "expected": overrides.get(case, g["expected"])}
    inputs = domain.ticket_inputs(case)
    record = domain.get_record(case)
    if inputs is None or record is None:
        return None
    fields = {**record, **inputs}
    return {"kind": "live", "id": case, "inputs": inputs, "fields": fields, "did": "asked the human: did not know",
            "expected": None, "ticket_field": dom["ticket_field"]}


async def teach(text: str, case: str | None = None) -> dict:
    """teach: the master's explanation of a mistake (exam case) or answer to "I don't know" (live ticket) → new rule."""
    dom = domain.get()
    old = store.load_skill()
    if not old:
        return {"ok": False, "say": "I haven't learned anything yet. Please show me a lesson first."}
    case = case or store.get_conversation().get("case")
    ctx = _case_context(str(case)) if case else None
    if ctx is None:
        return {"ok": False, "say": f"Which {domain.noun()} do you mean? I don't have a case to learn from."}
    trace = store.load_trace()
    tickets = lesson_tickets(trace, dom)
    extra_fields = [(e.get("snapshot") or {}).get("fields") or {} for e in trace if e.get("snapshot")] + [ctx["fields"]]
    case_payload = {k: v for k, v in ctx.items() if k in ("inputs", "fields", "did", "actual", "applied", "expected")}
    payload = {"app": app_context(dom, extra_fields), "skill": _for_grok(old), "case": case_payload, "explanation": text}
    snap = {"fields": ctx["fields"], "status": []}

    def check(raw):
        if not isinstance(raw, dict):
            return ["answer must be a JSON object"], []
        skill = normalize_skill(raw, old)
        skill["seen"] = merge_seen(skill["seen"], ctx["fields"], dom)
        errors, warnings = validate_skill(skill, dom, extra_fields)
        if errors:
            return errors, warnings
        errors = self_check(skill, tickets, dom)
        if ctx["expected"]:
            sim = rules.simulate(skill, {"snapshot_fields": ctx["fields"]}, dom)
            if not rules.score(ctx["expected"], sim["actual"]):
                errors.append(f"Your rules still give {sim['actual']} for this case, but the master expects {ctx['expected']}.")
        else:
            d = rules.decide(skill, snap, dom, mode="live", quiet=True)
            if d["uncertain"]:
                errors.append(f"For this case your rules are still unsure: {d['uncertain_reason']}.")
        return errors, warnings

    try:
        raw, problems, _ = await _ask("teach", prompts.TEACH, payload, fast=True, check=check)
    except Exception as e:
        return _fail("teach", e)
    skill = normalize_skill(raw, old)
    hard, _ = validate_skill(skill, dom, extra_fields)
    if hard:
        return _fail("teach", LearnError("; ".join(hard[:3])))
    skill["seen"] = merge_seen(skill["seen"], ctx["fields"], dom)
    skill["history"].append({"event": "taught", "case": ctx["id"], "explanation": text})
    store.save_skill(skill)
    old_ids = {r["id"]: r for r in old.get("rules", [])}
    new_rules = [r for r in skill["rules"] if r["id"] not in old_ids or r["source"] == "feedback" and old_ids.get(r["id"]) != r]
    rule = new_rules[0] if new_rules else None
    log.info("learner", "teach.done", f"v{old.get('version')} → v{skill['version']}, new rule {rule and rule['id']}",
             version_before=old.get("version"), version_after=skill["version"], case=ctx["id"],
             new_rule=rule, self_check_problems=problems)
    say = f"Understood. New rule: {rule['description'].rstrip('.')}." if rule else "Understood, I updated my rules."
    store.set_mode("idle")
    events.emit("rule", say, component="learner", case=ctx["id"])
    recheck = None
    if ctx["kind"] == "exam":  # M8: re-check instead of a full exam; the failed case runs live again
        from app import exam
        recheck = exam.start_recheck([ctx["id"]])
        say += " Let me re-check the exam."
    return {"ok": True, "say": say, "skill": skill, "rule": rule, "case": ctx["id"],
            "rerun": ctx["id"] if ctx["kind"] == "live" else None, "recheck": recheck, "problems": problems}


async def add_rule(text: str) -> dict:
    """add_rule (M5): the judge's rule → {"question"} if ambiguous, else a proposal with the exam decisions it changes."""
    from app import impact

    dom = domain.get()
    old = store.load_skill()
    if not old:
        return {"ok": False, "say": "I haven't learned anything yet. Please show me a lesson first."}
    trace = store.load_trace()
    extra_fields = [(e.get("snapshot") or {}).get("fields") or {} for e in trace if e.get("snapshot")]
    extra_fields += [dict(c["snapshot_fields"]) for c in domain.golden_cases()]  # values the judge can refer to
    payload = {"app": app_context(dom, extra_fields), "skill": _for_grok(old), "rule": text}
    old_ids = {r["id"] for r in old.get("rules", [])}

    def check(raw):
        if not isinstance(raw, dict):
            return ["answer must be a JSON object"], []
        if raw.get("question") and not raw.get("rules"):
            return [], []
        skill = normalize_skill(raw, old)
        errors, warnings = validate_skill(skill, dom, extra_fields)
        new = [r for r in skill["rules"] if r["id"] not in old_ids]
        if len(new) != 1:
            errors.append(f"add exactly one new rule (id J1 or the next free J number); you added {len(new)}")
        if len(skill["rules"]) - len(new) != len(old_ids):
            errors.append("keep every existing rule unchanged")
        return errors, warnings

    try:
        raw, problems, _ = await _ask("add_rule", prompts.ADD_RULE, payload, fast=True, check=check)
    except Exception as e:
        return _fail("add_rule", e)
    if raw.get("question") and not raw.get("rules"):
        question = str(raw["question"])
        log.info("learner", "add_rule.question", question, text=text)
        return {"ok": True, "question": question, "say": question}
    if problems:
        return _fail("add_rule", LearnError("; ".join(problems[:3])))
    skill = normalize_skill(raw, old)
    rule = next(r for r in skill["rules"] if r["id"] not in old_ids)
    rule["source"] = "judge"
    if not rule["description"]:
        rule["description"] = text
    grok_position = [r["id"] for r in skill["rules"]].index(rule["id"])
    skill = impact.place_judge_rules(skill, dom, {rule["id"]})
    log.info("learner", "add_rule.done", f"{rule['id']}: {rule['condition']} → {[a['name'] for a in rule['actions']]}",
             rule=rule, grok_position=grok_position, placed_at=[r["id"] for r in skill["rules"]].index(rule["id"]),
             order=[r["id"] for r in skill["rules"]])
    return impact.propose(old, skill, rule, text)


def confirm_rule(approve: bool = False) -> dict:
    from app import impact
    return impact.confirm_rule(approve)
