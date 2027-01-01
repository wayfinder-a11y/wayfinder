"""Custom controls must be found on any site, without class names from the demos."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.drivers.playwright_cdp import DOM_PROBE_SCRIPT

PAGE = """<!doctype html><html lang="en"><head><title>Shop</title></head><body><main><h1>Shop</h1>
<div id="buy" style="cursor:pointer;width:120px;height:40px"><span id="inner">Buy now</span></div>
<div id="close" style="cursor:pointer;width:16px;height:16px">×</div>
<p id="copy">Normal text.</p></main></body></html>"""


@pytest.mark.asyncio
async def test_probe_finds_custom_controls_by_behavior():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(PAGE)
        result = await page.evaluate(DOM_PROBE_SCRIPT)
        await browser.close()
    found = {(i["selector"], i["kind"]) for i in result["issues"]}
    assert found == {
        ("#buy", "non_semantic_clickable"),
        ("#close", "non_semantic_clickable"),
        ("#close", "unlabeled_control"),
        ("#close", "tiny_target"),
    }


def test_checks_do_not_name_demo_classes():
    extension = (ROOT / "extension" / "content" / "patcher.js").read_text(encoding="utf-8")
    for name in (".x-btn", ".pay-btn", ".day-cell", ".subtle-hint", "promo-overlay", ".menu-trigger"):
        assert name not in DOM_PROBE_SCRIPT
        assert name not in extension
