"""A repair that observes its own changes must not hang the page. Gemini wrote such a repair in a live run."""
import pytest
from playwright.async_api import async_playwright

from app.drivers.playwright_cdp import INJECT_PATCH_JS
from app.observer_guard import guard_observers
from app.patch_safety import validate_patch_safety

PAGE = """<!doctype html><html lang="en"><head><title>Dates</title></head><body><main><h1>Dates</h1>
<div id="grid"></div><script>
  function render() {
    const grid = document.getElementById("grid");
    grid.textContent = "";
    for (const day of [1, 2]) {
      const button = document.createElement("button");
      button.textContent = String(day);
      button.onclick = render;
      grid.appendChild(button);
    }
  }
  render();
</script></main></body></html>"""

MARK = """function sync() {
  document.querySelectorAll("#grid button").forEach((cell) => {
    let mark = cell.querySelector(".mark");
    if (!mark) { mark = document.createElement("span"); mark.className = "mark"; cell.appendChild(mark); }
    mark.textContent = "✓";
  });
}
sync();
"""
LOOPS = {
    "own changes": MARK + "new MutationObserver(sync).observe(document.getElementById('grid'), { childList: true, subtree: true });",
    "window name": MARK + "new window.MutationObserver(sync).observe(document.getElementById('grid'), { childList: true, subtree: true });",
    "two observers": MARK
    + "for (let i = 0; i < 2; i++) new MutationObserver(() => sync()).observe(document.getElementById('grid'), { childList: true, subtree: true });",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("js", LOOPS.values(), ids=LOOPS.keys())
async def test_repair_that_observes_its_own_changes_does_not_hang_the_page(js: str):
    safe, problems, _, js = validate_patch_safety("", guard_observers(js))
    assert safe, problems
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page()
        page.set_default_timeout(4000)
        await page.set_content(PAGE)
        await page.evaluate(INJECT_PATCH_JS, ["", js])
        await page.locator("#grid button").first.click(timeout=4000)  # the page draws its dates again, without marks
        await page.wait_for_function("document.querySelectorAll('#grid .mark').length === 2", timeout=4000)
        await browser.close()


def test_code_without_an_observer_stays_the_same_and_the_guard_is_added_once():
    assert guard_observers("sync();") == "sync();"
    once = guard_observers(LOOPS["own changes"])
    assert guard_observers(once) == once
