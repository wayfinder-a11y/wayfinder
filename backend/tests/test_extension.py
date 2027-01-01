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
    assert manifest["version"] == "1.1.0"
    assert "sidePanel" in manifest["permissions"]
    assert "tabs" in manifest["permissions"]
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
    assert 'id="chk-watch-dom"' in html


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
      <div id="dup">B</div>
      <img src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='32' height='32'%3E%3C/svg%3E" width="32" height="32" />
      <video width="160" height="90"></video>
      <div class="pulse"></div>
      <div id="dyn-host"></div>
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
        for need in ("missing_lang", "heading_hierarchy", "duplicate_ids", "missing_alt", "uncaptioned_media", "uncontrolled_motion"):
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

        await b.close()
