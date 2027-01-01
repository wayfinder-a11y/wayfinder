#!/usr/bin/env python3
"""Deterministic post-deploy smoke test for Wayfinder (HTTP + 390x844 mobile Playwright)."""
from __future__ import annotations

import argparse
import asyncio
import sys

import httpx

PUBLIC_ROUTES = ["/", "/studio", "/cabinet", "/impact", "/how-it-works", "/extension", "/brand"]


def run_http_checks(base: str) -> None:
    with httpx.Client(timeout=20.0, follow_redirects=True) as c:
        r_health = c.get(f"{base}/api/health")
        assert r_health.status_code == 200, f"/api/health returned {r_health.status_code}"
        health = r_health.json()
        assert health.get("status") == "ok", f"Unhealthy status: {health}"
        assert health.get("chromium_ready") is True, f"chromium_ready is not true: {health}"
        assert health.get("gemini_configured") is True, f"gemini_configured is not true: {health}"
        print(f"OK /api/health (chromium_ready=true, gemini_configured=true)")

        r_fb = c.get(f"{base}/api/firebase-config")
        assert r_fb.status_code == 200, f"/api/firebase-config returned {r_fb.status_code}"
        assert r_fb.json().get("enabled") is True, "Firebase config not enabled"
        print("OK /api/firebase-config (enabled=true)")

        r_prov = c.get(f"{base}/api/cabinet/vcs/providers")
        assert r_prov.status_code == 200, f"/api/cabinet/vcs/providers returned {r_prov.status_code}"
        prov = r_prov.json()
        cb_url = str((prov.get("github_app") or {}).get("callback_url") or "")
        assert cb_url.startswith(base), f"Unexpected GitHub App callback_url: {cb_url} (expected prefix {base})"
        print(f"OK /api/cabinet/vcs/providers (github_app.enabled={prov['github_app'].get('enabled')})")

        r_unauth = c.get(f"{base}/api/cabinet/sites")
        assert r_unauth.status_code == 401, f"Expected 401 for unauth /api/cabinet/sites, got {r_unauth.status_code}"
        print("OK /api/cabinet/sites unauth -> 401")

        for route in PUBLIC_ROUTES:
            rr = c.get(f"{base}{route}")
            assert rr.status_code == 200, f"{route} returned {rr.status_code}"
        print(f"OK {len(PUBLIC_ROUTES)} public routes -> 200")

        r_zip = c.get(f"{base}/downloads/wayfinder-extension.zip")
        assert r_zip.status_code == 200, f"extension zip returned {r_zip.status_code}"
        assert len(r_zip.content) > 10_000, f"extension zip unexpectedly small: {len(r_zip.content)} bytes"
        assert r_zip.content[:2] == b"PK", "extension download is not a valid ZIP archive"
        print(f"OK /downloads/wayfinder-extension.zip ({len(r_zip.content)} bytes)")


async def run_mobile_checks(base: str) -> None:
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch()
        try:
            ctx = await browser.new_context(viewport={"width": 390, "height": 844})
            page = await ctx.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda err: errors.append(f"pageerror: {err}"))
            page.on(
                "console",
                lambda msg: errors.append(f"console.{msg.type}: {msg.text}")
                if msg.type == "error" and "ERR_CONNECTION_REFUSED" not in msg.text
                else None,
            )

            for route in ("/", "/studio"):
                await page.goto(f"{base}{route}", wait_until="networkidle", timeout=30000)
                ovf = await page.evaluate(
                    "() => Math.max(0, document.documentElement.scrollWidth - window.innerWidth)"
                )
                assert ovf <= 2, f"Horizontal overflow on {route} at 390x844: {ovf}px"

            # Verify mobile Auth dialog layout (tabs + icon button width)
            await page.locator("button.mobile-sheet-trigger").first.click()
            await page.locator("dialog.mobile-sheet-dialog[open]").wait_for(state="visible", timeout=5000)
            await page.get_by_role("button", name="Auth & Secrets (Optional)").click()
            await page.locator("dialog.auth-dialog[open] .auth-kv-row .icon-btn").first.wait_for(
                state="visible", timeout=5000
            )
            metrics = await page.evaluate(
                """() => {
                    const dlg = document.querySelector('dialog.auth-dialog[open]');
                    const tabs = dlg.querySelector('.auth-tabs');
                    const icon = dlg.querySelector('.auth-kv-row .icon-btn');
                    return {
                        tabsH: Math.round(tabs.getBoundingClientRect().height),
                        iconW: Math.round(icon.getBoundingClientRect().width),
                        ovf: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
                    };
                }"""
            )
            assert metrics["tabsH"] >= 44, f"Mobile .auth-tabs too short: {metrics}"
            assert 0 < metrics["iconW"] <= 56, f"Mobile trash button stretched: {metrics}"
            assert metrics["ovf"] <= 2, f"Mobile auth dialog overflow: {metrics}"
            assert not errors, f"Console/page errors detected: {errors}"
            print(
                f"OK 390x844 mobile Playwright (tabsH={metrics['tabsH']}px, iconW={metrics['iconW']}px, ovf={metrics['ovf']}px, errors=0)"
            )
        finally:
            await browser.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Wayfinder live deployment smoke check")
    parser.add_argument("--url", default="https://wayfinder.cloud.run", help="Base URL to verify")
    parser.add_argument("--skip-browser", action="store_true", help="Run HTTP checks only")
    args = parser.parse_args()

    base = args.url.strip().rstrip("/")
    print(f"Running Wayfinder smoke checks against {base}...")
    run_http_checks(base)
    if not args.skip_browser:
        asyncio.run(run_mobile_checks(base))
    print("SMOKE CHECK PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
