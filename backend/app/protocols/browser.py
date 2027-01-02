from __future__ import annotations

from typing import Any, Awaitable, Callable, Protocol

from app.models import DOMProbeFacts, DeviceProfile, KeyboardAuditSummary, PersonaId, Point, Rect

FrameCallback = Callable[[str, int, int], Awaitable[None]]


class BrowserSession(Protocol):
    """Per-audit isolated browser session (Playwright CDP or future Chrome Extension tab)."""

    async def navigate(self, url: str) -> None: ...

    async def start_stream(self, on_frame: FrameCallback) -> None: ...

    async def stop_stream(self) -> None: ...

    async def capture_jpeg(self, quality: int = 72) -> bytes: ...

    async def probe_dom(self) -> DOMProbeFacts: ...

    async def count_axe_failures(self) -> int | None: ...

    async def audit_keyboard_navigation(self, max_tabs: int = 12) -> KeyboardAuditSummary: ...

    async def execute_computer_use(
        self,
        name: str,
        arguments: dict[str, Any],
        persona: PersonaId,
        step_seed: int,
        severity: float = 0.7,
    ) -> tuple[str, Point | None, Point | None, Rect | None, str | None]: ...

    async def execute_keyboard(self, action: str, text: str = "") -> str: ...

    async def execute_voice(self, heard: str) -> tuple[str, Rect | None, bool]: ...

    async def forward_user_input(self, payload: dict[str, Any]) -> dict[str, Any] | None: ...

    async def inject_patch(
        self, css_patch: str, js_patch: str
    ) -> tuple[bool, str, list[dict[str, Any]]]: ...

    async def toggle_patch(self, enabled: bool) -> bool: ...

    async def get_rects_for_selectors(self, selectors: list[str]) -> list[dict[str, Any]]: ...

    async def locate_findings(self, selectors: list[str], *, scroll: bool = False) -> list[dict[str, Any]]: ...

    async def close(self) -> None: ...


class BrowserDriver(Protocol):
    """Lifecycle manager for creating isolated BrowserSession instances."""

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def check_html(self, html: str) -> list[Any] | None: ...

    async def new_session(
        self,
        *,
        device: DeviceProfile = "desktop",
        auth_vault: Any = None,
        target_origin: str = "",
    ) -> BrowserSession: ...

    @property
    def is_ready(self) -> bool: ...
