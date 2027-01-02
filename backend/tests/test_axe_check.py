"""axe-core is a second check that is not our code. It must see real errors, leave the page alone, and never stop an audit."""
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

from app.drivers import playwright_cdp
from app.drivers.playwright_cdp import AXE_FILE, PlaywrightCDPSession

BAD = '<!doctype html><html lang="en"><title>Shop</title><main><h1>Shop</h1><button></button><img src="data:,"><input></main></html>'
GOOD = '<!doctype html><html lang="en"><title>Shop</title><main><h1>Shop</h1><button>Buy</button></main></html>'


async def _count(html: str) -> tuple[int | None, str]:
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        try:
            context = await browser.new_context()
            page = await context.new_page()
            await page.set_content(html)
            count = await PlaywrightCDPSession(context, page).count_axe_failures()
            return count, await page.evaluate("typeof window.axe")
        finally:
            await browser.close()


@pytest.mark.asyncio
async def test_axe_counts_the_elements_with_an_error_and_leaves_nothing_in_the_page():
    assert await _count(BAD) == (3, "undefined")
    assert await _count(GOOD) == (0, "undefined")


@pytest.mark.asyncio
async def test_a_page_cannot_give_a_false_answer():
    fake = "<script>window.axe = { run: async () => ({ violations: [] }) }; Object.freeze(window.axe)</script>"
    assert await _count(BAD + fake) == (3, "object")


@pytest.mark.asyncio
async def test_no_answer_is_not_zero(monkeypatch):
    monkeypatch.setattr(playwright_cdp, "AXE_LIMIT_S", 0.0001)
    assert (await _count(BAD))[0] is None


def test_the_copy_of_axe_is_the_file_of_the_npm_package():
    package = Path(__file__).resolve().parents[2] / "frontend" / "node_modules" / "axe-core" / "axe.min.js"
    if not package.exists():
        pytest.skip("The npm packages are not installed")
    assert AXE_FILE.read_bytes() == package.read_bytes()
