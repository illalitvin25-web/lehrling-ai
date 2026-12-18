# Engine checks (not seen by the agent)

Hand-written "master" skills used only by `scripts/golden_check.py` to test the rules engine
before/without Grok (TZ 5.5, M3). The agent never reads these files: its rules come only from
`data/skill.json`, written by Grok from the lesson.

- `erp_lesson_rules.json` — rules expected from the lesson in TZ 5.4 + the answer about exactly 5000 → 11/12 (C9 fails).
- `erp_lesson_rules_fixed.json` — the same + "New account from invoice → Reject" first → 12/12.
