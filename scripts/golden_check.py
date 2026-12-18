#!/usr/bin/env python3
"""Run the rules engine on every golden exam case, without a browser (TZ M3).

  python scripts/golden_check.py                                   # data/skill.json (what Grok learned)
  python scripts/golden_check.py golden/checks/erp_lesson_rules.json --expect 11
  python scripts/golden_check.py data/skill.json --live            # + live invoices in live mode (uncertain?)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import domain, rules  # noqa: E402
from app.store import OVERRIDES_PATH, read_json  # noqa: E402


def fmt(actual: dict, expected: dict) -> str:
    return ", ".join(f"{k}={actual.get(k)}" for k in expected) or "-"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("skill", nargs="?", default=str(ROOT / "data" / "skill.json"))
    ap.add_argument("--expect", type=int, help="exit 1 unless exactly this many cases pass")
    ap.add_argument("--overrides", action="store_true", help="apply data/golden_overrides.json (judge rules)")
    ap.add_argument("--live", action="store_true", help="also decide live invoices in live mode")
    args = ap.parse_args()

    path = Path(args.skill)
    if not path.exists():
        sys.stderr.write(f"skill not found: {path}\n")
        return 2
    skill = json.loads(path.read_text(encoding="utf-8"))
    dom = domain.get()
    overrides = (read_json(OVERRIDES_PATH) or {}) if args.overrides else {}

    print(f"skill: {path}  (v{skill.get('version')}, {len(skill.get('rules', []))} rules)")
    for r in skill.get("rules", []):
        print(f"  {r.get('id'):>4}  {r.get('condition')}  →  {[a.get('name') for a in r.get('actions', [])]}")
    print(f"  dflt  {[a.get('name') for a in skill.get('default_actions', [])]}")
    print()
    print(f"{'case':<5} {'invoice':<8} {'expected':<34} {'actual':<34} {'ok':<3} rules")
    passed, failed = 0, []
    for case in domain.golden_cases():
        expected = overrides.get(case["id"], case["expected"])
        sim = rules.simulate(skill, case, dom)
        ok = rules.score(expected, sim["actual"])
        passed += ok
        if not ok:
            failed.append(case["id"])
        d = sim["decision"]
        mark = "✓" if ok else "✗"
        exp = ", ".join(f"{k}={v}" for k, v in expected.items())
        print(f"{case['id']:<5} {case['inputs'][dom['ticket_field']]:<8} {exp:<34} {fmt(sim['actual'], expected):<34} "
              f"{mark:<3} {','.join(d['applied']) or '-'} → {d['terminal_rule']}"
              + (f"  ERR {d['errors']}" if d.get("errors") else ""))
    total = len(domain.golden_cases())
    print(f"\n{passed}/{total}" + (f"  failed: {', '.join(failed)}" if failed else ""))

    if args.live:
        print("\nlive (mode=live):")
        for item in domain.live_items():
            record = domain.get_record(item["ticket"]) or {}
            snap = {"fields": {**record, **item["inputs"]}, "status": []}
            d = rules.decide(skill, snap, dom, mode="live", quiet=True)
            what = f"UNCERTAIN: {d['uncertain_reason']}" if d["uncertain"] else f"{d['outcome']} via {d['terminal_rule']}"
            print(f"  {item['ticket']}  {item['inputs']}  →  {what}")

    if args.expect is not None and passed != args.expect:
        sys.stderr.write(f"expected {args.expect} passing, got {passed}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
