from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[2]
EXT_DIR = ROOT / "extension"


def _strip_js_comments(src: str) -> str:
    # Remove single-line // comments (excluding URLs like http://) and block /* ... */ comments
    src = re.sub(r"/\*[\s\S]*?\*/", "", src)
    lines = []
    for line in src.splitlines():
        if line.lstrip().startswith("//"):
            continue
        lines.append(line)
    return "\n".join(lines)


def test_extension_manifest_mv3_and_csp_safety():
    manifest = json.loads((EXT_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == 3
    assert manifest["version"] == "2.0.0"
    assert "sidePanel" in manifest["permissions"]
    assert "tabs" in manifest["permissions"]
    assert "contextMenus" in manifest["permissions"]
    assert "action" in manifest and "side_panel" in manifest
    assert "background" in manifest and manifest["background"]["service_worker"] == "service-worker.js"

    for size, rel in manifest["icons"].items():
        icon_path = EXT_DIR / rel
        assert icon_path.exists() and icon_path.stat().st_size > 0, f"Missing icon for {size}: {icon_path}"

    js_files = [
        EXT_DIR / "service-worker.js",
        EXT_DIR / "content" / "patcher.js",
        EXT_DIR / "sidepanel" / "sidepanel.js",
    ]
    for jf in js_files:
        # Syntax check via node --check
        res = subprocess.run(["node", "--check", str(jf)], capture_output=True, text=True)
        assert res.returncode == 0, f"Syntax error in {jf}: {res.stderr}"

        code = _strip_js_comments(jf.read_text(encoding="utf-8"))
        assert not re.search(r"\beval\s*\(", code), f"Forbidden eval() in {jf}"
        assert not re.search(r"\bnew\s+Function\s*\(", code), f"Forbidden new Function() in {jf}"

    html = (EXT_DIR / "sidepanel" / "sidepanel.html").read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)", html, re.I), "Inline <script> forbidden in MV3"
    assert not re.search(r"\son[a-z]+\s*=", html, re.I), "Inline event handler forbidden in MV3"
    for need_opt in ("protanopia", "tritanopia", "reduced_motion"):
        assert f'value="{need_opt}"' in html, f"Missing lens option {need_opt}"
    for need_id in ("chk-watch-dom", "tab-assist", "tab-dev", "btn-describe", "btn-simplify", "btn-escape", "btn-read-aloud", "chk-global-aids"):
        assert f'id="{need_id}"' in html, f"Missing v2.0 control {need_id}"


@pytest.mark.asyncio
async def test_extension_content_script_probes_parity_checks_and_lenses():
    patcher_js = (EXT_DIR / "content" / "patcher.js").read_text(encoding="utf-8")
    html = """<!doctype html><html><head><title>Ext Parity</title><style>
      @keyframes pulse { from { opacity: 1; } to { opacity: 0.4; } }
      .pulse { width: 40px; height: 40px; background: #2563eb; animation: pulse 1s infinite; }
    </style></head><body>
      <h1>Title</h1>
      <h3>Skipped heading</h3>
      <div id="dup">A</div>
      <div id="dup">B</div><p aria-describedby="dup">Text</p>
      <img src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='32' height='32'%3E%3C/svg%3E" width="32" height="32" />
      <video width="160" height="90"></video>
      <div class="pulse"></div>
      <div id="dyn-host"></div>
      <button aria-label="Submit form">Save changes</button>
    </body></html>"""

    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await b.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(html)
        await page.evaluate(
            """() => {
              window.__wfHandler = null;
              window.chrome = {
                runtime: {
                  onMessage: { addListener: (fn) => { window.__wfHandler = fn; } }
                }
              };
            }"""
        )
        await page.add_script_tag(content=patcher_js)

        probe = await page.evaluate(
            "() => new Promise((res) => window.__wfHandler({ type: 'wf_probe' }, null, res))"
        )
        kinds = {i["kind"] for i in probe["issues"]}
        for need in ("missing_lang", "missing_landmark", "heading_hierarchy", "duplicate_ids", "missing_alt", "uncaptioned_media", "uncontrolled_motion", "label_in_name"):
            assert need in kinds, f"Extension probe missing {need}; got {sorted(kinds)}"

        # Check new empathy lenses mount cleanly
        for lens, cls in [("protanopia", "wf-lens-prot"), ("tritanopia", "wf-lens-trit"), ("reduced_motion", "wf-lens-reduced-motion")]:
            await page.evaluate(f"() => new Promise((res) => window.__wfHandler({{ type: 'wf_set_lens', lens: '{lens}' }}, null, res))")
            has_cls = await page.evaluate(f"() => document.documentElement.classList.contains('{cls}')")
            assert has_cls, f"Lens {lens} did not add class {cls}"

        # Check MutationObserver re-applies declarative fix to dynamically mounted node
        apply_res = await page.evaluate(
            """() => new Promise((res) => window.__wfHandler({
              type: 'wf_apply_patch',
              css_patch: '.dyn-btn { outline: 2px solid #2563eb; }',
              dom_fixes: [{ selector: '.dyn-btn', action: 'add_aria_label', label: 'Dynamic Action' }],
              watch_dom: true
            }, null, res))"""
        )
        assert apply_res["ok"] and apply_res["watching"]

        await page.evaluate(
            """() => {
              const btn = document.createElement('button');
              btn.className = 'dyn-btn';
              btn.textContent = 'Go';
              document.getElementById('dyn-host').appendChild(btn);
            }"""
        )
        await page.wait_for_timeout(350)
        label = await page.locator(".dyn-btn").get_attribute("aria-label")
        assert label == "Dynamic Action", f"MutationObserver did not re-apply fix: {label}"

        # --- v2.0 Assistive Aids, Focus-Trap Escape, Describe & Simplify context tests ---
        aid_res = await page.evaluate(
            """() => new Promise((res) => window.__wfHandler({
              type: 'wf_apply_aids',
              config: {
                profiles: ['color_blind', 'low_vision', 'motor_tremor', 'vestibular_motion', 'cognitive_dyslexia', 'switch_access', 'deaf_hard_of_hearing'],
                colorVisionMode: 'deuteranopia',
                focusRuler: true,
                cleanMagnifier: true,
                tremorGuard: true,
                switchAutoScan: false
              }
            }, null, res))"""
        )
        assert aid_res["ok"] and len(aid_res["activeProfiles"]) == 7
        aid_state = await page.evaluate(
            """() => ({
              daltonize: document.documentElement.classList.contains('wf-aid-daltonize'),
              svgFilter: Boolean(document.getElementById('wf-ext-daltonize-filter')),
              ruler: Boolean(document.getElementById('wf-ext-aid-ruler')),
              loupe: Boolean(document.getElementById('wf-ext-aid-loupe')),
              videoControls: document.querySelector('video')?.hasAttribute('controls'),
              vestibular: document.documentElement.classList.contains('wf-aid-vestibular'),
              dyslexia: document.documentElement.classList.contains('wf-aid-dyslexia'),
            })"""
        )
        assert all(aid_state.values()), f"Assistive aids missing: {aid_state}"

        # Focus trap escape hatch + toast feedback
        await page.evaluate(
            """() => {
              const m = document.createElement('div');
              m.setAttribute('role', 'dialog');
              m.setAttribute('aria-modal', 'true');
              m.style.position = 'fixed';
              m.tabIndex = 5;
              document.body.appendChild(m);
            }"""
        )
        esc_res = await page.evaluate(
            "() => new Promise((res) => window.__wfHandler({ type: 'wf_escape_focus_trap' }, null, res))"
        )
        assert esc_res["ok"] and esc_res["released"] >= 1
        assert await page.evaluate("() => Boolean(document.getElementById('wf-ext-toast'))")

        # Collect describe targets + apply live alt/aria-label
        desc_targets = await page.evaluate(
            "() => new Promise((res) => window.__wfHandler({ type: 'wf_collect_describe_targets' }, null, res))"
        )
        assert len(desc_targets["items"]) >= 1
        img_sel = desc_targets["items"][0]["selector"]
        applied = await page.evaluate(
            """(sel) => new Promise((res) => window.__wfHandler({
              type: 'wf_apply_descriptions',
              descriptions: [{ selector: sel, kind: 'alt', label: 'Quarterly sales chart icon' }]
            }, null, res))""",
            img_sel,
        )
        assert applied["applied"] == 1
        assert await page.locator("img").first.get_attribute("alt") == "Quarterly sales chart icon"

        # Simplify context collector
        simp_ctx = await page.evaluate(
            "() => new Promise((res) => window.__wfHandler({ type: 'wf_collect_simplify_context', selectionText: 'Sample clause' }, null, res))"
        )
        assert simp_ctx["selected_text"] == "Sample clause"

        await b.close()


def test_assist_api_endpoints_with_mocked_engine(monkeypatch):
    import sys
    from unittest.mock import AsyncMock
    from fastapi.testclient import TestClient
    if str(ROOT / "backend") not in sys.path:
        sys.path.insert(0, str(ROOT / "backend"))
    import app.main as main_mod
    from app.models import (
        AssistDescribeResponse,
        AssistDescribedElement,
        AssistFormFieldGuide,
        AssistSimplifyResponse,
        TabHealResponse,
    )

    monkeypatch.setattr(main_mod.agent_engine, "_api_key", "test-ci-key")
    monkeypatch.setattr(
        main_mod.agent_engine,
        "synthesize_declarative_tab_patch",
        AsyncMock(return_value=TabHealResponse(summary="Profile-aware fix", css_patch="button{min-height:36px}", dom_fixes=[], barriers=[], latency_ms=120)),
    )
    monkeypatch.setattr(
        main_mod.agent_engine,
        "assist_describe_elements",
        AsyncMock(return_value=AssistDescribeResponse(
            summary="Labeled 1 image.",
            descriptions=[AssistDescribedElement(selector="img", kind="alt", label="Checkout shield icon", detail="Security icon")],
            latency_ms=210,
        )),
    )
    monkeypatch.setattr(
        main_mod.agent_engine,
        "assist_simplify_content",
        AsyncMock(return_value=AssistSimplifyResponse(
            headline="Permit Form Summary",
            plain_summary="Enter your name and email to book an appointment.",
            bullet_points=["Pick an open date", "Enter contact details"],
            form_guide=[AssistFormFieldGuide(field="Email", explanation="Confirmation receipt address", example="alex@example.com")],
            latency_ms=180,
        )),
    )
    client = TestClient(main_mod.app)
    r_heal = client.post("/api/heal/tab", json={"url": "https://example.com", "profiles": ["motor_tremor", "color_blind"], "color_vision_mode": "protanopia"})
    assert r_heal.status_code == 200 and r_heal.json()["summary"] == "Profile-aware fix"

    r_desc = client.post("/api/assist/describe", json={"url": "https://example.com", "items": [{"selector": "img", "tag": "img"}]})
    assert r_desc.status_code == 200 and r_desc.json()["descriptions"][0]["label"] == "Checkout shield icon"

    r_simp = client.post("/api/assist/simplify", json={"url": "https://example.com", "selected_text": "Dense legal terms"})
    assert r_simp.status_code == 200 and r_simp.json()["headline"] == "Permit Form Summary"

    # Read Aloud uses the free voice of the device. No public address makes a paid voice
    assert client.post("/api/assist/tts", json={"text": "Hello world"}).status_code in (404, 405)
    assert "assist/tts" not in (EXT_DIR / "sidepanel" / "sidepanel.js").read_text(encoding="utf-8")


CROWDED_PAGE = """<!doctype html><html lang="en"><head><title>Crowded</title><style>
  .cell { display: inline-block; width: 18px; height: 18px; cursor: pointer; }
  .mark { display: block; width: 10px; height: 10px; border-radius: 50%; }
</style></head><body><h1>Crowded</h1>
<div>CELLS</div>
<table><tr><td>North</td><td><i class="mark" id="m1" style="background:#c62828"></i></td></tr>
<tr><td>South</td><td><i class="mark" id="m2" style="background:#2e7d32"></i></td></tr></table>
<button id="alt"><img alt="Search" width="30" height="30" src="data:image/gif;base64,R0lGODlhAQABAAAAACw="></button>
<button id="svg"><svg width="30" height="30"><title>Settings</title></svg></button>
<span id="name">Close</span><button id="by" aria-labelledby="name">×</button>
<button id="bare"><svg width="30" height="30"></svg></button>
<div id="last" style="cursor:pointer;width:120px;height:40px">Send the form</div>
</body></html>""".replace("CELLS", "".join(f'<div class="cell">{n}</div>' for n in range(1, 41)))


@pytest.mark.asyncio
async def test_extension_shows_each_different_barrier_on_a_crowded_page():
    """40 calendar cells once filled the list of 25, and the last button was not in it."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page(viewport={"width": 1280, "height": 800})
        await page.set_content(CROWDED_PAGE)
        await page.evaluate("() => { window.chrome = { runtime: { onMessage: { addListener: (fn) => { window.__wfHandler = fn; } } } }; }")
        await page.add_script_tag(content=(EXT_DIR / "content" / "patcher.js").read_text(encoding="utf-8"))
        probe = await page.evaluate("() => new Promise((res) => window.__wfHandler({ type: 'wf_probe' }, null, res))")
        await browser.close()
    found = {(i["selector"], i["kind"]) for i in probe["issues"]}
    assert ("#last", "non_semantic_clickable") in found
    assert {s for s, kind in found if kind == "color_only_indicator"} == {"#m1", "#m2"}
    assert {s for s, kind in found if kind == "unlabeled_control"} == {"#bare"}
    kinds = [i["kind"] for i in probe["issues"]]
    assert len(kinds) <= 45 and max(map(kinds.count, kinds)) <= 8
    assert any("40 elements like this" in i["detail"] for i in probe["issues"])


@pytest.mark.asyncio
async def test_low_vision_setting_enlarges_small_text_and_puts_it_back():
    """A rule for body changed no text, because each site sets the size on the text itself."""
    html = "<style>.s{font-size:11px}</style><body><p class=s>Small</p><p id=i style='font-size:12px'>Inline</p><h1>Large</h1><input class=s></body>"
    sizes = "() => [...document.querySelectorAll('p, h1, input')].map((e) => parseFloat(getComputedStyle(e).fontSize))"
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
        page = await browser.new_page()
        await page.set_content(html)
        await page.evaluate("() => { window.chrome = { runtime: { onMessage: { addListener: (fn) => { window.__wfHandler = fn; } } } }; }")
        await page.add_script_tag(content=(EXT_DIR / "content" / "patcher.js").read_text(encoding="utf-8"))
        send = "(m) => new Promise((res) => window.__wfHandler(m, null, res))"
        before = await page.evaluate(sizes)
        await page.evaluate(send, {"type": "wf_apply_aids", "config": {"profiles": ["low_vision"]}})
        during = await page.evaluate(sizes)
        await page.evaluate(send, {"type": "wf_clear_aids"})
        after = await page.evaluate(sizes)
        await browser.close()
    assert before == after == [11, 12, 32, 11]
    assert during == [16, 16, 32, 16]


def test_the_panel_has_no_text_under_12_px():
    css = (EXT_DIR / "sidepanel" / "sidepanel.css").read_text(encoding="utf-8")
    sizes = [float(size) for size in re.findall(r"font-size:\s*([\d.]+)px", css)]
    assert sizes and min(sizes) >= 12
