"""Voice control finds a control only by its role and its accessible name."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.drivers.playwright_cdp import DOM_PROBE_SCRIPT
from app.voice_control import VoiceControl, parse_command

PAGE = """<!doctype html><html lang="en"><title>Shop</title><main><h1>Shop</h1>
<button id="save" aria-label="Submit form" onclick="log('save')">Save changes</button>
<button id="ok" aria-label="Delete invoice 12" onclick="log('delete')">Delete</button>
<div id="fake" style="cursor:pointer" onclick="log('fake')">Place order</div>
<button onclick="log('edit1')">Edit name</button><button onclick="log('edit2')">Edit address</button>
<button id="day" aria-label="January 15, available">15 ✓</button>
<label for="mail">Email</label><input id="mail"><label for="tel">Phone</label><input id="tel" aria-label="Contact number">
<p id="log"></p></main><script>function log(x){document.getElementById('log').textContent+=x+' '}</script></html>"""


@pytest.mark.parametrize(
    ("heard", "expected"),
    [
        ("Click Save changes.", ("click", "Save changes")),
        ("tap on Email", ("click", "Email")),
        ("Type alex@example.com", ("type", "alex@example.com")),
        ("scroll down", ("scroll", "down")),
        ("press Escape", ("press", "escape")),
        ("Save changes", ("click", "Save changes")),
    ],
)
def test_parse_command(heard, expected):
    assert parse_command(heard) == expected


@pytest.mark.asyncio
async def test_commands_and_probe():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page()
        await page.set_content(PAGE)

        async def type_text(text: str) -> str:
            await page.keyboard.type(text)
            return f"Typed '{text}'."

        voice = VoiceControl(page, type_text)

        text, _, worked = await voice.run("click Save changes")
        assert not worked and "no control has the name" in text
        assert not (await voice.run("click Place order"))[2]
        assert not (await voice.run("type hello"))[2]

        assert (await voice.run("click Delete"))[2]
        text, _, _ = await voice.run("click Edit")
        assert "1 = Edit name, 2 = Edit address" in text
        assert (await voice.run("click 2"))[2]
        assert (await voice.run("click Email"))[2] and (await voice.run("type sam@example.com"))[2]
        assert await page.input_value("#mail") == "sam@example.com"
        assert (await page.text_content("#log")).split() == ["delete", "edit2"]

        issues = (await page.evaluate(DOM_PROBE_SCRIPT))["issues"]
        await browser.close()
    assert {i["selector"] for i in issues if i["kind"] == "label_in_name"} == {"#save", "#tel"}
