"""The visitor must see the result of each click, also when a click causes only one new picture."""
import asyncio

import pytest
from playwright.async_api import async_playwright

from app.drivers.playwright_cdp import PlaywrightCDPSession

PAGE = """<!doctype html><html lang="en"><head><title>Steps</title></head><body><main>
<button style="width:300px;height:80px" onclick="this.textContent = 'Step ' + (++n)">Step 0</button><script>let n = 0</script></main></body></html>"""


@pytest.mark.asyncio
@pytest.mark.parametrize("send_time", [0, 0.15])
async def test_each_click_changes_the_last_picture(send_time):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        context = await browser.new_context(viewport={"width": 640, "height": 400})
        page = await context.new_page()
        session = PlaywrightCDPSession(context, page)
        pictures: list[str] = []

        async def on_frame(data: str, width: int, height: int) -> None:
            await asyncio.sleep(send_time)  # a slow connection
            pictures.append(data)

        await page.set_content(PAGE)
        await session.start_stream(on_frame)
        await page.mouse.move(100, 40)
        await asyncio.sleep(0.45)
        last = [pictures[-1]]
        for _ in range(6):
            await page.mouse.click(100, 40)
            await asyncio.sleep(0.45)
            last.append(pictures[-1])
        await session.stop_stream()
        await browser.close()
    assert len(set(last)) == 7, "A click did not change the picture"
