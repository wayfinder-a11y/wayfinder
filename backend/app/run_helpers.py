"""Decisions of a run that need no browser and no model: messages, order of findings, and repairs with one measured answer."""
from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from typing import Any
from urllib.parse import urljoin, urlsplit

from fastapi import HTTPException
from pydantic import ValidationError

from app.drivers.target_url import PageLoadError
from app.models import AgentAction, DOMProbeFacts, DOMProbeIssue, PersonaId, Point
from app.protocols.browser import BrowserSession

logger = logging.getLogger(__name__)


# A link of the accessibility tree and its address, for example: - link "Blog": and below it - /url: blog/
_LINK = re.compile(r'^ *- \'?link "((?:[^"\\]|\\.)+)"[^\n]*\n *- /url: "?([^"\n]*)', re.MULTILINE)
_NOT_A_TASK = re.compile(
    r"\b(?:home|log ?in|log ?out|sign ?(?:in|up|out)|register|delete|remove|buy|cookies?|privacy|terms|skip|more|here)\b", re.IGNORECASE
)
_FILE = re.compile(r"\.(?:pdf|zip|docx?|xlsx?|png|jpe?g|gif|mp[34])$", re.IGNORECASE)


def _page(path: str) -> str:
    return re.sub(r"index\.html?$", "", path).rstrip("/")


def infer_goal(probe: DOMProbeFacts) -> str:
    """A first task for any page, without a model: open one real link, because the page that opens shows a clear end."""
    title = (probe.title or "this page").strip()[:60]
    tree = probe.aria_snapshot
    here = urlsplit(probe.url)
    main = re.search(r"^ *- main\b", tree, re.MULTILINE)
    links = []
    for found in _LINK.finditer(tree):
        name = found[1].replace('\\"', '"').strip()
        target = urlsplit(urljoin(probe.url, found[2].strip()))
        other_page = target.netloc == here.netloc and _page(target.path) != _page(here.path)
        if not other_page or _FILE.search(target.path) or not 3 <= len(name) <= 80 or _NOT_A_TASK.search(name):
            continue
        in_main = bool(main and found.start() > main.start())
        links.append((not in_main, " " not in name, len(links), name))
    if links:
        return f'On {title}, find the link "{min(links)[-1]}" and open it.'
    if re.search(r"^ *- searchbox\b", tree, re.MULTILINE):
        return f"On {title}, search for one word and check that the results appear."
    return f"On {title}, go through the page and activate the main link or button."


ROLE_NAMES = {
    "a": "link",
    "input": "text field",
    "textarea": "text field",
    "textbox": "text field",
    "searchbox": "search field",
    "select": "list",
    "combobox": "list",
    "menuitem": "menu item",
    "iframe": "frame",
    "div": "no role",
    "span": "no role",
}


def spoken_focus(probe: DOMProbeFacts, *, on_page: str) -> str:
    """What the lens says about the element with the focus."""
    if probe.active_tag == "body":
        return f"Document: {probe.title}{on_page}"
    return f"{ROLE_NAMES.get(probe.active_role, probe.active_role)}: {probe.active_name or 'no name'}"


def focus_note(probe: DOMProbeFacts) -> str:
    """Problems of the focused element that a screen reader does not say."""
    if probe.active_tag == "body":
        return ""
    notes = []
    if probe.active_name_is_placeholder:
        notes.append("The name comes only from the placeholder. It disappears when you type.")
    if not probe.focus_outline_visible:
        notes.append("The focus is not visible.")
    return " ".join(notes)


def leave_flashing_page(rate: float) -> AgentAction:
    """A person with photosensitive epilepsy cannot look at the page to do a task, so no model is necessary."""
    return AgentAction(
        kind="blocked",
        name="blocked",
        monologue=f"This page flashes {rate:g} times in one second. The limit is 3, so I leave the page.",
        summary="Left the page: dangerous flashes",
    )


def findings_to_show(probe: DOMProbeFacts) -> list[DOMProbeIssue]:
    """The findings that are visible now, a different kind first, so that repeated items do not fill the time."""
    seen: Counter[str] = Counter()
    ranked = []
    for issue in probe.issues:
        r = issue.rect
        if r and r.width > 0 and 0 <= r.x < 1280 and 0 <= r.y < 780 and r.width * r.height < 400_000:
            ranked.append((seen[issue.kind], issue))
            seen[issue.kind] += 1
    return [issue for _, issue in sorted(ranked, key=lambda pair: pair[0])]


# What a person with this lens does not get from the page. The studio draws it on the page itself
LENS_NOTES = {
    PersonaId.DEAF_HARD_OF_HEARING: ("uncaptioned_media", "Sound plays here. No captions."),
    PersonaId.VESTIBULAR_MOTION: ("uncontrolled_motion", "Moves without a stop button"),
}


def lens_notes(persona: PersonaId, probe: DOMProbeFacts) -> list[dict[str, Any]]:
    """Notes for the lenses that do not change the picture: at most 4, the largest elements first."""
    kind, label = LENS_NOTES.get(persona, ("", ""))
    rects = [(i.selector, i.rect) for i in probe.issues if i.kind == kind and i.rect and i.rect.width > 0 and i.rect.height > 0]
    rects.sort(key=lambda item: -item[1].width * item[1].height)
    return [{"id": f"note-{n}", "selector": sel, "label": label, "rect": r.model_dump(), "tone": "note"} for n, (sel, r) in enumerate(rects[:4])]


def missed_by(cursor: Point | None, intended: Point | None, target: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The distance between the wanted point and the real point, when the click missed a small control."""
    if not (cursor and intended and target):
        return []
    distance = round(math.hypot(cursor.x - intended.x, cursor.y - intended.y))
    return [{"id": "missed", "selector": "", "label": f"Missed by {distance} px", "rect": target, "tone": "note"}]


def measured_repairs(probe: DOMProbeFacts) -> tuple[str, str]:
    """CSS and JS for findings that have one measured answer: text color, size, hidden name, and heading level."""
    issues = [*probe.issues, *probe.unlisted]
    css = [f"{i.selector} {{ color: {i.readable_color} !important; }}" for i in issues if i.kind == "low_contrast" and i.readable_color]
    if css:
        css.insert(0, "/* Measured after the repair: nearest readable text colors (WCAG 1.4.3) */")
    js = []
    small = ", ".join(dict.fromkeys(i.selector for i in issues if i.kind == "tiny_target"))
    if small:
        js.append(
            f"document.querySelectorAll({json.dumps(small)}).forEach((el) => {{ "
            'if (getComputedStyle(el).display === "inline") { el.style.display = "inline-block"; el.style.textAlign = "center"; } '
            'el.style.minWidth = "24px"; el.style.minHeight = "24px"; }); // large enough for a shaking hand (WCAG 2.5.8)'
        )
    for issue in issues:
        found = f"document.querySelectorAll({json.dumps(issue.selector)}).forEach((el) => {{"
        if issue.kind == "label_in_name":
            js.append(f'{found} el.removeAttribute("aria-label"); el.removeAttribute("aria-labelledby"); }}); // the visible text is the name (WCAG 2.5.3)')
        elif issue.kind == "heading_hierarchy" and issue.heading_level:
            js.append(f'{found} el.setAttribute("aria-level", "{issue.heading_level}"); }}); // no gap in the heading levels (WCAG 1.3.1)')
    trap = probe.keyboard_audit.trap_selectors if probe.keyboard_audit else []
    if trap:
        inside = json.dumps(", ".join(trap))
        js.append(
            "if (!document.documentElement.dataset.wfTabFree) { document.documentElement.dataset.wfTabFree = '1'; "
            f'window.addEventListener("keydown", (e) => {{ if (e.key === "Tab" && e.target.closest && e.target.closest({inside})) '
            "e.stopImmediatePropagation(); }, true); } // the Tab key leaves this group again (WCAG 2.1.2)"
        )
    return "\n".join(dict.fromkeys(css)), "\n".join(dict.fromkeys(js))


async def add_keyboard_trap(browser: BrowserSession, probe: DOMProbeFacts) -> None:
    """Press the Tab key through the page. A trap is a finding, the same as the findings of the DOM probe."""
    try:
        probe.keyboard_audit = audit = await browser.audit_keyboard_navigation(max_tabs=40)
    except Exception:
        return  # the other findings are still correct
    if audit.trap_selectors:
        names = ", ".join(audit.trap_selectors)
        detail = f"The Tab key never leaves {names}, so a keyboard user cannot reach the rest of the page (WCAG 2.1.2)."
        probe.issues.append(DOMProbeIssue(wf_id="wf-trap", selector=audit.trap_selectors[0], tag="", kind="keyboard_trap", detail=detail))


def open_findings(probe: DOMProbeFacts) -> list[DOMProbeIssue]:
    """The findings that code can still repair. Real captions need a person."""
    return [issue for issue in probe.issues if issue.kind != "uncaptioned_media"]


def describe_load_error(exc: Exception) -> str:
    """Plain message for a page that does not open. The technical cause goes to the server log."""
    if isinstance(exc, PageLoadError):
        return str(exc)
    code = re.search(r"net::(ERR_[A-Z_]+)", str(exc))
    cause = "The page took too long to open" if isinstance(exc, TimeoutError) else "The page did not open"
    return f"{cause}{f' ({code[1]})' if code else ''}. Check the address, or try one of the demo pages."


def describe_bad_request(exc: Exception) -> str:
    """Name the wrong fields, and nothing of their content: a field can hold a password."""
    fields = sorted({".".join(str(part) for part in e["loc"]) for e in exc.errors()}) if isinstance(exc, ValidationError) else []
    return f"The request is not valid{': check ' + ', '.join(fields[:5]) if fields else ''}."


def service_error(what: str, exc: Exception) -> HTTPException:
    """HTTP answer with a plain message. Only the type of the cause goes to the log, because its text can hold a token."""
    text = str(exc).lower()
    busy = isinstance(exc, TimeoutError) or any(code in text for code in ("429", "503", "resource_exhausted", "overloaded", "unavailable"))
    logger.warning("%s failed: %s", what, type(exc).__name__)
    cause = "The service is busy right now." if busy else "An error occurred on the server."
    return HTTPException(status_code=503 if busy else 500, detail=f"{what} is not ready. {cause} Try again in a minute.")


def describe_run_error(exc: Exception) -> str:
    """Plain message for a visitor. The technical cause goes to the server log."""
    if isinstance(exc, PageLoadError):
        return str(exc)
    text = str(exc).lower()
    if isinstance(exc, TimeoutError):
        cause = "Gemini took too long to answer, so the audit stopped."
    elif any(code in text for code in ("429", "503", "resource_exhausted", "overloaded", "unavailable")):
        cause = "Gemini is busy right now, so the audit stopped."
    else:
        cause = "The audit could not finish on this page."
    return f"{cause} Try again in a minute, or run Quick Scan, which needs no AI."
