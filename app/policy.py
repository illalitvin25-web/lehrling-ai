"""Mandate (TZ M7): what the agent may do at its trust level. Pure code, the LLM has no say here.

Called by the executor right before the terminal click. The money limit applies only to outcomes that spend money
(domain.spending_actions, e.g. booked); safe outcomes (pending_approval, rejected, …) are never blocked by it.
"""
from __future__ import annotations

from app import db, domain, events, rules, trust
from app.logs import log


def _amount(snapshot: dict, dom: dict) -> float | None:
    fields = (snapshot or {}).get("fields") or {}
    return rules.parse_number(fields.get(dom.get("amount_field", "Amount")))


def _record(dom: dict, mode: str, action: str, detail: dict) -> None:
    try:
        db.add_log(domain.app_name(), mode, "agent", action, detail)
    except Exception as e:  # the block itself must not fail because of the journal
        log.error("policy", "policy.journal_failed", str(e), exc=e)


def check(level: str, terminal: str | None, snapshot: dict, mode: str = "live", record: bool = True) -> dict:
    """-> {"allowed", "needs_confirm", "terminal" (maybe redirected), "blocked_reason", "say", "limit_eur"}"""
    dom = domain.get()
    outcome = domain.outcome(terminal)
    ticket = ((snapshot or {}).get("fields") or {}).get(dom["ticket_field"])
    base = {"allowed": True, "needs_confirm": False, "terminal": terminal, "blocked_reason": None, "say": "",
            "limit_eur": trust.limit_for(level), "level": level, "mode": mode}

    if mode != "live":  # sandbox / exam: the agent acts strictly by its rules
        return base
    if not terminal or not outcome:
        result = {**base, "allowed": False, "blocked_reason": "no terminal action",
                  "say": "I don't have a final action for this invoice."}
        log.warn("policy", "policy.block", result["say"], ticket=ticket, terminal=terminal, level=level)
        return result
    if level not in ("Geselle", "Meister"):
        result = {**base, "allowed": False, "blocked_reason": "exam not passed",
                  "say": "I haven't passed my exam yet, so I'm not allowed to process real invoices."}
        log.info("policy", "policy.block", f"{level}: {terminal} on {ticket} blocked", ticket=ticket,
                 terminal=terminal, level=level, reason="exam not passed")
        if record:
            _record(dom, mode, "policy_block", {"invoice_no": ticket, "terminal": terminal, "reason": "exam not passed"})
            events.emit("policy", result["say"], speak=True)
        return result

    result = {**base, "needs_confirm": level == "Geselle"}
    limit = trust.limit_for(level)
    if outcome in set(dom.get("spending_actions", [])):
        amount = _amount(snapshot, dom)
        if amount is None or amount > limit:
            safe = domain.button_for(dom.get("over_limit_outcome"))
            if amount is None:
                say = f"I can't read the amount, so I won't {terminal.lower()} it myself: sending it to approval."
            else:
                say = f"{amount:g} euros is above my limit of {limit} euros, so I'm sending it to approval instead."
            result.update({"terminal": safe, "blocked_reason": "above limit", "say": say})
            log.info("policy", "policy.redirect", f"{terminal} → {safe} on {ticket}: above limit {limit}",
                     ticket=ticket, terminal=terminal, redirected_to=safe, amount=amount, limit=limit, level=level)
            if record:
                _record(dom, mode, "policy_limit",
                        {"invoice_no": ticket, "terminal": terminal, "redirected_to": safe, "amount": amount, "limit": limit})
                events.emit("policy", say, speak=True)
            return result
    log.info("policy", "policy.allow", f"{level}: {terminal} on {ticket} allowed"
             + (" after human confirmation" if result["needs_confirm"] else ""),
             ticket=ticket, terminal=terminal, level=level, needs_confirm=result["needs_confirm"])
    return result
