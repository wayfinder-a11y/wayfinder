#!/usr/bin/env python3
"""Automated Playwright + offline axe-core accessibility & layout regression audit across all routes/themes/viewports."""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.async_api import Dialog, Page, Route, WebSocketRoute, async_playwright

ROOT = Path(__file__).resolve().parents[1]
AXE_JS = ROOT / "frontend" / "node_modules" / "axe-core" / "axe.min.js"

_parser = argparse.ArgumentParser(description=__doc__)
_parser.add_argument("--part", choices=["all", "matrix", "interactive"], default="all", help="Run one part so that parts can run in parallel")
_parser.add_argument("--theme", choices=["all", "dark", "light"], default="all")
_parser.add_argument("--port", type=int, default=18090, help="Use a different port for each parallel part")
ARGS = _parser.parse_args()
PORT = ARGS.port
BASE = f"http://127.0.0.1:{PORT}"

ROUTES = ["/", "/studio", "/cabinet", "/impact", "/how-it-works", "/extension", "/brand"]
THEMES = ["dark", "light"] if ARGS.theme == "all" else [ARGS.theme]
VIEWPORTS = [
    ("desktop", 1440, 900),
    ("laptop", 1280, 720),
    ("tablet", 820, 1180),
    ("mobile", 390, 844),
]


def wait_up() -> None:
    deadline = time.time() + 25
    while time.time() < deadline:
        try:
            r = httpx.get(f"{BASE}/api/health", timeout=2.0)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.3)
    raise RuntimeError("Local Uvicorn failed to start for E2E audit")


async def run_axe(page: Page) -> list[dict]:
    return await page.evaluate("""async () => {
        const res = await axe.run(document, {
            runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }
        });
        return res.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, target: v.nodes[0]?.target }));
    }""")


async def check_cabinet(page: Page, axe_source: str) -> list[dict]:
    """Uses a simulated guest account and a simulated API for saved sites: no Firebase call and no stored data."""
    def part(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")

    now = int(time.time())
    token = f"{part({'alg': 'none'})}.{part({'sub': 'guest', 'user_id': 'guest', 'iat': now, 'exp': now + 3600})}.x"
    site = {
        "id": "s1", "name": "Staging shop", "url": "https://staging.example.com", "default_goal": "Buy", "default_device": "desktop",
        "default_persona": "low_vision", "vcs_connection_id": "v1", "repo_full_name": "me/shop", "repo_branch": "main",
        "repo_file_path": "", "has_auth": True, "auth_summary": "1 header", "last_before_issues": None,
    }
    conn = {"id": "v1", "provider": "github", "label": "Work GitHub", "account_handle": "me", "base_url": "", "auth_mode": "pat"}
    audit = {
        "id": "audit_1", "target_url": "https://shop.example.com/", "goal": "Buy", "persona": "low_vision", "device": "mobile", "demo_id": None,
        "status": "complete", "before_status": "blocked", "after_status": "completed", "before_issues_count": 5, "after_issues_count": 0,
        "has_pictures": True, "created_at": now * 1000, "updated_at": now * 1000,
    }
    audits = [audit, {**audit, "id": "audit_2", "status": "running", "before_issues_count": None, "after_issues_count": None}]
    sites, sent, asked = [site], [], []
    refuse = True

    async def on_config(route: Route) -> None:
        await route.fulfill(json={"enabled": True, "apiKey": "x", "authDomain": "x.local", "projectId": "x", "appId": "1:1:web:1"})

    async def on_identity(route: Route) -> None:
        if "lookup" in route.request.url:
            await route.fulfill(json={"users": [{"localId": "guest"}]})
        else:
            await route.fulfill(json={"idToken": token, "refreshToken": "r", "expiresIn": "3600", "localId": "guest"})

    async def on_cabinet(route: Route) -> None:
        method, path = route.request.method, route.request.url.split("/api/cabinet", 1)[1]
        if path == "/vcs/providers":
            await route.continue_()
        elif method == "GET":
            await route.fulfill(json=sites if path == "/sites" else [conn] if path == "/vcs" else [])
        else:
            sent.append(f"{method} {path}")
            if method == "DELETE":
                sites.clear()
            if method == "POST" and refuse:
                await route.fulfill(status=422, json={"detail": [{"loc": ["body", "url"], "msg": "This address does not work"}]})
            else:
                await route.fulfill(json=site)

    async def on_audits(route: Route) -> None:
        if route.request.method == "DELETE":
            audits.pop(0)
            await route.fulfill(json={"deleted": True})
        else:
            await route.fulfill(json=audits)

    async def on_question(dialog: Dialog) -> None:
        asked.append(dialog.message)
        await dialog.accept()

    page.on("dialog", on_question)
    await page.route("**/api/firebase-config", on_config)
    await page.route("**identitytoolkit**", on_identity)
    await page.route("**/api/cabinet/**", on_cabinet)
    await page.route("**/api/audits**", on_audits)
    await page.goto(f"{BASE}/cabinet", wait_until="networkidle")
    await page.get_by_role("button", name="Continue as a guest").click()
    await page.get_by_role("button", name="Edit Staging shop").wait_for(timeout=8000)
    await page.add_script_tag(content=axe_source)
    violations = await run_axe(page)
    dialog = page.locator("dialog[open]")

    # The saved login data is never shown, so an empty form must not delete it
    await page.get_by_role("button", name="Login data for Staging shop").click()
    violations += await run_axe(page)
    await dialog.locator(".primary-cta, .btn-emerald").last.click()
    await dialog.wait_for(state="detached", timeout=2000)
    assert sent == [], sent

    # An error shows in the dialog, where the user is
    await page.get_by_role("button", name="Add a site").click()
    await dialog.get_by_label("Site Name").fill("Shop")
    await dialog.get_by_role("button", name="Add a site").click()
    await dialog.get_by_role("alert").get_by_text("url: This address does not work").wait_for(timeout=2000)
    violations += await run_axe(page)
    refuse = False
    await dialog.get_by_role("button", name="Add a site").click()
    await page.get_by_role("status").get_by_text('Saved "Shop"').wait_for(timeout=2000)

    sent.clear()
    await page.get_by_role("button", name="Delete Staging shop").click()
    await page.get_by_role("heading", name="Saved sites (0)").wait_for(timeout=2000)
    assert len(asked) == 1 and sent == ["DELETE /sites/s1"], (asked, sent)
    assert await page.evaluate("document.activeElement.tagName") == "H2", "A delete loses the keyboard focus"

    await page.get_by_role("button", name="Delete the audit: shop.example.com").first.click()
    await page.get_by_role("heading", name="Your audits (1)").wait_for(timeout=2000)
    await page.get_by_role("link", name="Open the audit: shop.example.com").wait_for(timeout=2000)
    return violations


async def check_results(page: Page, axe_source: str) -> list[dict]:
    """Uses a simulated session and a simulated /api/pr/diff: no Gemini call and no pull request."""
    patch = {"summary": "Named the pay button", "css_patch": ".pay { color: #111; }", "js_patch": "", "barriers": []}
    card = {"id": "patch", "component": "PatchDiffCard", "props": {"summary": patch["summary"], "cssPatch": patch["css_patch"]}}
    diff = {"file_path": "checkout.html", "unified_diff": "-<div>Pay</div>\n+<button>Pay</button>", "patched_content": "x"}
    sockets: list[WebSocketRoute] = []
    runs: list[dict] = []
    previews: list[dict] = []
    actions: list[dict] = []

    def on_message(raw: str | bytes) -> None:
        msg = json.loads(raw)
        if msg.get("type") == "start_run":
            runs.append(msg["payload"])
        elif msg.get("type") == "preview_url":
            previews.append(msg["payload"])
        elif msg.get("type") == "a2ui.userAction":
            actions.append(msg)

    def on_socket(ws: WebSocketRoute) -> None:
        sockets.append(ws)
        ws.on_message(on_message)
        ws.send(json.dumps({"type": "connected", "gemini_configured": True}))

    def finish_audit(css: str) -> None:
        for msg in (
            {"type": "run_started", "demo_id": "checkout"},
            {"type": "patch_applied_live", "patch": {**patch, "css_patch": css}},
            {"type": "a2ui.surfaceUpdate", "surface_id": "inspector", "components": [card]},
        ):
            sockets[-1].send(json.dumps(msg))

    async def on_diff(route: Route) -> None:
        await asyncio.sleep(0.4)
        await route.fulfill(json=diff)

    await page.route_web_socket("**/ws/session/**", on_socket)
    await page.route("**/api/pr/diff", on_diff)
    await page.add_init_script("""
        window.spoken = [];
        speechSynthesis.speak = (u) => { spoken.push(u.text); window.endSpeech = () => u.onend?.(); };
    """)
    await page.goto(f"{BASE}/studio", wait_until="networkidle")
    dialog = page.locator("dialog.pr-dialog")
    open_button = page.get_by_role("button", name="See the source change").first
    generate = dialog.locator(".card-actions .primary-cta")
    result = dialog.get_by_text("UNIFIED GIT DIFF · ")

    # Enter in the address field opens the page
    address = page.get_by_label("Target website URL")
    first = await address.input_value()
    await address.fill("example.com")
    await address.press("Enter")
    await page.wait_for_timeout(200)
    assert previews[-1]["target_url"] == "example.com", "Enter does not open the address"
    await address.fill(first)

    # The start button goes away. The focus must stay in the panel.
    await page.add_script_tag(content=axe_source)
    await page.locator(".empathy-run-btn").focus()
    await page.keyboard.press("Enter")
    finish_audit(".pay { color: #111; }")
    await open_button.wait_for(timeout=4000)
    assert await page.evaluate("document.activeElement.closest('.inspector-column') !== null"), "The start of an audit loses the focus"

    sockets[-1].send(json.dumps({"type": "phase_changed", "phase": "experience"}))
    await page.get_by_role("button", name="Stop", exact=True).wait_for(timeout=2000)
    # The audit keeps its site and its lens: a visitor must not change them before the end
    assert await page.get_by_role("radio").count() == 0, "A lens can be selected during an audit"
    assert await page.get_by_label("Target website URL").count() == 0, "The address can be changed during an audit"
    await page.locator(".run-line", has_text="Color Blind on Metro Civic").wait_for(timeout=2000)
    # The two moments that nobody may miss: the user is blocked, and the page is repaired
    stage = page.locator(".stage-holder")
    pixel = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    sockets[-1].send(json.dumps({"type": "cdp_frame", "data": pixel, "width": 1280, "height": 800}))
    sockets[-1].send(json.dumps({"type": "run_started", "demo_id": "checkout"}))
    sockets[-1].send(json.dumps({"type": "pass_result", "phase": "before", "status": "blocked", "steps": 4, "reason": "The menu has no name."}))
    sockets[-1].send(json.dumps({"type": "phase_changed", "phase": "heal"}))
    await stage.get_by_text("Blocked after 4 steps").wait_for(timeout=2000)
    blocked = await run_axe(page)
    sockets[-1].send(json.dumps({"type": "patch_applied_live", "patch": {**patch, "barriers": [{"id": "b1", "selector": "#a"}]}}))
    await stage.get_by_text("1 barrier repaired").wait_for(timeout=2000)
    sockets[-1].send(json.dumps({"type": "a2ui.surfaceUpdate", "surface_id": "inspector", "components": [card]}))
    sockets[-1].send(json.dumps({"type": "phase_changed", "phase": "complete"}))
    assert runs[-1]["enable_tts"] is False, "A run asks for the paid voice, and nobody selected it"

    # The free voice of the device speaks the words of the steps in order. "Voice off" gives them to the screen reader
    def say(step: str, text: str) -> None:
        sockets[-1].send(json.dumps({"type": "caption", "step_id": step, "phase": "before", "text": text, "action_summary": "Tab"}))

    for step, text in (("s1", "I cannot find the button."), ("s2", "Now I hear it."), ("s3", "Never spoken.")):
        say(step, text)
    await page.wait_for_function("spoken.length === 1", timeout=2000)
    await page.evaluate("endSpeech()")
    await page.get_by_label("Voice", exact=True).select_option("off")
    await page.evaluate("endSpeech()")
    say("s4", "Only for the screen reader.")
    await page.locator("[aria-live]", has_text="Only for the screen reader.").wait_for(state="attached", timeout=2000)
    assert await page.evaluate("spoken") == ["I cannot find the button.", "Now I hear it."], await page.evaluate("spoken")

    # Before/after view: one slider for the keyboard, and no second control without a function
    summary = {"before_status": "blocked", "after_status": "completed", "before_steps": 4, "after_steps": 6, "before_issues_count": 7, "after_issues_count": 0, "before_axe_count": 1, "after_axe_count": 0}
    sockets[-1].send(json.dumps({"type": "run_complete", "summary": summary, "before_wipe_b64": pixel, "after_wipe_b64": pixel}))
    # The color lens opens the comparison itself, and the result is on the page and in words
    await stage.get_by_role("heading", name="Blocked → Completed").wait_for(timeout=2000)
    await page.locator("[aria-live]", has_text="Before the repair: blocked after 4 steps. After the repair: completed after 6 steps.").wait_for(state="attached", timeout=2000)
    await stage.get_by_text("axe-core, a separate checker: 1 before, 0 after.").wait_for(timeout=2000)
    await page.get_by_role("slider", name="Compare Before and After").wait_for(timeout=2000)
    assert await page.locator(".stage-frame-box button").count() == 0, "A drag handle is a Tab stop without a function"
    violations = blocked + await run_axe(page)
    await stage.get_by_role("button", name="Close the result").click()
    await page.get_by_role("button", name="Back to the live page").click()

    # The visitor changes between the repaired and the broken live page, and the bar names the version
    version = page.get_by_role("group", name="Version of the live page")
    await version.get_by_role("button", name="Broken page").click()
    await page.wait_for_timeout(200)
    assert [a["context"]["enabled"] for a in actions if a["action_name"] == "toggle_patch"] == [False], actions
    sockets[-1].send(json.dumps({"type": "patch_toggled", "enabled": False}))
    await page.get_by_text("BROKEN PAGE", exact=True).wait_for(timeout=2000)
    violations += await run_axe(page)
    sockets[-1].send(json.dumps({"type": "patch_toggled", "enabled": True}))
    sockets[-1].send(json.dumps({"type": "control_mode", "enabled": False}))
    await page.get_by_text("REPAIRED PAGE", exact=True).wait_for(timeout=2000)

    await open_button.click()
    await generate.focus()
    await page.keyboard.press("Enter")
    await dialog.get_by_text("writes the change…").wait_for(timeout=2000)
    assert await generate.evaluate("el => el === document.activeElement"), "The busy button loses the keyboard focus"
    await result.wait_for(timeout=4000)
    violations += await run_axe(page)

    await dialog.get_by_role("button", name="GitHub repository").click()
    await dialog.get_by_label("GitHub Repository").fill("owner/first")
    assert await result.count() == 0, "The demo change is offered for a GitHub repository"
    await generate.click()
    await result.wait_for(timeout=4000)
    await dialog.get_by_label("GitHub Repository").fill("owner/second")
    await result.wait_for(state="detached", timeout=2000)
    await generate.click()
    await result.wait_for(timeout=4000)
    await page.keyboard.press("Escape")
    assert await open_button.evaluate("el => el === document.activeElement"), "The focus does not go back after Escape"
    finish_audit(".pay { color: #222; }")
    await open_button.click()
    assert await result.count() == 0, "The dialog shows the change of the audit before"
    await page.keyboard.press("Escape")

    # Without AI budget, the story plays as a recording. Messages of the live page must not change it
    summary_msg = json.dumps({"type": "run_complete", "summary": summary})
    sockets[-1].send(json.dumps({"type": "phase_changed", "phase": "complete"}))
    sockets[-1].send(summary_msg)
    await page.get_by_role("button", name="Run again").wait_for(timeout=2000)
    await page.get_by_role("button", name="Change", exact=True).click()
    assert await address.evaluate("el => el === document.activeElement"), "The button Change loses the keyboard focus"
    await address.press("Enter")
    sockets[-1].send(json.dumps({"type": "preview_ready", "title": "Page", "target_url": first}))
    sent = len(runs)
    await page.get_by_role("button", name="Watch Gemini get blocked").click()
    await page.wait_for_timeout(200)
    assert len(runs) == sent + 1, "The story button does not start an audit"
    sockets[-1].send(json.dumps({"type": "error", "code": "daily_limit", "message": "The AI budget is used up."}))
    notice = page.get_by_role("region", name="Recorded audit")
    await notice.wait_for(timeout=5000)
    sockets[-1].send(json.dumps({"type": "phase_changed", "phase": "complete"}))
    await page.get_by_text("RECORDED AUDIT", exact=True).wait_for(timeout=3000)
    await page.get_by_role("button", name="Stop", exact=True).wait_for(timeout=3000)
    violations += await run_axe(page)
    await notice.get_by_role("button", name="Open the live page").click()
    await notice.wait_for(state="detached", timeout=2000)
    assert previews[-1]["target_url"] == "/demo/saas-billing", "The live page after the recording is a different page"
    return violations


async def main() -> int:
    assert AXE_JS.exists(), f"Missing {AXE_JS} — run npm install -D axe-core in frontend/"
    axe_source = AXE_JS.read_text(encoding="utf-8")

    proc = subprocess.Popen(
        [str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        env={**os.environ, "PORT": str(PORT)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        wait_up()
        report: list[dict] = []
        total_violations = 0
        total_overflows = 0
        total_errors = 0

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])

            two_at_a_time = asyncio.Semaphore(2)

            async def audit_viewport(vp_name: str, w: int, h: int) -> None:
                nonlocal total_violations, total_overflows, total_errors
                async with two_at_a_time:
                    for theme in THEMES:
                        ctx = await browser.new_context(
                            viewport={"width": w, "height": h},
                            color_scheme=theme,
                        )
                        page = await ctx.new_page()

                        for route in ROUTES:
                            console_errs: list[str] = []
                            page_errs: list[str] = []
                            ws_opens: list[str] = []

                            def on_console(m):
                                if m.type == "error":
                                    console_errs.append(m.text)

                            def on_pageerr(e):
                                page_errs.append(str(e))

                            def on_ws(ws):
                                ws_opens.append(ws.url)

                            page.on("console", on_console)
                            page.on("pageerror", on_pageerr)
                            page.on("websocket", on_ws)

                            await page.goto(f"{BASE}{route}", wait_until="networkidle")
                            if route == "/studio":
                                try:
                                    await page.wait_for_function(
                                        "() => { const img = document.querySelector('img[src^=\"data:image/jpeg\"]'); return img && img.complete && img.naturalWidth > 0; }",
                                        timeout=10000,
                                    )
                                except Exception:
                                    pass
                            else:
                                await page.wait_for_timeout(250)

                            await page.add_script_tag(content=axe_source)
                            axe_res = await page.evaluate("""async () => {
                                const res = await axe.run(document, {
                                    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }
                                });
                                return res.violations.map(v => ({
                                    id: v.id,
                                    impact: v.impact,
                                    help: v.help,
                                    nodes: v.nodes.slice(0, 4).map(n => ({
                                        target: n.target,
                                        failureSummary: n.failureSummary,
                                        html: n.html.slice(0, 140),
                                    }))
                                }));
                            }""")

                            layout = await page.evaluate("""() => {
                                const docW = document.documentElement.scrollWidth;
                                const winW = window.innerWidth;
                                const header = document.querySelector('header.studio-header');
                                const img = document.querySelector('img[src^="data:image/jpeg"]');
                                return {
                                    overflowPx: Math.max(0, docW - winW),
                                    headerH: header ? Math.round(header.getBoundingClientRect().height) : null,
                                    // A cropped or stretched stream puts clicks and highlights beside their target
                                    streamCropped: Boolean(img?.naturalWidth) &&
                                        Math.abs(img.clientWidth / img.clientHeight - img.naturalWidth / img.naturalHeight) > 0.03,
                                    stageImgH: img ? Math.round(img.getBoundingClientRect().height) : null,
                                };
                            }""")

                            page.remove_listener("console", on_console)
                            page.remove_listener("pageerror", on_pageerr)
                            page.remove_listener("websocket", on_ws)

                            if layout["streamCropped"]:
                                page_errs.append("The live view does not have the shape of the stream")
                            ws_unexpected = (route != "/studio" and len(ws_opens) > 0)
                            entry = {
                                "viewport": vp_name,
                                "theme": theme,
                                "route": route,
                                "violations": axe_res,
                                "overflowPx": layout["overflowPx"],
                                "headerH": layout["headerH"],
                                "stageImgH": layout["stageImgH"],
                                "consoleErrors": console_errs,
                                "pageErrors": page_errs,
                                "wsUnexpected": ws_unexpected,
                            }
                            report.append(entry)
                            total_violations += len(axe_res)
                            if layout["overflowPx"] > 2:
                                total_overflows += 1
                            total_errors += len(console_errs) + len(page_errs) + (1 if ws_unexpected else 0)

                        await ctx.close()

            if ARGS.part != "interactive":
                await asyncio.gather(*(audit_viewport(*vp) for vp in VIEWPORTS))

            # --- v2 Interactive E2E & axe-core Flow Audits (Zero AI cost) ---
            interactive_checks: list[str] = []
            if ARGS.part != "matrix":
                for theme in THEMES:
                    ctx = await browser.new_context(viewport={"width": 1280, "height": 720}, color_scheme=theme)
                    page = await ctx.new_page()
                    errs: list[str] = []
                    page.on("pageerror", lambda e: errs.append(str(e)))
                    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

                    # 0. Showcase WCAG 2.2 footer popup (keyboard Esc + light-dismiss + axe)
                    await page.goto(f"{BASE}/", wait_until="networkidle")
                    await page.evaluate("document.fonts.ready.then(() => null)")  # another font moves the menu
                    hdr_showcase = await page.evaluate("""() => {
                        const header = document.querySelector('header.studio-header');
                        const brand = document.querySelector('.brand-link');
                        const nav = document.querySelector('.primary-nav');
                        const firstNav = document.querySelector('.primary-nav .nav-link');
                        const actions = document.querySelectorAll('.header-actions button');
                        const themeBtn = actions[actions.length - 1];
                        return {
                            headerH: Math.round(header.getBoundingClientRect().height),
                            brandX: brand.getBoundingClientRect().left,
                            brandY: brand.getBoundingClientRect().top,
                            navX: nav.getBoundingClientRect().left,
                            navY: nav.getBoundingClientRect().top,
                            firstNavX: firstNav.getBoundingClientRect().left,
                            themeRight: themeBtn.getBoundingClientRect().right,
                        };
                    }""")
                    wcag_btns = page.locator("button.wcag-info-btn")
                    assert await wcag_btns.count() == 12, f"Expected 12 WCAG info buttons, found {await wcag_btns.count()}"
                    first_wcag_btn = wcag_btns.first
                    await first_wcag_btn.click()
                    dlg = page.locator("dialog.wcag-dialog[open]")
                    await dlg.wait_for(state="visible", timeout=5000)
                    dlg_txt = await dlg.inner_text()
                    assert "WCAG 2.2" in dlg_txt and "2.1.1" in dlg_txt and "Level A" in dlg_txt, dlg_txt[:220]
                    await page.add_script_tag(content=axe_source)
                    dlg_viol = await page.evaluate("""async () => {
                        const res = await axe.run(document, {
                            runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }
                        });
                        return res.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, target: v.nodes[0]?.target }));
                    }""")
                    if dlg_viol:
                        total_violations += len(dlg_viol)
                        print(f"ISSUE wcag_dialog@{theme}: {dlg_viol}")
                    await page.keyboard.press("Escape")
                    await page.wait_for_function("() => document.querySelectorAll('dialog.wcag-dialog[open]').length === 0", timeout=5000)
                    focused_same = await first_wcag_btn.evaluate("el => document.activeElement === el")
                    assert focused_same, f"Focus did not return to first WCAG button after Escape ({theme})"

                    await page.get_by_role("button", name="explain criteria for Tunnel Vision").click()
                    await dlg.wait_for(state="visible", timeout=5000)
                    dlg_tv_txt = await dlg.inner_text()
                    assert "1.4.10" in dlg_tv_txt and "2.4.11" in dlg_tv_txt, dlg_tv_txt[:220]
                    await page.mouse.click(10, 10)
                    await page.wait_for_function("() => document.querySelectorAll('dialog.wcag-dialog[open]').length === 0", timeout=5000)
                    interactive_checks.append(f"wcag_dialog@{theme} (viol={len(dlg_viol)})")

                    # 1. Showcase deep-link -> /studio
                    deep_link = page.locator('a[href*="/studio?"]').first
                    assert await deep_link.count() > 0, "Missing Showcase deep-link to /studio?..."
                    await deep_link.click()
                    await page.wait_for_url("**/studio**", timeout=8000)
                    await page.wait_for_function(
                        "() => { const img = document.querySelector('img[src^=\"data:image/jpeg\"]'); return img && img.complete && img.naturalWidth > 0; }",
                        timeout=10000,
                    )
                    await page.evaluate("document.fonts.ready.then(() => null)")  # another font moves the menu
                    hdr_studio = await page.evaluate("""() => {
                        const header = document.querySelector('header.studio-header');
                        const brand = document.querySelector('.brand-link');
                        const nav = document.querySelector('.primary-nav');
                        const firstNav = document.querySelector('.primary-nav .nav-link');
                        const actions = document.querySelectorAll('.header-actions button');
                        const themeBtn = actions[actions.length - 1];
                        return {
                            headerH: Math.round(header.getBoundingClientRect().height),
                            brandX: brand.getBoundingClientRect().left,
                            brandY: brand.getBoundingClientRect().top,
                            navX: nav.getBoundingClientRect().left,
                            navY: nav.getBoundingClientRect().top,
                            firstNavX: firstNav.getBoundingClientRect().left,
                            themeRight: themeBtn.getBoundingClientRect().right,
                        };
                    }""")
                    assert hdr_studio["headerH"] == hdr_showcase["headerH"], f"headerH jumped@{theme}: {hdr_showcase} vs {hdr_studio}"
                    for k in ("brandX", "brandY", "navX", "navY", "firstNavX", "themeRight"):
                        assert abs(hdr_studio[k] - hdr_showcase[k]) <= 1, f"{k} jumped@{theme}: {hdr_showcase[k]} vs {hdr_studio[k]}"
                    interactive_checks.append(f"header_stable@{theme}")
                    interactive_checks.append(f"deeplink@{theme}")

                    # 2. Switch to Pulse Media (/demo/media-hub) preset & run Quick WCAG 2.2 Scan
                    pulse_btn = page.get_by_role("button", name="Pulse Media")
                    assert await pulse_btn.count() == 1, "Missing Pulse Media preset chip"
                    await pulse_btn.click()
                    await page.wait_for_timeout(800)
                    qs_btn = page.get_by_role("button", name="Quick Scan").first
                    await qs_btn.click()
                    await page.wait_for_selector("text=kinds of problem", timeout=12000)
                    card_txt = await page.locator("aside.inspector-column").inner_text()
                    assert "Level A:" in card_txt and "Level AA:" in card_txt and "Level AAA:" not in card_txt, card_txt[:200]
                    boxes = page.locator(".stage-pin.finding")
                    await boxes.first.wait_for(timeout=5000)
                    all_boxes = await boxes.count()
                    show = page.get_by_role("button", name="Show on the page").first
                    await show.click()
                    await page.wait_for_selector("[aria-pressed='true'][aria-label^='Show on the page']", timeout=5000)
                    assert await boxes.count() < all_boxes, "One card must show only its own boxes"
                    await page.add_script_tag(content=axe_source)
                    qs_viol = await page.evaluate("""async () => {
                        const res = await axe.run(document, {
                            runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }
                        });
                        return res.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, target: v.nodes[0]?.target }));
                    }""")
                    if qs_viol:
                        total_violations += len(qs_viol)
                        print(f"ISSUE quick_scan@{theme}: {qs_viol}")
                    interactive_checks.append(f"quick_scan_media_hub@{theme} (viol={len(qs_viol)})")

                    # 2b. A keyboard user can enter the live page, sees how to leave, and leaves at once (WCAG 2.1.2)
                    stage = page.locator(".stage-frame-box")
                    await stage.focus()
                    await page.keyboard.press("Tab")
                    assert await page.locator(".key-exit-hint").is_visible(), "No visible way out of the live page"
                    await page.keyboard.press("Shift+Escape")
                    await page.keyboard.press("Tab")
                    assert not await stage.evaluate("el => el === document.activeElement"), "Keyboard trap in the live page"
                    await page.get_by_role("button", name="Use the page").click()
                    interactive_checks.append(f"keyboard_exit@{theme}")

                    # 3. Cycle all Empathy Picker disability lenses + Color Vision sub-modes
                    lens_btns = page.locator("div.empathy-ribbon button.persona-pill[role='radio']")
                    count = await lens_btns.count()
                    assert count == 12, f"Expected 12 disability lens radio buttons, found {count}"
                    for i in range(count):
                        await lens_btns.nth(i).click()
                        await page.wait_for_timeout(60)
                    # A radio group is one Tab stop, and the arrow keys select (ARIA radio pattern)
                    stops = await lens_btns.evaluate_all("els => els.filter(el => el.tabIndex === 0).length")
                    assert stops == 1, f"Expected 1 Tab stop in the lens group, found {stops}"
                    await page.keyboard.press("ArrowRight")
                    assert await lens_btns.first.get_attribute("aria-checked") == "true", "ArrowRight does not wrap to the first lens"
                    await page.keyboard.press("End")
                    last = lens_btns.nth(count - 1)
                    assert await last.evaluate("el => el === document.activeElement && el.ariaChecked === 'true'"), "End does not select the last lens"
                    interactive_checks.append(f"lens_arrow_keys@{theme}")
                    # Verify Deuteranopia / Protanopia / Tritanopia toggle on color_blind
                    cb_btn = page.get_by_role("radio", name="Color Blind")
                    await cb_btn.click()
                    for sub in ("Green-blind", "Red-blind", "Blue-blind"):
                        await page.get_by_role("button", name=sub, exact=True).click()
                        await page.wait_for_timeout(40)
                    ovf = await page.evaluate("() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)")
                    if ovf > 2:
                        total_overflows += 1
                        print(f"ISSUE lens_cycle@{theme}: overflow={ovf}px")

                    # 3b. Open Auth & Secrets dialog + verify 0 axe violations & Esc close
                    auth_btn = page.locator("button.auth-trigger-btn")
                    await auth_btn.click()
                    await page.locator("dialog.auth-dialog[open]").wait_for(state="visible", timeout=4000)
                    auth_viol = await page.evaluate("""async () => {
                        const res = await axe.run(document, {
                            runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }
                        });
                        return res.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, target: v.nodes[0]?.target }));
                    }""")
                    if auth_viol:
                        total_violations += len(auth_viol)
                        print(f"ISSUE auth_dialog@{theme}: {auth_viol}")
                    await page.keyboard.press("Escape")
                    await page.wait_for_function("() => document.querySelectorAll('dialog.auth-dialog[open]').length === 0", timeout=4000)

                    # 3c. Toggle Mobile 390x844 touch device emulation & verify portrait phone bezel
                    await page.get_by_role("button", name="Mobile 390×844 Touch").click()
                    await page.locator(".browser-bezel.mobile-bezel").wait_for(state="visible", timeout=8000)
                    await page.get_by_role("button", name="Desktop 1280×800").click()
                    await page.wait_for_function("() => !document.querySelector('.browser-bezel.mobile-bezel')", timeout=8000)
                    interactive_checks.append(f"auth_and_mobile_dev@{theme} (viol={len(auth_viol)})")

                    if errs:
                        total_errors += len(errs)
                        print(f"ISSUE interactive@{theme}: errs={errs}")
                    interactive_checks.append(f"lenses_{count}@{theme}")
                    await ctx.close()

                # 3c. Results of an audit: keyboard focus, before/after view, and the source change dialog
                for theme in THEMES:
                    ctx_pr = await browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme=theme)
                    viol_pr = await check_results(await ctx_pr.new_page(), axe_source)
                    if viol_pr:
                        total_violations += len(viol_pr)
                        print(f"ISSUE audit_results@{theme}: {viol_pr}")
                    interactive_checks.append(f"audit_results@{theme}")
                    await ctx_pr.close()

                # 3d. Private Cabinet after a sign-in
                for theme in THEMES:
                    ctx_cab = await browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme=theme)
                    viol_cab = await check_cabinet(await ctx_cab.new_page(), axe_source)
                    if viol_cab:
                        total_violations += len(viol_cab)
                        print(f"ISSUE cabinet@{theme}: {viol_cab}")
                    interactive_checks.append(f"cabinet_signed_in@{theme}")
                    await ctx_cab.close()

                # 4. Mobile 390x844 /studio 2-bar + bottom-sheet audit
                for theme in THEMES:
                    ctx_mob = await browser.new_context(viewport={"width": 390, "height": 844}, color_scheme=theme)
                    pmob = await ctx_mob.new_page()
                    await pmob.goto(f"{BASE}/studio", wait_until="networkidle")
                    try:
                        await pmob.wait_for_function(
                            "() => { const img = document.querySelector('img[src^=\"data:image/jpeg\"]'); return img && img.complete && img.naturalWidth > 0; }",
                            timeout=10000,
                        )
                    except Exception:
                        pass
                    stage_top = await pmob.evaluate("() => Math.round(document.querySelector('.browser-bezel')?.getBoundingClientRect().top || 999)")
                    assert stage_top < 260, f"Mobile /studio browser stage pushed too low ({theme}): top={stage_top}px"
                    ovf_m = await pmob.evaluate("() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)")
                    if ovf_m > 2:
                        total_overflows += 1
                        print(f"ISSUE mobile_studio@{theme}: overflow={ovf_m}px")

                    # Open Menu, Site, and Lens bottom sheets & run axe-core on Lens sheet
                    await pmob.get_by_role("button", name="Open navigation menu").click()
                    await pmob.locator("dialog.mobile-sheet-dialog[open]").wait_for(state="visible", timeout=4000)
                    await pmob.keyboard.press("Escape")
                    await pmob.wait_for_function("() => document.querySelectorAll('dialog.mobile-sheet-dialog[open]').length === 0", timeout=4000)

                    await pmob.locator("button.mobile-lens-trigger").click()
                    await pmob.locator("dialog.mobile-sheet-dialog[open]").wait_for(state="visible", timeout=4000)
                    await pmob.add_script_tag(content=axe_source)
                    m_viol = await pmob.evaluate("""async () => {
                        const res = await axe.run(document, {
                            runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }
                        });
                        return res.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, target: v.nodes[0]?.target }));
                    }""")
                    if m_viol:
                        total_violations += len(m_viol)
                        print(f"ISSUE mobile_lens_sheet@{theme}: {m_viol}")
                    await pmob.keyboard.press("Escape")
                    await pmob.wait_for_function("() => document.querySelectorAll('dialog.mobile-sheet-dialog[open]').length === 0", timeout=4000)

                    # Check A: Open Auth & Secrets dialog on 390x844 mobile via Site sheet
                    await pmob.locator("button.mobile-sheet-trigger").first.click()
                    await pmob.locator("dialog.mobile-sheet-dialog[open]").wait_for(state="visible", timeout=4000)
                    await pmob.get_by_role("button", name="Page login (optional)").click()
                    await pmob.locator("dialog.auth-dialog[open]").wait_for(state="visible", timeout=4000)
                    await pmob.locator("dialog.auth-dialog[open] .auth-kv-row .icon-btn").first.wait_for(state="visible", timeout=4000)
                    auth_metrics = await pmob.evaluate("""() => {
                        const dlg = document.querySelector('dialog.auth-dialog[open]');
                        const dlgR = dlg.getBoundingClientRect();
                        const tabs = dlg.querySelector('.auth-tabs');
                        const tabsR = tabs.getBoundingClientRect();
                        const tabBtns = Array.from(tabs.querySelectorAll('[role="tab"]')).map(b => {
                            const r = b.getBoundingClientRect();
                            return { text: b.textContent.trim(), h: r.height, rightOk: r.right <= dlgR.right + 1 };
                        });
                        const iconBtn = dlg.querySelector('.auth-kv-row .icon-btn');
                        const iconW = iconBtn ? iconBtn.getBoundingClientRect().width : 0;
                        return {
                            tabsH: tabsR.height,
                            tabBtns,
                            iconW,
                            overflow: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
                        };
                    }""")
                    assert auth_metrics["tabsH"] >= 44, f"Mobile .auth-tabs squished ({theme}): {auth_metrics}"
                    assert all(t["h"] >= 36 and t["rightOk"] for t in auth_metrics["tabBtns"]), f"Bad tab sizing ({theme}): {auth_metrics}"
                    assert 0 < auth_metrics["iconW"] <= 56, f"Trash icon stretched ({theme}): {auth_metrics}"
                    if auth_metrics["overflow"] > 2:
                        total_overflows += 1
                        print(f"ISSUE mobile_auth_dialog@{theme}: overflow={auth_metrics['overflow']}px")
                    m_auth_viol = await pmob.evaluate("""async () => {
                        const res = await axe.run(document, {
                            runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }
                        });
                        return res.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, target: v.nodes[0]?.target }));
                    }""")
                    if m_auth_viol:
                        total_violations += len(m_auth_viol)
                        print(f"ISSUE mobile_auth_dialog@{theme}: {m_auth_viol}")
                    await pmob.keyboard.press("Escape")
                    await pmob.wait_for_function("() => document.querySelectorAll('dialog.auth-dialog[open]').length === 0", timeout=4000)

                    # Check B: Heal & PR long unbroken 1500-char CSS patch inside .inspector-scroll on 390x844
                    blowout_metrics = await pmob.evaluate("""() => {
                        const scroller = document.querySelector('.inspector-scroll');
                        const card = document.createElement('article');
                        card.className = 'a2ui-card patch-card';
                        card.id = 'wf-blowout-test';
                        const pre = document.createElement('pre');
                        pre.className = 'code-preview';
                        pre.textContent = ':focus-visible{' + 'outline:3px_solid_blue;'.repeat(65) + '}';
                        card.appendChild(pre);
                        scroller.appendChild(card);
                        const hdrW = document.querySelector('.studio-header')?.getBoundingClientRect().width || 0;
                        const cardR = card.getBoundingClientRect().right;
                        const preR = pre.getBoundingClientRect().right;
                        const ovf = Math.max(0, document.documentElement.scrollWidth - window.innerWidth);
                        card.remove();
                        return { ovf, hdrW, preFits: preR <= cardR + 2 };
                    }""")
                    assert blowout_metrics["hdrW"] <= 391, f"Mobile header blew out ({theme}): {blowout_metrics}"
                    assert blowout_metrics["preFits"], f"Code preview escaped card ({theme}): {blowout_metrics}"
                    if blowout_metrics["ovf"] > 2:
                        total_overflows += 1
                        print(f"ISSUE mobile_heal_blowout@{theme}: overflow={blowout_metrics['ovf']}px")

                    interactive_checks.append(f"mobile_sheets+auth+heal@{theme} (top={stage_top}px tabsH={int(auth_metrics['tabsH'])}px iconW={int(auth_metrics['iconW'])}px viol={len(m_viol)+len(m_auth_viol)})")
                    await ctx_mob.close()

                # 4b. Check C: Generated HTML report responsive rendering at 390x844, 320x568, and 1280x800 (light & dark)
                esbuild_bin = ROOT / "frontend" / "node_modules" / ".bin" / "esbuild"
                if esbuild_bin.exists():
                    with tempfile.TemporaryDirectory() as td:
                        mjs_path = Path(td) / "report_mod.mjs"
                        subprocess.check_call(
                            [str(esbuild_bin), str(ROOT / "frontend/src/utils/exportReport.ts"), "--bundle", "--format=esm", "--platform=node", f"--outfile={mjs_path}"],
                            stdout=subprocess.DEVNULL,
                        )
                        html_path = Path(td) / "report.html"
                        node_script = f"""
    import {{ buildHtmlReport }} from {json.dumps(mjs_path.as_uri())};
    import fs from 'node:fs';
    const svg = "data:image/svg+xml;base64," + Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" width="800" height="500"><rect width="800" height="500" fill="#1d4ed8"/></svg>').toString('base64');
    const html = buildHtmlReport({{
      targetUrl: "https://serhiichuk.dev",
      goal: "On Yurii Serhiichuk | Cloud Architecture, DevOps and FinOps, tab through the primary navigation and activate the main link or button while checking focus and readability.",
      persona: {{ id: "color_blind", category: "vision", label: "Color Blindness (Deuteranopia)", short_label: "Color Blind", description: "", who_it_helps: "", try_it_prompt: "", wcag_focus: [], simulation_badge: "" }},
      summary: {{
        before_status: "completed", after_status: "completed", before_steps: 5, after_steps: 9,
        before_goal_confidence: 0.92, after_goal_confidence: 0.92, barriers_fixed: 2, total_duration_s: 86.4,
        before_issues_count: 16, after_issues_count: 4, resolved_issues_count: 12, before_axe_count: 9, after_axe_count: 2,
        before_issues_by_kind: {{ color_only_indicator: 8, very_long_unbroken_probe_identifier_example: 8 }},
        after_issues_by_kind: {{ color_only_indicator: 0, very_long_unbroken_probe_identifier_example: 4 }},
        wcag_criteria_fixed: ["1.4.1 Use of Color", "2.4.7 Focus Visible"]
      }},
      patch: {{
        summary: "Fix focus rings and breadcrumb link cues",
        expected_impact: "Clearer navigation",
        css_patch: "", js_patch: "",
        unified_diff: '--- a/src/styles/global.css +++ b/src/styles/global.css @@ -1,3 +1,11 @@ +:focus-visible {{ outline: 3px solid #2563eb; outline-offset: 3px; }} +nav[aria-label="Breadcrumb"] a {{ text-decoration: underline; text-underline-offset: 3px; text-decoration-thickness: 1.5px; }} +header nav a[aria-current="page"] {{ font-weight: 700; text-decoration: underline; text-underline-offset: 6px; text-decoration-thickness: 2px; }}',
        self_check_passed: true, pr_title: "Fix a11y", pr_body: "",
        barriers: [
          {{ id: "1", title: "Breadcrumb link relies on color alone", wcag_criterion: "1.4.1 Use of Color", severity: "serious", selector: '[data-wf-id="wf-16-very-long-selector-attribute-value"]', explanation: "The inline breadcrumb link has no underline.", fix_label: "Add persistent underline" }},
          {{ id: "2", title: "Strengthen keyboard focus visibility", wcag_criterion: "2.4.7 Focus Visible", severity: "moderate", selector: "header nav a, button[data-theme-toggle]", explanation: "High-contrast 3px outline prevents ambiguity.", fix_label: "3px focus-visible ring" }}
        ]
      }},
      components: [
        {{ id: "s1", component: "PersonaMonologueCard", props: {{ stepId: "1", phase: "before", stepNumber: 1, actionSummary: "press_key(intent=Pressing Tab to move focus into primary navigation links., key=Tab)", monologue: "Pressing Tab to move focus into primary navigation links.", decision: {{ latency_ms: 573, primary_barrier_type: "none", barrier_severity: 0, is_focus_trapped: 0, goal_completed: 0.01 }} }} }},
        {{ id: "s2", component: "PersonaMonologueCard", props: {{ stepId: "2", phase: "after", stepNumber: 2, actionSummary: "press_key(intent=Activating Contact with Enter., key=Enter)", monologue: "Activating Contact with Enter.", decision: {{ latency_ms: 363, primary_barrier_type: "none", barrier_severity: 0, is_focus_trapped: 0, goal_completed: 0.92 }} }} }}
      ],
      beforeWipeSrc: svg, afterWipeSrc: svg
    }});
    fs.writeFileSync({json.dumps(str(html_path))}, html);
    """
                        subprocess.check_call(["node", "--input-type=module", "-e", node_script])
                        rep_url = html_path.as_uri()
                        for vp_name, vp in [("mobile390", {"width": 390, "height": 844}), ("mobile320", {"width": 320, "height": 568}), ("desktop", {"width": 1280, "height": 800})]:
                            for theme in THEMES:
                                ctx_r = await browser.new_context(viewport=vp, color_scheme=theme)
                                pr = await ctx_r.new_page()
                                await pr.goto(rep_url, wait_until="load")
                                await pr.add_script_tag(content=axe_source)
                                rm = await pr.evaluate("""async () => {
                                    const res = await axe.run(document, {
                                        runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'] }
                                    });
                                    const thead = document.querySelector('.barriers-table thead');
                                    const pre = document.querySelector('pre');
                                    return {
                                        ovf: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
                                        theadDisplay: thead ? getComputedStyle(thead).display : 'missing',
                                        preLines: pre ? pre.textContent.split('\\n').length : 0,
                                        viol: res.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, target: v.nodes[0]?.target })),
                                    };
                                }""")
                                assert rm["preLines"] >= 4, f"Expected multi-line unified diff in report: {rm}"
                                if vp_name in ("mobile390", "mobile320"):
                                    assert rm["theadDisplay"] == "none", f"Expected stacked barriers card on {vp_name}: {rm}"
                                else:
                                    assert rm["theadDisplay"] == "table-header-group", f"Expected table header on desktop: {rm}"
                                if rm["ovf"] > 2:
                                    total_overflows += 1
                                    print(f"ISSUE html_report@{vp_name}/{theme}: overflow={rm['ovf']}px")
                                if rm["viol"]:
                                    total_violations += len(rm["viol"])
                                    print(f"ISSUE html_report@{vp_name}/{theme}: {rm['viol']}")
                                interactive_checks.append(f"html_report@{vp_name}/{theme} (ovf={rm['ovf']} viol={len(rm['viol'])} lines={rm['preLines']})")
                                await ctx_r.close()

                # 5. Direct /demo/media-hub check
                ctx_m = await browser.new_context(viewport={"width": 1280, "height": 800})
                pm = await ctx_m.new_page()
                resp_m = await pm.goto(f"{BASE}/demo/media-hub", wait_until="domcontentloaded")
                assert resp_m and resp_m.status == 200
                assert "Pulse Media" in (await pm.title())
                interactive_checks.append("demo_media_hub_200")
                await ctx_m.close()

            await browser.close()

        print(f"INTERACTIVE E2E CHECKS ({len(interactive_checks)}): {', '.join(interactive_checks)}")

        unique_rules: dict[str, dict] = {}
        for r in report:
            for v in r["violations"]:
                k = f"{v['id']} ({v['impact']})"
                if k not in unique_rules:
                    unique_rules[k] = {"help": v["help"], "places": [], "sample": v["nodes"][0] if v["nodes"] else None}
                unique_rules[k]["places"].append(f"{r['route']}@{r['viewport']}/{r['theme']}")

        print(f"AUDITED {len(report)} route×theme×viewport matrix cells")
        print(f"TOTAL axe violations: {total_violations} | horizontal overflows (>2px): {total_overflows} | console/page/ws errors: {total_errors}")
        if unique_rules:
            print("\n--- UNIQUE AXE VIOLATIONS ---")
            for rule, info in sorted(unique_rules.items()):
                print(f"* {rule}: {info['help']} ({len(info['places'])} cells, e.g. {info['places'][:3]})")
                if info["sample"]:
                    print(f"    target={info['sample']['target']} html={info['sample']['html']}")
        for r in report:
            if r["overflowPx"] > 2 or r["consoleErrors"] or r["pageErrors"] or r["wsUnexpected"]:
                print(f"ISSUE {r['route']}@{r['viewport']}/{r['theme']}: overflow={r['overflowPx']}px errs={r['consoleErrors']+r['pageErrors']} wsUnexpected={r['wsUnexpected']}")
            if r["route"] == "/studio" and r["viewport"] == "laptop":
                print(f"LAPTOP /studio ({r['theme']}): headerH={r['headerH']}px stageImgH={r['stageImgH']}px")

        return 0 if (total_violations == 0 and total_overflows == 0 and total_errors == 0) else 1
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
