"""Impact analysis and the judge's rule (TZ M5).

impact(): which exam decisions a new skill changes, by the same rules.decide on the golden snapshots.
place_judge_rules(): the judge's rule goes right after the leading reject-style rules and before everything else
(TZ 5M.6), whatever position Grok chose: after a general "otherwise approve" rule it would change nothing.
confirm_rule(): adopt → save skill, new expected values into data/golden_overrides.json, recheck the changed cases.
No domain knowledge here: outcomes that stay first come from domain.priority_outcomes.
"""
from __future__ import annotations

from app import domain, events, rules, store
from app.logs import log

_pending: dict | None = None  # {"skill", "rule", "changes", "text"} until confirm_rule


def _terminal_outcome(rule: dict, dom: dict) -> str | None:
    for a in rule.get("actions") or []:
        if a.get("name") in dom["terminal_buttons"]:
            return dom["terminal_buttons"][a["name"]]
    return None


def place_judge_rules(skill: dict, dom: dict, judge_ids: set[str]) -> dict:
    """Judge rules → after the leading run of priority (e.g. reject) rules, before all other rules; others keep order."""
    priority = set(dom.get("priority_outcomes") or ["rejected"])
    judge = [r for r in skill["rules"] if r["id"] in judge_ids]
    others = [r for r in skill["rules"] if r["id"] not in judge_ids]
    k = 0
    while k < len(others) and _terminal_outcome(others[k], dom) in priority:
        k += 1
    skill["rules"] = others[:k] + judge + others[k:]
    return skill


def impact(old_skill: dict, new_skill: dict, cases: list[dict]) -> list[dict]:
    """-> [{"case", "from", "to", "from_button", "to_button"}] for cases whose final outcome changes."""
    dom = domain.get()
    out = []
    for case in cases:
        before = rules.simulate(old_skill, case, dom)["decision"]
        after = rules.simulate(new_skill, case, dom)["decision"]
        if before["outcome"] != after["outcome"]:
            out.append({"case": case["id"], "from": before["outcome"], "to": after["outcome"],
                        "from_button": before["terminal"], "to_button": after["terminal"],
                        "rule": after["terminal_rule"]})
    return out


def live_impact(old_skill: dict, new_skill: dict) -> list[dict]:
    """Same for the live tickets of the domain (for the coach card: «and request 7003 will go to the doctor»)."""
    dom = domain.get()
    out = []
    for item in domain.live_items():
        ticket = str(item.get("ticket"))
        record = domain.get_record(ticket)
        if record is None:
            continue
        case = {"id": ticket, "snapshot_fields": {**record, **(item.get("inputs") or {})}}
        before = rules.simulate(old_skill, case, dom)["decision"]
        after = rules.simulate(new_skill, case, dom)["decision"]
        if before["outcome"] != after["outcome"]:
            out.append({"ticket": ticket, "from": before["outcome"], "to": after["outcome"],
                        "from_button": before["terminal"], "to_button": after["terminal"]})
    return out


def _words(n: int) -> str:
    return ["no", "one", "two", "three", "four", "five", "six"][n] if n < 7 else str(n)


def propose(old_skill: dict, new_skill: dict, rule: dict, text: str) -> dict:
    """Keep the new skill pending, put the proposal into state; the caller (tools.py) emits the spoken impact."""
    global _pending
    changes = impact(old_skill, new_skill, domain.golden_cases())
    live = live_impact(old_skill, new_skill)
    _pending = {"skill": new_skill, "rule": rule, "changes": changes, "text": text}
    proposal = {"rule": {k: rule[k] for k in ("id", "description", "condition", "actions", "source")},
                "changes": changes, "live_changes": live, "text": text}
    store.set_proposal(proposal)
    store.set_mode("confirming_rule")
    if len(changes) == 1:
        c = changes[0]
        say = f"Your rule changes one exam decision: {c['case']} from {c['from_button']} to {c['to_button']}."
    elif changes:
        listed = ", ".join(f"{c['case']} to {c['to_button']}" for c in changes)
        say = f"Your rule changes {_words(len(changes))} exam decisions: {listed}."
    else:
        say = "Your rule changes no exam decisions."
    say += " Should I adopt it?"
    log.info("impact", "impact.proposed", f"{rule['id']}: {len(changes)} exam change(s), {len(live)} live",
             rule=rule, changes=changes, live_changes=live, skill_version=new_skill.get("version"))
    return {"ok": True, "say": say, "proposal": proposal, "changes": changes, "live_changes": live}


def confirm_rule(approve: bool = False) -> dict:
    global _pending
    pending = _pending
    if pending is None:
        return {"ok": False, "say": "There is no rule waiting for your decision."}
    _pending = None
    store.set_proposal(None)
    if not approve:
        log.info("impact", "impact.rejected", f"{pending['rule']['id']} not adopted", rule=pending["rule"])
        store.set_mode("idle")
        return {"ok": True, "say": "All right, I won't adopt that rule.", "adopted": False}

    skill = pending["skill"]
    skill["history"].append({"event": "judge_rule", "rule": pending["rule"]["id"], "text": pending["text"],
                             "changes": pending["changes"]})
    store.save_skill(skill)
    dom = domain.get()
    overrides = store.read_json(store.OVERRIDES_PATH) or {}
    golden = {c["id"]: c for c in domain.golden_cases()}
    for ch in pending["changes"]:  # the master approved: the new decision is the new norm for this case
        case = golden[ch["case"]]
        old_expected = overrides.get(ch["case"], case["expected"])
        actual = rules.simulate(skill, case, dom)["actual"]
        overrides[ch["case"]] = {k: actual.get(k) for k in old_expected} | {"action": actual["action"]}
    store.write_json(store.OVERRIDES_PATH, overrides)
    changed = [c["case"] for c in pending["changes"]]
    log.info("impact", "impact.adopted", f"{pending['rule']['id']} adopted, v{skill['version']}, overrides {changed}",
             rule=pending["rule"], overrides={c: overrides[c] for c in changed}, skill_version=skill["version"])
    events.emit("rule", f"New rule adopted: {pending['rule']['description'].rstrip('.')}.", component="impact")
    store.set_mode("idle")
    from app import exam
    recheck = exam.start_recheck(changed) if changed else None
    say = "Adopted. " + ("Let me re-check the exam." if changed else "I'll use that rule from now on.")
    return {"ok": True, "say": say, "adopted": True, "changed": changed, "recheck": recheck}
