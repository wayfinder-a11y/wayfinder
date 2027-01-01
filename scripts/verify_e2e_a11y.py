#!/usr/bin/env python3
"""Automated Playwright + offline axe-core accessibility & layout regression audit across all routes/themes/viewports."""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
AXE_JS = ROOT / "frontend" / "node_modules" / "axe-core" / "axe.min.js"
PORT = 18090
BASE = f"http://127.0.0.1:{PORT}"

ROUTES = ["/", "/studio", "/cabinet", "/impact", "/how-it-works", "/extension", "/brand"]
THEMES = ["dark", "light"]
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


async def main() -> int:
    assert AXE_JS.exists(), f"Missing {AXE_JS} — run npm install -D axe-core in frontend/"
    axe_source = AXE_JS.read_text(encoding="utf-8")

    proc = subprocess.Popen(
        [str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        env={**os.environ, "PORT": str(PORT)},
        stdout=subprocess.PIPE,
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

            for vp_name, w, h in VIEWPORTS:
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
                                stageImgH: img ? Math.round(img.getBoundingClientRect().height) : null,
                            };
                        }""")

                        page.remove_listener("console", on_console)
                        page.remove_listener("pageerror", on_pageerr)
                        page.remove_listener("websocket", on_ws)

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

            # --- v2 Interactive E2E & axe-core Flow Audits (Zero AI cost) ---
            interactive_checks: list[str] = []
            for theme in THEMES:
                ctx = await browser.new_context(viewport={"width": 1280, "height": 720}, color_scheme=theme)
                page = await ctx.new_page()
                errs: list[str] = []
                page.on("pageerror", lambda e: errs.append(str(e)))
                page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)

                # 0. Showcase WCAG 2.2 footer popup (keyboard Esc + light-dismiss + axe)
                await page.goto(f"{BASE}/", wait_until="networkidle")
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
                assert await wcag_btns.count() == 10, f"Expected 10 WCAG info buttons, found {await wcag_btns.count()}"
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

                await wcag_btns.nth(3).click()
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
                await page.wait_for_selector("text=deterministic WCAG 2.2 flags", timeout=12000)
                card_txt = await page.locator("aside.inspector-column").inner_text()
                assert "Level A:" in card_txt and "Level AA:" in card_txt and "Level AAA:" in card_txt, card_txt[:200]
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

                # 3. Cycle all 10 Empathy Picker disability lenses + Color Vision sub-modes
                lens_btns = page.locator("div.empathy-ribbon button.persona-pill[role='radio']")
                count = await lens_btns.count()
                assert count == 10, f"Expected 10 disability lens radio buttons, found {count}"
                for i in range(count):
                    await lens_btns.nth(i).click()
                    await page.wait_for_timeout(60)
                # Verify Deuteranopia / Protanopia / Tritanopia toggle on color_blind
                cb_btn = page.get_by_role("radio", name="Color Blind")
                await cb_btn.click()
                for sub in ("Deut", "Prot", "Trit"):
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
                interactive_checks.append(f"mobile_sheets@{theme} (top={stage_top}px viol={len(m_viol)})")
                await ctx_mob.close()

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
