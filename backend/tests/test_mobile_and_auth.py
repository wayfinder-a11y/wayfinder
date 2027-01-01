from __future__ import annotations

import asyncio
import http.server
import json
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.auth_secrets import SecretVault, origin_string, origin_tuple
from app.drivers.playwright_cdp import PlaywrightCDPDriver
from app.engines.direct_gemini import _normalize_unified_diff
from app.models import AuthConfig, DOMProbeFacts, DOMProbeIssue, PersonaId
from app.orchestrator import WayfinderSessionController


def test_secret_vault_redaction_and_resolution():
    cfg = AuthConfig(
        headers={"Authorization": "Bearer super_secret_token_999", "Host": "evil.example"},
        basic_username="admin",
        basic_password="basic_password_456",
        cookie_header="sid=cookie_secret_777; theme=dark",
        local_storage={"jwt": "local_jwt_8888"},
        session_storage={"csrf": "session_csrf_1111"},
        secrets={"login_pass": "VaultPass!2027"},
    )
    vault = SecretVault(cfg)
    assert "Host" not in vault.headers
    assert vault.headers["Authorization"].startswith("Basic ")
    assert vault.placeholder_names() == ["LOGIN_PASS"]
    assert "header" in vault.summary() and "secret" in vault.summary()
    assert "VaultPass!2027" not in vault.summary()
    assert "cookie_secret_777" not in vault.summary()

    resolved, had_secret, display = vault.resolve_text("{{LOGIN_PASS}}")
    assert had_secret is True
    assert resolved == "VaultPass!2027"
    assert display == "{{LOGIN_PASS}} (masked)"
    assert "VaultPass!2027" not in display

    probe = DOMProbeFacts(
        active_name="Token basic_password_456",
        aria_snapshot="sid=cookie_secret_777",
        compact_html="<div data-t='local_jwt_8888'>VaultPass!2027</div>",
        visible_text_excerpt="csrf=session_csrf_1111",
        issues=[
            DOMProbeIssue(
                wf_id="wf-1",
                selector="#x",
                tag="input",
                kind="low_contrast",
                detail="Echoed VaultPass!2027",
                text="basic_password_456",
            )
        ],
    )
    redacted = vault.redact_probe(probe)
    dumped = json.dumps(redacted.model_dump())
    for secret in ("basic_password_456", "cookie_secret_777", "local_jwt_8888", "session_csrf_1111", "VaultPass!2027"):
        assert secret not in dumped, f"Secret leaked in redacted probe: {secret}"
    assert "[REDACTED]" in dumped


@pytest.mark.asyncio
async def test_mobile_390x844_emulation_and_usability_probes():
    driver = PlaywrightCDPDriver()
    try:
        session = await driver.new_session(device="mobile")
        assert session.is_mobile is True
        assert session.viewport_width == 390 and session.viewport_height == 844

        await session._page.set_content(
            """<!doctype html><html lang="en"><head><meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <title>Mobile Probe</title>
            <style>
              body { margin: 0; width: 620px; }
              .tap-mid { width: 32px; height: 32px; display: inline-block; }
              input { font-size: 13px; }
              .micro { font-size: 10px; }
            </style></head><body>
              <h1>Mobile Page</h1>
              <button class="tap-mid">OK</button>
              <input type="text" placeholder="Enter your email address" aria-label="Email" />
              <p class="micro">Tiny fine print text</p>
            </body></html>"""
        )

        metrics = await session._page.evaluate(
            "() => ({ w: window.innerWidth, screenW: window.screen.width, scrollW: document.documentElement.scrollWidth, touch: navigator.maxTouchPoints, ua: navigator.userAgent })"
        )
        assert metrics["screenW"] == 390
        assert metrics["scrollW"] >= 620
        assert metrics["touch"] > 0
        assert "Mobile" in metrics["ua"]

        probe = await session.probe_dom()
        kinds = {i.kind for i in probe.issues}
        for need in (
            "mobile_tiny_target",
            "mobile_input_zoom",
            "mobile_small_text",
            "mobile_keyboard_hint",
            "reflow_or_zoom_lock",
        ):
            assert need in kinds, f"Expected {need} in mobile probe; got {sorted(kinds)}"

        # Mobile tap + {{SECRET}} typing test
        vault = SecretVault(AuthConfig(secrets={"DEMO_PASS": "SecretMob#99"}))
        session._vault = vault
        await session._page.locator("input").focus()
        fb = await session.execute_keyboard("type_text", "{{DEMO_PASS}}")
        assert "SecretMob#99" not in fb
        assert "{{DEMO_PASS}} (masked)" in fb
        assert await session._page.locator("input").input_value() == "SecretMob#99"

        await session.close()
    finally:
        await driver.stop()


def _start_capture_server(captured: list[dict], third_party_url: str = "", host: str = "127.0.0.1"):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            captured.append(
                {
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "cookie": self.headers.get("Cookie"),
                    "x_custom": self.headers.get("X-Wayfinder-Auth"),
                }
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            if third_party_url:
                body = (
                    f"<!doctype html><html><body>"
                    f"<div id='ls'></div>"
                    f"<script>document.getElementById('ls').textContent = localStorage.getItem('spa_tok') || '';"
                    f"fetch('{third_party_url}/pixel');</script>"
                    f"</body></html>"
                )
            else:
                body = "<!doctype html><html><body>ok</body></html>"
            self.wfile.write(body.encode("utf-8"))

        def log_message(self, _fmt, *_args):
            return

    srv = http.server.ThreadingHTTPServer((host, 0), Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f"http://{host}:{port}"


@pytest.mark.asyncio
async def test_origin_scoped_auth_never_leaks_to_third_party_origin():
    target_hits: list[dict] = []
    third_party_hits: list[dict] = []
    # Use distinct hostnames (127.0.0.1 vs localhost) so browser cookie domain isolation (RFC 6265) is tested authentically
    tp_srv, tp_url = _start_capture_server(third_party_hits, host="127.0.0.1")
    tp_url = tp_url.replace("127.0.0.1", "localhost")
    tgt_srv, tgt_url = _start_capture_server(target_hits, third_party_url=tp_url, host="127.0.0.1")

    vault = SecretVault(
        AuthConfig(
            headers={"Authorization": "Bearer TOP_SECRET_TARGET", "X-Wayfinder-Auth": "yes_target"},
            cookie_header="session_tok=COOKIE_TARGET_123",
            local_storage={"spa_tok": "LS_TARGET_456"},
        )
    )
    assert origin_tuple(tgt_url) != origin_tuple(tp_url)

    driver = PlaywrightCDPDriver()
    try:
        session = await driver.new_session(
            device="desktop",
            auth_vault=vault,
            target_origin=origin_string(tgt_url),
        )
        await session._page.goto(tgt_url, wait_until="networkidle")
        ls_target = await session._page.locator("#ls").inner_text()
        assert ls_target == "LS_TARGET_456"

        # Navigate directly to third-party origin — localStorage, cookie & headers MUST be absent
        await session._page.goto(tp_url, wait_until="networkidle")
        ls_tp = await session._page.evaluate("() => localStorage.getItem('spa_tok')")
        assert ls_tp is None, f"localStorage leaked to third-party origin: {ls_tp}"

        assert len(target_hits) >= 1
        assert target_hits[0]["auth"] == "Bearer TOP_SECRET_TARGET"
        assert target_hits[0]["x_custom"] == "yes_target"
        assert "COOKIE_TARGET_123" in (target_hits[0]["cookie"] or "")

        assert len(third_party_hits) >= 1
        for hit in third_party_hits:
            assert hit["auth"] is None, f"Authorization leaked to third party: {hit}"
            assert hit["x_custom"] is None, f"Custom header leaked to third party: {hit}"
            assert "COOKIE_TARGET_123" not in (hit["cookie"] or ""), f"Cookie leaked to third party: {hit}"

        await session.close()
    finally:
        await driver.stop()
        tgt_srv.shutdown()
        tp_srv.shutdown()


@pytest.mark.asyncio
async def test_controller_set_auth_never_echoes_secrets_and_wipes_on_close():
    sent: list[dict] = []

    class DummySink:
        async def send_json(self, payload):
            sent.append(payload)

        async def send_frame(self, *_a):
            pass

        async def send_surface(self, *_a):
            pass

        async def send_data_update(self, *_a):
            pass

    class DummyDriver:
        is_ready = True

        async def start(self):
            pass

        async def stop(self):
            pass

        async def new_session(self, **_kw):
            raise AssertionError("not used")

    class DummyEngine:
        is_configured = True

    ctrl = WayfinderSessionController(
        session_id="s-auth",
        sink=DummySink(),
        driver=DummyDriver(),
        engine=DummyEngine(),
        semaphore=asyncio.Semaphore(1),
    )
    await ctrl.set_auth(AuthConfig(headers={"Authorization": "Bearer NEVER_ECHO"}, secrets={"API_KEY": "MY_RAW_KEY"}))
    assert len(sent) == 1
    assert sent[0]["type"] == "auth_updated"
    assert sent[0]["configured"] is True
    assert sent[0]["secret_names"] == ["API_KEY"]
    dumped = json.dumps(sent[0])
    assert "NEVER_ECHO" not in dumped and "MY_RAW_KEY" not in dumped

    await ctrl.close()
    assert ctrl._auth_config is None and ctrl._vault is None


def test_normalize_unified_diff_splits_collapsed_single_line_diff():
    collapsed = (
        '--- a/src/styles/global.css +++ b/src/styles/global.css '
        '@@ -1,3 +1,11 @@ '
        '+:focus-visible { outline: 3px solid #2563eb; outline-offset: 3px; } '
        '+nav[aria-label="Breadcrumb"] a { text-decoration: underline; text-underline-offset: 3px; text-decoration-thickness: 1.5px; } '
        '+header nav a[aria-current="page"] { font-weight: 700; text-decoration: underline; text-underline-offset: 6px; text-decoration-thickness: 2px; }'
    )
    out = _normalize_unified_diff(collapsed)
    lines = out.split("\n")
    assert lines == [
        "--- a/src/styles/global.css",
        "+++ b/src/styles/global.css",
        "@@ -1,3 +1,11 @@",
        "+:focus-visible { outline: 3px solid #2563eb; outline-offset: 3px; }",
        '+nav[aria-label="Breadcrumb"] a { text-decoration: underline; text-underline-offset: 3px; text-decoration-thickness: 1.5px; }',
        '+header nav a[aria-current="page"] { font-weight: 700; text-decoration: underline; text-underline-offset: 6px; text-decoration-thickness: 2px; }',
    ]

    # Already multi-line diff stays untouched
    already = "--- a/a.css\n+++ b/a.css\n@@ -1,1 +1,1 @@\n-body { color: red; }\n+body { color: blue; }"
    assert _normalize_unified_diff(already) == already

    # Plain CSS patch without diff headers stays untouched
    css_only = "body { color: blue; }"
    assert _normalize_unified_diff(css_only) == css_only
