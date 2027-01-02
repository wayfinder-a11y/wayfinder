from __future__ import annotations

import asyncio
import contextlib
import http.server
import socketserver
import sys
import threading
from pathlib import Path

import pytest
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.drivers.playwright_cdp as pcdp
from app.drivers.egress_proxy import BLOCKED_HEADER
from app.drivers.page_scripts import DOM_PROBE_SCRIPT
from app.drivers.playwright_cdp import PlaywrightCDPSession


class _HardeningHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002
        return

    def do_GET(self):  # noqa: N802
        if self.path == "/api.json":
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/doc.pdf":
            body = b"%PDF-1.4\n%stub"
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/loop":
            self.send_response(302)
            self.send_header("Location", "/loop")
            self.end_headers()
        elif self.path == "/spa":
            body = (
                b"<!doctype html><html lang='en'><head><title>SPA Hydration</title></head>"
                b"<body><div id='root'></div><script>"
                b"setTimeout(() => {"
                b"const m = document.createElement('main');"
                b"const h = document.createElement('h1'); h.textContent = 'Loaded SPA Dashboard';"
                b"const p = document.createElement('p'); p.textContent = 'This content hydrated asynchronously after domcontentloaded to simulate a client-side React or Vue application mounting cleanly.';"
                b"m.appendChild(h); m.appendChild(p); document.getElementById('root').appendChild(m);"
                b"}, 350);"
                b"</script></body></html>"
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            body = b"<!doctype html><html lang='en'><head><title>OK</title></head><body><main><h1>Hello</h1></main></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(body)


@pytest.fixture
def local_test_server():
    # One thread for each connection: Chromium can open a spare connection, and that must not stop the next request
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _HardeningHandler)
    server.daemon_threads = True
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.asyncio
async def test_navigate_rejects_non_html_and_redirect_loops_and_settles_spa(local_test_server, monkeypatch):
    # Bypass SSRF block strictly inside this unit test for our ephemeral loopback fixture server
    monkeypatch.setattr(pcdp, "validate_and_resolve_url", lambda u: u)

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = await b.new_context(viewport={"width": 1280, "height": 800})
        page = await ctx.new_page()
        sess = PlaywrightCDPSession(ctx, page)

        with pytest.raises(ValueError, match="non-HTML content \\(application/json\\)"):
            await sess.navigate(f"{local_test_server}/api.json")

        with pytest.raises(ValueError, match=r"non-HTML content \(application/pdf\)|file download"):
            await sess.navigate(f"{local_test_server}/doc.pdf")

        with pytest.raises(ValueError, match="redirect loop"):
            await sess.navigate(f"{local_test_server}/loop")

        await sess.navigate(f"{local_test_server}/spa")
        text = await page.locator("body").inner_text()
        assert "Loaded SPA Dashboard" in text, text

        await ctx.close()
        await b.close()


@pytest.mark.asyncio
async def test_dom_probe_detects_unlabeled_iframe_and_open_shadow_dom_barriers():
    html = """<!doctype html><html lang="en"><head><title>Iframe & Shadow</title></head>
    <body><main>
      <h1>Embedded Components</h1>
      <iframe src="about:blank" width="320" height="180"></iframe>
      <iframe src="about:blank" title="Accessible Embed" width="320" height="180"></iframe>
      <div id="wc-host"></div>
      <script>
        const host = document.getElementById("wc-host");
        const sr = host.attachShadow({ mode: "open" });
        const btn = document.createElement("button");
        btn.style.width = "40px";
        btn.style.height = "40px";
        sr.appendChild(btn);
        const img = document.createElement("img");
        img.src = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='32' height='32'%3E%3C/svg%3E";
        img.width = 32;
        img.height = 32;
        sr.appendChild(img);
      </script>
    </main></body></html>"""

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await b.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        probe = await page.evaluate(DOM_PROBE_SCRIPT)
        await b.close()

    issues = probe["issues"]
    assert any(i["kind"] == "unlabeled_control" and "iframe" in i["detail"].lower() for i in issues), issues
    assert not any("Accessible Embed" in i["detail"] for i in issues), issues
    assert any(i["kind"] == "unlabeled_control" and "shadow dom" in i["detail"].lower() for i in issues), issues
    assert any(i["kind"] == "missing_alt" and "shadow dom" in i["detail"].lower() for i in issues), issues


@pytest.mark.asyncio
@pytest.mark.parametrize(("address", "public"), [("http://10.0.0.1/", False), ("http://93.184.216.34/", True)])
async def test_silent_browser_does_not_hang_the_address_check(address, public):
    class SilentResponse:
        url = address

        async def server_addr(self):
            await asyncio.sleep(60)

    session = pcdp.PlaywrightCDPSession(None, None)  # type: ignore[arg-type]
    assert await asyncio.wait_for(session._is_answer_public(SilentResponse()), 4) is public  # type: ignore[arg-type]


def test_internal_addresses_are_not_public():
    from app.drivers.target_url import is_public_ip

    for address in ("127.0.0.1", "10.1.2.3", "172.20.0.1", "192.168.1.1", "169.254.169.254", "0.0.0.0", "::1", "[::1]", "fd00::1", "fe80::1%eth0", "::ffff:10.0.0.1"):
        assert not is_public_ip(address), address
    for address in ("93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946", "::ffff:93.184.216.34"):
        assert is_public_ip(address), address


@pytest.mark.asyncio
async def test_public_address_that_leads_to_an_internal_server_is_refused(local_test_server, monkeypatch):
    """The first address passes the check. The server that answers is internal, as after a redirect or a DNS change."""
    monkeypatch.setattr(pcdp, "validate_and_resolve_url", lambda u: u)
    driver = pcdp.PlaywrightCDPDriver()
    await driver.start()
    try:
        session = await driver.new_session()
        with pytest.raises(ValueError, match="internal network address"):
            await session.navigate(local_test_server.replace("127.0.0.1", "localhost") + "/")
        assert session._page.url == "about:blank"
        await session.navigate(f"{local_test_server}/")  # the demo pages are at 127.0.0.1
        assert session._page.url.startswith(local_test_server)

        # Chromium itself finds no server for an internal address, so frames and images cannot reach it either
        for address in ("http://10.0.0.1/", "http://169.254.169.254/", "http://127.0.0.2/", "http://metadata.google.internal/"):
            answer = None
            with contextlib.suppress(PlaywrightError):  # a browser policy of the host can refuse it before our proxy
                answer = await session._page.goto(address, timeout=3000)
            assert answer is None or answer.headers.get(BLOCKED_HEADER) == "internal", address
    finally:
        await driver.stop()
