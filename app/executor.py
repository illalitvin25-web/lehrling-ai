"""Playwright hands for FinanzDesk. One visible Chromium window, one run at a time."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

try:
    from app.logs import log
except ImportError:
    from app.grok import log


class ExecutorBusy(Exception):
    """Another run holds the agent window. HTTP layer maps this to 409."""


class MissingDevA(Exception):
    """A Dev A module or domain file this run needs is not in the tree yet."""


_busy = False
_pw = None
_browser = None
_context = None
_page = None
_pending: dict | None = None


def window_status() -> str:
    if _page is None:
        return "closed"
    try:
        return "closed" if _page.is_closed() else "open"
    except Exception:
        return "closed"


def current_pending() -> dict | None:
    return _pending


def _window() -> tuple[int, int, int, int]:
    raw = os.getenv("AGENT_WINDOW", "960,0,960,1040")
    try:
        x, y, w, h = [int(part) for part in raw.split(",")]
        return x, y, w, h
    except ValueError:
        return 960, 0, 960, 1040


def _base() -> str:
    return os.getenv("APP_BASE", "http://127.0.0.1:8000").rstrip("/")


def _load_domain() -> dict:
    name = os.getenv("DOMAIN", "erp").strip() or "erp"
    try:
        import app.domain as domain_mod
    except ImportError:
        domain_mod = None
    if domain_mod is not None:
        for attr in ("get_domain", "get", "load", "current"):
            fn = getattr(domain_mod, attr, None)
            if callable(fn):
                value = fn()
                if isinstance(value, dict) and value.get("app_path"):
                    return value
        for attr in ("DOMAIN", "domain"):
            value = getattr(domain_mod, attr, None)
            if isinstance(value, dict) and value.get("app_path"):
                return value
    path = ROOT / "domains" / f"{name}.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    raise MissingDevA(f"domains/{name}.json and app.domain are missing")


def _ticket_noun(domain: dict | None = None) -> str:
    """First word of the domain's ticket field. Invoice no → invoice, Request no → request."""
    if domain is None:
        try:
            domain = _load_domain()
        except MissingDevA:
            return "ticket"
    field = str((domain or {}).get("ticket_field") or "ticket").strip()
    word = field.split()[0].lower() if field else "ticket"
    return word or "ticket"


async def _maybe(module: str, name: str, *args, **kwargs):
    try:
        mod = __import__(module, fromlist=[name])
    except ImportError as exc:
        raise MissingDevA(f"{module} is missing") from exc
    fn = getattr(mod, name, None)
    if not callable(fn):
        raise MissingDevA(f"{module}.{name} is missing")
    result = fn(*args, **kwargs)
    if inspect.isawaitable(result):
        return await result
    return result


async def _skill() -> dict:
    for module, name in (("app.store", "get_skill"), ("app.learner", "get_skill")):
        try:
            value = await _maybe(module, name)
        except MissingDevA:
            continue
        if isinstance(value, dict):
            return value
    path = ROOT / "data" / "skill.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    raise MissingDevA("skill is not available (store.get_skill or data/skill.json)")


async def _level() -> str:
    try:
        state = await _maybe("app.store", "get_state")
    except MissingDevA:
        return "Lehrling"
    if isinstance(state, dict):
        trust = state.get("trust") or {}
        if isinstance(trust, dict) and trust.get("level"):
            return str(trust["level"])
    return "Lehrling"


async def _emit(kind: str, text: str, speak: bool = False, **extra) -> None:
    try:
        from app.events import emit
    except ImportError:
        log.warn("executor", "emit.missing", "events.emit missing", kind=kind, text=text)
        return
    result = emit(kind, text, speak=speak, **extra)
    if inspect.isawaitable(result):
        await result


def _set_run(run_id: str) -> None:
    try:
        import app.logs as logs_mod
    except ImportError:
        return
    for name in ("set_run_id", "set_context"):
        fn = getattr(logs_mod, name, None)
        if callable(fn):
            try:
                fn(run_id)
            except TypeError:
                try:
                    fn(run_id=run_id)
                except TypeError:
                    pass
            return


async def start() -> None:
    """Launch one persistent visible Chromium window from AGENT_WINDOW."""
    global _pw, _browser, _context, _page
    if _browser is not None:
        try:
            connected = _browser.is_connected()
        except Exception:
            connected = False
        if connected:
            if _page is None or _page.is_closed():
                _page = await _context.new_page()
                log.info("executor", "executor.window.reopen", "page reopened")
            return
    from playwright.async_api import async_playwright

    x, y, width, height = _window()
    _pw = await async_playwright().start()
    _browser = await _pw.chromium.launch(
        headless=False,
        args=[f"--window-position={x},{y}", f"--window-size={width},{height}"],
    )
    _context = await _browser.new_context(viewport={"width": width, "height": height})
    _page = await _context.new_page()
    log.info(
        "executor",
        "executor.window.open",
        "chromium open",
        position=f"{x},{y}",
        size=f"{width}x{height}",
    )


async def shutdown() -> None:
    global _pw, _browser, _context, _page, _pending
    browser, playwright = _browser, _pw
    _browser = _context = _page = _pw = None
    _pending = None
    try:
        if browser is not None:
            await browser.close()
        if playwright is not None:
            await playwright.stop()
    finally:
        log.info("executor", "executor.window.close", "chromium closed")


async def _screenshot(run_id: str, step: str) -> str | None:
    if _page is None:
        return None
    folder = ROOT / "data" / "logs" / "screens"
    folder.mkdir(parents=True, exist_ok=True)
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in step)[:40]
    path = folder / f"{run_id}_{safe}.png"
    try:
        await _page.screenshot(path=str(path))
    except Exception as exc:
        log.warn("executor", "executor.screenshot.error", str(exc), run_id=run_id, step=step)
        return None
    return str(path)


async def _snapshot() -> dict:
    if _page is None:
        return {"fields": {}, "status": []}
    value = await _page.evaluate(
        "() => window.__lehrlingSnapshot ? window.__lehrlingSnapshot() : {fields: {}, status: []}"
    )
    if not isinstance(value, dict):
        return {"fields": {}, "status": []}
    value.setdefault("fields", {})
    value.setdefault("status", [])
    return value


async def _wait_busy(run_id: str) -> None:
    started = time.perf_counter()
    await _page.wait_for_function("() => document.body.dataset.busy !== '1'", timeout=15000)
    log.info(
        "executor",
        "executor.wait",
        "busy cleared",
        run_id=run_id,
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    await _emit("wait", "Page is ready", run_id=run_id)


def _button_for(domain: dict, terminal) -> str:
    buttons = domain.get("terminal_buttons") or {}
    if terminal in buttons:
        return str(terminal)
    inverse = {action: name for name, action in buttons.items()}
    if terminal in inverse:
        return str(inverse[terminal])
    return str(terminal or "")


def _action_for(domain: dict, terminal, button: str) -> str:
    buttons = domain.get("terminal_buttons") or {}
    if button in buttons:
        return str(buttons[button])
    if terminal in buttons.values():
        return str(terminal)
    return str(terminal or "")


def _policy_view(result) -> dict:
    if result is None or result is True:
        return {"allow": True, "needs_confirm": False, "redirect": None, "reason": ""}
    if result is False:
        return {"allow": False, "needs_confirm": False, "redirect": None, "reason": "blocked by policy"}
    if not isinstance(result, dict):
        return {"allow": True, "needs_confirm": False, "redirect": None, "reason": ""}
    allow = result.get("allow", result.get("ok", True))
    redirect = result.get("redirect") or result.get("instead") or result.get("button")
    reason = result.get("reason") or result.get("say") or ""
    return {
        "allow": bool(allow),
        "needs_confirm": bool(result.get("needs_confirm") or result.get("confirm")),
        "redirect": redirect,
        "reason": str(reason),
    }


async def _fill_field(label: str, value, run_id: str, step_ms: int) -> None:
    started = time.perf_counter()
    loc = _page.get_by_label(label, exact=True)
    tag = await loc.evaluate("el => el.tagName.toLowerCase()")
    text = "" if value is None else str(value)
    event = "executor.fill"
    if tag == "select":
        event = "executor.select"
        try:
            await loc.select_option(label=text)
        except Exception:
            await loc.select_option(value=text)
        await loc.dispatch_event("change")
    else:
        await loc.fill(text)
        await loc.dispatch_event("change")
    await _wait_busy(run_id)
    if step_ms:
        await asyncio.sleep(step_ms / 1000)
    duration_ms = round((time.perf_counter() - started) * 1000)
    log.info("executor", event, f"{label}={text}", run_id=run_id, duration_ms=duration_ms, label=label)
    await _emit("fill", f"{label} = {text}", run_id=run_id)


async def _click_button(name: str, run_id: str, step_ms: int, expect_commit: bool) -> dict | None:
    started = time.perf_counter()
    button = _page.get_by_role("button", name=name, exact=True)
    body = None
    if expect_commit:
        async with _page.expect_response(
            lambda response: "/commit" in response.url and response.request.method == "POST",
            timeout=15000,
        ) as info:
            await button.click()
        response = await info.value
        try:
            body = await response.json()
        except Exception:
            body = {"status": response.status}
    else:
        await button.click()
    await _wait_busy(run_id)
    if step_ms:
        await asyncio.sleep(step_ms / 1000)
    log.info(
        "executor",
        "executor.click",
        name,
        run_id=run_id,
        duration_ms=round((time.perf_counter() - started) * 1000),
        button=name,
    )
    await _emit("click", name, run_id=run_id)
    return body


async def _fail(run_id: str, step: str, exc: Exception, snapshot: dict | None) -> None:
    shot = await _screenshot(run_id, step)
    url = None
    try:
        url = _page.url if _page is not None else None
    except Exception:
        url = None
    log.error(
        "executor",
        "executor.step.error",
        str(exc),
        exc=exc,
        run_id=run_id,
        step=step,
        url=url,
        screenshot=shot,
        snapshot=snapshot or {},
    )
    await _emit("error", f"Executor stopped during {step}", run_id=run_id)


async def run(inputs: dict, mode: str, step_ms: int, stop_before_terminal: bool) -> dict:
    """Fill the app, decide, and click. Raises ExecutorBusy when the window is taken."""
    global _busy, _pending
    if _busy:
        raise ExecutorBusy("Agent is busy with another run")
    _busy = True
    run_id = uuid.uuid4().hex[:8]
    _set_run(run_id)
    step = "start"
    snapshot: dict = {"fields": {}, "status": []}
    try:
        await start()
        domain = _load_domain()
        skill = await _skill()
        app_path = domain.get("app_path") or "/finanzdesk"
        url = f"{_base()}{app_path}?actor=agent&mode={mode}"
        step = "open"
        started = time.perf_counter()
        await _page.goto(url, wait_until="domcontentloaded")
        log.info(
            "executor",
            "executor.open",
            url,
            run_id=run_id,
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
        await _emit("open", f"Opened {app_path}", run_id=run_id)
        if step_ms:
            await asyncio.sleep(step_ms / 1000)

        ordered = list((inputs or {}).items())
        for label, value in ordered:
            step = f"fill-{label}"
            await _fill_field(str(label), value, run_id, step_ms)

        step = "snapshot"
        started = time.perf_counter()
        snapshot = await _snapshot()
        log.info(
            "executor",
            "executor.snapshot",
            "snapshot",
            run_id=run_id,
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
        await _emit("read", f"Read the {_ticket_noun(domain)}", run_id=run_id)

        step = "decide"
        decision = await _maybe("app.rules", "decide", skill, snapshot, domain, mode)
        if not isinstance(decision, dict):
            raise MissingDevA("rules.decide did not return an object")
        applied = decision.get("applied") or []
        explanation = decision.get("explanation") or []
        await _emit(
            "decision",
            "; ".join(str(line) for line in explanation) or "Decided",
            run_id=run_id,
        )
        if decision.get("uncertain"):
            question = str(decision.get("uncertain_reason") or "I have not seen this before. What should I do?")
            await _emit("ask", question, speak=True, run_id=run_id)
            return {
                "run_id": run_id,
                "status": "uncertain",
                "question": question,
                "uncertain": True,
                "applied": applied,
                "explanation": explanation,
                "snapshot": snapshot,
            }

        intermediate = set(domain.get("intermediate_buttons") or [])
        for action in decision.get("actions") or []:
            if not isinstance(action, dict) or action.get("op") != "click":
                continue
            name = str(action.get("name") or "")
            if name not in intermediate:
                continue
            step = f"click-{name}"
            await _click_button(name, run_id, step_ms, expect_commit=False)
            snapshot = await _snapshot()

        terminal = decision.get("terminal")
        button = _button_for(domain, terminal)
        action_code = _action_for(domain, terminal, button)
        level = await _level()
        step = "policy"
        try:
            policy_raw = await _maybe("app.policy", "check", level, terminal, snapshot)
        except MissingDevA:
            policy_raw = await _maybe("app.policy", "check", level, action_code, snapshot)
        policy = _policy_view(policy_raw)
        if not policy["allow"]:
            reason = policy["reason"] or "Policy blocked this action"
            redirect = policy["redirect"]
            redirect_button = _button_for(domain, redirect) if redirect else ""
            await _emit("policy", reason, speak=True, run_id=run_id)
            if redirect_button:
                step = f"click-{redirect_button}"
                body = await _click_button(redirect_button, run_id, step_ms, expect_commit=True)
                action_code = _action_for(domain, redirect, redirect_button)
                await _emit("result", action_code or redirect_button, run_id=run_id)
                _pending = None
                return {
                    "run_id": run_id,
                    "status": "done",
                    "terminal": redirect_button,
                    "action": action_code,
                    "applied": applied,
                    "explanation": explanation,
                    "snapshot": snapshot,
                    "commit": body,
                    "reason": reason,
                }
            return {
                "run_id": run_id,
                "status": "blocked",
                "reason": reason,
                "terminal": button,
                "action": action_code,
                "applied": applied,
                "explanation": explanation,
                "snapshot": snapshot,
            }

        if policy["needs_confirm"] or stop_before_terminal:
            because = explanation[0] if explanation else (applied[0] if applied else "")
            _pending = {
                "run_id": run_id,
                "button": button,
                "action": action_code,
                "terminal": terminal,
                "applied": applied,
                "explanation": explanation,
                "mode": mode,
            }
            try:
                await _maybe(
                    "app.store",
                    "set_pending",
                    {
                        "run_id": run_id,
                        "action": button,
                        "because": applied,
                        "ticket": (inputs or {}).get(str(domain.get("ticket_field") or "Invoice no")),
                    },
                )
            except MissingDevA:
                pass
            await _emit("wait", f"Waiting to {button}", run_id=run_id)  # tools.run_ticket voices the "I will …" line
            say = f"I will {button}."
            if because:
                say = f"I will {button}, because {because}."
            say += " Should I go ahead?"
            return {
                "run_id": run_id,
                "status": "pending_confirm",
                "terminal": button,
                "action": action_code,
                "applied": applied,
                "explanation": explanation,
                "snapshot": snapshot,
                "say": say,
            }

        step = f"click-{button}"
        body = await _click_button(button, run_id, step_ms, expect_commit=True)
        await _emit("result", action_code or button, run_id=run_id)
        _pending = None
        return {
            "run_id": run_id,
            "status": "done",
            "terminal": button,
            "action": action_code,
            "applied": applied,
            "explanation": explanation,
            "snapshot": snapshot,
            "commit": body,
        }
    except ExecutorBusy:
        raise
    except Exception as exc:
        await _fail(run_id, step, exc, snapshot)
        raise
    finally:
        _busy = False


async def confirm(run_id: str, approve: bool) -> dict:
    """Geselle: click the terminal button we stopped in front of, or leave it."""
    global _busy, _pending
    if _busy:
        raise ExecutorBusy("Agent is busy with another run")
    if not _pending or _pending.get("run_id") != run_id:
        raise MissingDevA(f"no pending run {run_id}")
    _busy = True
    _set_run(run_id)
    step = "confirm"
    try:
        pending = _pending
        button = pending.get("button") or ""
        if not approve:
            _pending = None
            try:
                await _maybe("app.store", "set_pending", None)
            except MissingDevA:
                pass
            await _emit("result", "Not confirmed", run_id=run_id)
            return {"run_id": run_id, "status": "declined", "action": None, "terminal": button}
        await start()
        step_ms = int(os.getenv("LIVE_STEP_MS", "600") or "600")
        step = f"click-{button}"
        body = await _click_button(str(button), run_id, step_ms, expect_commit=True)
        action = pending.get("action")
        await _emit("result", str(action or button), run_id=run_id)
        _pending = None
        try:
            await _maybe("app.store", "set_pending", None)
        except MissingDevA:
            pass
        return {
            "run_id": run_id,
            "status": "done",
            "action": action,
            "terminal": button,
            "commit": body,
            "applied": pending.get("applied") or [],
        }
    except Exception as exc:
        await _fail(run_id, step, exc, None)
        raise
    finally:
        _busy = False
