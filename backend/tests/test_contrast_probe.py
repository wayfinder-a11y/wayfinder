"""The low_contrast probe must work on any page, not only on the built-in demos."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.drivers.playwright_cdp import DOM_PROBE_SCRIPT

AXE_JS = ROOT / "frontend" / "node_modules" / "axe-core" / "axe.min.js"

PAGE = """<!doctype html><html lang="en"><head><title>Contrast</title><style>
body { background: #fff; color: #111; font: 16px sans-serif; }
@keyframes pulse { from { opacity: .2; } to { opacity: .3; } }
</style></head><body><main><h1>Contrast</h1>
<p class="faint" style="color:#9ca3af">Plain paragraph that is too faint.</p>
<p class="nearly" style="color:#7a7a7a">Just under the limit at 4.29 to one.</p>
<p class="seethrough" style="color:rgba(17,17,17,.35)">Transparent text is faint too.</p>
<p class="tinted" style="color:#111;background:rgba(0,0,0,.2)">Dark text on a light tint is fine.</p>
<p class="pulsing" style="color:#111;animation:pulse 1s infinite">Fading text has no fixed contrast.</p>
<p class="large" style="color:#8a8a8a;font-size:28px">Large text needs 3 to 1.</p>
<div class="wrapper" style="color:#eee"><p class="child" style="color:#111">Only the child owns text.</p></div>
<p class="gradient" style="color:#fff;background:linear-gradient(#000,#111)">Unknown background.</p>
<button class="off" disabled style="color:#bbb;background:#fff">Disabled is exempt</button>
<p class="hidden-copy" style="color:#ddd;display:none">Hidden</p>
</main></body></html>"""


async def _contrast_selectors(content: str | None = None, url: str | None = None) -> set[str]:
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        if url:
            await page.goto(url)
        else:
            await page.set_content(content or "")
        result = await page.evaluate(DOM_PROBE_SCRIPT)
        await browser.close()
    return {i["selector"] for i in result["issues"] if i["kind"] == "low_contrast"}


@pytest.mark.asyncio
async def test_contrast_probe_reads_every_text_element_and_avoids_false_positives():
    assert await _contrast_selectors(PAGE) == {".faint", ".nearly", ".seethrough"}


@pytest.mark.asyncio
async def test_each_finding_gives_a_text_color_that_passes():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        dark = '<p class="dark" style="color:#334155;background:#0f172a">Faint text on a dark card.</p></main>'
        await page.set_content(PAGE.replace("</main>", dark))
        faint = [i for i in (await page.evaluate(DOM_PROBE_SCRIPT))["issues"] if i["kind"] == "low_contrast"]
        css = "\n".join(f"{i['selector']} {{ color: {i['readable_color']} !important; }}" for i in faint if i["readable_color"])
        await page.add_style_tag(content=css)
        left = [i["selector"] for i in (await page.evaluate(DOM_PROBE_SCRIPT))["issues"] if i["kind"] == "low_contrast"]
        await browser.close()
    assert {i["selector"] for i in faint} == {".faint", ".nearly", ".seethrough", ".dark"}
    assert left == []


@pytest.mark.asyncio
@pytest.mark.parametrize("demo", ["checkout", "civic_portal", "media_hub", "saas_billing"])
async def test_contrast_probe_agrees_with_axe_on_the_demos(demo: str):
    if not AXE_JS.exists():
        pytest.skip("axe-core is not installed (run npm ci in frontend/)")
    url = (ROOT / "backend" / "app" / "demos" / f"{demo}.html").as_uri()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.goto(url)
        await page.add_style_tag(content="* { animation: none !important; }")  # axe samples one moment of a fade
        result = await page.evaluate(DOM_PROBE_SCRIPT)
        ours = [i["selector"] for i in result["issues"] if i["kind"] == "low_contrast"]
        await page.add_script_tag(content=AXE_JS.read_text(encoding="utf-8"))
        missed, false_alarms = await page.evaluate(
            """async (ours) => {
                const res = await axe.run(document, { runOnly: ["color-contrast"] });
                const inView = (el) => { const r = el.getBoundingClientRect(); return r.bottom > 0 && r.top < innerHeight; };
                const els = (rules) => rules.flatMap((v) => v.nodes).map((n) => document.querySelector(n.target[0]));
                const axeEls = els(res.violations).filter(inView);
                const axeReview = els(res.incomplete); // for example the single-character close button
                const ourEls = ours.map((s) => document.querySelector(s));
                const name = (el) => el.id || el.className || el.tagName;
                return [axeEls.filter((e) => !ourEls.includes(e)).map(name), ourEls.filter((e) => !axeEls.includes(e) && !axeReview.includes(e)).map(name)];
            }""",
            ours,
        )
        await browser.close()
    assert missed == []
    assert false_alarms == []
