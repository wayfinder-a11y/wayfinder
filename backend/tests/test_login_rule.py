"""On the public service, live audits and pages of visitors need a Google account."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app import main
from app.auth_firebase import FirebaseUser, LoginRequired, check_login
from app.config import settings
from app.models import PreviewRequestPayload, StartRunPayload
from app.orchestrator import WayfinderSessionController
from app.usage_guard import COST_CENTS, PaidLimitReached, UsageGuard
from app.visitor_limits import Visit, VisitorLimits

GOOGLE = FirebaseUser(uid="g1", provider="google.com")


@pytest.fixture
def public_service(monkeypatch):
    monkeypatch.setattr(settings, "google_login_required", True)


def controller():
    sent: list[dict] = []
    charged: list[FirebaseUser | None] = []

    class Sink:
        async def send_json(self, payload):
            sent.append(payload)

    class Engine:
        is_configured = True

    async def charge(user, count=True):
        if count:
            charged.append(user)

    ctrl = WayfinderSessionController(session_id="s", sink=Sink(), driver=None, engine=Engine(), semaphore=asyncio.Semaphore(1), charge_run=charge)
    return ctrl, sent, charged


def test_only_a_google_account_passes(public_service):
    check_login(GOOGLE)
    for user in (None, FirebaseUser(uid="a", provider="anonymous", is_anonymous=True), FirebaseUser(uid="e", provider="password")):
        with pytest.raises(LoginRequired):
            check_login(user)


def test_your_own_server_needs_no_login(monkeypatch):
    monkeypatch.delenv("K_SERVICE", raising=False)
    check_login(None)
    monkeypatch.setenv("K_SERVICE", "x")
    with pytest.raises(LoginRequired):
        check_login(None)


@pytest.mark.asyncio
async def test_an_audit_without_a_login_costs_nothing(public_service):
    ctrl, sent, charged = controller()
    ctrl._visit = Visit(VisitorLimits(), "a")
    await ctrl._run_with_limit(StartRunPayload(target_url="https://example.com/demo/checkout", goal="Buy"))
    assert [m["code"] for m in sent] == ["login_required"] and charged == []


@pytest.mark.asyncio
@pytest.mark.parametrize("url", ["https://example.com", "https://example.com/demo/checkout", "example.com/demo/checkout", "//example.com/demo/checkout"])
async def test_only_our_demo_pages_open_without_a_login(public_service, url):
    ctrl, sent, _ = controller()
    await ctrl.preview_url(PreviewRequestPayload(target_url=url))
    assert sent[-1]["code"] == "login_required"
    ctrl._count_page("/demo/checkout")


@pytest.mark.asyncio
async def test_a_guest_gets_one_audit_of_a_demo_page_each_day(public_service, monkeypatch):
    ctrl, sent, charged = controller()
    ran = []

    async def pipeline(payload):
        await ctrl._pay_for_run()
        ran.append(payload.target_url)

    monkeypatch.setattr(ctrl, "_run_pipeline", pipeline)
    limits, demo = VisitorLimits(), StartRunPayload(target_url="/demo/checkout", goal="Buy")
    ctrl._visit = Visit(limits, "a")
    await ctrl._run_with_limit(demo)
    await ctrl._run_with_limit(demo)
    assert len(ran) == 1 and charged == [None]
    assert sent[-1]["code"] == "login_required" and "for today" in sent[-1]["message"]
    ctrl._visit = Visit(limits, "b")
    await ctrl._run_with_limit(demo)
    ctrl._user, ctrl._visit = GOOGLE, Visit(limits, "a")
    await ctrl._run_with_limit(demo)
    assert len(ran) == 3


@pytest.mark.asyncio
async def test_a_guest_keeps_the_audit_when_it_does_not_start(public_service, monkeypatch):
    ctrl, sent, _ = controller()
    ctrl._visit = Visit(VisitorLimits(), "a")
    full = [True]

    async def charge(user, count=True):
        if full[0] and count:
            raise PaidLimitReached("daily_limit", "used up")

    async def page_does_not_open(payload):
        pass

    ctrl._charge_run = charge
    demo = StartRunPayload(target_url="/demo/checkout", goal="Buy")
    with pytest.raises(PaidLimitReached):
        await ctrl._pay_for_run()
    monkeypatch.setattr(ctrl, "_run_pipeline", page_does_not_open)
    await ctrl._run_with_limit(demo)
    full[0] = False
    await ctrl._pay_for_run()
    with pytest.raises(LoginRequired):
        await ctrl._pay_for_run()
    assert sent == []


def test_paid_routes_need_the_login(public_service):
    client = TestClient(main.app)
    for path in ("/api/pr/diff", "/api/pr/create"):
        answer = client.post(path, json={})
        assert answer.status_code == 401 and "Google" in answer.json()["detail"]


@pytest.mark.asyncio
async def test_each_account_has_its_own_day():
    class Store(dict):
        async def spent(self, key):
            return self.get(key, 0)

        async def add(self, key, cents):
            self[key] = self.get(key, 0) + cents

    store, run = Store(), COST_CENTS["run"]
    one, two = (UsageGuard(daily_cents=100 * run, visitor_cents=1, account_cents=2 * run, open_cents=run, store=store) for _ in range(2))
    await one.charge("run", "address", "g1")
    await two.charge("run", "address", "g1")
    with pytest.raises(PaidLimitReached, match="your account"):
        await one.charge("run", "address", "g1")
    await one.charge("run", "address", "g2")
    await two.charge("run")  # without a login: one budget for all of them
    with pytest.raises(PaidLimitReached):
        await one.charge("run")
    assert not any("g1" in key for key in store)
