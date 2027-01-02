"""Custom controls must be found on any site, without class names from the demos."""
from __future__ import annotations

import inspect
import re
import sys
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.drivers.page_scripts import DOM_PROBE_SCRIPT
from app.engines.direct_gemini import DirectGeminiEngine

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
    prompt = inspect.getsource(DirectGeminiEngine.synthesize_patch)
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
@pytest.mark.parametrize("name", ["good_patterns.html", "good_patterns_content.html"])
async def test_correct_patterns_give_no_findings(name):
    """Controls (labels, cards, widgets with one Tab stop) and content (tables, color keys, media, motion) that are correct."""
    html = (ROOT / "backend" / "tests" / "fixtures" / name).read_text(encoding="utf-8")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 3000})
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


ROOMS = """<!doctype html><html lang="en"><head><title>t</title><style>.rm{width:76px;height:40px;color:#fff;cursor:pointer;background:#2e7d32} .taken{background:#b23b2e}</style></head>
<body><main><h1>t</h1><div>%s</div></main></body></html>"""


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("taken", "free", "expected"),
    [
        ("R{}", "R{}", 1),
        ("R{} ✕", "R{}", 0),
        ("R{} taken", "R{} free", 0),
        ("<s>R{}</s>", "R{}", 0),
    ],
)
async def test_red_and_green_items_without_a_key(taken, free, expected):
    items = "".join(
        f'<div class="rm {"taken" if n % 3 == 0 else ""}" role="button" tabindex="0">{(taken if n % 3 == 0 else free).format(n)}</div>' for n in range(1, 7)
    )
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(ROOMS % items)
        issues = (await page.evaluate(DOM_PROBE_SCRIPT))["issues"]
        await browser.close()
    assert [i["text"] for i in issues if i["kind"] == "color_only_indicator"] == ["R3"] * expected


async def _findings(
    css: str, body: str, viewport: str = "width=device-width", hover: str = "", kinds: tuple[str, ...] = ("hover_only_content", "reflow_or_zoom_lock")
) -> tuple[list[str], list[str]]:
    html = f"""<!doctype html><html lang="en"><head><title>t</title><meta name="viewport" content="{viewport}"><style>{css}</style></head><body><main><h1>t</h1>{body}</main></body></html>"""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        if hover:
            await page.hover(hover)
        app = await page.evaluate(DOM_PROBE_SCRIPT)
        await page.evaluate("() => { window.chrome = { runtime: { onMessage: { addListener: (fn) => { window.__wfHandler = fn; } } } }; }")
        await page.add_script_tag(content=(ROOT / "extension" / "content" / "patcher.js").read_text(encoding="utf-8"))
        extension = await page.evaluate("() => new Promise((res) => window.__wfHandler({ type: 'wf_probe' }, null, res))")
        await browser.close()
    return [i["kind"] for i in app["issues"] if i["kind"] in kinds], [i["kind"] for i in extension["issues"] if i["kind"] in kinds]


MENU = '<div class="m"><span tabindex="0">Menu</span><ul><li><a href="#1">First item</a></li></ul></div>'
HIDE = ".m ul{display:none}"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("css", "body", "hover", "found"),
    [
        (HIDE + ".m:hover ul{display:block}", MENU, "", True),
        (HIDE + ".m:hover ul{display:block}", MENU, ".m", True),  # the mouse is on the menu during the check
        (HIDE + ".m{&:hover{ul{display:block}}}", MENU, "", True),  # nested CSS
        (".m ul{opacity:0}.x:hover,.m:is(:hover) ul{opacity:1}", MENU, "", True),
        (HIDE + ".m:hover ul{display:block}.m:focus-within>ul{display:block}", MENU, "", False),
        (HIDE + ".m:hover ul,.m:focus-within ul{display:block}", MENU, "", False),
        (HIDE + ".m:hover ul{display:block}", MENU.replace("<span", '<span role="button" aria-expanded="false"'), "", False),
        (".b:hover{opacity:.85}", '<button class="b">Buy</button>', "", False),
        (".b:hover{opacity:.85}", '<button class="b">Buy</button>', ".b", False),
        (".b:hover{display:inline-block}.b:hover::after{opacity:1}", '<button class="b">Buy</button>', "", False),
        (".b i{opacity:0}.b:hover i{opacity:1}", '<button class="b">Buy <i></i></button>', "", False),
    ],
)
async def test_content_that_only_a_mouse_can_open(css, body, hover, found):
    app, extension = await _findings(css, body, hover=hover)
    assert app == extension == ["hover_only_content"] * found


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("viewport", "found"),
    [("width=device-width, user-scalable=no", True), ("maximum-scale=1.5", True), ("maximum-scale=1.0", True), ("maximum-scale=5", False), ("maximum-scale=10, user-scalable=yes", False)],
)
async def test_zoom_lock(viewport, found):
    app, extension = await _findings("", "", viewport=viewport)
    assert app == extension == ["reflow_or_zoom_lock"] * found


LINK = "a{color:#1a4f9c;text-decoration:none}"  # 2.1:1 beside #222 text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("css", "body", "kind", "count"),
    [
        (LINK, '<p>Read the rules before you <a href="#1">send the form</a> to us.</p>', "color_only_indicator", 1),
        (LINK, '<ul><li><a href="#1">News</a></li><li><a href="#2">Tickets</a></li></ul>', "color_only_indicator", 0),
        (LINK, '<ul><li><h2><a href="#1">A title of a card</a></h2><p>Some words about this card.</p></li></ul>', "color_only_indicator", 0),
        (LINK, '<ul><li><em>Some words before <a href="#1">the link</a></em></li></ul>', "color_only_indicator", 1),
        (LINK + "a{font-weight:700}", '<p>Read the rules before you <a href="#1">send the form</a> to us.</p>', "color_only_indicator", 0),
        ("select,textarea{width:90px;height:40px}", "<select><option>12 am</option></select> <textarea></textarea>", "unlabeled_control", 2),
        ("select{width:90px;height:40px}", '<label>Hour <select><option>12 am</option></select></label><select title="Day"><option>1</option></select>', "unlabeled_control", 0),
        (".s{position:absolute;width:1px;height:1px;overflow:hidden}", '<a class="s" href="#m">Skip to content</a>', "tiny_target", 0),
        ("", '<div id="a">x</div><div id="a">y</div>', "duplicate_id", 0),
        ("input{height:30px}", '<label for="a">Name</label><input id="a"><input id="a" aria-label="City">', "duplicate_id", 1),
    ],
)
async def test_defects_from_real_pages(css, body, kind, count):
    app, extension = await _findings("body{color:#222}" + css, body, kinds=(kind, "duplicate_ids" if kind == "duplicate_id" else kind))
    assert len(app) == len(extension) == count, (app, extension)


@pytest.mark.asyncio
async def test_contrast_is_measured_after_a_theme_change():
    """A theme change moves the text color through low contrast values. The probe must wait for the end."""
    from app.drivers.playwright_cdp import PlaywrightCDPDriver

    driver = PlaywrightCDPDriver()
    await driver.start()
    session = await driver.new_session()
    try:
        await session._page.set_content(
            """<html lang="en"><title>t</title><style>body{background:#fff;color:#eee} *{transition:color .3s} .light{color:#111}</style>
            <body><main><h1>Title</h1><div><p>Some text</p></div></main></body></html>"""
        )
        await session._page.evaluate("() => { document.body.offsetWidth; document.body.className = 'light'; }")
        facts = await session.probe_dom()
    finally:
        await session.close()
        await driver.stop()
    assert [i.kind for i in facts.issues if i.kind == "low_contrast"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("scroll", [0, 2000])
async def test_the_whole_page_is_checked(scroll):
    """The app once checked only the first screen, so a long page looked better than it was."""
    html = f"""<!doctype html><html lang="en"><head><title>t</title><style>input{{display:block;height:30px}} .later,.far p{{color:#bbb}} .later{{opacity:0}} .far{{position:absolute;left:-9999px}}</style></head><body><main><h1>t</h1>
<input id="top"><div style="height:1900px">{"<p>Words that fill the short copy of the page.</p>" * 200}</div><div style="height:4000px"></div><input id="deep" class="deep-field">
<section class="later"><p>A scroll effect shows this text later.</p></section><div class="far"><p>Text outside the page.</p></div></main></body></html>"""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        await page.evaluate("(y) => window.scrollTo(0, y)", scroll)
        issues = (await page.evaluate(DOM_PROBE_SCRIPT))["issues"]
        await browser.close()
    assert [(i["kind"], i["selector"]) for i in issues] == [("unlabeled_control", "#top"), ("unlabeled_control", "#deep")]
    assert [i.get("html", "") for i in issues] == ["", '<input id="deep" class="deep-field">']


def test_extension_uses_the_same_rules():
    from app.color_rules import COLOR_RULES_JS
    from app.control_rules import CONTROL_RULES_JS
    from app.page_rules import PAGE_RULES_JS

    extension = (ROOT / "extension" / "content" / "patcher.js").read_text(encoding="utf-8")
    assert CONTROL_RULES_JS in extension
    assert COLOR_RULES_JS in extension
    assert PAGE_RULES_JS in extension
