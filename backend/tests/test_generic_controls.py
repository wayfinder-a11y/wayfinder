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
    for name in (".legend-dot", ".x-btn", ".pay-btn", ".day-cell", ".subtle-hint", "promo-overlay", ".menu-trigger"):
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


@pytest.mark.asyncio
async def test_correct_patterns_give_no_findings():
    """Labels, summaries, cards, Tab stops of widgets, and named icons once gave 21 false findings on this page."""
    html = (ROOT / "backend" / "tests" / "fixtures" / "good_patterns.html").read_text(encoding="utf-8")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        app = await page.evaluate(DOM_PROBE_SCRIPT)
        await page.evaluate("() => { window.chrome = { runtime: { onMessage: { addListener: (fn) => { window.__wfHandler = fn; } } } }; }")
        await page.add_script_tag(content=(ROOT / "extension" / "content" / "patcher.js").read_text(encoding="utf-8"))
        extension = await page.evaluate("() => new Promise((res) => window.__wfHandler({ type: 'wf_probe' }, null, res))")
        await browser.close()
    assert [(i["selector"], i["kind"]) for i in app["issues"]] == []
    assert [(i["selector"], i["kind"]) for i in extension["issues"]] == []


@pytest.mark.asyncio
async def test_wrong_use_of_the_same_patterns_is_still_found():
    html = """<!doctype html><html lang="en"><head><title>t</title><style>div,i,a{display:block} .s{width:18px;height:18px}</style></head><body><main><h1>t</h1>
<div id="card" onclick="1" style="cursor:pointer;width:200px;height:60px">Open <button>Like this</button></div>
<div role="menu" id="menu"><div role="menuitem" id="item" style="cursor:pointer;height:30px">Delete</div></div>
<input id="field" placeholder="City" style="height:30px">
<button id="near1" aria-label="One" class="s"></button><button id="near2" aria-label="Two" class="s"></button>
<button id="alone" aria-label="Alone" class="s" style="display:block;margin:60px"></button></main></body></html>"""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        issues = (await page.evaluate(DOM_PROBE_SCRIPT))["issues"]
        await browser.close()
    found = {(i["selector"], i["kind"]): i["detail"] for i in issues}
    assert ("#card", "non_semantic_clickable") in found
    assert ("#item", "non_semantic_clickable") in found
    assert ("#field", "unlabeled_control") in found
    assert "below 24×24px minimum" in found["#near1", "tiny_target"] and "below 24×24px minimum" in found["#near2", "tiny_target"]
    assert "hard to hit with a tremor" in found["#alone", "tiny_target"]


def test_extension_uses_the_same_rules():
    from app.color_rules import COLOR_RULES_JS
    from app.control_rules import CONTROL_RULES_JS

    extension = (ROOT / "extension" / "content" / "patcher.js").read_text(encoding="utf-8")
    assert CONTROL_RULES_JS in extension
    assert COLOR_RULES_JS in extension
