"""Evaluate the repair step alone: which model setup writes a repair that is good enough?

It does not run the simulated user, so a case costs only the repair calls. For each case it opens a page, collects the
findings, asks Gemini for a repair, adds the repair to the page, and then measures:

- injected: the safety guard and the self-check accept the repair
- task:     a fixed task works with the keyboard alone (focus each control, press Enter)
- raw/left: findings after the repair, before and after the measured corrections (real captions need a person: not counted)
- axe:      axe-core rules that fail after the repair and did not fail before it
- keyboard: controls that the Tab key skips, or a focus trap
- cost:     measured tokens with the prices below

Examples:
  .venv/bin/python scripts/eval_repair.py --setups gemini-4-neon,gemini-helium --repeat 2
  .venv/bin/python scripts/eval_repair.py --setups gemini-helium+gemini-4-neon    # as in production: the second model repairs the rest
The exit code is 1 when a setup does not pass the gate. Calls to Gemini cost money: about $0.04 to $0.10 for each case.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import threading
import time
from contextvars import ContextVar
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
AXE = ROOT / "frontend" / "node_modules" / "axe-core" / "axe.min.js"
PORT = int(os.environ.get("EVAL_PORT", "18241"))

# US dollars for 1 million tokens (input, output with thinking). Check ai.google.dev/pricing before you trust a result.
PRICES = {"gemini-4-neon": (3.00, 15.00), "gemini-helium": (1.50, 7.50)}

# The limits for a setup that can go to production
GATE = {"injected": 1.0, "task": 1.0, "left": 0.5, "new_axe": 0, "keyboard": 0}

Step = tuple[str, ...]
CASES: list[dict[str, Any]] = [
    {
        "page": "checkout",
        "persona": "screen_reader",
        "goal": "Dismiss the promo popup, enter alex@example.com as the receipt email, and place the order.",
        "task": [("press", "#promo-close"), ("fill", "#checkout-email", "alex@example.com"), ("press", "#place-order-btn")],
        "expect": ("#order-confirmed", "alex@example.com"),
    },
    {
        "page": "civic-portal",
        "persona": "color_blind",
        "goal": "Pick an open January date, enter Alex Rivera and alex@example.com, and confirm booking.",
        "task": [
            ("press", '#date-grid [data-day="12"]'),
            ("fill", "#applicant-name", "Alex Rivera"),
            ("fill", "#applicant-email", "alex@example.com"),
            ("press", "#confirm-booking-btn"),
        ],
        "expect": ("#booking-confirmed", "January 2027 12"),
    },
    {
        "page": "saas-billing",
        "persona": "switch_access",
        "goal": "Dismiss cookies, open Workspace -> Billing & Plans, enable Auto-Renew, and save changes.",
        "task": [
            ("press", "#cookie-accept"),
            ("press", "#workspace-trigger"),
            ("press", "#nav-billing"),
            ("press", "#auto-renew-toggle"),
            ("press", "#save-billing-btn"),
        ],
        "expect": ("#plan-saved", "Enabled"),
    },
    {
        "page": "media-hub",
        "persona": "vestibular_motion",
        "goal": "Enter Jordan Lee and jordan@example.com, select a webinar track, and register for the webinar.",
        "task": [("fill", "#reg-name", "Jordan Lee"), ("fill", "#reg-email", "jordan@example.com"), ("press", "#register-btn")],
        "expect": ("#registration-confirmed", "Jordan Lee"),
    },
    {
        "page": "library",  # no prompt mentions this page
        "file": "backend/tests/fixtures/heldout_library.html",
        "persona": "screen_reader",
        "goal": "Close the notice, pick a free room, enter Sam Ortiz as the member name, and reserve the room.",
        "task": [("press", ".card svg"), ("press", "#rooms > :nth-child(3)"), ("fill", "#who", "Sam Ortiz"), ("press", ".go")],
        "expect": ("#done", "Room R3 is reserved for Sam Ortiz"),
    },
]

usage_log: ContextVar[list[tuple[str, int, int]] | None] = ContextVar("usage_log", default=None)


def record_usage() -> None:
    """Note the model and the tokens of each Gemini answer in the log of the current case."""
    from google.genai.models import AsyncModels

    original = AsyncModels.generate_content

    async def wrapped(self: AsyncModels, **kwargs: Any) -> Any:
        answer = await original(self, **kwargs)
        used, log = answer.usage_metadata, usage_log.get()
        if log is not None and used is not None:
            log.append((kwargs["model"], used.prompt_token_count or 0, (used.candidates_token_count or 0) + (used.thoughts_token_count or 0)))
        return answer

    AsyncModels.generate_content = wrapped  # type: ignore[method-assign]


async def axe_rules(page: Any) -> set[str]:
    await page.evaluate(AXE.read_text(encoding="utf-8") + ";0")
    return set(
        await page.evaluate(
            """async () => (await axe.run(document, { resultTypes: ["violations"], runOnly: ["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"] }))
              .violations.map((v) => v.id)"""
        )
    )


async def do_task(page: Any, steps: list[Step], expect: tuple[str, str]) -> str:
    """Do the task with the keyboard alone. The answer is "" when it works, or the first problem."""
    for action, selector, *value in steps:
        target = page.locator(selector).first
        try:
            await target.wait_for(state="visible", timeout=2000)
            if not await target.evaluate("(el) => { el.focus(); return document.activeElement === el; }"):
                return f"no focus: {selector}"
            if action == "fill":
                await page.keyboard.insert_text(value[0])
            else:
                await page.keyboard.press("Enter")
            await page.wait_for_timeout(120)
        except Exception as exc:
            return f"{type(exc).__name__}: {selector}"
    done = page.locator(expect[0]).first
    shown = await done.is_visible() and expect[1] in await done.inner_text()
    return "" if shown else f"no result in {expect[0]}"


async def run_case(driver: Any, engine: Any, case: dict[str, Any], setup: str) -> dict[str, Any]:
    from app.models import PersonaId
    from app.run_helpers import add_keyboard_trap, measured_repairs, open_findings

    row: dict[str, Any] = {"setup": setup, "page": case["page"], "persona": case["persona"], "injected": False, "error": ""}
    log: list[tuple[str, int, int]] = []
    usage_log.set(log)
    session = await driver.new_session()
    page = session._page
    url = case.get("url") or f"/demo/{case['page']}"
    try:
        await session.navigate(url)
        if "task" in case and not await page.locator(case["expect"][0]).count():
            raise RuntimeError(f"{url} did not open")
        before = await session.probe_dom()
        axe_before = await axe_rules(page)
        await add_keyboard_trap(session, before)
        picture = await session.capture_jpeg(quality=70)
        started = time.perf_counter()
        request = {"persona": PersonaId(case["persona"]), "goal": case["goal"], "probe": before, "steps": [], "failing_jpeg": picture}
        patch = await engine.synthesize_patch(**request)
        ok, notes, _ = await session.inject_patch(patch.css_patch, patch.js_patch)
        row["first_try"] = ok
        if not ok:
            patch = await engine.synthesize_patch(**request, retry_error=notes, expert=True)
            ok, notes, _ = await session.inject_patch(patch.css_patch, patch.js_patch)
        row.update(seconds=round(time.perf_counter() - started, 1), injected=ok, error="" if ok else notes[:200], before=len(before.issues))

        async def repaired(css: str, js: str) -> list[Any]:
            await session.navigate(url)
            await session.inject_patch(css, js)
            await page.wait_for_timeout(300)
            probe = await session.probe_dom()
            await add_keyboard_trap(session, probe)
            return probe

        async def measure(patch: Any) -> tuple[Any, int]:
            """Add the measured corrections to the patch, as the app does."""
            probe = await repaired(patch.css_patch, patch.js_patch)
            raw = len(open_findings(probe))
            more_css, more_js = measured_repairs(probe)
            if more_css or more_js:
                patch.css_patch, patch.js_patch = f"{patch.css_patch}\n{more_css}", f"{patch.js_patch}\n{more_js}"
                probe = await repaired(patch.css_patch, patch.js_patch)
            return probe, raw

        probe, row["raw"] = await measure(patch)
        if engine.repair_model != engine.expert_model and open_findings(probe):
            row["expert"] = len(open_findings(probe))
            rest_probe = probe.model_copy(update={"issues": open_findings(probe)})
            note = "The first patch stays active, and the page below already contains it. Return only the additional changes."
            rest = await engine.synthesize_patch(**{**request, "probe": rest_probe}, retry_error=note, expert=True)
            both = patch.followed_by(rest)
            new_probe, _ = await measure(both)
            if len(open_findings(new_probe)) < len(open_findings(probe)):
                patch, probe = both, new_probe
            row["seconds"] = round(time.perf_counter() - started, 1)
        css, js, found = patch.css_patch, patch.js_patch, open_findings(probe)
        await repaired(css, js)
        row["left"] = len(found)
        row["left_kinds"] = sorted(f"{i.kind}:{i.selector}" for i in found)
        row["new_axe"] = sorted(await axe_rules(page) - axe_before)
        audit = await session.audit_keyboard_navigation(max_tabs=60)
        row["skipped"] = [*(audit.skipped_clickable_selectors or []), *(["focus trap"] if audit.focus_trap_detected else [])]
        row["keyboard"] = len(row["skipped"])
        await repaired(css, js)
        row["task_problem"] = await do_task(page, case["task"], case["expect"]) if "task" in case else ""
        row["patch"] = {"css": css, "js": js}
    except Exception as exc:
        row["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    finally:
        await session.close()
    row["calls"] = len(log)
    row["tokens_out"] = sum(out for _, _, out in log)
    row["cost"] = round(sum((used * PRICES[model][0] + out * PRICES[model][1]) / 1e6 for model, used, out in log), 4)
    return row


def summarize(setup: str, rows: list[dict[str, Any]]) -> tuple[dict[str, Any], list[str]]:
    def mean(key: str, worst: float) -> float:
        return round(statistics.mean(row.get(key, worst) for row in rows), 2)

    result = {
        "setup": setup,
        "cases": len(rows),
        "injected": round(statistics.mean(bool(row["injected"]) for row in rows), 2),
        "first_try": round(statistics.mean(bool(row.get("first_try")) for row in rows), 2),
        "task": round(statistics.mean(row.get("task_problem") == "" for row in rows), 2),
        "raw": mean("raw", 20),
        "left": mean("left", 20),
        "new_axe": sum(len(row.get("new_axe", ["error"])) for row in rows),
        "keyboard": sum(row.get("keyboard", 1) for row in rows),
        "seconds": mean("seconds", 120),
        "cost": mean("cost", 0),
    }
    result["cost"] = round(statistics.mean(row["cost"] for row in rows), 4)
    problems = [f"{key} {result[key]} (limit {GATE[key]})" for key in ("injected", "task") if result[key] < GATE[key]]
    problems += [f"{key} {result[key]} (limit {GATE[key]})" for key in ("left", "new_axe", "keyboard") if result[key] > GATE[key]]
    return result, problems


async def evaluate(args: argparse.Namespace) -> int:
    from app.config import settings
    from app.drivers.playwright_cdp import PlaywrightCDPDriver
    from app.engines.direct_gemini import DirectGeminiEngine

    driver = PlaywrightCDPDriver()
    await driver.start()
    limit = asyncio.Semaphore(args.concurrency)
    cases = [case for case in CASES if not args.pages or case["page"] in args.pages.split(",")]
    if args.urls:  # a public page has no task, so only the findings count
        goal = "Read this page and use its links and fields."
        cases = [{"page": url.split("/")[2], "url": url, "persona": "screen_reader", "goal": goal} for url in args.urls.split(",")]
    setups = args.setups.split(",")

    async def one(setup: str, case: dict[str, Any]) -> dict[str, Any]:
        async with limit:
            first, _, second = setup.partition("+")
            engine = DirectGeminiEngine()
            engine.repair_model, engine.expert_model = first, second or first
            row = await run_case(driver, engine, case, setup)
            problem = row["error"] or row.get("task_problem") or "ok"
            print(f"{setup:28} {row['page']:13} {row.get('before')} -> {row.get('raw')} -> {row.get('left')}  {row.get('seconds')} s  ${row['cost']}  {problem}", flush=True)
            return row

    try:
        rows = await asyncio.gather(*(one(setup, case) for _ in range(args.repeat) for case in cases for setup in setups))
    finally:
        await driver.stop()
    failed = False
    results = []
    for setup in setups:
        result, problems = summarize(setup, [row for row in rows if row["setup"] == setup])
        results.append({**result, "problems": problems})
        failed |= bool(problems)
        print(json.dumps(result))
        print("  GATE:", "pass" if not problems else "FAIL: " + "; ".join(problems))
    if args.out:
        Path(args.out).write_text(json.dumps({"production": f"{settings.model_repair}+{settings.model_healer}", "results": results, "rows": rows}, indent=1), encoding="utf-8")
    return int(failed)


def serve_pages() -> None:
    """The demo pages come from the app itself. The held-out page is added only here."""
    import httpx
    import uvicorn

    import app.drivers.target_url as target_url
    from app import presets
    from app.main import app
    from app.models import DemoPreset, PersonaId

    for case in CASES:
        if "file" in case:
            presets.DEMO_PRESETS.append(
                DemoPreset(
                    id=case["page"], title=case["page"], url=f"/demo/{case['page']}", default_goal=case["goal"],
                    recommended_persona=PersonaId(case["persona"]), tagline="", demo_file=str(ROOT / case["file"]),
                )
            )
            target_url.ALLOWED_DEMO_PATHS = {*target_url.ALLOWED_DEMO_PATHS, f"/demo/{case['page']}"}
    threading.Thread(target=uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning")).run, daemon=True).start()
    for _ in range(100):
        try:
            httpx.get(f"http://127.0.0.1:{PORT}/api/health", timeout=2)
            return
        except httpx.HTTPError:
            time.sleep(0.2)
    raise RuntimeError("The local server did not start")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--setups", default="gemini-helium+gemini-4-neon", help='Model names with commas. "a+b": model b repairs what model a leaves open')
    parser.add_argument("--pages", default="", help="Page names with commas (default: all)")
    parser.add_argument("--urls", default="", help="Public pages with commas, in place of the demo pages. Only for pages that you may test")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--concurrency", type=int, default=5)
    parser.add_argument("--out", default="", help="JSON file for all rows and patches")
    args = parser.parse_args()
    os.environ["PORT"] = str(PORT)
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT / "backend"))
    record_usage()
    serve_pages()
    return asyncio.run(evaluate(args))


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    os._exit(code)  # the server thread does not stop by itself
