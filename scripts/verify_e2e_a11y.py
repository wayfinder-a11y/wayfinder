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

ROUTES = ["/", "/studio", "/how-it-works", "/extension", "/brand"]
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
            await browser.close()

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
