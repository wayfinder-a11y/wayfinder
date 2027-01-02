"""Limits for the paid Gemini calls: one budget for the service for each day, and one limit for each visitor."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import logging
import math
import os
import secrets
import time
from collections import deque
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from app.config import settings

logger = logging.getLogger(__name__)

PaidWork = Literal["run", "tab_repair", "source_change", "assist"]

# Estimates in US cents. A run is 14 cents on average.
COST_CENTS: dict[PaidWork, int] = {"run": 15, "tab_repair": 4, "source_change": 5, "assist": 1}
# 5 cents pay for a source file of this size. Gemini reads and writes the complete file, so a longer file costs more.
SOURCE_CHARS_IN_BASE = 11_000
SOURCE_CHARS_PER_CENT = 2_200
VISITOR_WINDOW_S = 3600.0
STORE_LIMIT_S = 3.0
MAX_VISITORS = 5000

DAILY_LIMIT_TEXT = (
    "The AI budget of this free service is used up for today. It starts again at 00:00 UTC. "
    "Quick Scan and the lenses still work, because they need no AI."
)
VISITOR_LIMIT_TEXT = (
    "You reached the limit of AI work for one hour. Try again later. "
    "Quick Scan and the lenses still work, because they need no AI."
)


ACCOUNT_LIMIT_TEXT = (
    "You used the AI work of your account for today. It starts again at 00:00 UTC. "
    "Quick Scan and the lenses still work, because they need no AI."
)


def extra_source_cents(chars: int) -> int:
    """The cost of a long source file, above the base cost of a source change."""
    return math.ceil(max(0, chars - SOURCE_CHARS_IN_BASE) / SOURCE_CHARS_PER_CENT)


class PaidLimitReached(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SpendStore(Protocol):
    async def spent(self, day: str) -> int: ...
    async def add(self, day: str, cents: int) -> None: ...


class FirestoreSpendStore:
    """One number for each day, shared by all instances. An account has its own number for each day, under a hash and not a name."""

    def __init__(self) -> None:
        self._client: Any = None

    def _doc(self, day: str) -> Any:
        if self._client is None:
            from google.cloud import firestore

            self._client = firestore.AsyncClient(project=settings.gcp_project_id)
        return self._client.collection("service_usage").document(day)

    async def spent(self, day: str) -> int:
        snap = await self._doc(day).get()
        return int((snap.to_dict() or {}).get("cents", 0)) if snap.exists else 0

    async def add(self, day: str, cents: int) -> None:
        from google.cloud import firestore

        await self._doc(day).set({"cents": firestore.Increment(cents)}, merge=True)


class UsageGuard:
    def __init__(
        self, *, daily_cents: int, visitor_cents: int, store: SpendStore | None = None, account_cents: int = 0, open_cents: int = 0
    ) -> None:
        self._daily_cents = daily_cents
        self._visitor_cents = visitor_cents
        self._account_cents = account_cents
        self._open_cents = open_cents  # work without a login
        self._store = store
        self._day = ""
        self._day_cents = 0  # of this instance: the fallback when the shared number is not available
        self._part_cents: dict[str, int] = {}  # the same for each account, and for the work without a login
        self._visitors: dict[str, deque[tuple[float, int]]] = {}
        self._lock = asyncio.Lock()
        self._salt = secrets.token_bytes(16)

    def visitor_key(self, headers: Mapping[str, str]) -> str:
        """Cloud Run adds the real address at the end. A visitor can write all entries before it."""
        address = headers.get("x-forwarded-for", "").rsplit(",", 1)[-1].strip()
        if not address and os.environ.get("K_SERVICE"):
            address = "no address"  # Cloud Run always gives one, so this request did not come from the network
        try:
            ip = ipaddress.ip_address(address)
            if ip.version == 6 and ip.ipv4_mapped is None:
                # One connection gets a whole /64 network, so all its addresses are one visitor
                address = str(ipaddress.ip_network((ip, 64), strict=False))
        except ValueError:
            pass
        return hashlib.sha256(self._salt + address.encode()).hexdigest()[:24] if address else ""

    async def _spent_today(self, day: str, part: str = "") -> int:
        here = self._part_cents.get(part, 0) if part else self._day_cents
        if self._store is not None:
            try:
                return max(here, await asyncio.wait_for(self._store.spent(_document(day, part)), STORE_LIMIT_S))
            except Exception as exc:
                logger.warning("The shared AI budget is not available: %s", type(exc).__name__)
        return here

    def _visitor_spent(self, visitor: str, now: float) -> int:
        used = self._visitors.get(visitor)
        while used and now - used[0][0] >= VISITOR_WINDOW_S:
            used.popleft()
        return sum(cents for _, cents in used or ())

    async def charge(self, work: PaidWork, visitor: str = "", account: str = "", *, cents: int | None = None, count: bool = True) -> None:
        """Count the work, or raise PaidLimitReached before it costs money. Without count it only looks."""
        cents = COST_CENTS[work] if cents is None else cents
        part = hashlib.sha256(account.encode()).hexdigest()[:32] if account else "open"
        part_limit = self._account_cents if account else self._open_cents
        async with self._lock:
            now, day = time.monotonic(), datetime.now(UTC).date().isoformat()
            if day != self._day:
                self._day, self._day_cents, self._part_cents = day, 0, {}
            if visitor and not account and self._visitor_cents and self._visitor_spent(visitor, now) + cents > self._visitor_cents:
                raise PaidLimitReached("visitor_limit", VISITOR_LIMIT_TEXT)
            if part_limit and await self._spent_today(day, part) + cents > part_limit:
                raise PaidLimitReached("visitor_limit", ACCOUNT_LIMIT_TEXT if account else DAILY_LIMIT_TEXT)
            if self._daily_cents and await self._spent_today(day) + cents > self._daily_cents:
                logger.warning("The AI budget of the day is used up")
                raise PaidLimitReached("daily_limit", DAILY_LIMIT_TEXT)
            if not count:
                return
            self._day_cents += cents
            self._part_cents[part] = self._part_cents.get(part, 0) + cents
            if visitor and not account:
                if visitor not in self._visitors and len(self._visitors) >= MAX_VISITORS:
                    self._visitors.pop(next(iter(self._visitors)))
                self._visitors.setdefault(visitor, deque()).append((now, cents))
            if self._store is not None:
                try:
                    await asyncio.wait_for(self._store.add(day, cents), STORE_LIMIT_S)
                    if part_limit:
                        await asyncio.wait_for(self._store.add(_document(day, part), cents), STORE_LIMIT_S)
                except Exception as exc:
                    logger.warning("The shared AI budget was not updated: %s", type(exc).__name__)


def _document(day: str, part: str) -> str:
    return f"{day}_{part}" if part else day


def service_guard() -> UsageGuard:
    on_cloud_run = bool(os.environ.get("K_SERVICE"))
    return UsageGuard(
        daily_cents=settings.daily_ai_budget_cents,
        visitor_cents=settings.open_visitor_ai_budget_cents if settings.needs_login else settings.visitor_ai_budget_cents,
        account_cents=settings.account_ai_budget_cents,
        open_cents=settings.open_ai_budget_cents if settings.needs_login else 0,
        store=FirestoreSpendStore() if on_cloud_run else None,
    )
