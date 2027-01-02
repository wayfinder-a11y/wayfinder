from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import httpx
import pytest
from PIL import Image

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.a2ui import compile_inspector_surface
from app.drivers.target_url import validate_and_resolve_url
from app.main import app
from app.models import (
    BarrierItem,
    DecisionMetrics,
    OverlayTelemetry,
    PatchProposal,
    PersonaId,
    PhaseId,
    Point,
    RunSummary,
    StepRecord,
)
from app.personas import (
    PERSONA_SPECS,
    apply_motor_tremor,
    degrade_for_cognitive,
    degrade_for_color_blind,
    degrade_for_low_vision,
    degrade_for_tunnel_vision,
    transform_visual_for_persona,
)
from app.presets import DEMO_PRESETS, get_preset_by_id, get_preset_by_url


def _make_test_jpeg(width: int = 320, height: int = 200) -> bytes:
    img = Image.new("RGB", (width, height), (255, 255, 255))
    for y in range(height):
        for x in range(width // 2):
            img.putpixel((x, y), (220, 38, 38))
        for x in range(width // 2, width):
            img.putpixel((x, y), (22, 163, 74))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def test_all_personas_defined():
    assert len(PERSONA_SPECS) == 12
    expected = {
        PersonaId.SCREEN_READER,
        PersonaId.LOW_VISION,
        PersonaId.COLOR_BLIND,
        PersonaId.TUNNEL_VISION,
        PersonaId.DEAF_HARD_OF_HEARING,
        PersonaId.MOTOR_TREMOR,
        PersonaId.SWITCH_ACCESS,
        PersonaId.VOICE_CONTROL,
        PersonaId.PHOTOSENSITIVE_EPILEPSY,
        PersonaId.COGNITIVE_DYSLEXIA,
        PersonaId.VESTIBULAR_MOTION,
        PersonaId.MAGNIFIER_REFLOW,
    }
    assert set(PERSONA_SPECS.keys()) == expected
    assert PERSONA_SPECS[PersonaId.DEAF_HARD_OF_HEARING].category == "hearing"
    for spec in PERSONA_SPECS.values():
        assert spec.label and spec.short_label and spec.voice_name
        assert len(spec.wcag_focus) >= 2


def test_color_blind_deuteranopia_collapses_red_green():
    raw = _make_test_jpeg()
    out = degrade_for_color_blind(raw, severity=1.0)
    im_raw = Image.open(io.BytesIO(raw)).convert("RGB")
    im_out = Image.open(io.BytesIO(out)).convert("RGB")

    r_raw, g_raw, _ = im_raw.getpixel((60, 100))
    r2_raw, g2_raw, _ = im_raw.getpixel((260, 100))
    raw_rg_diff = abs((r_raw - g_raw) - (r2_raw - g2_raw))

    r_out, g_out, _ = im_out.getpixel((60, 100))
    r2_out, g2_out, _ = im_out.getpixel((260, 100))
    out_rg_diff = abs((r_out - g_out) - (r2_out - g2_out))

    assert raw_rg_diff > 200
    assert out_rg_diff < 35, f"Expected deuteranopia R-G collapse, got {out_rg_diff}"


def test_color_vision_submodes_produce_distinct_transforms():
    # Build 3 vertical swatches: pure red | pure green | pure blue
    img = Image.new("RGB", (90, 30))
    for x in range(30):
        for y in range(30):
            img.putpixel((x, y), (220, 40, 40))
            img.putpixel((x + 30, y), (40, 190, 60))
            img.putpixel((x + 60, y), (30, 80, 230))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=98)
    raw = buf.getvalue()

    deut = Image.open(io.BytesIO(degrade_for_color_blind(raw, severity=1.0, color_mode="deuteranopia"))).convert("RGB")
    prot = Image.open(io.BytesIO(degrade_for_color_blind(raw, severity=1.0, color_mode="protanopia"))).convert("RGB")
    trit = Image.open(io.BytesIO(degrade_for_color_blind(raw, severity=1.0, color_mode="tritanopia"))).convert("RGB")

    d_r, d_g, d_b = deut.getpixel((15, 15)), deut.getpixel((45, 15)), deut.getpixel((75, 15))
    p_r, p_g, p_b = prot.getpixel((15, 15)), prot.getpixel((45, 15)), prot.getpixel((75, 15))
    t_r, t_g, t_b = trit.getpixel((15, 15)), trit.getpixel((45, 15)), trit.getpixel((75, 15))

    def _dist(a, b):
        return sum((a[i] - b[i]) ** 2 for i in range(3)) ** 0.5

    assert _dist(d_r, p_r) > 8.0 or _dist(d_g, p_g) > 8.0
    assert _dist(d_b, t_b) > 40.0
    assert _dist(p_b, t_b) > 40.0
    assert _dist(t_g, t_b) < _dist(d_g, d_b)
    assert _dist(t_r, t_g) > _dist(d_r, d_g)


def test_low_vision_and_cognitive_and_tunnel_transforms():
    raw = _make_test_jpeg(400, 300)
    lv = degrade_for_low_vision(raw, severity=0.8)
    cog = degrade_for_cognitive(raw, severity=0.8)
    tv = degrade_for_tunnel_vision(raw, focus_point=Point(x=640, y=400), severity=0.9)

    for b in (lv, cog, tv):
        im = Image.open(io.BytesIO(b))
        assert im.size == (400, 300)

    im_tv = Image.open(io.BytesIO(tv)).convert("RGB")
    corner_luma = sum(im_tv.getpixel((5, 5))) / 3
    center_luma = sum(im_tv.getpixel((200, 150))) / 3
    assert corner_luma < 30
    assert center_luma > corner_luma + 40


def test_center_loss_hides_the_gaze_point_and_keeps_the_edges():
    buf = io.BytesIO()
    Image.new("RGB", (640, 400), (250, 250, 250)).save(buf, format="JPEG")
    out = transform_visual_for_persona(
        PersonaId.TUNNEL_VISION, buf.getvalue(), focus_point=Point(x=320, y=200), severity=0.8, vision_field="central"
    )
    view = Image.open(io.BytesIO(out)).convert("RGB")
    assert abs(view.getpixel((160, 100))[0] - 139) < 8  # gaze point, at half scale
    assert view.getpixel((500, 300))[0] > 240 and view.getpixel((5, 5))[0] > 240


def test_motor_tremor_scales_with_severity():
    x_mild, y_mild = apply_motor_tremor(500, 400, step_seed=7, severity=0.2)
    x_sev, y_sev = apply_motor_tremor(500, 400, step_seed=7, severity=1.0)
    d_mild = abs(x_mild - 500) + abs(y_mild - 400)
    d_sev = abs(x_sev - 500) + abs(y_sev - 400)
    assert d_mild > 0
    assert d_sev >= d_mild


def test_magnifier_reflow_pillow_transform():
    from app.personas import degrade_for_magnifier_reflow

    raw = _make_test_jpeg(400, 300)
    zoomed = degrade_for_magnifier_reflow(raw, focus_point=Point(x=200, y=150), severity=1.0, viewport_width=400, viewport_height=300)
    im = Image.open(io.BytesIO(zoomed))
    assert im.size == (400, 300)
    assert zoomed != raw


def test_magnifier_reflow_coordinate_remapping():
    from app.personas import compute_magnifier_crop_rect, remap_magnifier_normalized_coords

    # Centered at severity=1.0 -> zoom=2.2x, center maps back to center (500, 500)
    cx, cy = remap_magnifier_normalized_coords(500, 500, focus_point=None, severity=1.0, viewport_width=1280, viewport_height=800)
    assert 498.0 <= cx <= 502.0 and 498.0 <= cy <= 502.0

    # Top-left corner (0, 0) of centered crop lands inside the viewport interior, NOT at (0, 0)
    left, top, crop_w, crop_h = compute_magnifier_crop_rect(1280, 800, focus_point=None, severity=1.0, viewport_width=1280, viewport_height=800)
    ox, oy = remap_magnifier_normalized_coords(0, 0, focus_point=None, severity=1.0, viewport_width=1280, viewport_height=800)
    assert ox == pytest.approx((left / 1280) * 1000.0, abs=0.5)
    assert oy == pytest.approx((top / 800) * 1000.0, abs=0.5)
    assert ox > 200.0 and oy > 200.0

    # Panned to top-left corner -> crop clamps to (0, 0) and (1000, 1000) maps to (crop_w, crop_h)
    rx, ry = remap_magnifier_normalized_coords(1000, 1000, focus_point=Point(x=0, y=0), severity=1.0, viewport_width=1280, viewport_height=800)
    assert rx == pytest.approx((crop_w / 1280) * 1000.0, abs=0.5)
    assert ry == pytest.approx((crop_h / 800) * 1000.0, abs=0.5)


def test_ssrf_and_url_validation():
    assert validate_and_resolve_url("/demo/checkout").endswith("/demo/checkout")
    assert validate_and_resolve_url("/demo/civic-portal").endswith("/demo/civic-portal")
    assert validate_and_resolve_url("/demo/saas-billing").endswith("/demo/saas-billing")
    assert validate_and_resolve_url("/demo/media-hub").endswith("/demo/media-hub")

    for bad in (
        "",
        "/demo/nonexistent",
        "http://localhost:8080",
        "localhost:8080",
        "http://127.0.0.1/secret",
        "127.0.0.1",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "data:text/html,<script>alert(1)</script>",
    ):
        with pytest.raises(ValueError):
            validate_and_resolve_url(bad)


def test_bare_domain_normalization():
    # Uses a public IP literal so test is deterministic and offline-safe
    assert validate_and_resolve_url("93.184.216.34") == "https://93.184.216.34"
    assert validate_and_resolve_url("https://93.184.216.34/test") == "https://93.184.216.34/test"


def test_presets_lookup():
    assert len(DEMO_PRESETS) == 4
    assert get_preset_by_id("checkout") is not None
    assert get_preset_by_id("media-hub") is not None
    assert get_preset_by_url("/demo/civic-portal") is not None
    assert get_preset_by_url("/demo/media-hub") is not None
    assert get_preset_by_url("https://example.com") is None


def test_a2ui_surface_compiler_complete_state():
    step = StepRecord(
        step_id="before-1",
        phase="before",
        step_number=1,
        action_summary="Press Tab",
        monologue="Focus is stuck inside the modal.",
        overlay=OverlayTelemetry(persona=PersonaId.SCREEN_READER, phase=PhaseId.EXPERIENCE),
        decision=DecisionMetrics(
            is_focus_trapped=0.95,
            missing_accessible_name=0.8,
            target_unusable=0.1,
            goal_completed=0.01,
            barrier_severity=3.0,
            primary_barrier_type="focus_trap",
            latency_ms=215,
        ),
    )
    patch = PatchProposal(
        summary="Healed modal trap and unlabeled close button",
        barriers=[
            BarrierItem(
                id="b1",
                title="Unlabeled modal close icon",
                wcag_criterion="4.1.2 Name, Role, Value",
                selector="#close-promo",
                explanation="Symbol-only × button lacked aria-label.",
                fix_label="Added aria-label + focus ring",
            )
        ],
        css_patch="#close-promo:focus-visible { outline: 3px solid #10b981; }",
        js_patch="",
        expected_impact="Screen readers can dismiss modal.",
        pr_title="fix(a11y): heal modal focus trap",
        self_check_passed=True,
    )
    summary = RunSummary(
        before_status="blocked",
        after_status="completed",
        before_steps=3,
        after_steps=5,
        barriers_fixed=1,
        wcag_criteria_fixed=["4.1.2 Name, Role, Value"],
        before_goal_confidence=0.01,
        after_goal_confidence=0.98,
        total_duration_s=32.4,
    )
    surface = compile_inspector_surface(
        phase=PhaseId.COMPLETE,
        steps=[step],
        patch=patch,
        patch_enabled=True,
        summary=summary,
        before_wipe_b64="abc",
        after_wipe_b64="def",
        take_control=False,
        pr_url=None,
    )
    kinds = [c.component for c in surface.components]
    assert "VerificationProofCard" in kinds
    assert "PatchDiffCard" in kinds
    assert "BarrierDiagnosisCard" in kinds
    assert "CodePRCard" in kinds
    assert "PersonaMonologueCard" in kinds


@pytest.mark.asyncio
async def test_fastapi_http_endpoints():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", follow_redirects=False) as client:
        rh = await client.get("/api/health")
        assert rh.status_code == 200
        assert rh.json()["app"] == "Wayfinder"

        rp = await client.get("/api/presets")
        assert rp.status_code == 200
        data = rp.json()
        assert len(data["presets"]) == 4
        assert len(data["personas"]) == 12

        for demo_id in ("checkout", "civic-portal", "saas-billing", "media-hub"):
            rd = await client.get(f"/demo/{demo_id}")
            assert rd.status_code == 200
            assert "<html" in rd.text.lower()

        rd_missing = await client.get("/demo/does-not-exist")
        assert rd_missing.status_code == 404

        rsc = await client.get("/showcase")
        assert rsc.status_code == 302
        assert rsc.headers.get("location") == "/"

        r_root = await client.get("/")
        assert r_root.status_code == 200
        assert "<title>Wayfinder: see where people get stuck, repair it live</title>" in r_root.text
        assert 'property="og:title" content="Wayfinder: see where people get stuck, repair it live"' in r_root.text

        r_studio = await client.get("/studio")
        assert r_studio.status_code == 200
        assert "<title>Wayfinder Studio: try a disability lens on a live page</title>" in r_studio.text
        assert 'property="og:title" content="Wayfinder Studio: try a disability lens on a live page"' in r_studio.text


@pytest.mark.asyncio
async def test_dom_probe_extended_checks():
    from playwright.async_api import async_playwright
    from app.drivers.page_scripts import DOM_PROBE_SCRIPT

    html = """<!doctype html><html><body>
      <img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7" width="80" height="80" />
      <div onclick="void(0)" style="width:16px;height:16px;cursor:pointer;outline:none" id="tiny-btn"></div>
    </body></html>"""
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await b.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        await page.focus("#tiny-btn") if False else None
        res = await page.evaluate(DOM_PROBE_SCRIPT)
        kinds = {i["kind"] for i in res["issues"]}
        assert "missing_alt" in kinds, kinds
        assert "missing_landmark" in kinds, kinds
        assert "tiny_target" in kinds, kinds
        assert "non_semantic_clickable" in kinds, kinds
        assert "<script" not in res["compact_html"].lower()
        await b.close()


def test_ws_invalid_url_emits_error_without_dropping():
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        with client.websocket_connect("/ws/session/test-err-recovery") as ws:
            conn = ws.receive_json()
            assert conn["type"] == "connected"
            ws.send_json({"type": "preview_url", "payload": {"target_url": "http://127.0.0.1:9999/secret", "persona": "screen_reader", "severity": 0.7}})
            err = ws.receive_json()
            assert err["type"] == "error"
            assert err["code"] == "preview_failed"
            # Verify socket stays alive for subsequent valid commands!
            ws.send_json({"type": "pong"})
            ws.send_json({"type": "preview_url", "payload": {"target_url": "not valid url", "persona": "color_blind", "severity": 0.6}})
            err2 = ws.receive_json()
            assert err2["type"] == "error"
            assert err2["code"] == "preview_failed"


@pytest.mark.asyncio
async def test_the_lens_texts_in_the_page_are_the_texts_of_the_server():
    from app.main import list_presets

    copy = Path(__file__).resolve().parents[2] / "frontend" / "src" / "utils" / "fallbackPersonas.json"
    assert json.loads(copy.read_text(encoding="utf-8")) == (await list_presets())["personas"]
