"""Reset demo check (TZ 16): POST /api/reset, then L1, empty journal / rules / overrides / exam / trace, idle, cache kept, <= 3 s."""
import json, time, httpx
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
B = "http://127.0.0.1:8000"; DATA = ROOT / "data"
cache = len(list((DATA / "grok_cache").glob("*.json")))
t = time.perf_counter(); r = httpx.post(f"{B}/api/reset", timeout=10); dt = time.perf_counter() - t
s = httpx.get(f"{B}/api/state").json()
log = httpx.get(f"{B}/api/log?mode=live").json()["log"] + httpx.get(f"{B}/api/log?mode=sandbox").json()["log"]
checks = {
    "level L1": s["trust"]["level"] == "Lehrling" and s["trust"]["streak"] == 0,
    "journal empty": not log,
    "rules empty": not (DATA / "skill.json").exists() and not (s.get("skill") or {}).get("rules"),
    "overrides cleared": not (DATA / "golden_overrides.json").exists(),
    "exam cleared": not (DATA / "exam_last.json").exists() and s["exam"]["passed"] == 0,
    "trace cleared": not (DATA / "trace.json").exists(),
    "conversation idle": s["conversation"] == {"mode": "idle", "question": None, "case": None},
    "no pending/proposal": s["pending"] is None and s["proposal"] is None,
    "own cases cleared": not (DATA / "custom_records.json").exists() or json.loads((DATA / "custom_records.json").read_text() or "[]") in ([], {}),
    "cache kept": len(list((DATA / "grok_cache").glob("*.json"))) == cache and cache > 0,
    "≤ 3 s": dt <= 3,
}
print(f"reset {dt*1000:.0f} ms, cache {cache} files")
for k, v in checks.items(): print(("  ✅ " if v else "  ❌ ") + k)
