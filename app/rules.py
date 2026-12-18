"""Rules engine (TZ M3): a tiny safe DSL evaluated over a page snapshot, and decide().

Conditions come only from skill.json (written by Grok). Nothing domain-specific lives here.
DSL: num("L"), text("L") (lowercase), empty("L"), contains("L", "w"), has_status("w"),
     and / or / not, comparisons, True / False, number and string constants.
"""
from __future__ import annotations

import ast
import re
from typing import Any

from app.logs import log

FUNCS = {"num": 1, "text": 1, "empty": 1, "contains": 2, "has_status": 1}
LABEL_FUNCS = {"num", "text", "empty", "contains"}
_CMP = (ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE)


class RuleError(Exception):
    pass


# ---------------------------------------------------------------- parsing helpers

def normalize(cond: str) -> str:
    """Forgive common JS-isms from the model: true/false, &&, ||."""
    cond = (cond or "").strip()
    cond = re.sub(r"\btrue\b", "True", cond)
    cond = re.sub(r"\bfalse\b", "False", cond)
    return cond.replace("&&", " and ").replace("||", " or ")


def parse_number(raw: Any) -> float | None:
    """'7.200,50' / '7,200.50' / '7200' / '0.50' / '€ 1 200' → float; unparseable → None."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    s = re.sub(r"[^\d,.\-]", "", str(raw))
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):  # 7.200,50
            s = s.replace(".", "").replace(",", ".")
        else:  # 7,200.50
            s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        s = s.replace(",", ".") if len(parts) == 2 and len(parts[1]) in (1, 2) else s.replace(",", "")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    elif "." in s:
        head, tail = s.split(".")
        if len(tail) == 3 and head not in ("", "0", "-0"):  # 1.200 = 1200 (German thousands)
            s = head + tail
    try:
        return float(s)
    except ValueError:
        return None


def _check(node: ast.AST, errors: list[str]) -> None:
    if isinstance(node, ast.Expression):
        _check(node.body, errors)
    elif isinstance(node, ast.BoolOp):
        for v in node.values:
            _check(v, errors)
    elif isinstance(node, ast.UnaryOp):
        if isinstance(node.op, ast.Not):
            _check(node.operand, errors)
        elif isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant) \
                and isinstance(node.operand.value, (int, float)):
            pass
        else:
            errors.append(f"operator {type(node.op).__name__} is not allowed")
    elif isinstance(node, ast.Compare):
        for op in node.ops:
            if not isinstance(op, _CMP):
                errors.append(f"comparison {type(op).__name__} is not allowed")
        _check(node.left, errors)
        for c in node.comparators:
            _check(c, errors)
    elif isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCS:
            name = node.func.id if isinstance(node.func, ast.Name) else ast.unparse(node.func)
            errors.append(f"function {name}() is not allowed; use {', '.join(FUNCS)}")
            return
        if node.keywords:
            errors.append(f"{node.func.id}() takes no keyword arguments")
        if len(node.args) != FUNCS[node.func.id]:
            errors.append(f"{node.func.id}() takes {FUNCS[node.func.id]} argument(s), got {len(node.args)}")
        for a in node.args:
            if not (isinstance(a, ast.Constant) and isinstance(a.value, str)):
                errors.append(f"{node.func.id}() arguments must be string literals")
    elif isinstance(node, ast.Constant):
        if not isinstance(node.value, (str, int, float, bool)):
            errors.append(f"constant {node.value!r} is not allowed")
    elif isinstance(node, ast.Name):
        if node.id not in ("True", "False"):
            errors.append(f"name {node.id!r} is not allowed (labels go inside num/text/…: text(\"{node.id}\"))")
    else:
        errors.append(f"{type(node).__name__} is not allowed")


def _parse(cond: str) -> ast.Expression:
    try:
        return ast.parse(normalize(cond), mode="eval")
    except SyntaxError as e:
        raise RuleError(f"syntax error in {cond!r}: {e.msg}") from e


def validate(cond: str) -> list[str]:
    """[] if the condition is valid DSL, otherwise human-readable errors (fed back to Grok)."""
    if not isinstance(cond, str) or not cond.strip():
        return ["condition must be a non-empty string"]
    try:
        tree = _parse(cond)
    except RuleError as e:
        return [str(e)]
    errors: list[str] = []
    _check(tree, errors)
    return errors


def labels_in(cond: str) -> list[str]:
    """Field labels a condition reads (for validation against the domain / trace)."""
    try:
        tree = _parse(cond)
    except RuleError:
        return []
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in LABEL_FUNCS \
                and node.args and isinstance(node.args[0], ast.Constant):
            out.append(str(node.args[0].value))
    return out


def string_comparisons(cond: str) -> list[tuple[str, str]]:
    """(label, value) for every text("L") / contains("L", …) compared with a string constant."""
    try:
        tree = _parse(cond)
    except RuleError:
        return []
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "contains" \
                and len(node.args) == 2 and all(isinstance(a, ast.Constant) for a in node.args):
            out.append((str(node.args[0].value), str(node.args[1].value)))
        if not isinstance(node, ast.Compare):
            continue
        sides = [node.left, *node.comparators]
        calls = [s for s in sides if isinstance(s, ast.Call) and isinstance(s.func, ast.Name)
                 and s.func.id == "text" and s.args and isinstance(s.args[0], ast.Constant)]
        consts = [s for s in sides if isinstance(s, ast.Constant) and isinstance(s.value, str)]
        for c in calls:
            for k in consts:
                out.append((str(c.args[0].value), str(k.value)))
    return out


# ---------------------------------------------------------------- evaluation

class _Eval:
    def __init__(self, snapshot: dict):
        self.fields = {str(k): v for k, v in ((snapshot or {}).get("fields") or {}).items()}
        self.fields_ci = {k.lower(): v for k, v in self.fields.items()}
        self.status = [str(s) for s in ((snapshot or {}).get("status") or [])]

    def field(self, label: str) -> Any:
        if label in self.fields:
            return self.fields[label]
        return self.fields_ci.get(label.lower())

    def run(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return self.run(node.body)
        if isinstance(node, ast.BoolOp):
            if isinstance(node.op, ast.And):
                return all(bool(self.run(v)) for v in node.values)
            return any(bool(self.run(v)) for v in node.values)
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.Not):
                return not bool(self.run(node.operand))
            return -self.run(node.operand)
        if isinstance(node, ast.Compare):
            left = self.run(node.left)
            for op, comp in zip(node.ops, node.comparators):
                right = self.run(comp)
                if not _compare(op, left, right):
                    return False
                left = right
            return True
        if isinstance(node, ast.Call):
            name = node.func.id
            args = [a.value for a in node.args]
            if name == "num":
                return parse_number(self.field(args[0]))
            if name == "text":
                v = self.field(args[0])
                return "" if v is None else str(v).strip().lower()
            if name == "empty":
                v = self.field(args[0])
                return v is None or str(v).strip() == ""
            if name == "contains":
                v = self.field(args[0])
                return str(args[1]).lower() in ("" if v is None else str(v).lower())
            if name == "has_status":
                w = str(args[0]).lower()
                return any(w in s.lower() for s in self.status)
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            return node.id == "True"
        raise RuleError(f"cannot evaluate {type(node).__name__}")


def _compare(op: ast.cmpop, a: Any, b: Any) -> bool:
    if a is None or b is None:  # missing / unparseable field never matches
        return isinstance(op, ast.NotEq) and not (a is None and b is None)
    if isinstance(a, bool) or isinstance(b, bool):
        a, b = bool(a), bool(b)
    elif isinstance(a, (int, float)) or isinstance(b, (int, float)):
        a, b = parse_number(a), parse_number(b)
        if a is None or b is None:
            return isinstance(op, ast.NotEq)
    else:  # strings: case-insensitive, text() is lowercase anyway
        a, b = str(a).strip().lower(), str(b).strip().lower()
    if isinstance(op, ast.Eq):
        return a == b
    if isinstance(op, ast.NotEq):
        return a != b
    try:
        if isinstance(op, ast.Lt):
            return a < b
        if isinstance(op, ast.LtE):
            return a <= b
        if isinstance(op, ast.Gt):
            return a > b
        if isinstance(op, ast.GtE):
            return a >= b
    except TypeError:
        return False
    return False


def evaluate(cond: str, snapshot: dict) -> bool:
    errors = validate(cond)
    if errors:
        raise RuleError("; ".join(errors))
    return bool(_Eval(snapshot).run(_parse(cond)))


# ---------------------------------------------------------------- exam cases without a browser

def case_snapshot(case: dict) -> dict:
    """Snapshot of an exam case (6.4) as the page would show it after loading the ticket."""
    return {"fields": dict(case.get("snapshot_fields") or {}), "status": []}


def simulate(skill: dict, case: dict, domain: dict, quiet: bool = True) -> dict:
    """decide() on the stored snapshot → the record state the app would commit (action + intermediate flags)."""
    decision = decide(skill, case_snapshot(case), domain, mode="sandbox", quiet=quiet)
    clicked = {a["name"] for a in decision["actions"]}
    actual = {"action": decision["outcome"]}
    for button, flag in (domain.get("intermediate_flags") or {}).items():
        actual[flag] = button in clicked
    return {"decision": decision, "actual": actual}


def score(expected: dict, actual: dict) -> bool:
    """Only keys present in expected are graded (TZ 5.5)."""
    return all(actual.get(k) == v for k, v in (expected or {}).items())


# ---------------------------------------------------------------- decide

def _clicks(actions: list | None) -> list[dict]:
    out = []
    for a in actions or []:
        if isinstance(a, dict) and a.get("name") and a.get("op", "click") == "click":
            out.append({"op": "click", "name": str(a["name"])})
    return out


def _unseen(skill: dict, snapshot: dict, domain: dict) -> list[tuple[str, str]]:
    """All categorical values on the page that never appeared in the lesson: [(label, value), …]."""
    seen = (skill.get("seen") or {}).get("categorical") or {}
    fields = (snapshot or {}).get("fields") or {}
    out = []
    for label in domain.get("categorical_fields", []):
        value = fields.get(label)
        if value is None or str(value).strip() == "" or label not in seen:
            continue
        known = {str(v).strip().lower() for v in seen[label]}
        if str(value).strip().lower() not in known:
            out.append((label, str(value)))
    return out


def _out_of_range(skill: dict, snapshot: dict, domain: dict) -> tuple[str, float, float, float] | None:
    seen = (skill.get("seen") or {}).get("numeric") or {}
    fields = (snapshot or {}).get("fields") or {}
    for label in domain.get("numeric_fields", []):
        rng = seen.get(label)
        value = parse_number(fields.get(label))
        if value is None or not rng or len(rng) != 2:
            continue
        lo, hi = parse_number(rng[0]), parse_number(rng[1])
        if lo is None or hi is None:
            continue
        if value < 0.5 * lo or value > 2 * hi:
            return label, value, lo, hi
    return None


def decide(skill: dict, snapshot: dict, domain: dict, mode: str = "sandbox", quiet: bool = False) -> dict:
    """Rules in order; every matching rule adds its intermediate actions; the terminal click comes from the
    first matching rule that has one, else default_actions. 'I don't know' only in live mode."""
    terminal_buttons = domain.get("terminal_buttons", {})
    intermediate: list[dict] = []
    terminal = terminal_rule = None
    applied: list[str] = []
    explanation: list[str] = []
    errors: list[str] = []

    for i, rule in enumerate((skill or {}).get("rules") or []):
        rid = str(rule.get("id") or f"R{i + 1}")
        try:
            matched = evaluate(rule.get("condition", ""), snapshot)
        except RuleError as e:
            errors.append(f"{rid}: {e}")
            continue
        if not matched:
            continue
        applied.append(rid)
        explanation.append(f"{rid}: {rule.get('description', '').strip()}")
        for a in _clicks(rule.get("actions")):
            if a["name"] in terminal_buttons:
                if terminal is None:
                    terminal, terminal_rule = a["name"], rid
            elif a not in intermediate:
                intermediate.append(a)

    if terminal is None:
        for a in _clicks((skill or {}).get("default_actions")):
            if a["name"] in terminal_buttons:
                if terminal is None:
                    terminal, terminal_rule = a["name"], "default"
            elif a not in intermediate:
                intermediate.append(a)
        if terminal_rule == "default":
            explanation.append(f"default: nothing special applies, so {terminal}")

    outcome = terminal_buttons.get(terminal) if terminal else None
    uncertain, reason = False, None
    if mode == "live":
        options = list(terminal_buttons)
        ask = f" What should I do: {', '.join(options[:-1])} or {options[-1]}?" if len(options) > 1 else ""
        unseen = _unseen(skill or {}, snapshot, domain)
        safe = set(domain.get("safe_outcomes") or ["rejected"])  # cautious outcomes need no question
        if unseen and outcome not in safe:
            what = " or ".join(f"{label} '{value}'" for label, value in unseen[:2])
            uncertain, reason = True, f"I've never seen {what} before.{ask}"
        elif terminal_rule == "default":
            oor = _out_of_range(skill or {}, snapshot, domain)
            if oor:
                uncertain = True
                reason = (f"{oor[0]} {oor[1]:g} is far outside what I saw in the lesson "
                          f"({oor[2]:g} to {oor[3]:g}).{ask}")
        if terminal is None and not uncertain:
            uncertain, reason = True, f"None of my rules covers this {domain.get('ticket_noun', 'case')}.{ask}"

    actions = intermediate + ([{"op": "click", "name": terminal}] if terminal else [])
    result = {"actions": actions, "terminal": terminal, "outcome": outcome, "terminal_rule": terminal_rule,
              "applied": applied, "explanation": explanation, "uncertain": uncertain, "uncertain_reason": reason}
    if errors:
        result["errors"] = errors
        log.warn("rules", "rules.condition_error", f"{len(errors)} condition(s) failed", errors=errors)
    if not quiet:
        log.info("rules", "rules.decide",
                 f"{terminal or 'no action'} via {terminal_rule or '-'}" + (f"; uncertain: {reason}" if uncertain else ""),
                 applied=applied, terminal=terminal, outcome=outcome, uncertain=uncertain,
                 uncertain_reason=reason, mode=mode, skill_version=(skill or {}).get("version"))
    return result
