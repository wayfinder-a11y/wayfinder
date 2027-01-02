"""Limits for the free work of one visitor, and for the size of a request. Each instance counts alone."""

from __future__ import annotations

import asyncio
import time
from collections import Counter, OrderedDict, deque
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from app.auth_firebase import GUEST_LIMIT_TEXT, LoginRequired
from app.config import settings
from app.drivers.target_url import PageLoadError
from app.usage_guard import MAX_VISITORS, VISITOR_WINDOW_S

FreeWork = Literal["page", "pull_request", "guest_audit"]
PER_HOUR: dict[FreeWork, int] = {"page": 120, "pull_request": 10}
DAY_S = 86_400.0
LIVE_BROWSERS = 2
SOCKETS = 4
MAX_BODY_BYTES = 1024 * 1024
LARGE_BODY_BYTES = {
    "/api/assist/describe": 8 * 1024 * 1024,  # the extension sends one screenshot
    "/api/pr/create": 2 * 1024 * 1024,  # a complete source file
}


class TooMuchWork(PageLoadError):
    """The message is plain and can go to the visitor."""


class VisitorLimits:
    """A visitor without an address (a local server) has no limit."""

    def __init__(self) -> None:
        self._done: OrderedDict[tuple[FreeWork, str], deque[float]] = OrderedDict()
        self._open: dict[str, Counter[str]] = {"browser": Counter(), "socket": Counter()}

    def count(self, work: FreeWork, visitor: str) -> None:
        if not visitor:
            return
        now = time.monotonic()
        guest = work == "guest_audit"
        limit, window = (settings.guest_audits_per_day, DAY_S) if guest else (PER_HOUR[work], VISITOR_WINDOW_S)
        used = self._done.setdefault((work, visitor), deque())
        self._done.move_to_end((work, visitor))
        while len(self._done) > MAX_VISITORS:
            self._done.popitem(last=False)
        while used and now - used[0] >= window:
            used.popleft()
        if len(used) >= limit:
            if guest:
                raise LoginRequired(GUEST_LIMIT_TEXT)
            what = "pages" if work == "page" else "pull requests"
            raise TooMuchWork(f"You reached the limit of {limit} {what} in one hour. Try again later.")
        used.append(now)

    def check_guest_audit(self, visitor: str) -> None:
        """Refuse before the page opens. count() decides."""
        now = time.monotonic()
        if visitor and sum(now - t < DAY_S for t in self._done.get(("guest_audit", visitor), ())) >= settings.guest_audits_per_day:
            raise LoginRequired(GUEST_LIMIT_TEXT)

    def give_back(self, work: FreeWork, visitor: str) -> None:
        if used := self._done.get((work, visitor)):
            used.pop()

    def enter(self, place: Literal["browser", "socket"], visitor: str) -> bool:
        """Take one place. The caller must give it back with leave()."""
        limit = LIVE_BROWSERS if place == "browser" else SOCKETS
        if visitor and self._open[place][visitor] >= limit:
            return False
        self._open[place][visitor] += 1
        return True

    def leave(self, place: Literal["browser", "socket"], visitor: str) -> None:
        self._open[place][visitor] -= 1
        if self._open[place][visitor] <= 0:
            del self._open[place][visitor]


class Visit:
    """The limits of the visitor of one session."""

    def __init__(self, limits: VisitorLimits, visitor: str) -> None:
        self._limits, self._visitor, self._has_browser = limits, visitor, False

    def open_page(self) -> None:
        self._limits.count("page", self._visitor)

    def check_guest_audit(self) -> None:
        self._limits.check_guest_audit(self._visitor)

    def guest_audit(self) -> None:
        self._limits.count("guest_audit", self._visitor)

    def give_back_guest_audit(self) -> None:
        self._limits.give_back("guest_audit", self._visitor)

    def take_browser(self) -> None:
        if self._has_browser:
            return
        if not self._limits.enter("browser", self._visitor):
            raise TooMuchWork(f"You have {LIVE_BROWSERS} live pages open already. Close one Wayfinder tab, and try again.")
        self._has_browser = True

    def return_browser(self) -> None:
        if self._has_browser:
            self._has_browser = False
            self._limits.leave("browser", self._visitor)


class Inbox:
    """The messages of one tab, in their order. The reader sees a closed tab also while the work waits."""

    MAX_CHARS = 2_000_000
    MAX_MESSAGES = 2_000

    def __init__(self) -> None:
        self._waiting: asyncio.Queue[str] = asyncio.Queue()
        self._chars = 0

    async def fill(self, receive: Callable[[], Awaitable[str]]) -> None:
        while True:
            raw = await receive()
            self._chars += len(raw)
            if self._chars > self.MAX_CHARS or self._waiting.qsize() >= self.MAX_MESSAGES:
                raise TooMuchWork("This tab sends too many messages.")
            self._waiting.put_nowait(raw)

    async def get(self) -> str:
        raw = await self._waiting.get()
        self._chars -= len(raw)
        return raw


SECURITY_HEADERS = [
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"strict-origin-when-cross-origin"),
    (b"content-security-policy", b"frame-ancestors 'self'; object-src 'none'; base-uri 'self'"),
    (b"strict-transport-security", b"max-age=31536000"),
]


def cache_time(path: str) -> bytes | None:
    """The browser keeps these files, so they do not use the server again."""
    if path.startswith("/assets/"):
        return b"public, max-age=31536000, immutable"  # the name changes with the content
    return b"public, max-age=3600" if path.startswith(("/brand/", "/recordings/")) else None


class RequestGuard:
    """Refuse a request body that is too large, and add the security headers to each answer."""

    def __init__(self, app: Any) -> None:
        self._app = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        size, started = 0, False
        limit = LARGE_BODY_BYTES.get(scope["path"], MAX_BODY_BYTES)

        async def guarded_receive() -> Any:
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > limit:
                raise _TooLarge
            return message

        async def guarded_send(message: Any) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                have = {name.lower() for name, _ in message.get("headers", [])}
                extra = [h for h in SECURITY_HEADERS if h[0] not in have]
                if message["status"] == 200 and b"cache-control" not in have and (cache := cache_time(scope["path"])):
                    extra.append((b"cache-control", cache))
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        declared = dict(scope["headers"]).get(b"content-length", b"0")
        try:
            if declared.isdigit() and int(declared) > limit:
                raise _TooLarge
            await self._app(scope, guarded_receive, guarded_send)
        except _TooLarge:
            if not started:
                headers = [(b"content-type", b"application/json"), (b"connection", b"close")]
                await guarded_send({"type": "http.response.start", "status": 413, "headers": headers})
                await guarded_send({"type": "http.response.body", "body": b'{"detail":"The request is too large."}'})


class _TooLarge(BaseException):
    """Not an Exception, so that a route cannot turn it into another answer."""
