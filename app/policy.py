"""Mandate (TZ M7): what the agent may do at its trust level. Pure code, the LLM has no say here.

Called by the executor right before the terminal click. The money limit applies only to outcomes that spend money
(domain.spending_actions, e.g. booked); safe outcomes (pending_approval, rejected, …) are never blocked by it.

Result keys follow the executor (Dev B): allow / needs_confirm / redirect / reason. A redirect means: do not press
`terminal`, press `redirect` instead (e.g. Book above the limit → Send to approval).
"""
from __future__ import annotations

import contextvars

from app import db, domain, rules, trust
from app.logs import log

# exam.py sets "sandbox" around executor.run, because the executor does not pass the mode to check()
mode_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("policy_mode", default=None)


def _amount(snapshot: dict, dom: dict) -> float | None:
    fields = (snapshot or {}).get("fields") or {}
    return rules.parse_number(fields.get(dom.get("amount_field", "Amount")))


def _journal(mode: str, action: str, detail: dict) -> None:
    try:
        db.add_log(domain.app_name(), mode, "agent", action, detail)
    except Exception as e:  # the block itself must not fail because of the journal
        log.error("policy", "policy.journal_failed", str(e), exc=e)


def check(level: str, terminal: str | None, snapshot: dict, mode: str | None = None, record: bool = True) -> dict:
    """-> {"allow", "needs_confirm", "redirect", "reason", "terminal", "limit_eur", "level", "mode"}"""
    dom = domain.get()
    mode = mode or mode_var.get() or "live"
    if terminal and terminal not in dom["terminal_buttons"]:  # executor may pass the outcome instead of the button
        terminal = domain.button_for(terminal) or terminal
    outcome = domain.outcome(terminal)
    ticket = ((snapshot or {}).get("fields") or {}).get(dom["ticket_field"])
    base = {"allow": True, "needs_confirm": False, "redirect": None, "reason": "", "terminal": terminal,
            "limit_eur": trust.limit_for(level), "level": level, "mode": mode}

    if mode != "live":  # sandbox / exam: the agent acts strictly by its rules
        return base
    if not terminal or not outcome:
        result = {**base, "allow": False, "reason": f"I don't have a final action for this {domain.noun()}."}
        log.warn("policy", "policy.block", result["reason"], ticket=ticket, terminal=terminal, level=level)
        return result
    if level not in ("Geselle", "Meister"):
        result = {**base, "allow": False,
                  "reason": f"I haven't passed my exam yet, so I'm not allowed to handle real {domain.noun(True)}."}
        log.info("policy", "policy.block", f"{level}: {terminal} on {ticket} blocked (exam not passed)",
                 ticket=ticket, terminal=terminal, level=level)
        if record:
            _journal(mode, "policy_block", {"ticket": ticket, "terminal": terminal, "reason": "exam not passed"})
        return result

    limit = trust.limit_for(level)
    if outcome in set(dom.get("spending_actions", [])):
        amount = _amount(snapshot, dom)
        if amount is None or amount > limit:
            safe = domain.button_for(dom.get("over_limit_outcome"))
            if amount is None:
                reason = f"I can't read the {dom.get('amount_field', 'amount').lower()}, so I won't {terminal.lower()} it myself: {safe.lower()} instead."
            else:
                reason = f"{amount:g} euros is above my limit of {limit} euros, so I'll {safe.lower()} instead."
            log.info("policy", "policy.redirect", f"{terminal} → {safe} on {ticket}: above limit {limit}",
                     ticket=ticket, terminal=terminal, redirected_to=safe, amount=amount, limit=limit, level=level)
            if record:
                _journal(mode, "policy_limit",
                         {"ticket": ticket, "terminal": terminal, "redirected_to": safe, "amount": amount, "limit": limit})
            return {**base, "allow": False, "redirect": safe, "reason": reason}

    result = {**base, "needs_confirm": level == "Geselle"}
    log.info("policy", "policy.allow", f"{level}: {terminal} on {ticket} allowed"
             + (" after human confirmation" if result["needs_confirm"] else ""),
             ticket=ticket, terminal=terminal, level=level, needs_confirm=result["needs_confirm"])
    return result
