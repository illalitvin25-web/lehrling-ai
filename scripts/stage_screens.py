"""Walk the stage scenario through the coach buttons and PraxisDesk, screenshot key steps into docs/screens/.

Real server, real Grok (cache), real executor. Usage: python scripts/stage_screens.py (server on :8000, DOMAIN=med).
"""
import asyncio, json, time
from pathlib import Path
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screens"
B = "http://127.0.0.1:8000"
P = json.loads((ROOT / "golden" / "med_phrases.json").read_text())
T0 = time.perf_counter()
notes: list[str] = []


def note(msg: str) -> None:
    line = f"{time.perf_counter() - T0:6.1f}s  {msg}"
    notes.append(line)
    print(line, flush=True)


async def shot(page, name: str, sel: str | None = None) -> None:
    path = OUT / f"{name}.png"
    if sel:
        await page.locator(sel).first.scroll_into_view_if_needed()
        await page.locator(sel).first.screenshot(path=str(path))
    else:
        await page.screenshot(path=str(path))
    note(f"screen {path.name}")


def section(inner: str) -> str:
    return f"xpath=//*[@id='{inner}']/ancestor::section[1]"


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
        coach = await ctx.new_page()
        desk = await ctx.new_page()
        await coach.goto(f"{B}/coach")
        await coach.click("details.menu summary")
        await coach.click("[data-tool-reset='demo']")
        await coach.wait_for_timeout(800)
        await shot(coach, "01_reset")

        await coach.click("[data-tool='start_lesson']")
        await desk.goto(f"{B}/praxisdesk")
        await desk.wait_for_selector("button.chip")
        lesson = [("5001", ["approve-refill"]), ("5002", ["book-appointment"]), ("5003", ["check-interactions", "approve-refill"])]
        chips = desk.locator("button.chip")
        for i, (no, buttons) in enumerate(lesson):
            await desk.fill("#request-no", no)
            await desk.press("#request-no", "Tab")
            await desk.wait_for_timeout(900)
            await chips.nth(i).click()
            for b in buttons:
                await desk.click(f"#{b}")
                await desk.wait_for_timeout(700)
        await shot(desk, "02_praxisdesk_lesson")

        # Hold the learn response 2 s so the Thinking animation is visible on a warm cache.
        async def slow(route):
            await asyncio.sleep(2)
            await route.continue_()
        await coach.route("**/api/tools/stop_and_learn", slow)
        await coach.bring_to_front()
        await coach.click("[data-tool='stop_and_learn']")
        await coach.wait_for_timeout(600)
        note(f"thinking visible: {await coach.locator('#thinking').is_visible()}")
        await shot(coach, "03_thinking", section("thinking"))
        await coach.wait_for_selector("#answer-form:not([hidden])", timeout=60000)
        note("question: " + (await coach.locator("#question-list").inner_text()).strip())
        await shot(coach, "04_rules_and_question", section("rules"))

        await coach.fill("#answer-text", P["answer"])
        await coach.click("#answer-form button[type=submit]")
        await coach.wait_for_selector("#answer-form", state="hidden", timeout=60000)

        await coach.wait_for_selector("#live-tickets button")
        note("live tickets: " + " | ".join(await coach.locator("#live-tickets button").all_inner_texts()))
        await coach.locator("#live-tickets button", has_text="7004").click()
        await coach.wait_for_timeout(1200)
        await shot(coach, "05_live_locked", section("live-tickets"))

        await coach.click("[data-tool='start_exam']")
        await coach.wait_for_function("document.getElementById('exam-score').textContent.startsWith('11/12')", timeout=90000)
        await coach.wait_for_selector("#exam-teach:not([hidden])", timeout=10000)
        note("exam: " + await coach.locator("#exam-score").inner_text())
        await shot(coach, "06_exam_11_of_12", section("exam-score"))

        await coach.fill("#exam-teach-text", P["explanation"])
        await coach.click("#exam-teach-send")
        await coach.wait_for_function("document.getElementById('exam-score').textContent.startsWith('12/12')", timeout=90000)
        await coach.wait_for_timeout(1000)
        note("exam: " + await coach.locator("#exam-score").inner_text())
        await shot(coach, "07_exam_12_geselle")

        await coach.fill("#rule-text", "Patients over 75 always go to the doctor")
        await coach.click("#send-rule")
        await coach.wait_for_selector("#proposal:not([hidden])", timeout=60000)
        note("proposal: " + (await coach.locator("#proposal").inner_text()).replace("\n", " | "))
        await shot(coach, "08_judge_rule_card", "#proposal")
        await coach.click("#accept-rule")
        await coach.wait_for_timeout(4000)

        await coach.locator("#live-tickets button", has_text="7003").click()
        await coach.wait_for_selector("#decision:not([hidden])", timeout=60000)
        note("decision: " + await coach.locator("#decision-text").inner_text())
        await shot(coach, "09_7003_send_to_doctor", section("live-tickets"))
        await coach.click("#approve-decision")
        await coach.wait_for_timeout(2000)
        await shot(coach, "10_after_7003", None)
        await browser.close()
    (OUT / "notes.txt").write_text("\n".join(notes) + "\n")


asyncio.run(main())
