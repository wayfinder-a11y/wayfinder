"""The server repairs a hidden name or a heading gap that the AI patch left open, on the real page and through the patch filter."""
import pytest
from playwright.async_api import async_playwright

from app.drivers.playwright_cdp import DOM_PROBE_SCRIPT, INJECT_PATCH_JS
from app.models import DOMProbeFacts, DOMProbeIssue
from app.orchestrator import measured_repairs
from app.patch_safety import validate_patch_safety

PAGE = """<!doctype html><html lang="en"><head><title>Seats</title></head><body><main>
  <h1>Seats</h1><div class="card"><div role="heading" aria-level="4">Order</div></div>
  <label for="name">Full name</label><input id="name" aria-label="Your attendee details" />
  <button id="save" aria-label="Submit form">Save changes</button>
  <button id="del" aria-label="Delete invoice 12">Delete</button>
</main></body></html>"""


@pytest.mark.asyncio
async def test_measured_repairs_close_names_and_heading_gaps():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(PAGE)

        async def probe() -> DOMProbeFacts:
            return DOMProbeFacts(issues=[DOMProbeIssue(**i) for i in (await page.evaluate(DOM_PROBE_SCRIPT))["issues"]])

        targets = {"label_in_name", "heading_hierarchy"}
        before = await probe()
        assert sorted(i.kind for i in before.issues if i.kind in targets) == ["heading_hierarchy", "label_in_name", "label_in_name"]

        _, js = measured_repairs(before)
        safe, problems, css, js = validate_patch_safety("", js)
        assert safe, problems
        await page.evaluate(INJECT_PATCH_JS, [css, js])

        assert not targets & {i.kind for i in (await probe()).issues}
        assert await page.get_by_role("textbox", name="Full name", exact=True).count() == 1
        assert await page.get_by_role("button", name="Save changes", exact=True).count() == 1
        assert await page.get_by_role("button", name="Delete invoice 12").count() == 1  # correct before, so not changed
        assert await page.get_by_role("heading", name="Order", level=2).count() == 1
        await browser.close()
