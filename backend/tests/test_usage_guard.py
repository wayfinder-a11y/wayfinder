import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main, usage_guard
from app.orchestrator import WayfinderSessionController
from app.usage_guard import COST_CENTS, PaidLimitReached, UsageGuard, extra_source_cents


class SharedNumber:
    def __init__(self, cents: int = 0, broken: bool = False) -> None:
        self.cents, self.broken = cents, broken

    async def spent(self, day: str) -> int:
        if self.broken:
            raise OSError("no database")
        return self.cents

    async def add(self, day: str, cents: int) -> None:
        if self.broken:
            raise OSError("no database")
        self.cents += cents


@pytest.mark.asyncio
async def test_all_instances_share_the_budget_of_the_day():
    shared = SharedNumber()
    one, two = (UsageGuard(daily_cents=2 * COST_CENTS["run"], visitor_cents=0, store=shared) for _ in range(2))
    await one.charge("run")
    await two.charge("run")
    with pytest.raises(PaidLimitReached) as stop:
        await one.charge("run")
    assert stop.value.code == "daily_limit"
    assert shared.cents == 2 * COST_CENTS["run"]  # refused work is not counted


@pytest.mark.asyncio
async def test_the_limit_holds_without_the_database():
    guard = UsageGuard(daily_cents=COST_CENTS["run"], visitor_cents=0, store=SharedNumber(broken=True))
    await guard.charge("run")
    with pytest.raises(PaidLimitReached):
        await guard.charge("run")


@pytest.mark.asyncio
async def test_parallel_work_does_not_pass_the_limit():
    guard = UsageGuard(daily_cents=3 * COST_CENTS["run"], visitor_cents=0, store=SharedNumber())
    done = await asyncio.gather(*(guard.charge("run") for _ in range(10)), return_exceptions=True)
    assert done.count(None) == 3


@pytest.mark.asyncio
async def test_one_visitor_does_not_use_the_budget_of_the_others(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(usage_guard.time, "monotonic", lambda: now[0])
    guard = UsageGuard(daily_cents=0, visitor_cents=COST_CENTS["run"])
    a, b = guard.visitor_key({"x-forwarded-for": "192.0.2.1"}), guard.visitor_key({"x-forwarded-for": "192.0.2.2"})
    await guard.charge("run", a)
    with pytest.raises(PaidLimitReached) as stop:
        await guard.charge("run", a)
    assert stop.value.code == "visitor_limit"
    await guard.charge("run", b)
    now[0] += usage_guard.VISITOR_WINDOW_S
    await guard.charge("run", a)


def test_a_visitor_cannot_choose_the_address():
    guard = UsageGuard(daily_cents=0, visitor_cents=1)
    real = guard.visitor_key({"x-forwarded-for": "192.0.2.1"})
    assert guard.visitor_key({"x-forwarded-for": "198.51.100.9, 192.0.2.1"}) == real
    assert "192.0.2.1" not in real
    assert guard.visitor_key({}) == ""


@pytest.mark.asyncio
async def test_a_refused_run_opens_no_browser_and_says_why():
    sent = []

    class Sink:
        async def send_json(self, payload):
            sent.append(payload)

    class Engine:
        is_configured = True

    async def refuse(_user, count=True):
        raise PaidLimitReached("daily_limit", "used up")

    ctrl = WayfinderSessionController(
        session_id="limit", sink=Sink(), driver=None, engine=Engine(), semaphore=asyncio.Semaphore(1), charge_run=refuse
    )
    await ctrl._run_with_limit(None)
    assert sent == [{"type": "error", "code": "daily_limit", "message": "used up"}]


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/heal/tab", {"url": "https://example.com", "title": "x"}),
        ("/api/assist/describe", {"url": "https://example.com", "items": []}),
        ("/api/assist/simplify", {"url": "https://example.com"}),
        ("/api/pr/diff", {"source_code": "x", "patch": {"summary": "x", "css_patch": "", "js_patch": "", "barriers": [], "expected_impact": ""}}),
    ],
)
def test_each_paid_route_stops_at_the_limit(monkeypatch, path, body):
    class Engine:
        is_configured = True

    monkeypatch.setattr(main, "agent_engine", Engine())
    monkeypatch.setattr(main, "usage_guard", UsageGuard(daily_cents=1, visitor_cents=0))
    main.usage_guard._day_cents = 1
    main.usage_guard._day = usage_guard.datetime.now(usage_guard.UTC).date().isoformat()
    answer = TestClient(main.app).post(path, json=body)
    assert answer.status_code == 429, answer.text
    assert "00:00 UTC" in answer.json()["detail"]


@pytest.mark.parametrize("path", ["/api/heal/tab", "/api/assist/describe", "/api/assist/simplify", "/api/pr/diff"])
def test_a_wrong_request_costs_nothing(monkeypatch, path):
    class Engine:
        is_configured = True

    guard = UsageGuard(daily_cents=100, visitor_cents=0)
    monkeypatch.setattr(main, "agent_engine", Engine())
    monkeypatch.setattr(main, "usage_guard", guard)
    assert TestClient(main.app).post(path, json={}).status_code == 422
    assert guard._day_cents == 0


@pytest.mark.asyncio
async def test_a_look_at_the_budget_does_not_count():
    guard = UsageGuard(daily_cents=COST_CENTS["run"], visitor_cents=0)
    await guard.charge("run", count=False)
    await guard.charge("run")
    with pytest.raises(PaidLimitReached):
        await guard.charge("run", count=False)


def test_a_long_source_file_costs_more():
    assert extra_source_cents(8_000) == 0
    assert extra_source_cents(11_001) == 1
    # Gemini reads and writes 60,000 characters (about 15,000 tokens each) for about 27 cents
    assert COST_CENTS["source_change"] + extra_source_cents(60_000) == 28


def test_the_source_route_counts_the_length_before_gemini_starts(monkeypatch):
    class Engine:
        is_configured = True

        async def generate_source_patch(self, **_):
            raise AssertionError("Gemini must not start")

    monkeypatch.setattr(main, "agent_engine", Engine())
    monkeypatch.setattr(main, "usage_guard", UsageGuard(daily_cents=10, visitor_cents=0))
    patch = {"summary": "x", "css_patch": "", "js_patch": "", "barriers": [], "expected_impact": ""}
    answer = TestClient(main.app).post("/api/pr/diff", json={"source_code": "x" * 60_000, "patch": patch})
    assert answer.status_code == 429, answer.text
