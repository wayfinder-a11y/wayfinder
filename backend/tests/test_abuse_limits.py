"""Limits for one visitor, the size of a request, and what a hostile page can reach."""
import asyncio
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from starlette.websockets import WebSocketDisconnect

from app import main, visitor_limits
from app.auth_secrets import is_same_site
from app.drivers import egress_proxy, playwright_cdp
from app.drivers.target_url import is_public_ip
from app.engines.gemini_extension import MAX_LIST_CHARS, _list_for_prompt, is_safe_attribute
from app.models import MAX_SOURCE_CHARS, SourceDiffRequest, StartRunPayload, TabDomFix
from app.orchestrator import WayfinderSessionController
from app.usage_guard import UsageGuard
from app.vcs import get_vcs_provider
from app.visitor_limits import LIVE_BROWSERS, PER_HOUR, SOCKETS, TooMuchWork, Visit, VisitorLimits

FROM = {"x-forwarded-for": "192.0.2.7"}


def test_pages_in_one_hour(monkeypatch):
    now = [10.0]
    monkeypatch.setattr(visitor_limits.time, "monotonic", lambda: now[0])
    limits = VisitorLimits()
    for _ in range(PER_HOUR["page"]):
        limits.count("page", "a")
    with pytest.raises(TooMuchWork, match="120 pages in one hour"):
        limits.count("page", "a")
    limits.count("page", "b")
    limits.count("page", "")
    now[0] += visitor_limits.VISITOR_WINDOW_S
    limits.count("page", "a")


def test_one_visitor_cannot_take_all_browsers():
    limits = VisitorLimits()
    visits = [Visit(limits, "a") for _ in range(LIVE_BROWSERS + 1)]
    for visit in visits[:-1]:
        visit.take_browser()
        visit.take_browser()  # the same session keeps its place
    with pytest.raises(TooMuchWork):
        visits[-1].take_browser()
    visits[-1].return_browser()  # it has none, so it gives none back
    with pytest.raises(TooMuchWork):
        visits[-1].take_browser()
    visits[0].return_browser()
    visits[-1].take_browser()


@pytest.mark.asyncio
async def test_a_closed_session_gives_the_browser_back():
    class Sink:
        async def send_json(self, payload):
            pass

    class Driver:
        async def new_session(self, **_):
            raise RuntimeError("no browser")

    limits = VisitorLimits()
    ctrl = WayfinderSessionController(
        session_id="s", sink=Sink(), driver=Driver(), engine=None, semaphore=asyncio.Semaphore(1), visit=Visit(limits, "a")
    )
    with pytest.raises(RuntimeError):
        await ctrl._ensure_browser()
    await ctrl.close()
    assert not limits._open["browser"]


def test_too_many_tabs(monkeypatch):
    monkeypatch.setattr(main, "visitor_limits", VisitorLimits())
    client = TestClient(main.app)
    open_tabs = [client.websocket_connect(f"/ws/session/{n}", headers=FROM).__enter__() for n in range(SOCKETS)]
    with client.websocket_connect("/ws/session/more", headers=FROM) as ws:
        assert ws.receive_json()["code"] == "too_many_tabs"
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    for tab in open_tabs:
        tab.close()


def test_pull_requests_have_a_limit(monkeypatch):
    monkeypatch.setattr(main, "visitor_limits", VisitorLimits())
    client = TestClient(main.app)
    answers = [client.post("/api/pr/create", json={}, headers=FROM).status_code for _ in range(PER_HOUR["pull_request"] + 1)]
    assert answers[-1] == 429 and set(answers[:-1]) == {422}


def test_ipv6_addresses_of_one_connection_are_one_visitor():
    guard = UsageGuard(daily_cents=0, visitor_cents=0)
    key = [guard.visitor_key({"x-forwarded-for": a}) for a in ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:3::1")]
    assert key[0] == key[1] != key[2]


def test_large_requests_are_refused():
    client = TestClient(main.app)
    size = visitor_limits.MAX_BODY_BYTES + 1
    assert client.post("/api/assist/describe", content=b"x" * size).status_code == 422  # a screenshot can be larger
    assert client.post("/api/assist/simplify", content=b"x" * size).status_code == 413
    assert client.post("/api/assist/simplify", content=iter([b"x" * size])).status_code == 413  # without a declared size
    with pytest.raises(ValidationError):
        StartRunPayload(target_url="/demo/checkout", goal="x" * 1001)
    with pytest.raises(ValidationError):
        SourceDiffRequest(source_code="x" * (MAX_SOURCE_CHARS + 1), patch={})


def test_many_wrong_items_give_a_short_answer():
    answer = TestClient(main.app).post("/api/heal/tab", content=b'{"url":"x","issues":[' + b"1," * 400_000 + b"1]}")
    assert answer.status_code == 422 and len(answer.content) < 3000 and "input" not in answer.json()["detail"][0]


def test_long_values_do_not_go_into_a_prompt():
    huge = "x" * 900_000
    assert len(_list_for_prompt([{"detail": huge, huge: "a"}] * 200)) <= 2 * MAX_LIST_CHARS
    assert json.loads(_list_for_prompt([{"selector": "#a", "kind": "tiny_target"}])) == [{"selector": "#a", "kind": "tiny_target"}]


@pytest.mark.parametrize("address", ["http://127.0.0.1:18082/any/path?q=1#", "https://a.example/#", "https://a.example/?q", "https://u:p@a.example", "http://a.example", "file:///etc"])
def test_a_repository_server_needs_a_plain_https_address(address):
    with pytest.raises(ValueError, match="https address"):
        get_vcs_provider("gitlab", token="t", base_url=address)


@pytest.mark.asyncio
async def test_a_repository_server_cannot_be_internal():
    proxy = egress_proxy.EgressProxy()
    await proxy.start()
    try:
        for address in ("https://127.0.0.1", "https://169.254.169.254", "metadata.google.internal"):
            with pytest.raises(httpx.ProxyError):
                await get_vcs_provider("gitlab", token="t", base_url=address, proxy=proxy.address).verify_token()
    finally:
        await proxy.stop()
    assert get_vcs_provider("gitlab", token="t", proxy="http://x")._proxy is None
    assert get_vcs_provider("github", token="t", base_url="https://a.example")._api == "https://api.github.com"


def test_a_closed_tab_gives_its_place_back_while_it_waits(monkeypatch):
    """Before this, two reloads while all browsers are in use blocked the visitor."""
    limits = VisitorLimits()
    monkeypatch.setattr(main, "visitor_limits", limits)
    monkeypatch.setattr(main, "session_semaphore", asyncio.Semaphore(0))
    with TestClient(main.app) as client:
        for n in range(LIVE_BROWSERS + 1):
            with client.websocket_connect(f"/ws/session/wait{n}", headers=FROM) as ws:
                ws.send_json({"type": "preview_url", "payload": {"target_url": "/demo/checkout"}})
                while (message := ws.receive_json())["type"] in ("connected", "ping", "auth_updated"):
                    pass
                assert message.get("waiting"), message
                ws.close()
                for _ in range(50):
                    if not limits._open["browser"]:
                        break
                    time.sleep(0.05)
                assert not limits._open["browser"]


@pytest.mark.asyncio
async def test_a_tab_cannot_fill_the_memory():
    async def receive():
        return "x" * 900_000

    with pytest.raises(TooMuchWork):
        await visitor_limits.Inbox().fill(receive)


def test_security_headers():
    answer = TestClient(main.app).get("/api/health")
    assert answer.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'self'" in answer.headers["content-security-policy"]


@pytest.mark.parametrize(
    ("attr", "value", "selector", "safe"),
    [
        ("aria-label", "Close", "#x", True),
        ("ALT", "A chart", "img", True),
        ("content", "width=device-width, initial-scale=1", "meta[name='viewport']", True),
        ("content", "0;url=https://example.com", "meta[http-equiv=refresh]", False),
        ("href", "https://example.com", "a", False),
        ("formaction", "https://example.com", "button", False),
        ("srcdoc", "<p>", "iframe", False),
        ("onclick", "x()", "a", False),
        ("style", "position:fixed", "a", False),
    ],
)
def test_the_extension_changes_only_descriptions(attr, value, selector, safe):
    assert is_safe_attribute(TabDomFix(action="set_attr", selector=selector, attr=attr, value=value)) is safe


def test_login_values_stay_on_their_site():
    site = "https://app.example.com"
    assert all(is_same_site(u, site) for u in ("https://app.example.com/login", "https://sso.app.example.com/", "https://example.com/"))
    assert is_same_site("https://example.com/", "http://example.com")
    for url in ("http://app.example.com/", "https://evil.com/", "https://app.example.com.evil.com/", "https://com/", "about:blank"):
        assert not is_same_site(url, site), url


@pytest.mark.asyncio
async def test_a_public_name_cannot_lead_to_an_internal_server(monkeypatch):
    """The page asks for a public name that points to an internal address, as in a DNS rebinding attack."""
    assert not is_public_ip("100.64.0.1")
    hits = []

    async def internal(reader, writer):
        hits.append(await reader.readline())
        writer.write(b"HTTP/1.1 200 OK\r\nAccess-Control-Allow-Origin: *\r\nContent-Length: 6\r\nConnection: close\r\n\r\nsecret")
        writer.close()

    server = await asyncio.start_server(internal, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    loop = asyncio.get_running_loop()
    real = loop.getaddrinfo

    async def lookup(host, *args, **kwargs):
        return await real("127.0.0.1" if host == "rebind.example.com" else host, *args, **kwargs)

    monkeypatch.setattr(loop, "getaddrinfo", lookup)
    driver = playwright_cdp.PlaywrightCDPDriver()
    await driver.start()
    proxy_port = int(driver.proxy.address.rsplit(":", 1)[1])

    async def ask(head: str) -> bytes:
        reader, writer = await asyncio.open_connection("127.0.0.1", proxy_port)
        writer.write(head.encode() + b"\r\n\r\n")
        answer = await asyncio.wait_for(reader.read(), 5)
        writer.close()
        return answer

    try:
        for address in (f"rebind.example.com:{port}", f"[::1]:{port}", "169.254.169.254:80", "0.0.0.0:80"):
            for head in (f"GET http://{address}/ HTTP/1.1", f"CONNECT {address} HTTP/1.1"):
                assert b"x-wayfinder-blocked: internal" in await ask(head), head
        page = await (await driver._browser.new_context()).new_page()
        for address in (f"http://127.0.0.1:{port}/", f"http://localhost:{port}/"):
            answer = await page.goto(address)
            assert answer.headers.get(egress_proxy.BLOCKED_HEADER) == "internal", address
        assert hits == []
        driver.proxy.local_ports.add(port)  # a demo page of this server stays open
        await page.goto(f"http://127.0.0.1:{port}/demo/checkout?x=1")
        assert await page.inner_text("body") == "secret" and hits[0] == b"GET /demo/checkout?x=1 HTTP/1.1\r\n"
        # A hostile page must not use the API of this server, where it has no address and no limit
        for head in (f"POST http://127.0.0.1:{port}/demo/checkout", f"GET http://127.0.0.1:{port}/api/presets", f"CONNECT 127.0.0.1:{port}"):
            assert b"x-wayfinder-blocked: internal" in await ask(f"{head} HTTP/1.1"), head
        assert len(hits) == 1
    finally:
        await driver.stop()
        server.close()


@pytest.mark.asyncio
async def test_chromium_gets_no_keys(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "not-for-the-browser")
    seen = {}

    async def launch(self, options):
        seen.update(options)

    monkeypatch.setattr(playwright_cdp.PlaywrightCDPDriver, "_launch", launch)
    driver = playwright_cdp.PlaywrightCDPDriver()
    await driver.start()
    await driver.stop()
    assert "PATH" in seen["env"] and "not-for-the-browser" not in seen["env"].values()
