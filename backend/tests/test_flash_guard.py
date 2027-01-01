"""WCAG 2.3.1: the meter counts flashes without a paint, and the guard stops them. No test shows a flash on a screen."""
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

from app.drivers.playwright_cdp import DOM_PROBE_SCRIPT
from app.flash_guard import FLASH_GUARD_JS, FLASH_JS

PAGE = """<!doctype html><html lang="en"><head><title>Flash</title><style>
  body { margin: 0; background: #0f172a; color: #fff; }
  div { width: 600px; height: 60px; background: #fde047; color: #111; }
  @keyframes colors { 0%, 49% { background: #fde047; } 50%, 100% { background: #7f1d1d; } }
  @keyframes blink { 50% { opacity: 0; } }
  @keyframes soft { 50% { opacity: 0.97; } }
  @keyframes slide { to { transform: translateX(40px); } }
  @keyframes never { from { opacity: 1; } to { opacity: 0; } }
  #fast { animation: colors 0.2s infinite; }
  #opacity { animation: blink 0.25s step-start infinite; }
  #burst { animation: blink 0.2s linear 5; }
  #paused { animation: colors 0.2s infinite paused; }
  #alternate { animation: never 0.1s linear infinite alternate; }
  #slow { animation: colors 1s infinite; }
  #three { animation: colors 0.34s infinite; }
  #faint { animation: soft 0.2s infinite; }
  #moving { animation: slide 0.2s infinite; }
  #one-step { animation: never 0.2s step-end infinite; }
  #small { width: 100px; height: 60px; animation: colors 0.2s infinite; }
</style></head><body><main><h1>Flash</h1>
  <div id="fast">a</div><div id="opacity">b</div><div id="burst">c</div><div id="paused">d</div><div id="alternate">e</div>
  <div id="slow">f</div><div id="three">g</div><div id="faint">h</div><div id="moving">i</div><div id="one-step">j</div><div id="small">k</div>
</main></body></html>"""


async def _flashes(page) -> dict[str, float]:
    issues = (await page.evaluate(DOM_PROBE_SCRIPT))["issues"]
    return {i["selector"]: i["flash_rate"] for i in issues if i["kind"] == "flash_hazard"}


@pytest.mark.asyncio
async def test_meter_counts_flashes_and_guard_holds_them_until_the_repair():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 900})
        await page.add_init_script(FLASH_GUARD_JS)
        await page.route("http://flash.test/", lambda r: r.fulfill(body=PAGE, content_type="text/html"))
        await page.goto("http://flash.test/")
        await page.wait_for_timeout(300)

        found = await _flashes(page)
        assert set(found) == {"#fast", "#opacity", "#burst", "#paused", "#alternate"}
        assert found["#fast"] == 5 and found["#opacity"] == 4, found

        # The guard holds the dangerous animations only
        states = await page.evaluate(
            "() => Object.fromEntries(document.getAnimations().map((a) => [a.effect.target.id, a.playState]))"
        )
        assert {states[k] for k in ("fast", "opacity", "paused", "alternate")} == {"paused"}, states
        assert {states[k] for k in ("slow", "three", "faint", "moving")} == {"running"}, states

        # An animation from a script has no start event
        await page.evaluate("() => document.querySelector('#moving').animate([{opacity: 1}, {opacity: 0}, {opacity: 1}], {duration: 200, iterations: Infinity})")
        await page.wait_for_timeout(400)
        assert await page.evaluate("() => document.querySelector('#moving').getAnimations().some((a) => a.playState === 'paused')")

        # A slower animation is safe, so it plays again
        await page.add_style_tag(content="#fast { animation-duration: 2s; } #opacity, #burst, #paused, #alternate { animation: none; }")
        assert set(await _flashes(page)) == {"#moving"}
        assert await page.evaluate("() => document.querySelector('#fast').getAnimations()[0].playState") == "running"
        await browser.close()


def test_extension_uses_the_same_meter():
    patcher = Path(__file__).resolve().parents[2] / "extension" / "content" / "patcher.js"
    assert FLASH_JS in patcher.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_no_demo_page_plays_a_flash_in_the_browser_of_a_visitor():
    demos = Path(__file__).resolve().parents[1] / "app" / "demos"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        flashing = {}
        for demo in sorted(demos.glob("*.html")):
            page = await browser.new_page(viewport={"width": 1280, "height": 800})
            await page.set_content(demo.read_text(encoding="utf-8"))  # without the guard
            states = await page.evaluate(
                "() => {" + FLASH_JS + "return document.getAnimations().filter((a) => flashesPerSecond(a)).map((a) => a.playState); }"
            )
            flashing[demo.stem] = states
            await page.close()
        await browser.close()
    assert flashing == {"checkout": [], "civic_portal": [], "media_hub": ["paused"], "saas_billing": []}
