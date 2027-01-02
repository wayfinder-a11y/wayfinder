from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import re
import time
from collections.abc import Awaitable
from pathlib import Path
from typing import Any

from playwright.async_api import Browser, BrowserContext, CDPSession, Page, Playwright, Response, async_playwright
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from app.auth_secrets import SecretVault, is_same_site, origin_string, origin_tuple
from app.config import settings
from app.drivers.page_scripts import DOM_PROBE_SCRIPT, INJECT_PATCH_JS, PATCH_OFF_JS, STABLE_SELECTOR_JS
from app.drivers.egress_proxy import BLOCKED_HEADER, EgressProxy
from app.drivers.target_url import BLOCK_INTERNAL_HOSTS_ARG, PageLoadError, is_public_ip, validate_and_resolve_url
from app.flash_guard import FLASH_GUARD_JS
from app.models import DOMProbeFacts, DOMProbeIssue, DeviceProfile, KeyboardAuditSummary, PersonaId, Point, Rect
from app.page_rules import PAGE_RULES_JS
from app.patch_safety import validate_patch_safety
from app.personas import apply_motor_tremor
from app.protocols.browser import FrameCallback
from app.voice_control import VoiceControl, command_feedback

logger = logging.getLogger(__name__)

# A script that we run in a page normally ends in less than a second
PAGE_SCRIPT_LIMIT_S = 8.0
VOICE_LIMIT_S = 12.0
AXE_FILE = Path(__file__).resolve().parents[1] / "vendor" / "axe.min.js"
AXE_LIMIT_S = 6.0
BROWSER_ENV = {"PATH", "HOME", "LANG", "LC_ALL", "TZ", "TMPDIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "FONTCONFIG_PATH"}
# At most 25 pictures in one second, for a page with an animation
FRAME_GAP_S = 0.04
SPOKEN_STOPS = 10
ROLE_WORDS = {"textbox": "text field", "combobox": "list", "generic": "no role", "searchbox": "search field", "Iframe": "frame", "menuitem": "menu item"}

DEVICE_PROFILES: dict[str, dict[str, Any]] = {
    "desktop": {
        "width": settings.viewport_width,
        "height": settings.viewport_height,
        "is_mobile": False,
        "has_touch": False,
        "user_agent": None,
    },
    "mobile": {
        "width": 390,
        "height": 844,
        "is_mobile": True,
        "has_touch": True,
        "user_agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    },
}


PLAYWRIGHT_KEY_MAP = {
    "return": "Enter",
    "enter": "Enter",
    "tab": "Tab",
    "escape": "Escape",
    "esc": "Escape",
    "space": "Space",
    " ": "Space",
    "backspace": "Backspace",
    "delete": "Delete",
    "control": "Control",
    "ctrl": "Control",
    "shift": "Shift",
    "alt": "Alt",
    "meta": "Meta",
    "arrowdown": "ArrowDown",
    "down": "ArrowDown",
    "arrowup": "ArrowUp",
    "up": "ArrowUp",
    "arrowleft": "ArrowLeft",
    "left": "ArrowLeft",
    "arrowright": "ArrowRight",
    "right": "ArrowRight",
    "home": "Home",
    "end": "End",
    "pageup": "PageUp",
    "pagedown": "PageDown",
}


ARIA_LIMIT = 4800


def _whole_lines(text: str, size: int) -> str:
    return text[:size].rpartition("\n")[0] or text[:size]


def aria_near_focus(aria: str, limit: int = ARIA_LIMIT, top: int = 800) -> str:
    """Shorten a long accessibility tree: keep the top of the page and the part near the focus, as complete lines."""
    if len(aria) <= limit:
        return aria
    more = "\n# ... more content below"
    focus = aria.find("[active]")
    if focus < limit * 2 // 3:
        return _whole_lines(aria, limit) + more
    # A screen reader reads forward, so most of the space is for the content after the focus
    size = limit - top
    rest = aria[aria.find("\n", focus - size // 3, focus) + 1 or focus - size // 3 :]
    near = rest if len(rest) <= size else _whole_lines(rest, size) + more
    return _whole_lines(aria, top) + "\n# ... content not shown\n" + near



class PlaywrightCDPSession:
    """Isolated Playwright BrowserContext + CDP Screencast session."""

    def __init__(
        self,
        context: BrowserContext,
        page: Page,
        *,
        device: DeviceProfile = "desktop",
        viewport_width: int | None = None,
        viewport_height: int | None = None,
        is_mobile: bool = False,
        auth_vault: SecretVault | None = None,
        login_site: str = "",
        behind_proxy: bool = False,
    ) -> None:
        self._context = context
        self._page = page
        self.device: DeviceProfile = device
        self.viewport_width: int = viewport_width or (390 if device == "mobile" else settings.viewport_width)
        self.viewport_height: int = viewport_height or (844 if device == "mobile" else settings.viewport_height)
        self.is_mobile: bool = is_mobile or device == "mobile"
        self._vault: SecretVault | None = auth_vault
        self._login_site = login_site
        self._behind_proxy = behind_proxy
        self._cdp: CDPSession | None = None
        self._streaming = False
        self._frame_inflight = False
        self._on_frame: FrameCallback | None = None
        self._next_frame: dict[str, Any] | None = None
        self._last_css_patch: str = ""
        self._last_js_patch: str = ""
        self._patch_enabled: bool = False
        self._current_url: str = ""
        self._voice = VoiceControl(page, lambda text: self.execute_keyboard("type_text", text))

    async def _connect_cdp(self) -> CDPSession:
        if self._cdp is None:
            self._cdp = await self._context.new_cdp_session(self._page)
            self._cdp.on("Page.screencastFrame", self._handle_cdp_frame)
        return self._cdp

    async def _evaluate(self, script: str, arg: Any = None, *, retry: bool = True) -> Any:
        """Run a script in the page. When an endless loop blocks the page, stop the loop, switch the patch off, and try again."""
        cdp = await self._connect_cdp()  # connect first: a blocked page accepts no new connection
        try:
            return await asyncio.wait_for(self._page.evaluate(script, arg), PAGE_SCRIPT_LIMIT_S)
        except TimeoutError:
            logger.warning("The page did not answer in %.0f s, stopping its script", PAGE_SCRIPT_LIMIT_S)
        try:
            await self._stop_page_script(cdp)
            if not retry:
                raise TimeoutError
            return await asyncio.wait_for(self._page.evaluate(script, arg), PAGE_SCRIPT_LIMIT_S)
        except TimeoutError as exc:
            raise RuntimeError("The page is blocked by a script that does not end.") from exc

    async def _stop_page_script(self, cdp: CDPSession) -> None:
        """Stop the script that blocks the page, and switch the patch off, because the patch can be the cause."""
        await asyncio.wait_for(cdp.send("Runtime.terminateExecution"), 3)
        await asyncio.wait_for(self._page.evaluate(PATCH_OFF_JS), 3)
        self._patch_enabled = False

    async def _input(self, action: Awaitable[None], *, extra_s: float = 0) -> None:
        """Send one click or key. Playwright waits without a limit when the page starts a script that never ends."""
        cdp = await self._connect_cdp()
        try:
            await asyncio.wait_for(action, PAGE_SCRIPT_LIMIT_S + extra_s)
        except TimeoutError:
            logger.warning("The page did not answer to an input in %.0f s, stopping its script", PAGE_SCRIPT_LIMIT_S + extra_s)
            try:
                await self._stop_page_script(cdp)
            except TimeoutError as exc:
                raise RuntimeError("The page is blocked by a script that does not end.") from exc

    async def navigate(self, url: str) -> None:
        resolved = await asyncio.to_thread(validate_and_resolve_url, url)
        self._current_url = resolved
        try:
            try:
                response = await self._page.goto(resolved, wait_until="domcontentloaded", timeout=12000)
            except Exception as first_exc:
                if "interrupted by another navigation" in str(first_exc).lower():
                    await asyncio.sleep(0.15)
                    response = await self._page.goto(resolved, wait_until="domcontentloaded", timeout=12000)
                else:
                    raise
        except Exception as exc:
            # Clear pending error-page commits (e.g. chrome-error:// after redirect loop) so session stays reusable
            try:
                await asyncio.sleep(0.12)
                await self._page.goto("about:blank", wait_until="domcontentloaded", timeout=2000)
            except Exception:
                pass
            msg = str(exc)
            low = msg.lower()
            if "err_too_many_redirects" in low:
                raise PageLoadError("Target site entered a redirect loop (ERR_TOO_MANY_REDIRECTS).") from exc
            if "timeout" in low:
                raise PageLoadError("Target site timed out after 12s while loading.") from exc
            if "err_name_not_resolved" in low:
                raise PageLoadError("Could not resolve target hostname (ERR_NAME_NOT_RESOLVED).") from exc
            if "err_connection_refused" in low:
                raise PageLoadError("Target host refused the connection (ERR_CONNECTION_REFUSED).") from exc
            if "err_tunnel_connection_failed" in low:
                raise PageLoadError("The site does not answer, or it leads to an internal network address.") from exc
            if "download is starting" in low:
                raise PageLoadError("Target URL triggers a file download instead of an HTML web page.") from exc
            raise

        # A public address can redirect to an internal one. Only a demo page starts at 127.0.0.1.
        refused = ""
        if response is not None and not resolved.startswith("http://127.0.0.1:"):
            if self._behind_proxy:
                refused = response.headers.get(BLOCKED_HEADER, "")
            elif not await self._is_answer_public(response):
                refused = "internal"
        if refused == "unreachable":
            await self._page.goto("about:blank", wait_until="domcontentloaded", timeout=2000)
            raise PageLoadError("The site does not answer. Check the address.")
        if refused:
            await self._page.goto("about:blank", wait_until="domcontentloaded", timeout=2000)
            raise PageLoadError("The target site leads to an internal network address, which is blocked for security.")

        if response is not None:
            ctype = (response.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
            if ctype and ctype not in ("text/html", "application/xhtml+xml"):
                raise PageLoadError(
                    f"Target URL returned non-HTML content ({ctype}). Wayfinder audits HTML web pages (PDF, JSON, images, and binaries are unsupported)."
                )

        # Fast-path for built-in/static pages; polite bounded hydration settle for sparse SPAs
        try:
            await self._page.wait_for_load_state("load", timeout=2500)
        except Exception:
            pass
        await self._settle_spa_if_sparse()

    def _resolve_secrets(self, text: str) -> tuple[str, bool, str]:
        """A page can lead the model to another site. A login value is typed only on the site it belongs to."""
        assert self._vault is not None
        if self._login_site and not is_same_site(self._page.url, self._login_site):
            return text, False, text
        return self._vault.resolve_text(text)

    async def _is_answer_public(self, response: Response) -> bool:
        """Check the server that answered. When Chromium does not name it in 2 s, look up the final address again."""
        try:
            server = await asyncio.wait_for(response.server_addr(), 2)
        except Exception:
            server = None
        if server:
            return is_public_ip(server["ipAddress"])
        try:
            await asyncio.to_thread(validate_and_resolve_url, response.url)
        except ValueError:
            return False
        return True

    async def _settle_spa_if_sparse(self, max_wait_s: float = 2.0) -> None:
        """Wait briefly when an SPA root initially mounts empty/loading text, with ~0ms cost on normal pages."""
        try:
            snap = await self._evaluate(
                "() => ({ len: (document.body?.innerText || '').trim().length, nodes: document.querySelectorAll('body *').length })"
            )
            if snap.get("len", 0) >= 80 and snap.get("nodes", 0) >= 12:
                await asyncio.sleep(0.12)
                return
            deadline = time.monotonic() + max_wait_s
            prev_len = int(snap.get("len", 0))
            stable_ticks = 0
            while time.monotonic() < deadline:
                await asyncio.sleep(0.25)
                cur = await self._evaluate("() => (document.body?.innerText || '').trim().length")
                if cur >= 80 and cur == prev_len:
                    stable_ticks += 1
                    if stable_ticks >= 2:
                        return
                else:
                    stable_ticks = 0
                prev_len = int(cur)
        except Exception:
            await asyncio.sleep(0.15)

    async def start_stream(self, on_frame: FrameCallback) -> None:
        self._on_frame = on_frame
        await self._connect_cdp()
        if not self._streaming:
            self._streaming = True
            await self._cdp.send(
                "Page.startScreencast",
                {
                    "format": "jpeg",
                    "quality": 62,
                    "maxWidth": self.viewport_width,
                    "maxHeight": self.viewport_height,
                    "everyNthFrame": 1,  # a click can cause only one new picture, so none may be skipped
                },
            )

    def _handle_cdp_frame(self, params: dict[str, Any]) -> None:
        asyncio.create_task(self._process_cdp_frame(params))

    async def _process_cdp_frame(self, params: dict[str, Any]) -> None:
        if not self._cdp or not self._streaming:
            return
        sid = params.get("sessionId")
        try:
            await self._cdp.send("Page.screencastFrameAck", {"sessionId": sid})
        except Exception:
            return

        # A slow connection skips pictures, but never the newest one
        self._next_frame = params
        if self._frame_inflight or self._on_frame is None:
            return
        self._frame_inflight = True
        try:
            while self._next_frame and self._streaming:
                params, self._next_frame = self._next_frame, None
                data = params.get("data", "")
                meta = params.get("metadata") or {}
                w = int(meta.get("deviceWidth") or self.viewport_width)
                h = int(meta.get("deviceHeight") or self.viewport_height)
                if data:
                    await self._on_frame(data, w, h)
                    await asyncio.sleep(FRAME_GAP_S)
        except Exception:
            pass
        finally:
            self._frame_inflight = False

    async def stop_stream(self) -> None:
        self._streaming = False
        if self._cdp:
            try:
                await self._cdp.send("Page.stopScreencast")
            except Exception:
                pass

    async def capture_jpeg(self, quality: int = 72) -> bytes:
        try:
            return await self._page.screenshot(type="jpeg", quality=quality, timeout=PAGE_SCRIPT_LIMIT_S * 1000)
        except PlaywrightTimeoutError:
            await self._stop_page_script(await self._connect_cdp())
            return await self._page.screenshot(type="jpeg", quality=quality)

    async def count_axe_failures(self) -> int | None:
        """Count the elements that fail a WCAG A or AA rule of axe-core. None: axe-core gave no answer.

        axe-core runs in its own script world. The page cannot see it or change it, and it leaves nothing in the page.
        """
        script = (
            f"{AXE_FILE.read_text(encoding='utf-8')};\n"
            "axe.run(document, { resultTypes: ['violations'], iframes: false, runOnly: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] })"
            ".then((result) => result.violations.reduce((sum, rule) => sum + rule.nodes.length, 0))"
        )
        try:
            cdp = await self._connect_cdp()
            async with asyncio.timeout(AXE_LIMIT_S):
                frame = (await cdp.send("Page.getFrameTree"))["frameTree"]["frame"]["id"]
                world = await cdp.send("Page.createIsolatedWorld", {"frameId": frame, "worldName": "wayfinder-axe"})
                answer = await cdp.send(
                    "Runtime.evaluate",
                    {
                        "expression": script,
                        "contextId": world["executionContextId"],
                        "awaitPromise": True,
                        "returnByValue": True,
                        "timeout": AXE_LIMIT_S * 1000,
                    },
                )
        except Exception as exc:
            logger.warning("axe-core gave no answer: %s", type(exc).__name__)
            return None
        count = answer.get("result", {}).get("value")
        return count if isinstance(count, int) else None

    async def probe_dom(self) -> DOMProbeFacts:
        # A color that is halfway through a transition gives a false contrast value, for example after a theme change
        await self._evaluate(
            """async () => {
              const end = performance.now() + 1500;
              // The end of one transition can start the next one in a child, so ask again until none is active
              while (performance.now() < end && document.getAnimations().some((a) => a instanceof CSSTransition)) {
                await new Promise((resolve) => setTimeout(resolve, 50));
              }
            }"""
        )
        raw = await self._evaluate(DOM_PROBE_SCRIPT)
        try:
            aria = await self._page.locator("body").aria_snapshot(timeout=2500)
        except Exception:
            aria = ""
        if len(aria) > ARIA_LIMIT:
            try:
                # This mode marks the element with the focus: [active]
                aria = re.sub(r" \[(?:ref|cursor)=[^\]]*\]", "", await self._page.locator("body").aria_snapshot(mode="ai", timeout=2500))
            except Exception:
                pass
            aria = aria_near_focus(aria)

        issues = [DOMProbeIssue(**i) for i in raw.get("issues", [])]
        unlisted = [DOMProbeIssue(**i) for i in raw.get("unlisted", [])]
        active_rect = Rect(**raw["active_rect"]) if raw.get("active_rect") else None

        return DOMProbeFacts(
            url=raw.get("url", ""),
            title=raw.get("title", ""),
            active_tag=raw.get("active_tag", ""),
            active_wf_id=raw.get("active_wf_id", ""),
            active_selector=raw.get("active_selector", ""),
            active_many_stops=bool(raw.get("active_many_stops", False)),
            active_role=raw.get("active_role", ""),
            active_name=raw.get("active_name", ""),
            active_name_is_placeholder=raw.get("active_name_is_placeholder", False),
            active_rect=active_rect,
            focus_outline_visible=bool(raw.get("focus_outline_visible", True)),
            aria_snapshot=aria,
            compact_html=raw.get("compact_html", ""),
            visible_text_excerpt=raw.get("visible_text_excerpt", ""),
            issues=issues,
            unlisted=unlisted,
            kind_totals=raw.get("kind_totals", {}),
            is_bot_challenge=bool(raw.get("is_bot_challenge", False)),
            bot_challenge_reason=raw.get("bot_challenge_reason", ""),
        )

    async def audit_reflow_overflow(self, narrow_width: int = 640) -> list[dict[str, Any]]:
        """Temporarily resize to 200%-zoom equivalent width (640px) and detect horizontal overflow or zoom lock."""
        orig_w = self.viewport_width
        orig_h = self.viewport_height
        await self._page.set_viewport_size({"width": narrow_width, "height": orig_h})
        try:
            await asyncio.sleep(0.06)
            return await self._evaluate(
                """() => {/*PAGE_RULES*/
                  const vw = window.innerWidth || 640;
                  const out = [];
                  if (zoomLock()) {
                    out.push({ selector: "meta[name='viewport']", overflow_px: 0, detail: `Viewport disables pinch-to-zoom ("${zoomLock()}") (WCAG 1.4.4).` });
                  }
                  const docOverflow = document.documentElement.scrollWidth - vw;
                  if (docOverflow > 4) {
                    out.push({
                      selector: "html",
                      overflow_px: Math.round(docOverflow),
                      detail: `At 200% zoom (${vw}px wide), page overflows horizontally by ${Math.round(docOverflow)}px (WCAG 1.4.10 Reflow).`,
                    });
                    for (const el of Array.from(document.querySelectorAll("body *")).slice(0, 260)) {
                      const st = getComputedStyle(el);
                      if (st.display === "none" || st.visibility === "hidden") continue;
                      const r = el.getBoundingClientRect();
                      if (r.right > vw + 6 && r.width > vw * 0.9) {
                        const sel = el.id ? `#${CSS.escape(el.id)}` : (el.className && typeof el.className === "string" ? `.${el.className.trim().split(/\\s+/)[0]}` : el.tagName.toLowerCase());
                        if (!out.some((o) => o.selector === sel)) {
                          out.push({
                            selector: sel,
                            overflow_px: Math.round(r.right - vw),
                            detail: `Element ${sel} extends ${Math.round(r.right - vw)}px past the ${vw}px 200%-zoom edge (WCAG 1.4.10).`,
                          });
                        }
                        if (out.length >= 8) break;
                      }
                    }
                  }
                  return out;
                }""".replace("/*PAGE_RULES*/", PAGE_RULES_JS)
            )
        finally:
            try:
                await self._page.set_viewport_size({"width": orig_w, "height": orig_h})
            except Exception:
                pass

    async def audit_reduced_motion(self) -> list[dict[str, str]]:
        """Temporarily emulate prefers-reduced-motion: reduce and return animations that ignore it."""
        await self._page.emulate_media(reduced_motion="reduce")
        try:
            await asyncio.sleep(0.05)
            offenders = await self._evaluate(
                """() => {
                  const vw = window.innerWidth || 1280;
                  const vh = window.innerHeight || 800;
                  const out = [];
                  for (const m of Array.from(document.querySelectorAll("marquee, blink")).slice(0, 10)) {
                    const r = m.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) {
                      out.push({ selector: m.id ? `#${CSS.escape(m.id)}` : m.tagName.toLowerCase(), animation: m.tagName.toLowerCase(), detail: `Unstoppable <${m.tagName.toLowerCase()}> ignores prefers-reduced-motion: reduce (WCAG 2.2.2 / 2.3.3).` });
                    }
                  }
                  for (const el of Array.from(document.querySelectorAll("body *")).slice(0, 260)) {
                    const st = getComputedStyle(el);
                    if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) continue;
                    const r = el.getBoundingClientRect();
                    if (r.width <= 0 || r.height <= 0 || r.bottom <= 0 || r.right <= 0 || r.top >= vh || r.left >= vw) continue;
                    if (
                      st.animationName &&
                      st.animationName !== "none" &&
                      st.animationIterationCount === "infinite" &&
                      st.animationPlayState !== "paused" &&
                      parseFloat(st.animationDuration || "0") > 0
                    ) {
                      const sel = el.id ? `#${CSS.escape(el.id)}` : (el.className && typeof el.className === "string" ? `.${el.className.trim().split(/\\s+/)[0]}` : el.tagName.toLowerCase());
                      out.push({
                        selector: sel,
                        animation: st.animationName,
                        detail: `Element ${sel} keeps running infinite animation "${st.animationName}" (${st.animationDuration}) even under prefers-reduced-motion: reduce (WCAG 2.3.3).`,
                      });
                      if (out.length >= 12) break;
                    }
                  }
                  return out;
                }"""
            )
            return offenders
        finally:
            try:
                await self._page.emulate_media(reduced_motion="no-preference")
            except Exception:
                pass

    async def audit_keyboard_navigation(self, max_tabs: int = 12) -> KeyboardAuditSummary:
        """Empirically Tab through visible controls to detect real focus traps, invisible focus rings, and skipped clickables."""
        t0 = time.perf_counter()
        prev_active_info = await self._evaluate(
            """() => {
              const el = document.activeElement;
              if (el && el !== document.body && !el.getAttribute("data-wf-prev-focus")) {
                el.setAttribute("data-wf-prev-focus", "1");
                return true;
              }
              return false;
            }"""
        )

        # Gather visible custom clickable controls that should be keyboard-reachable
        candidates = await self._evaluate(
            "() => {" + STABLE_SELECTOR_JS + """
              const vw = window.innerWidth || 1280;
              const vh = window.innerHeight || 800;
              const out = [];
              const els = Array.from(document.querySelectorAll(
                "button, a[href], input, select, textarea, [onclick], [role='button'], [role='switch'], [role='menuitem']"
              )).concat(Array.from(document.querySelectorAll("body *")).slice(0, 4000).filter((el) =>
                getComputedStyle(el).cursor === "pointer" && getComputedStyle(el.parentElement).cursor !== "pointer" && !el.closest("a, button, label")
              )).filter((el, i, list) => list.indexOf(el) === i).slice(0, 120);
              let idx = 1;
              for (const el of els) {
                const st = getComputedStyle(el);
                if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) continue;
                const r = el.getBoundingClientRect();
                if (r.width <= 0 || r.height <= 0 || r.bottom <= 0 || r.right <= 0 || r.top >= vh || r.left >= vw) continue;
                if (el.disabled) continue;
                if (!el.getAttribute("data-wf-id")) el.setAttribute("data-wf-id", `wf-kb-${idx++}`);
                const sel = selectorFor(el);
                const tag = el.tagName.toLowerCase();
                const isNative = ["a", "button", "input", "select", "textarea"].includes(tag);
                const hasPointer = el.hasAttribute("onclick") || typeof el.onclick === "function" || st.cursor === "pointer";
                out.push({
                  selector: sel,
                  isCustomClickable: !isNative && hasPointer,
                  tag,
                  borderColor: st.borderColor,
                  backgroundColor: st.backgroundColor,
                });
              }
              return out;
            }"""
        )
        baseline_colors: dict[str, tuple[str, str]] = {
            c["selector"]: (str(c.get("borderColor", "")), str(c.get("backgroundColor", "")))
            for c in candidates
        }

        # Start from document body cleanly
        await self._evaluate("() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); window.scrollTo(0, 0); }")

        visited: list[str] = []
        invisible_focus: list[str] = []
        seen_invisible: set[str] = set()
        trap_detected = False
        trap_selectors: list[str] = []
        consecutive_same = 0
        spoken: list[str] = []

        for _ in range(max_tabs):
            await self._input(self._page.keyboard.press("Tab"))
            await asyncio.sleep(0.025)
            info = await self._evaluate(
                "() => {" + STABLE_SELECTOR_JS + """
                  const el = document.activeElement;
                  if (!el || el === document.body || el === document.documentElement) {
                    return { isBody: true, selector: "body", visibleFocus: true, borderColor: "", backgroundColor: "" };
                  }
                  if (!el.getAttribute("data-wf-id")) el.setAttribute("data-wf-id", `wf-kb-a-${Math.random().toString(36).slice(2,7)}`);
                  const sel = selectorFor(el);
                  const st = getComputedStyle(el);
                  const hasOutline = st.outlineStyle !== "none" && parseFloat(st.outlineWidth || "0") > 0;
                  const hasShadow = st.boxShadow && st.boxShadow !== "none";
                  return {
                    isBody: false,
                    selector: sel,
                    visibleFocus: Boolean(hasOutline || hasShadow),
                    inDialog: el.closest('dialog[open], [aria-modal="true"]') !== null,
                    manyStops: hasManyStops(el),
                    borderColor: st.borderColor,
                    backgroundColor: st.backgroundColor,
                  };
                }"""
            )
            sel = str(info.get("selector", "body"))
            if info.get("manyStops") and visited and sel == visited[-1]:
                continue
            if visited and sel == visited[-1] and not info.get("isBody"):
                consecutive_same += 1
            else:
                consecutive_same = 0
            if sel not in visited and not info.get("isBody") and len(spoken) < SPOKEN_STOPS:
                spoken.append(await self._spoken_focus())
            visited.append(sel)

            visible_focus = bool(info.get("visibleFocus"))
            if not visible_focus and sel in baseline_colors:
                orig_border, orig_bg = baseline_colors[sel]
                if str(info.get("borderColor", "")) != orig_border or str(info.get("backgroundColor", "")) != orig_bg:
                    visible_focus = True

            if not info.get("isBody") and not visible_focus and sel not in seen_invisible:
                seen_invisible.add(sel)
                invisible_focus.append(sel)

            # An open dialog keeps the focus inside on purpose
            if info.get("inDialog"):
                continue
            # Real focus trap check: stuck on 1 element (2+ repeats) OR tight 2-element loop across last 4 presses
            if consecutive_same >= 2:
                trap_detected = True
                trap_selectors = [sel]
                break
            if len(visited) >= 4:
                tail = visited[-4:]
                uniq = set(tail)
                if "body" not in uniq and len(uniq) <= 2:
                    trap_detected = True
                    trap_selectors = sorted(uniq)
                    break

        # When the key presses run out before the end of the page, an unvisited control is not a skipped control
        reached_end = trap_detected or "body" in visited[1:]
        visited_set = set(visited)
        skipped_clickables: list[str] = []
        for c in candidates:
            csel = c["selector"]
            if reached_end and c["isCustomClickable"] and csel not in visited_set and csel not in skipped_clickables:
                skipped_clickables.append(csel)
        skipped_clickables = skipped_clickables[:12]

        # Restore previous focus cleanly without side effects
        if prev_active_info:
            await self._evaluate(
                """() => {
                  const prev = document.querySelector("[data-wf-prev-focus='1']");
                  if (prev) {
                    prev.removeAttribute("data-wf-prev-focus");
                    try { prev.focus(); } catch (_) {}
                  }
                }"""
            )
        else:
            # Put the start of the Tab order back to the top: the next Tab key of the user must not continue from here
            await self._evaluate(
                """() => {
                  document.body.setAttribute("tabindex", "-1");
                  document.body.focus({ preventScroll: true });
                  document.body.blur();
                  document.body.removeAttribute("tabindex");
                  window.scrollTo(0, 0);
                }"""
            )

        return KeyboardAuditSummary(
            tab_stops_visited=len(visited),
            tab_order_selectors=visited,
            focus_trap_detected=trap_detected,
            trap_selectors=trap_selectors,
            invisible_focus_selectors=invisible_focus[:12],
            skipped_clickable_selectors=skipped_clickables,
            spoken_stops=[s for s in spoken if s],
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )

    async def _spoken_focus(self) -> str:
        """The role and the name of the focused element, from the accessibility tree of Chromium."""
        try:
            cdp = await self._connect_cdp()
            found = await cdp.send("Runtime.evaluate", {"expression": "document.activeElement"})
            tree = await cdp.send("Accessibility.getPartialAXTree", {"objectId": found["result"]["objectId"], "fetchRelatives": False})
            node = tree["nodes"][0]
            role = str(node.get("role", {}).get("value", "")) or "element"
            name = " ".join(str(node.get("name", {}).get("value", "")).split())
        except Exception:
            return ""  # the list is an extra, the audit is complete without it
        role = ROLE_WORDS.get(role, re.sub(r"(?<=[a-z])(?=[A-Z])", " ", role).lower())
        return f"{name[:70] or 'No name'}, {role}"

    def _denorm_x(self, x: float) -> int:
        val = int(round((float(x) / 1000.0) * self.viewport_width))
        return max(1, min(self.viewport_width - 2, val))

    def _denorm_y(self, y: float) -> int:
        val = int(round((float(y) / 1000.0) * self.viewport_height))
        return max(1, min(self.viewport_height - 2, val))

    async def _inspect_point(self, x: int, y: int) -> dict[str, Any]:
        return await self._evaluate(
            """([px, py]) => {
              const el = document.elementFromPoint(px, py);
              if (!el) return { found: false };
              const r = el.getBoundingClientRect();
              return {
                found: true,
                tag: el.tagName.toLowerCase(),
                id: el.id || "",
                wf_id: el.getAttribute("data-wf-id") || "",
                text: (el.innerText || "").replace(/\\s+/g, " ").trim().slice(0, 40),
                rect: { x: Math.round(r.left), y: Math.round(r.top), width: Math.round(r.width), height: Math.round(r.height) },
              };
            }""",
            [x, y],
        )

    async def execute_computer_use(
        self,
        name: str,
        arguments: dict[str, Any],
        persona: PersonaId,
        step_seed: int,
        severity: float = 0.7,
    ) -> tuple[str, Point | None, Point | None, Rect | None, str | None]:
        """Execute a Gemini Computer Use action with persona-authentic motor physics."""
        intended: Point | None = None
        actual: Point | None = None
        undersized: Rect | None = None
        slip_msg: str | None = None

        norm_name = name.lower().strip()
        is_click = norm_name in ("click", "click_at", "left_click", "double_click", "double_click_at")
        is_type = norm_name in ("type", "type_text", "type_text_at", "input_text")
        is_hover = norm_name in ("hover", "hover_at", "mouse_move", "move_cursor")

        if is_click or is_type or is_hover:
            has_coords = "x" in arguments and "y" in arguments
            if has_coords:
                ix = self._denorm_x(arguments.get("x", 500))
                iy = self._denorm_y(arguments.get("y", 400))
                intended = Point(x=ix, y=iy)
                ax, ay = ix, iy

                if persona == PersonaId.MOTOR_TREMOR and (is_click or is_type):
                    before_el = await self._inspect_point(ix, iy)
                    ax, ay = apply_motor_tremor(
                        ix,
                        iy,
                        step_seed,
                        self.viewport_width,
                        self.viewport_height,
                        severity=severity,
                    )
                    after_el = await self._inspect_point(ax, ay)
                    if before_el.get("found"):
                        br = before_el["rect"]
                        if br["width"] < 24 or br["height"] < 24:
                            undersized = Rect(**br)
                            if (
                                not after_el.get("found")
                                or after_el.get("wf_id") != before_el.get("wf_id")
                                or after_el.get("text") != before_el.get("text")
                            ):
                                slip_msg = (
                                    f"Motor tremor slipped off tiny {br['width']}×{br['height']}px target "
                                    f"('{before_el.get('text') or before_el.get('tag')}') and hit "
                                    f"'{after_el.get('text') or after_el.get('tag', 'empty space')}' instead."
                                )

                actual = Point(x=ax, y=ay)
                await self._input(self._page.mouse.move(ax, ay, steps=4))

            if is_click and actual is not None:
                if "double" in norm_name:
                    await self._input(self._page.mouse.dblclick(actual.x, actual.y))
                elif self.is_mobile:
                    try:
                        await self._input(self._page.touchscreen.tap(actual.x, actual.y))
                    except Exception:
                        await self._input(self._page.mouse.click(actual.x, actual.y))
                else:
                    await self._input(self._page.mouse.click(actual.x, actual.y))
                await asyncio.sleep(0.15)
                feedback = slip_msg or f"{'Tapped' if self.is_mobile else 'Clicked'} at ({actual.x}, {actual.y})."
                return feedback, intended, actual, undersized, slip_msg

            if is_hover and actual is not None:
                await asyncio.sleep(0.22)
                return f"Hovered at ({actual.x}, {actual.y}).", intended, actual, undersized, slip_msg

            if is_type:
                if actual is not None:
                    if self.is_mobile:
                        try:
                            await self._input(self._page.touchscreen.tap(actual.x, actual.y))
                        except Exception:
                            await self._input(self._page.mouse.click(actual.x, actual.y))
                    else:
                        await self._input(self._page.mouse.click(actual.x, actual.y))
                    if arguments.get("clear_before_typing", True):
                        await self._input(self._page.keyboard.press("Control+A"))
                        await self._input(self._page.keyboard.press("Backspace"))
                raw_text = str(arguments.get("text", ""))
                if self._vault is not None:
                    resolved_text, _had_secret, display_text = self._resolve_secrets(raw_text)
                else:
                    resolved_text, display_text = raw_text, raw_text
                if resolved_text:
                    await self._input(self._page.keyboard.type(resolved_text, delay=18), extra_s=len(resolved_text) * 0.04)
                if arguments.get("press_enter", False):
                    await self._input(self._page.keyboard.press("Enter"))
                await asyncio.sleep(0.2)
                loc_str = f" at ({actual.x}, {actual.y})" if actual else ""
                feedback = slip_msg or f"Typed '{display_text}'{loc_str}."
                return feedback, intended, actual, undersized, slip_msg

        if norm_name in ("key_combination", "key_press", "press_key", "press_keys", "key"):
            keys = arguments.get("keys") or arguments.get("key") or []
            if isinstance(keys, str):
                keys = [k.strip() for k in keys.split("+") if k.strip()]
            mapped = [PLAYWRIGHT_KEY_MAP.get(k.lower(), k) for k in keys]
            combo = "+".join(mapped) if mapped else "Enter"
            await self._input(self._page.keyboard.press(combo))
            await asyncio.sleep(0.2)
            return f"Pressed {combo}.", None, None, None, None

        if norm_name in ("scroll", "scroll_document", "scroll_at"):
            direction = str(arguments.get("direction", "down")).lower()
            magnitude = int(arguments.get("magnitude", arguments.get("amount", 360)))
            dx, dy = 0, magnitude
            if direction == "up":
                dy = -magnitude
            elif direction == "left":
                dx, dy = -magnitude, 0
            elif direction == "right":
                dx, dy = magnitude, 0
            await self._input(self._page.mouse.wheel(dx, dy))
            await asyncio.sleep(0.2)
            return f"Scrolled {direction}.", None, None, None, None

        if norm_name in ("wait", "wait_5_seconds"):
            await asyncio.sleep(0.6)
            return "Waited briefly.", None, None, None, None

        if norm_name in ("back", "go_back"):
            await self._page.go_back(wait_until="domcontentloaded", timeout=5000)
            await asyncio.sleep(0.2)
            return "Navigated back.", None, None, None, None

        return f"Executed action '{name}'.", intended, actual, undersized, slip_msg

    async def execute_keyboard(self, action: str, text: str = "") -> str:
        act = action.strip()
        lower = act.lower()
        if lower == "type_text":
            if self._vault is not None:
                resolved_text, _had_secret, display_text = self._resolve_secrets(text)
            else:
                resolved_text, display_text = text, text
            if resolved_text:
                await self._input(self._page.keyboard.type(resolved_text, delay=15), extra_s=len(resolved_text) * 0.04)
            await asyncio.sleep(0.18)
            return f"Typed '{display_text}' via keyboard."

        if lower in ("shift+tab", "shift_tab"):
            await self._input(self._page.keyboard.press("Shift+Tab"))
            await asyncio.sleep(0.18)
            return "Pressed Shift+Tab."

        key = PLAYWRIGHT_KEY_MAP.get(lower, act)
        await self._input(self._page.keyboard.press(key))
        await asyncio.sleep(0.18)
        return f"Pressed {key}."

    async def execute_voice(self, heard: str) -> tuple[str, Rect | None, bool]:
        try:
            result = await asyncio.wait_for(self._voice.run(heard), VOICE_LIMIT_S)
        except TimeoutError:
            await self._stop_page_script(await self._connect_cdp())
            return "Nothing happened: the page did not react.", None, False
        await asyncio.sleep(0.2)
        return result

    async def forward_user_input(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Forward live interactive user keyboard/click events ('Feel It Yourself' & 'Take Control' modes)."""
        kind = payload.get("kind")
        if kind == "click":
            x = max(1, min(self.viewport_width - 2, int(payload.get("x", 0))))
            y = max(1, min(self.viewport_height - 2, int(payload.get("y", 0))))
            intended_x = payload.get("intended_x")
            intended_y = payload.get("intended_y")
            telemetry: dict[str, Any] = {
                "cursor_pos": {"x": x, "y": y},
                "intended_pos": (
                    {"x": int(intended_x), "y": int(intended_y)}
                    if intended_x is not None and intended_y is not None
                    else None
                ),
                "undersized_rect": None,
                "slip_message": None,
            }

            if payload.get("persona") == PersonaId.MOTOR_TREMOR.value and intended_x is not None and intended_y is not None:
                ix = max(1, min(self.viewport_width - 2, int(intended_x)))
                iy = max(1, min(self.viewport_height - 2, int(intended_y)))
                before_el = await self._inspect_point(ix, iy)
                after_el = await self._inspect_point(x, y)
                if before_el.get("found"):
                    br = before_el["rect"]
                    if br["width"] < 24 or br["height"] < 24:
                        telemetry["undersized_rect"] = br
                        if (
                            not after_el.get("found")
                            or after_el.get("wf_id") != before_el.get("wf_id")
                            or after_el.get("text") != before_el.get("text")
                        ):
                            telemetry["slip_message"] = (
                                f"Your click missed the {br['width']}×{br['height']} px button “{before_el.get('text') or before_el.get('tag')}”."
                            )

            if self.is_mobile:
                try:
                    await self._input(self._page.touchscreen.tap(x, y))
                except Exception:
                    await self._input(self._page.mouse.click(x, y))
            else:
                await self._input(self._page.mouse.click(x, y))
            await asyncio.sleep(0.08)
            return telemetry
        elif kind == "key":
            key = str(payload.get("key", ""))
            if not key:
                return None
            mods = []
            if payload.get("shift") and key not in ("Shift",):
                mods.append("Shift")
            if payload.get("ctrl") and key not in ("Control",):
                mods.append("Control")
            if payload.get("alt") and key not in ("Alt",):
                mods.append("Alt")
            mapped = PLAYWRIGHT_KEY_MAP.get(key.lower(), key)
            combo = "+".join([*mods, mapped]) if mods else mapped
            try:
                await self._input(self._page.keyboard.press(combo))
            except Exception:
                if len(key) == 1:
                    await self._input(self._page.keyboard.type(key))
            await asyncio.sleep(0.08)
        elif kind == "voice":
            heard = str(payload.get("text", ""))[:200].strip()
            return command_feedback(await self.execute_voice(heard)) if heard else None
        elif kind == "wheel":
            dy = int(payload.get("deltaY", 0))
            await self._input(self._page.mouse.wheel(0, dy))
        return None

    async def inject_patch(
        self, css_patch: str, js_patch: str
    ) -> tuple[bool, str, list[dict[str, Any]]]:
        """Validate, inject CSS + JS patch with throttled MutationObserver, and auto-rollback on regression/errors."""
        is_safe, violations, safe_css, safe_js = validate_patch_safety(css_patch, js_patch)
        if not is_safe:
            return False, "Blocked by patch safety guard: " + "; ".join(violations), []

        self._last_css_patch = safe_css
        self._last_js_patch = safe_js
        self._patch_enabled = True

        try:
            result = await self._evaluate(INJECT_PATCH_JS, [safe_css, safe_js], retry=False)
        except RuntimeError:
            return False, "Patch rolled back: the script did not end (endless loop).", []
        ok = bool(result.get("ok"))
        if not ok:
            self._patch_enabled = False
        await asyncio.sleep(0.08)
        return ok, str(result.get("notes", "")), []

    async def toggle_patch(self, enabled: bool) -> bool:
        """Cleanly toggle the live patch ON or OFF on the current page."""
        self._patch_enabled = enabled
        if not enabled:
            try:
                await self._evaluate(
                    """() => {
                      window.__wfPatchActive = false;
                      if (window.__wfPatchObserver) {
                        window.__wfPatchObserver.disconnect();
                        window.__wfPatchObserver = null;
                      }
                    }"""
                )
            except Exception:
                pass
            # Clean reload without patch so every JS listener and DOM change reverts cleanly
            if self._current_url:
                await self._page.goto(self._current_url, wait_until="domcontentloaded", timeout=10000)
                await asyncio.sleep(0.12)
            return False

        if self._last_css_patch or self._last_js_patch:
            ok, _, _ = await self.inject_patch(self._last_css_patch, self._last_js_patch)
            return ok
        return True

    async def get_rects_for_selectors(self, selectors: list[str]) -> list[dict[str, Any]]:
        if not selectors:
            return []
        return await self._evaluate(
            """(sels) => {
              const out = [];
              for (const sel of sels) {
                try {
                  const el = document.querySelector(sel);
                  if (!el) continue;
                  const r = el.getBoundingClientRect();
                  if (r.width > 0 && r.height > 0) {
                    out.push({
                      selector: sel,
                      rect: { x: Math.round(r.left), y: Math.round(r.top), width: Math.round(r.width), height: Math.round(r.height) },
                    });
                  }
                } catch (_) {}
              }
              return out;
            }""",
            selectors,
        )

    async def locate_findings(self, selectors: list[str], *, scroll: bool = False) -> list[dict[str, Any]]:
        """Where each element is now: "shown" (in the view), "away" (the page must scroll), or "hidden"."""
        return await self._evaluate(
            """({ sels, scroll }) => {
              const find = (sel) => { try { return document.querySelector(sel); } catch (_) { return null; } };
              const measure = (sel) => {
                const el = find(sel);
                const r = el && el.getBoundingClientRect();
                const visible = r && r.width > 0 && r.height > 0 && el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
                if (!visible) return { selector: sel, state: "hidden", rect: null };
                const inView = r.top < innerHeight && r.bottom > 0 && r.left < innerWidth && r.right > 0;
                return {
                  selector: sel,
                  state: inView ? "shown" : "away",
                  rect: { x: Math.round(r.left), y: Math.round(r.top), width: Math.round(r.width), height: Math.round(r.height) },
                };
              };
              let out = sels.map(measure);
              const away = out.find((o) => o.state === "away");
              if (scroll && away && !out.some((o) => o.state === "shown")) {
                find(away.selector).scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });
                out = sels.map(measure);
              }
              return out;
            }""",
            {"sels": selectors, "scroll": scroll},
        )

    async def close(self) -> None:
        await self.stop_stream()
        try:
            await self._context.close()
        except Exception:
            pass


class PlaywrightCDPDriver:
    """Warm singleton Chromium manager creating lightweight BrowserContexts (~40ms each)."""

    def __init__(self) -> None:
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._lock = asyncio.Lock()
        self._check_slots = asyncio.Semaphore(2)
        self.proxy = EgressProxy()

    @property
    def is_ready(self) -> bool:
        return self._browser is not None and self._browser.is_connected()

    async def start(self) -> None:
        async with self._lock:
            if self.is_ready:
                return
            if self._pw is None:
                self._pw = await async_playwright().start()
            exe = settings.resolved_chromium_path()
            await self.proxy.start()
            launch_kwargs: dict[str, Any] = {
                "headless": True,
                # A page that breaks out of its process must find no keys
                "env": {k: v for k, v in os.environ.items() if k in BROWSER_ENV},
                "args": [
                    f"--proxy-server={self.proxy.address}",
                    "--proxy-bypass-list=<-loopback>",
                    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--disable-background-timer-throttling",
                    "--disable-renderer-backgrounding",
                    BLOCK_INTERNAL_HOSTS_ARG,
                ],
            }
            if exe:
                launch_kwargs["executable_path"] = exe
            self._browser = await self._launch(launch_kwargs)

    async def _launch(self, options: dict[str, Any]) -> Browser:
        """Use the sandbox of Chromium where the host permits it."""
        assert self._pw is not None
        if os.geteuid() != 0:
            browser = None
            try:
                browser = await self._pw.chromium.launch(**options, chromium_sandbox=True, timeout=10_000)
                page = await browser.new_page()
                await asyncio.wait_for(page.goto("data:text/html,<p>ok"), 5)
                await page.close()
                logger.info("Chromium runs with its sandbox")
                return browser
            except Exception as exc:
                logger.warning("Chromium runs without its sandbox: %s", str(exc).splitlines()[0][:200] if str(exc) else type(exc).__name__)
                if browser is not None:
                    with contextlib.suppress(Exception):
                        await browser.close()
        return await self._pw.chromium.launch(**options, chromium_sandbox=False)

    async def stop(self) -> None:
        async with self._lock:
            await self.proxy.stop()
            if self._browser:
                try:
                    await self._browser.close()
                except Exception:
                    pass
                self._browser = None
            if self._pw:
                try:
                    await self._pw.stop()
                except Exception:
                    pass
                self._pw = None

    async def check_html(self, html: str) -> list[DOMProbeIssue] | None:
        """Run the checks on one HTML file in a browser without a network. Return None when the file shows no page."""
        if not self.is_ready:
            await self.start()
        assert self._browser is not None
        async with self._check_slots:
            context = await self._browser.new_context(
                viewport={"width": 1280, "height": 800}, offline=True, service_workers="block", reduced_motion="reduce"
            )
            try:
                await context.route("**/*", lambda route: route.abort())
                page = await context.new_page()

                async def run() -> dict[str, Any]:
                    await page.set_content(html, wait_until="domcontentloaded", timeout=6000)
                    await asyncio.sleep(0.3)
                    return await page.evaluate(DOM_PROBE_SCRIPT)

                raw = await asyncio.wait_for(run(), PAGE_SCRIPT_LIMIT_S)
            except (TimeoutError, PlaywrightTimeoutError):
                raise RuntimeError("The file contains a script that does not end.") from None
            finally:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(context.close(), 5)
        if len(raw.get("visible_text_excerpt", "").strip()) < 20:
            return None
        return [DOMProbeIssue(**i) for i in raw.get("issues", [])]

    async def new_session(
        self,
        *,
        device: DeviceProfile = "desktop",
        auth_vault: SecretVault | None = None,
        target_origin: str = "",
    ) -> PlaywrightCDPSession:
        if not self.is_ready:
            await self.start()
        assert self._browser is not None
        prof = DEVICE_PROFILES.get(device, DEVICE_PROFILES["desktop"])
        ctx_kwargs: dict[str, Any] = {
            "viewport": {"width": prof["width"], "height": prof["height"]},
            "device_scale_factor": 1,
            "is_mobile": bool(prof["is_mobile"]),
            "has_touch": bool(prof["has_touch"]),
            "reduced_motion": "reduce",
        }
        if prof.get("user_agent"):
            ctx_kwargs["user_agent"] = prof["user_agent"]
        context = await self._browser.new_context(**ctx_kwargs)

        canonical_origin = origin_string(target_origin)
        if auth_vault is not None and auth_vault.has_any() and canonical_origin:
            expected_origin = origin_tuple(canonical_origin)

            # 1. Origin-scoped headers (NEVER use global extra_http_headers — prevents leaks to 3rd parties!)
            if auth_vault.headers:
                scoped_headers = dict(auth_vault.headers)

                async def _inject_scoped_headers(route: Any) -> None:
                    req = route.request
                    if origin_tuple(req.url) == expected_origin:
                        merged = {**req.headers, **scoped_headers}
                        await route.continue_(headers=merged)
                    else:
                        await route.continue_()

                await context.route("**/*", _inject_scoped_headers)

            # 2. Origin-scoped cookies
            cookies = auth_vault.parsed_cookies()
            if cookies:
                await context.add_cookies(
                    [{"name": c["name"], "value": c["value"], "url": canonical_origin} for c in cookies]
                )

            # 3. Origin-scoped localStorage / sessionStorage
            if auth_vault.local_storage or auth_vault.session_storage:
                init_js = (
                    "(() => {"
                    f"const targetOrigin = {json.dumps(canonical_origin)};"
                    f"const lsData = {json.dumps(auth_vault.local_storage)};"
                    f"const ssData = {json.dumps(auth_vault.session_storage)};"
                    "if (window.location.origin !== targetOrigin) return;"
                    "try {"
                    "for (const [k, v] of Object.entries(lsData || {})) { window.localStorage.setItem(k, String(v)); }"
                    "for (const [k, v] of Object.entries(ssData || {})) { window.sessionStorage.setItem(k, String(v)); }"
                    "} catch {}"
                    "})();"
                )
                await context.add_init_script(init_js)

        await context.add_init_script(FLASH_GUARD_JS)
        page = await context.new_page()
        page.set_default_timeout(10000)
        return PlaywrightCDPSession(
            context=context,
            page=page,
            device=device,
            viewport_width=prof["width"],
            viewport_height=prof["height"],
            is_mobile=bool(prof["is_mobile"]),
            auth_vault=auth_vault,
            login_site=canonical_origin,
            behind_proxy=True,
        )
