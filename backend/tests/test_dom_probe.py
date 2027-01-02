from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.drivers.page_scripts import DOM_PROBE_SCRIPT


BROKEN_FIXTURE = """<!doctype html>
<html>
<head>
  <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no" />
  <style>
    @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
    .ticker { animation: spin 2s linear infinite; width: 40px; height: 40px; background: #1d4ed8; }
    .menu .panel { display: none; }
    .menu:hover .panel { display: block; }
    p { color: #111827; }
    p a { color: #1d4ed8; text-decoration: none; }
    .k { display: inline-block; width: 12px; height: 12px; } .ok { background: #16a34a; } .no { background: #dc2626; }
    .wide { width: 1600px; height: 20px; }
  </style>
</head>
<body>
  <h1>Heading One</h1>
  <h3>Skipped Heading Three</h3>
  <div id="dup">First</div>
  <div id="dup">Second</div><p aria-describedby="dup">Text</p>
  <label for="ghost-input">Orphan label</label>
  <button aria-labelledby="missing-aria-id">Save</button>
  <p>Read our <a href="/terms">terms</a> here.</p>
  <div><span><i class="k ok"></i>Free</span> <span><i class="k no"></i>Taken</span></div>
  <div class="seats"><b class="ok">1</b><b class="no">2</b><b class="ok">3</b><b class="no">4</b></div>
  <video autoplay width="200" height="100"></video>
  <div class="ticker"></div>
  <div class="menu"><span>Menu</span><div class="panel">Item</div></div>
  <div class="wide">Wide content</div>
</body>
</html>"""

ACCESSIBLE_FIXTURE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Accessible Reference Page</title>
  <style>
    body { font-family: sans-serif; background: #ffffff; color: #111827; margin: 0; padding: 20px; }
    p a { color: #1d4ed8; text-decoration: underline; }
    .menu .panel { display: none; }
    .menu:hover .panel, .menu:focus-within .panel { display: block; }
    button, input { min-width: 44px; min-height: 44px; padding: 8px 12px; }
    button { background: #1d4ed8; color: #ffffff; border: 0; }
    button:focus-visible { outline: 3px solid #2563eb; outline-offset: 2px; }
  </style>
</head>
<body>
  <main>
    <h1>Welcome</h1>
    <h2 id="details-heading">Order Details</h2>
    <p>Read our <a href="/terms">terms of service</a> before submitting.</p>
    <label for="email">Email address</label>
    <input id="email" type="email" />
    <button type="button" id="submit" aria-labelledby="submit details-heading">Submit</button>
    <div class="menu"><button type="button">Options</button><div class="panel"><a href="/a">A</a></div></div>
  </main>
</body>
</html>"""


@pytest.mark.asyncio
async def test_dom_probe_catches_all_nine_new_wcag_rules():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(BROKEN_FIXTURE)
        timings = []
        for _ in range(3):  # best of three, so that a busy test machine does not fail the speed check
            t0 = time.perf_counter()
            res = await page.evaluate(DOM_PROBE_SCRIPT)
            timings.append((time.perf_counter() - t0) * 1000)
        probe_ms = min(timings)
        await browser.close()

    kinds = {i["kind"] for i in res["issues"]}
    expected = {
        "heading_hierarchy",
        "duplicate_id",
        "broken_aria_ref",
        "missing_lang_or_title",
        "color_only_indicator",
        "uncaptioned_media",
        "uncontrolled_motion",
        "reflow_or_zoom_lock",
        "hover_only_content",
    }
    missing = expected - kinds
    assert not missing, f"Missing expected DOM probe kinds: {missing} (got {sorted(kinds)})"
    assert probe_ms < 100.0, f"DOM probe too slow: {probe_ms:.1f}ms"


@pytest.mark.asyncio
async def test_dom_probe_zero_false_positives_on_accessible_fixture():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(ACCESSIBLE_FIXTURE)
        res = await page.evaluate(DOM_PROBE_SCRIPT)
        await browser.close()

    assert res["issues"] == [], f"Unexpected false positives: {res['issues']}"


@pytest.mark.asyncio
async def test_audit_reduced_motion_catches_ignoring_animation_and_respects_media_query():
    from app.drivers.playwright_cdp import PlaywrightCDPSession

    html = """<!doctype html><html lang="en"><head><title>Motion Test</title><style>
      @keyframes slide { from { transform: translateX(0); } to { transform: translateX(20px); } }
      .bad-spin { width: 40px; height: 40px; background: #2563eb; animation: slide 1.5s infinite; }
      .good-spin { width: 40px; height: 40px; background: #10b981; animation: slide 1.5s infinite; }
      @media (prefers-reduced-motion: reduce) {
        .good-spin { animation: none !important; }
      }
    </style></head><body><main><h1>Motion</h1><div class="bad-spin"></div><div class="good-spin"></div></main></body></html>"""

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await b.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        await page.set_content(html)
        sess = PlaywrightCDPSession(ctx, page)
        offenders = await sess.audit_reduced_motion()
        await ctx.close()
        await b.close()

    selectors = [o["selector"] for o in offenders]
    assert ".bad-spin" in selectors, offenders
    assert ".good-spin" not in selectors, offenders


@pytest.mark.asyncio
async def test_audit_reflow_overflow_catches_fixed_width_and_zoom_lock():
    from app.drivers.playwright_cdp import PlaywrightCDPSession

    html = """<!doctype html><html lang="en"><head>
      <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no" />
      <title>Reflow Test</title>
      <style>
        .fixed-table { width: 980px; height: 40px; background: #e5e7eb; }
      </style>
    </head><body><main><h1>Wide</h1><div class="fixed-table">Wide table</div></main></body></html>"""

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await b.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        await page.set_content(html)
        sess = PlaywrightCDPSession(ctx, page)
        offenders = await sess.audit_reflow_overflow(narrow_width=640)
        restored_size = page.viewport_size
        await ctx.close()
        await b.close()

    selectors = [o["selector"] for o in offenders]
    assert "meta[name='viewport']" in selectors, offenders
    assert "html" in selectors, offenders
    assert restored_size == {"width": 1280, "height": 800}, restored_size


@pytest.mark.asyncio
async def test_media_hub_demo_barriers_and_registration_flow():
    from app.config import DEMOS_DIR
    from app.drivers.playwright_cdp import PlaywrightCDPSession

    html = (DEMOS_DIR / "media_hub.html").read_text(encoding="utf-8")
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await b.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        await page.set_content(html)

        probe = await page.evaluate(DOM_PROBE_SCRIPT)
        kinds = {i["kind"] for i in probe["issues"]}
        for need in ("uncaptioned_media", "uncontrolled_motion", "reflow_or_zoom_lock", "heading_hierarchy", "missing_alt"):
            assert need in kinds, f"media_hub missing {need}; got {sorted(kinds)}"

        sess = PlaywrightCDPSession(ctx, page)
        motion_offenders = await sess.audit_reduced_motion()
        assert any(".ticker-track" in o["selector"] or ".live-badge" in o["selector"] for o in motion_offenders), motion_offenders

        reflow_offenders = await sess.audit_reflow_overflow(narrow_width=640)
        reflow_selectors = [o["selector"] for o in reflow_offenders]
        assert "meta[name='viewport']" in reflow_selectors and "html" in reflow_selectors, reflow_offenders

        # Registration completion flow works
        await page.fill("#reg-name", "Jordan Lee")
        await page.fill("#reg-email", "jordan@example.com")
        await page.click("#register-btn")
        msg = await page.locator("#registration-confirmed").inner_text()
        assert "Registration Confirmed" in msg and "Jordan Lee" in msg

        await ctx.close()
        await b.close()


@pytest.mark.asyncio
async def test_dom_probe_honors_aria_level_for_heading_hierarchy():
    html = """<!doctype html><html lang="en"><head><title>ARIA Headings</title></head>
    <body><main>
      <h1>Main Title</h1>
      <h3 role="heading" aria-level="2">Patched Section Heading</h3>
      <h4 role="heading" aria-level="3">Subsection</h4>
    </main></body></html>"""
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await b.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        probe = await page.evaluate(DOM_PROBE_SCRIPT)
        await b.close()
    heading_issues = [i for i in probe["issues"] if i["kind"] == "heading_hierarchy"]
    assert heading_issues == [], heading_issues


@pytest.mark.asyncio
async def test_dom_probe_nested_media_hover_and_aria_hidden_focusable():
    html = """<!doctype html><html lang="en"><head><title>Pass A</title><style>
      .tip .body { display: none; }
      @media (hover: hover) {
        .tip:hover .body { display: block; }
      }
      button { min-width: 44px; min-height: 44px; }
    </style></head><body><main>
      <h1>Nested Probe</h1>
      <div class="tip"><span>Info</span><div class="body">Details</div></div>
      <div aria-hidden="true">
        <button id="bad-hidden-btn" type="button">Trapped</button>
        <button id="ok-hidden-btn" type="button" tabindex="-1">Ignored</button>
      </div>
    </main></body></html>"""
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await b.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        probe = await page.evaluate(DOM_PROBE_SCRIPT)
        await b.close()

    issues = probe["issues"]
    assert any(i["kind"] == "hover_only_content" and ".tip:hover" in i["detail"] for i in issues), issues
    hidden_issues = [i for i in issues if i["kind"] == "aria_hidden_focusable"]
    assert any("#bad-hidden-btn" in i["selector"] for i in hidden_issues), hidden_issues
    assert not any("#ok-hidden-btn" in i["selector"] for i in hidden_issues), hidden_issues



@pytest.mark.asyncio
async def test_color_marks_are_found_on_any_page_but_not_beside_text():
    """The rule must not depend on a class name, and a mark with text beside it is not a barrier."""
    html = """<!doctype html><html lang="en"><head><title>Servers</title><style>
      i { display: inline-block; width: 10px; height: 10px; border-radius: 50%; }
      .g { background: #16a34a; } .r { background: #dc2626; }
      .sym::before { content: "✓"; font-size: 9px; }
    </style></head><body><main><h1>Servers</h1>
      <table><tr><td>api</td><td><i id="lone-a" class="g"></i></td></tr>
             <tr><td>web</td><td><i id="lone-b" class="r"></i></td></tr>
             <tr><td>db</td><td><i id="symbol" class="g sym"></i></td></tr></table>
      <p><i id="texted" class="g status-dot"></i> Online</p>
      <div><i id="deco-a" class="r"></i><i id="deco-b" class="g"></i></div>
    </main></body></html>"""
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await b.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        probe = await page.evaluate(DOM_PROBE_SCRIPT)
        await b.close()

    found = {i["selector"] for i in probe["issues"] if i["kind"] == "color_only_indicator"}
    assert found == {"#lone-a", "#lone-b"}, probe["issues"]


@pytest.mark.asyncio
async def test_color_key_is_found_only_when_the_items_have_no_other_sign():
    """The key itself has words. The barrier is in the items that it explains, so the repair must change the items."""
    key = '<p><i id="free" class="k g"></i>Free</p><p><i id="taken" class="k r"></i>Taken</p>'
    page_html = """<!doctype html><html lang="en"><head><title>Seats</title><style>
      .k {{ display: inline-block; width: 10px; height: 10px; }} .g {{ background: #16a34a; }} .r {{ background: #dc2626; }}
      li {{ display: inline-block; width: 40px; height: 40px; }} {css}
    </style></head><body><main><h1>Seats</h1><section>{key}</section><ul>{items}</ul></main></body></html>"""
    seats = '<li class="g">1</li><li class="r">2</li><li class="g">3</li><li class="r">4</li>'
    cases = {
        "no sign": ("", seats, {"#free", "#taken"}),
        "strikethrough": ("li.r { text-decoration: line-through; }", seats, set()),
        "generated symbol": ("li.r::after { content: '✕'; }", seats, set()),
        "words": ("", seats.replace("2<", "2 taken<").replace("4<", "4 taken<"), set()),
        "no items in these colors": ("", "<li>1</li><li>2</li><li>3</li><li>4</li>", set()),
    }
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await b.new_page(viewport={"width": 1280, "height": 800})
        for name, (css, items, expected) in cases.items():
            await page.set_content(page_html.format(css=css, key=key, items=items))
            probe = await page.evaluate(DOM_PROBE_SCRIPT)
            assert {i["selector"] for i in probe["issues"] if i["kind"] == "color_only_indicator"} == expected, name
        await b.close()
