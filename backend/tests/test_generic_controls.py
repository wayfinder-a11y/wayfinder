"""Custom controls must be found on any site, without class names from the demos."""
from __future__ import annotations

import re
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
<div id="sold" role="button" aria-disabled="true" style="cursor:pointer;width:120px;height:40px">Blue, sold out</div>
<div id="bare" aria-disabled="true" style="cursor:pointer;width:120px;height:40px">Red, sold out</div>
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
        ("#bare", "non_semantic_clickable"),  # no role, so nobody hears that it is a disabled control
    }


def test_checks_do_not_name_demo_classes():
    extension = (ROOT / "extension" / "content" / "patcher.js").read_text(encoding="utf-8")
    for name in (".x-btn", ".pay-btn", ".day-cell", ".subtle-hint", "promo-overlay", ".menu-trigger"):
        assert name not in DOM_PROBE_SCRIPT
        assert name not in extension


def test_heal_prompt_does_not_name_demo_parts():
    source = (ROOT / "backend" / "app" / "engines" / "direct_gemini.py").read_text(encoding="utf-8")
    prompt = source[source.index("async def synthesize_patch(") : source.index("async def synthesize_speech(")]
    for demo in (ROOT / "backend" / "app" / "demos").glob("*.html"):
        for name in re.findall(r'\bid="([a-z]+-[a-z-]+)"', demo.read_text(encoding="utf-8")):
            assert f"#{name}" not in prompt, f"{name} from {demo.name}"
    for name in (".day-cell", ".promo-overlay", ".legend-dot", ".menu-trigger", "cookie banner"):
        assert name not in prompt


@pytest.mark.asyncio
async def test_probe_finds_the_barriers_on_the_held_out_page():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.goto((ROOT / "backend" / "tests" / "fixtures" / "heldout_library.html").as_uri())
        result = await page.evaluate(DOM_PROBE_SCRIPT)
        await browser.close()
    kinds = {i["kind"] for i in result["issues"]}
    clickable = {i["text"] for i in result["issues"] if i["kind"] == "non_semantic_clickable"}
    assert "Reserve room" in clickable  # six similar room buttons must not push the submit button off the list
    assert {"non_semantic_clickable", "unlabeled_control", "tiny_target", "low_contrast", "heading_hierarchy"} <= kinds


@pytest.mark.asyncio
async def test_selectors_find_the_same_element_after_a_reload():
    url = (ROOT / "backend" / "tests" / "fixtures" / "heldout_library.html").as_uri()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.goto(url)
        first = await page.evaluate(DOM_PROBE_SCRIPT)
        await page.reload()
        again = await page.evaluate(
            """(issues) => issues.map((i) => {
                const all = document.querySelectorAll(i.selector);
                return [i.selector, all.length, all[0]?.tagName.toLowerCase() === i.tag];
            })""",
            first["issues"],
        )
        await browser.close()
    assert len(again) > 10
    assert [row for row in again if row[1:] != [1, True]] == []
    assert "data-wf-id" not in first["compact_html"]
