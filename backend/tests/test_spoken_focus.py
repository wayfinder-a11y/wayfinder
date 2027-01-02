"""The Screen Reader lens says the name that a real browser gives to a control."""
import pytest
from playwright.async_api import async_playwright

from app.drivers.playwright_cdp import PlaywrightCDPSession
from app.run_helpers import focus_note, spoken_focus

PLACEHOLDER = "The name comes only from the placeholder. It disappears when you type."
CASES = [
    ('<input id="x" placeholder="Email for receipt">', "text field: Email for receipt", PLACEHOLDER),
    ('<input id="x">', "text field: no name", ""),
    ('<label for="x">Email</label><input id="x" placeholder="alex@example.com">', "text field: Email", ""),
    ('<input id="x" title="Search the shop" placeholder="Shoes">', "text field: Search the shop", ""),
    ('<input id="x" type="submit" value="Pay">', "button: Pay", ""),
    ('<label><input id="x" type="checkbox"> Renew</label>', "checkbox: Renew", ""),
    ('<button id="x" style="outline:none">Keep Offer</button>', "button: Keep Offer", "The focus is not visible."),
    ('<a id="x" href="#a">Plans</a>', "link: Plans", ""),
]


@pytest.mark.asyncio
async def test_the_lens_says_the_name_from_the_accessibility_tree():
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        try:
            context = await browser.new_context()
            page = await context.new_page()
            session = PlaywrightCDPSession(context, page)
            for html, spoken, note in CASES:
                await page.set_content(f"<!doctype html><title>Shop</title><main>{html}</main>")
                assert spoken_focus(await session.probe_dom(), on_page=" (press Tab)") == "Document: Shop (press Tab)"
                await page.focus("#x")
                probe = await session.probe_dom()
                assert (spoken_focus(probe, on_page=""), focus_note(probe)) == (spoken, note), html
                # The same name as in the accessibility tree of Chromium
                name = (await session._spoken_focus()).rpartition(", ")[0]
                assert name == (probe.active_name or "No name"), html
        finally:
            await browser.close()
