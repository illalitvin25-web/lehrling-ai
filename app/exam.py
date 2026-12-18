"""Exam (TZ M8): every golden case through the real executor in the sandbox; recheck after teach / judge rule.

The golden set is used here only to grade; the agent decides with skill.json + rules.decide (TZ 0.7).
"""
from __future__ import annotations

import asyncio
import time

from app import db, domain, events, rules, store, trust
from app.config import settings
from app.logs import log, new_id, run_context

_lock = asyncio.Lock()
_idle = asyncio.Event()
_idle.set()
done = _idle  # tools.py (Dev B) waits on exam.done
_task: asyncio.Task | None = None
_current: dict = {}

WORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"]


def _word(n: int) -> str:
    return WORDS[n] if 0 <= n < len(WORDS) else str(n)


def is_running() -> bool:
    return not _idle.is_set()


async def wait_done(timeout: float = 30) -> bool:
    """run_ticket waits for the exam instead of getting 409."""
    if not is_running():
        return True
    events.emit("wait", "Finishing the exam first.", speak=True, component="exam")
    try:
        await asyncio.wait_for(_idle.wait(), timeout=timeout)
        return True
    except asyncio.TimeoutError:
        log.warn("exam", "exam.wait_timeout", f"exam still running after {timeout}s")
        return False


def last() -> dict | None:
    return store.read_json(store.EXAM_PATH)


def overrides() -> dict:
    return store.read_json(store.OVERRIDES_PATH) or {}


def _executor():
    try:
        from app import executor
    except ImportError as e:
        raise RuntimeError("app/executor.py is not available yet (Dev B)") from e
    return executor


def _actual_from_record(record: dict | None, dom: dict) -> dict:
    record = record or {}
    actual = {"action": record.get("action")}
    for flag in (dom.get("intermediate_flags") or {}).values():
        actual[flag] = bool(record.get(flag))
    return actual


def _tile(res: dict) -> str:
    button = domain.button_for(res["actual"].get("action")) or res["actual"].get("action") or "nothing"
    rule = res.get("terminal_rule") or "-"
    rule = "otherwise" if rule == "default" else rule
    if res["pass"]:
        text = f"{res['id']} ✓ {button} · {rule}"
    else:
        expected = domain.button_for(res["expected"].get("action")) or res["expected"]
        text = f"{res['id']} ✗ {button} · {rule} (expected {expected})"
    if res.get("rechecked"):
        text += " · re-checked"
    return text


async def _run_live(case: dict, expected: dict, step_ms: int, run_id: str) -> dict:
    """One case in the agent window, sandbox mode."""
    from app import policy

    dom = domain.get()
    started = time.perf_counter()
    token = policy.mode_var.set("sandbox")
    try:
        r = await _executor().run(case["inputs"], "sandbox", step_ms, False)
    except Exception as e:
        log.error("exam", "exam.case_error", f"{case['id']}: executor failed: {e}", exc=e, case=case["id"])
        r = {"status": "error", "say": str(e)}
    finally:
        policy.mode_var.reset(token)
    record = r.get("record") or (r.get("commit") or {}).get("state")
    actual = _actual_from_record(record, dom)
    decision = r.get("decision")
    if not decision and r.get("snapshot"):  # for the tile and the coach: same engine, same snapshot
        decision = rules.decide(store.load_skill() or {}, r["snapshot"], dom, mode="sandbox", quiet=True)
    decision = decision or {}
    return {
        "id": case["id"], "pass": rules.score(expected, actual), "expected": expected, "actual": actual,
        "did": r.get("did") or decision.get("actions", []), "applied": r.get("applied") or decision.get("applied", []), "terminal_rule": decision.get("terminal_rule"),
        "explanation": decision.get("explanation", []), "snapshot": r.get("snapshot") or {"fields": {}, "status": []},
        "status": r.get("status"), "rechecked": False, "why": case.get("why"),
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }


def _run_engine(case: dict, expected: dict, skill: dict) -> dict:
    """Same rules.decide, on the stored snapshot, no browser (recheck of unchanged cases)."""
    sim = rules.simulate(skill, case, domain.get())
    d = sim["decision"]
    return {
        "id": case["id"], "pass": rules.score(expected, sim["actual"]), "expected": expected, "actual": sim["actual"],
        "did": d["actions"], "applied": d["applied"], "terminal_rule": d["terminal_rule"],
        "explanation": d["explanation"], "snapshot": rules.case_snapshot(case), "status": "rechecked",
        "rechecked": True, "why": case.get("why"),
    }


def _summary(results: list[dict], kind: str) -> str:
    total, passed = len(results), sum(r["pass"] for r in results)
    head = f"{_word(passed)} out of {_word(total).lower()}."
    if kind == "recheck":
        live = sum(not r["rechecked"] for r in results)
        head += f" {live} run live, {total - live} re-checked."
    failed = [r for r in results if not r["pass"]]
    if not failed:
        return head + (" All exam cases passed." if kind == "full" else "")
    f = failed[0]
    did = domain.button_for(f["actual"].get("action")) or "nothing"
    exp = domain.button_for(f["expected"].get("action")) or f["expected"].get("action")
    more = f" and {len(failed) - 1} more" if len(failed) > 1 else ""
    return head + f" I failed {f['id']}{more}: I clicked {did}, the master expects {exp} — {f.get('why') or 'see the case'}."


def _finish(run_id: str, kind: str, results: list[dict], started: float) -> dict:
    for r in results:  # the coach shows buttons, not outcome codes
        r["expected_button"] = domain.button_for(r["expected"].get("action")) or r["expected"].get("action")
        r["actual_button"] = domain.button_for(r["actual"].get("action")) or r["actual"].get("action") or "nothing"
    passed = sum(r["pass"] for r in results)
    failed = [r["id"] for r in results if not r["pass"]]
    summary = _summary(results, kind)
    result = {
        "run_id": run_id, "kind": kind, "running": False, "started": started, "finished": time.time(),
        "passed": passed, "total": len(results), "failed": failed,
        "live_runs": sum(not r["rechecked"] for r in results), "rechecked": sum(r["rechecked"] for r in results),
        "skill_version": (store.load_skill() or {}).get("version"), "summary": summary, "cases": results,
    }
    store.write_json(store.EXAM_PATH, result)
    log.info("exam", f"exam.{kind}.done", f"{passed}/{len(results)} failed={failed}", run_id=run_id,
             passed=passed, total=len(results), failed=failed, live_runs=result["live_runs"],
             duration_ms=int((time.time() - started) * 1000))
    events.emit("exam", summary, speak=True, run_id=run_id, passed=passed, total=len(results), failed=failed,
                final=True, component="exam")
    trust.on_exam(passed, len(results))
    if failed:
        f = next(r for r in results if not r["pass"])
        store.set_mode("teaching", case=f["id"],
                       question=f"Why is {f['id']} {f['expected_button']}, not {f['actual_button']}?")
    elif store.get_mode() == "teaching":
        store.set_mode("idle")
    return result


async def run(run_id: str | None = None) -> dict:
    """Full exam in the browser (only the first one in the demo): 15–25 s."""
    run_id = run_id or new_id("e")
    async with _lock:
        _idle.clear()
        started = time.time()
        try:
            with run_context(run_id=run_id):
                skill = store.load_skill()
                if not skill:
                    say = "I need a lesson before I can take the exam."
                    log.warn("exam", "exam.no_skill", say)
                    events.emit("exam", say, speak=True, component="exam")
                    return {"ok": False, "say": say}
                _executor()  # fail early with a clear message
                cases = domain.golden_cases()
                ovr = overrides()
                db.reset("sandbox")
                log.info("exam", "exam.full.start", f"exam started: {len(cases)} cases, skill v{skill.get('version')}",
                         skill_version=skill.get("version"))
                events.emit("exam", f"Exam started: {len(cases)} {domain.noun(True)} in the sandbox.", component="exam",
                            total=len(cases))
                results = []
                for i, case in enumerate(cases):
                    with run_context(case=case["id"]):
                        step = settings.EXAM_FIRST_STEP_MS if i == 0 else settings.EXAM_STEP_MS
                        res = await _run_live(case, ovr.get(case["id"], case["expected"]), step, run_id)
                        results.append(res)
                        log.info("exam", "exam.case", f"{case['id']} {'✓' if res['pass'] else '✗'} {res['actual']}",
                                 expected=res["expected"], actual=res["actual"], applied=res["applied"])
                        events.emit("exam", _tile(res), speak=(i == 0), case=case["id"], run_id=run_id,
                                    rechecked=False, component="exam", **{"pass": res["pass"]})
                return {"ok": True, **_finish(run_id, "full", results, started)}
        except Exception as e:
            log.error("exam", "exam.failed", f"exam failed: {e}", exc=e, run_id=run_id)
            events.emit("error", f"The exam stopped: {e}", speak=True, component="exam")
            return {"ok": False, "say": f"The exam stopped: {e}"}
        finally:
            _idle.set()


async def recheck(cases: list[str]) -> dict:
    """Listed cases + previously failed ones run live in the agent window; the rest via rules.decide on snapshots."""
    run_id = new_id("e")
    async with _lock:
        _idle.clear()
        started = time.time()
        try:
            with run_context(run_id=run_id):
                skill = store.load_skill()
                if not skill:
                    return {"ok": False, "say": "I have no rules to recheck."}
                prev = last() or {}
                live_ids = set(cases or []) | set(prev.get("failed", []))
                ovr = overrides()
                log.info("exam", "exam.recheck.start", f"recheck: live {sorted(live_ids)}", live=sorted(live_ids),
                         skill_version=skill.get("version"))
                results = []
                for case in domain.golden_cases():
                    expected = ovr.get(case["id"], case["expected"])
                    with run_context(case=case["id"]):
                        if case["id"] in live_ids:
                            res = await _run_live(case, expected, settings.EXAM_FIRST_STEP_MS, run_id)
                        else:
                            res = _run_engine(case, expected, skill)
                        results.append(res)
                        log.info("exam", "exam.case", f"{case['id']} {'✓' if res['pass'] else '✗'} "
                                 f"{'re-checked' if res['rechecked'] else 'live'} {res['actual']}",
                                 expected=expected, actual=res["actual"], applied=res["applied"],
                                 rechecked=res["rechecked"])
                        events.emit("exam", _tile(res), case=case["id"], run_id=run_id,
                                    rechecked=res["rechecked"], component="exam", **{"pass": res["pass"]})
                return {"ok": True, **_finish(run_id, "recheck", results, started)}
        except Exception as e:
            log.error("exam", "exam.recheck_failed", f"recheck failed: {e}", exc=e, run_id=run_id)
            events.emit("error", f"The recheck stopped: {e}", speak=True, component="exam")
            return {"ok": False, "say": f"The recheck stopped: {e}"}
        finally:
            _idle.set()


def _spawn(coro, name: str) -> None:
    global _task
    _idle.clear()  # visible as running right away, before the task gets the lock

    async def wrapper():
        try:
            await coro
        finally:
            if not _lock.locked():
                _idle.set()

    _task = asyncio.create_task(wrapper(), name=name)


def start() -> dict:
    """start_exam: full exam in the background, returns at once; the result is spoken by the final exam event."""
    if is_running():
        return {"ok": False, "say": "The exam is already running."}
    if not store.load_skill():
        return {"ok": False, "say": "I need a lesson before I can take the exam."}
    run_id = new_id("e")
    _spawn(run(run_id), f"exam-{run_id}")
    n = len(domain.golden_cases())
    return {"ok": True, "say": f"Starting the exam: {_word(n).lower()} {domain.noun(True)} in the sandbox.", "run_id": run_id}


def start_recheck(cases: list[str]) -> dict:
    """Background recheck after teach / confirm_rule(true)."""
    _spawn(recheck(cases), f"recheck-{'-'.join(cases)}")
    return {"ok": True, "say": "Let me re-check the exam."}
