"""An empty caption file must never count as a fix."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.a2ui import confirmed_fixes
from app.drivers.playwright_cdp import DOM_PROBE_SCRIPT
from app.models import BarrierItem
from app.patch_safety import validate_patch_safety

EMPTY = "data:text/vtt,WEBVTT"
REAL = "data:text/vtt,WEBVTT%0A%0A00:00.000%20--%3E%2000:02.000%0AWelcome"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("track", "flagged"),
    [
        ("", True),
        ('<track kind="captions">', True),
        (f'<track kind="captions" src="{EMPTY}">', True),
        (f'<track kind="captions" src="{REAL}">', False),
        ('<track kind="subtitles" src="/captions/en.vtt">', False),
    ],
)
async def test_only_real_captions_clear_the_finding(track: str, flagged: bool):
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page()
        await page.set_content(f'<html lang="en"><title>t</title><h1>t</h1><video controls width="300" height="150">{track}</video></html>')
        result = await page.evaluate(DOM_PROBE_SCRIPT)
        await browser.close()
    assert any(i["kind"] == "uncaptioned_media" for i in result["issues"]) is flagged


@pytest.mark.parametrize("js", ['const t = document.createElement("track");', f'el.src = "{EMPTY}";'])
def test_patch_cannot_invent_captions(js: str):
    ok, violations, _, _ = validate_patch_safety("", js)
    assert not ok
    assert any("captions need a person" in v for v in violations)


def test_open_findings_are_not_reported_as_fixed():
    def barrier(criterion: str) -> BarrierItem:
        return BarrierItem(id=criterion, title="t", wcag_criterion=criterion, selector="#x", explanation="e", fix_label="f")

    claimed = [barrier("1.2.2 Captions (Level A)"), barrier("1.4.2 Audio Control"), barrier("4.1.2 Name, Role, Value")]
    kept = [b.wcag_criterion for b in confirmed_fixes(claimed, {"uncaptioned_media": 1})]
    assert kept == ["1.4.2 Audio Control", "4.1.2 Name, Role, Value"]
    assert confirmed_fixes(claimed, {}) == claimed
