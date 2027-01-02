from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import DEMOS_DIR
from app.drivers.playwright_cdp import ARIA_LIMIT, PlaywrightCDPSession
from app.models import DOMProbeFacts
from app.run_helpers import add_keyboard_trap, measured_repairs


ACCESSIBLE_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Keyboard Accessible Page</title>
  <style>
    button, a { display: inline-block; margin: 12px; padding: 10px 16px; }
    button:focus-visible, a:focus-visible { outline: 3px solid #2563eb; outline-offset: 2px; }
  </style>
</head>
<body>
  <main>
    <h1>Demo</h1>
    <button id="b1" type="button">One</button>
    <a id="l1" href="#next">Two</a>
    <button id="b2" type="button">Three</button>
  </main>
</body>
</html>"""


@pytest.mark.asyncio
async def test_keyboard_audit_detects_real_nimbus_cookie_trap_and_skipped_controls():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        await page.set_content((DEMOS_DIR / "saas_billing.html").read_text(encoding="utf-8"))
        sess = PlaywrightCDPSession(ctx, page)
        audit = await sess.audit_keyboard_navigation(max_tabs=12)
        await ctx.close()
        await browser.close()

    assert audit.focus_trap_detected is True, audit
    assert "#cookie-prefs" in audit.trap_selectors or "#cookie-accept" in audit.trap_selectors, audit
    assert len(audit.invisible_focus_selectors) >= 1, audit
    assert len(audit.skipped_clickable_selectors) >= 1, audit
    assert audit.duration_ms < 2500, audit


@pytest.mark.asyncio
async def test_keyboard_audit_detects_checkout_and_civic_barriers():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        for demo, expect_skipped in [("checkout.html", True), ("civic_portal.html", False)]:
            ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
            page = await ctx.new_page()
            await page.set_content((DEMOS_DIR / demo).read_text(encoding="utf-8"))
            sess = PlaywrightCDPSession(ctx, page)
            audit = await sess.audit_keyboard_navigation(max_tabs=12)
            await ctx.close()

            assert audit.tab_stops_visited >= 1, (demo, audit)
            assert len(audit.invisible_focus_selectors) >= 1, (demo, audit)
            if expect_skipped:
                assert len(audit.skipped_clickable_selectors) >= 1, (demo, audit)
            assert audit.duration_ms < 2500, (demo, audit)
        await browser.close()


@pytest.mark.asyncio
async def test_keyboard_audit_clean_on_accessible_page():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        await page.set_content(ACCESSIBLE_HTML)
        sess = PlaywrightCDPSession(ctx, page)
        audit = await sess.audit_keyboard_navigation(max_tabs=8)
        await ctx.close()
        await browser.close()

    assert audit.focus_trap_detected is False, audit
    assert audit.invisible_focus_selectors == [], audit
    assert audit.skipped_clickable_selectors == [], audit
    assert "#b1" in audit.tab_order_selectors and "#b2" in audit.tab_order_selectors, audit


@pytest.mark.asyncio
async def test_keyboard_audit_recognizes_border_color_focus_ring():
    html = """<!doctype html><html lang="en"><head><title>Border Focus</title><style>
      button { border: 2px solid #cbd5e1; background: #ffffff; padding: 10px 16px; outline: none; }
      #border-focus:focus { outline: none; border-color: #2563eb; }
      #no-focus:focus { outline: none; }
    </style></head><body><main>
      <h1>Focus Styles</h1>
      <button id="border-focus" type="button">Border Ring</button>
      <button id="no-focus" type="button">No Ring</button>
    </main></body></html>"""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        await page.set_content(html)
        sess = PlaywrightCDPSession(ctx, page)
        audit = await sess.audit_keyboard_navigation(max_tabs=4)
        await ctx.close()
        await browser.close()

    assert "#border-focus" not in audit.invisible_focus_selectors, audit
    assert "#no-focus" in audit.invisible_focus_selectors, audit


@pytest.mark.asyncio
@pytest.mark.parametrize(("presses", "skipped"), [(6, []), (30, ["#no-key"])])
async def test_controls_after_the_last_key_press_are_not_skipped(presses, skipped):
    links = "".join(f'<a href="#{n}">Link {n}</a> ' for n in range(10))
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        await page.set_content(f"""<!doctype html><html lang="en"><title>t</title><body>{links}
            <div id="key" onclick="1" tabindex="0">Can</div><div id="no-key" onclick="1">Cannot</div></body></html>""")
        audit = await PlaywrightCDPSession(ctx, page).audit_keyboard_navigation(max_tabs=presses)
        await browser.close()
    assert audit.skipped_clickable_selectors == skipped


TRAP = """<!doctype html><html lang="en"><title>t</title><body><a id="top" href="#1">Top</a><div id="box" {role}><button id="a">A</button><button id="b">B</button></div><a id="end" href="#2">End</a>
<script>document.getElementById("b").addEventListener("keydown", (e) => {{ if (e.key === "Tab") {{ e.preventDefault(); document.getElementById("a").focus(); }} }});</script></body></html>"""


@pytest.mark.asyncio
async def test_a_trap_is_a_finding_and_the_measured_repair_opens_it():
    """Gemini changed the tabindex of a trap in 6 of 6 repairs, but the key handler of the page still caught the Tab key."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        session = PlaywrightCDPSession(ctx, page)
        await page.set_content(TRAP.format(role=""))
        before = DOMProbeFacts()
        await add_keyboard_trap(session, before)
        css, js = measured_repairs(before)
        ok, notes, _ = await session.inject_patch(css, js)
        after = DOMProbeFacts()
        await add_keyboard_trap(session, after)
        await page.keyboard.press("Tab")
        first = await page.evaluate("document.activeElement.id")

        await page.set_content(TRAP.format(role='role="dialog" aria-modal="true" aria-label="Notice"'))
        dialog = DOMProbeFacts()
        await add_keyboard_trap(session, dialog)
        await browser.close()
    assert [(i.kind, i.selector) for i in before.issues] == [("keyboard_trap", "#a")]
    assert ok, notes
    assert after.issues == []
    assert first == "top"  # the check must not move the start of the Tab order
    assert dialog.issues == []


@pytest.mark.asyncio
async def test_the_simulated_user_hears_the_part_of_a_long_page_near_the_focus():
    links = "".join(f'<li><a id="a{n}" href="#{n}">Topic number {n}</a> Some text about this topic.</li>' for n in range(200))
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        session = PlaywrightCDPSession(page.context, page)
        await page.set_content(f"<main><h1>All topics</h1><ul>{links}</ul></main>")
        top = (await session.probe_dom()).aria_snapshot
        await page.focus("#a150")
        middle = (await session.probe_dom()).aria_snapshot
        await page.focus("#a199")
        end = (await session.probe_dom()).aria_snapshot
        await browser.close()

    assert "All topics" in top and "Topic number 3" in top and "Topic number 150" not in top
    assert "All topics" in middle and '"Topic number 150" [active]' in middle and "Topic number 158" in middle
    assert "Topic number 100" not in middle and "[ref=" not in middle
    assert '"Topic number 199" [active]' in end and not end.endswith("more content below")
    assert all(len(text) < ARIA_LIMIT + 100 for text in (top, middle, end))


@pytest.mark.asyncio
async def test_the_parts_of_a_video_or_a_date_field_are_not_a_trap():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        session = PlaywrightCDPSession(ctx, page)
        await page.set_content(
            "<main><button>Start</button><label>Day <input type='datetime-local'></label><video controls width='400'></video>"
            "<iframe title='Map' srcdoc='<button>1</button><button>2</button><button>3</button><button>4</button>'></iframe><button id='end'>End</button></main>"
        )
        probe = DOMProbeFacts()
        await add_keyboard_trap(session, probe)
        await browser.close()
    assert not probe.issues, probe.issues
    assert "#end" in probe.keyboard_audit.tab_order_selectors


@pytest.mark.asyncio
async def test_the_audit_lists_the_names_that_a_screen_reader_gets():
    html = "<body><button>\u00d7</button><button aria-label='Close offer'>\u00d7</button><input placeholder='Email'><div tabindex=0></div><a href='#a'>Help</a></body>"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await browser.new_context()
        page = await ctx.new_page()
        await page.set_content(html)
        audit = await PlaywrightCDPSession(ctx, page).audit_keyboard_navigation(max_tabs=12)
        await browser.close()
    assert audit.spoken_stops == ["\u00d7, button", "Close offer, button", "Email, text field", "No name, no role", "Help, link"]
