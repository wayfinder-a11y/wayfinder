"""A click, a key, or a spoken command can start a script that never ends. The studio must stop the script and continue."""
import asyncio

import pytest
from playwright.async_api import async_playwright

import app.drivers.playwright_cdp as cdp
from app.models import PersonaId

PAGE = """<!doctype html><html lang="en"><head><title>T</title></head><body><main><h1>Shop</h1>
<button id="b" style="position:absolute;left:100px;top:100px;width:200px;height:60px">Order</button></main>
<script>document.getElementById("b").addEventListener("%s", () => { while (true) {} });</script></body></html>"""


@pytest.mark.asyncio
@pytest.mark.parametrize("event, action", [("click", "click"), ("keydown", "key"), ("click", "voice"), ("click", "visitor")])
async def test_an_endless_script_does_not_stop_the_run(monkeypatch: pytest.MonkeyPatch, event: str, action: str):
    monkeypatch.setattr(cdp, "PAGE_SCRIPT_LIMIT_S", 1.0)
    monkeypatch.setattr(cdp, "VOICE_LIMIT_S", 1.5)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        context = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await context.new_page()
        await page.set_content(PAGE % event)
        session = cdp.PlaywrightCDPSession(context=context, page=page)
        await session.probe_dom()

        async def act():
            if action == "click":
                await session.execute_computer_use("click", {"x": 200 / 1.28, "y": 130 / 0.8}, PersonaId.COLOR_BLIND, step_seed=1)
            elif action == "key":
                await page.focus("#b")
                await session.execute_keyboard("Enter")
            elif action == "voice":
                await session.execute_voice("click order")
            else:
                await session.forward_user_input({"kind": "click", "x": 200, "y": 130})

        await asyncio.wait_for(act(), 8)
        assert (await asyncio.wait_for(session.probe_dom(), 8)).title == "T"  # the page answers again
        assert len(await asyncio.wait_for(session.capture_jpeg(), 8)) > 1000
        await browser.close()
