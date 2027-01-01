"""Voice Control lens: a spoken command works only when a real control has the words as its accessible name (WCAG 2.5.3)."""
from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Any

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Locator, Page

from app.models import Rect

# Voice control software offers only elements with a control role. A clickable <div> does not exist for it.
CONTROL_ROLES = (
    "button", "link", "textbox", "searchbox", "checkbox", "radio", "switch", "combobox",
    "menuitem", "menuitemcheckbox", "menuitemradio", "tab", "option", "slider", "spinbutton",
)
KEYS = {"escape": "Escape", "enter": "Enter", "tab": "Tab", "space": "Space"}


def parse_command(heard: str) -> tuple[str, str]:
    """Split a spoken sentence into a command and its words, for example ("click", "save changes")."""
    text = re.sub(r"\s+", " ", heard).strip().rstrip(".!?")
    if m := re.fullmatch(r"(?:type|write|dictate) (.+)", text, re.I):
        return "type", m[1]
    if m := re.fullmatch(r"(?:scroll|go|page) (up|down)", text, re.I):
        return "scroll", m[1].lower()
    if m := re.fullmatch(r"press (escape|enter|tab|space)(?: key)?", text, re.I):
        return "press", m[1].lower()
    if m := re.fullmatch(r"(?:click|tap|press|open|select|choose|focus)(?: on)? (.+)", text, re.I):
        return "click", m[1].strip("\"'")
    return "click", text


class VoiceControl:
    """Runs spoken commands on one page, as voice control software does."""

    def __init__(self, page: Page, type_text: Callable[[str], Awaitable[str]]) -> None:
        self._page = page
        self._type_text = type_text
        self._numbered: list[Locator] = []

    async def run(self, heard: str) -> tuple[str, Rect | None, bool]:
        """Return what the user notices, the control that was used, and whether the command worked."""
        command, words = parse_command(heard)
        if command == "type":
            editable = await self._page.evaluate(
                "() => { const e = document.activeElement; return !!e && (e.isContentEditable || /^(input|textarea)$/i.test(e.tagName)); }"
            )
            if not editable:
                return "Nothing was typed: no text field is active.", None, False
            await self._page.keyboard.press("ControlOrMeta+A")
            return await self._type_text(words), None, True
        if command == "scroll":
            await self._page.mouse.wheel(0, 500 if words == "down" else -500)
            return f"Scrolled {words}.", None, True
        if command == "press":
            await self._page.keyboard.press(KEYS[words])
            return f"Pressed {words}.", None, True
        return await self._click(words)

    async def _click(self, words: str) -> tuple[str, Rect | None, bool]:
        number = int(words) if words.isdigit() else 0
        if self._numbered and 1 <= number <= len(self._numbered):
            matches = [self._numbered[number - 1]]
        else:
            matches = await self._find(words, exact=True) or await self._find(words, exact=False)
        self._numbered = []
        if not matches:
            return f'Nothing happened: no control has the name "{words}".', None, False
        if len(matches) > 1:
            self._numbered = matches[:9]
            names = [await self._name(m) for m in self._numbered]
            listed = ", ".join(f"{i} = {n}" for i, n in enumerate(names, 1))
            return f'Several controls match "{words}". Numbers appeared: {listed}. Say "click" and a number.', None, True
        target = matches[0]
        try:
            box = await target.bounding_box(timeout=1500)
            if await target.evaluate("(e) => e.tagName === 'SELECT'"):
                await target.focus(timeout=1500)
            else:
                await target.click(timeout=2000)
        except PlaywrightError:
            return f'Nothing happened: something covers "{words}".', None, False
        rect = Rect(x=box["x"], y=box["y"], width=box["width"], height=box["height"]) if box else None
        return f'Clicked "{words}".', rect, True

    async def _find(self, words: str, *, exact: bool) -> list[Locator]:
        found = self._page.get_by_role(CONTROL_ROLES[0], name=words, exact=exact)
        for role in CONTROL_ROLES[1:]:
            found = found.or_(self._page.get_by_role(role, name=words, exact=exact))  # type: ignore[arg-type]
        return [item for item in (await found.all())[:40] if await item.is_visible()]

    @staticmethod
    async def _name(item: Locator) -> str:
        script = "(e) => (e.getAttribute('aria-label') || e.innerText || e.getAttribute('placeholder') || e.tagName).trim().slice(0, 40)"
        return str(await item.evaluate(script))


def command_feedback(result: tuple[str, Rect | None, bool]) -> dict[str, Any]:
    text, rect, worked = result
    return {"voice_feedback": text, "voice_rect": rect, "voice_worked": worked}
