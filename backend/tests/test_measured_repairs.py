"""The server repairs a hidden name or a heading gap that the AI patch left open, on the real page and through the patch filter."""
import pytest
from playwright.async_api import async_playwright

from app.drivers.page_scripts import DOM_PROBE_SCRIPT, INJECT_PATCH_JS
from app.models import DOMProbeFacts, DOMProbeIssue
from app.run_helpers import measured_repairs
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


@pytest.mark.asyncio
async def test_measured_repairs_reach_the_findings_after_the_short_list():
    """The list shows 8 findings of one kind. A page with 30 small links must not need four repairs."""
    links = "".join(f'<div style="display:inline"><a href="#{n}" class="p{n}" style="font-size:9px">{n}</a> </div>' for n in range(30))
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(f"<!doctype html><html lang='en'><head><title>Pages</title></head><body><main><h1>Pages</h1>{links}</main></body></html>")

        async def probe() -> DOMProbeFacts:
            raw = await page.evaluate(DOM_PROBE_SCRIPT)
            return DOMProbeFacts(**{key: [DOMProbeIssue(**i) for i in raw[key]] for key in ("issues", "unlisted")})

        before = await probe()
        assert [len([i for i in found if i.kind == "tiny_target"]) for found in (before.issues, before.unlisted)] == [8, 22]
        _, js = measured_repairs(before)
        safe, problems, css, js = validate_patch_safety("", js)
        assert safe, problems
        await page.evaluate(INJECT_PATCH_JS, [css, js])
        after = await probe()
        assert not [i for i in [*after.issues, *after.unlisted] if i.kind == "tiny_target"]
        await browser.close()
