from __future__ import annotations

import base64
import sys
from pathlib import Path

import httpx
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import git_pr
from app.models import BarrierItem, CreatePRRequest, PatchProposal, RunSummary, SourceDiffRequest


def test_format_github_error_diagnostics_and_no_secret_leak():
    r401 = httpx.Response(401, json={"message": "Bad credentials"})
    msg401 = git_pr._format_github_error("open PR", r401, "acme/web")
    assert "401" in msg401 and "Personal Access Token" in msg401 and "Bad credentials" in msg401

    r403_rl = httpx.Response(403, headers={"x-ratelimit-remaining": "0"}, json={"message": "API rate limit exceeded"})
    msg403_rl = git_pr._format_github_error("read repo", r403_rl, "acme/web")
    assert "rate limit" in msg403_rl.lower()

    r403_perm = httpx.Response(403, json={"message": "Resource not accessible by personal access token"})
    msg403_perm = git_pr._format_github_error("create branch", r403_perm, "acme/web")
    assert "contents:write" in msg403_perm and "pull_requests:write" in msg403_perm

    r404 = httpx.Response(404, json={"message": "Not Found"})
    msg404 = git_pr._format_github_error("fetch 'index.html'", r404, "acme/web")
    assert "404" in msg404 and "acme/web" in msg404

    r422 = httpx.Response(422, json={"message": "A pull request already exists"})
    msg422 = git_pr._format_github_error("open PR", r422, "acme/web")
    assert "422" in msg422 and "already exists" in msg422


def test_build_pr_body_includes_deterministic_dom_delta():
    patch = PatchProposal(
        summary="Healed contrast and missing labels",
        barriers=[
            BarrierItem(
                id="b1",
                title="Unlabeled button",
                wcag_criterion="4.1.2 Name, Role, Value",
                selector="#pay",
                explanation="Missing aria-label",
                fix_label="+ aria-label",
            )
        ],
        css_patch="",
        js_patch="",
        expected_impact="Screen reader completes checkout.",
    )
    summary = RunSummary(
        before_status="blocked",
        after_status="completed",
        before_steps=3,
        after_steps=5,
        barriers_fixed=1,
        before_goal_confidence=0.01,
        after_goal_confidence=0.98,
        before_issues_count=11,
        after_issues_count=2,
        resolved_issues_count=9,
    )
    request = SourceDiffRequest(demo_id="checkout", patch=patch, summary=summary)
    assert "axe-core" not in git_pr._build_pr_body(request), "axe-core gave no answer"
    summary.before_axe_count, summary.after_axe_count = 3, 0
    body = git_pr._build_pr_body(SourceDiffRequest(demo_id="checkout", patch=patch, summary=summary))
    assert "11 → 2 (−9 resolved)" in body
    assert "axe-core, elements that fail a WCAG A or AA rule:** 3 → 0" in body
    assert "4.1.2 Name, Role, Value" in body


@pytest.mark.asyncio
async def test_fetch_github_file_auto_detect_and_error_handling(monkeypatch):
    class _MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            if url.endswith("/repos/acme/missing/contents"):
                return httpx.Response(404, json={"message": "Not Found"})
            if url.endswith("/repos/acme/app/contents"):
                return httpx.Response(200, json=[{"name": "index.html", "path": "index.html", "type": "file"}])
            if url.endswith("/repos/acme/app/contents/index.html"):
                encoded = base64.b64encode(b"<html><body>Hi</body></html>").decode("ascii")
                return httpx.Response(200, json={"content": encoded})
            return httpx.Response(500, json={"message": "Unexpected URL"})

    monkeypatch.setattr(git_pr.httpx, "AsyncClient", _MockAsyncClient)

    with pytest.raises(ValueError, match="owner/repo"):
        await git_pr.fetch_github_file("invalid-repo-name", None)

    with pytest.raises(ValueError, match="404.*acme/missing"):
        await git_pr.fetch_github_file("acme/missing", None)

    path, content = await git_pr.fetch_github_file("acme/app", None)
    assert path == "index.html"
    assert "<body>Hi</body>" in content


@pytest.mark.asyncio
async def test_create_github_pr_validates_token_and_surfaces_403(monkeypatch):
    req_no_tok = CreatePRRequest(
        repo="acme/app",
        file_path="index.html",
        patched_content="<html/>",
        commit_message="fix: a11y",
        pr_title="fix: a11y",
        pr_body="body",
        github_token="   ",
    )
    with pytest.raises(ValueError, match="Personal Access Token"):
        await git_pr.create_github_pull_request(req_no_tok)

    class _MockForbiddenClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            return httpx.Response(200, json={"object": {"sha": "abc123"}})

        async def post(self, url, **kwargs):
            return httpx.Response(403, json={"message": "Resource not accessible by integration"})

    monkeypatch.setattr(git_pr.httpx, "AsyncClient", _MockForbiddenClient)
    req = req_no_tok.model_copy(update={"github_token": "ghp_fake_token_value"})
    with pytest.raises(ValueError) as exc_info:
        await git_pr.create_github_pull_request(req)
    err = str(exc_info.value)
    assert "contents:write" in err
    assert "ghp_fake_token_value" not in err


PAGE = '<!doctype html><html lang="en"><head><title>Shop</title></head><body><main><h1>Shop for shoes today</h1>{}</main></body></html>'


@pytest.mark.asyncio
async def test_changed_file_is_measured_in_a_browser_without_a_network():
    """Gemini writes the changed file separately, so the live result does not prove it."""
    from app.drivers.playwright_cdp import PlaywrightCDPDriver

    bad = PAGE.format('<input id="mail"><script>fetch("http://127.0.0.1:1/").catch(() => document.body.dataset.net = "off")</script>')
    good = PAGE.format('<label for="mail">Email</label><input id="mail" style="min-height:32px">')
    endless = PAGE.format("<script>for (;;) {}</script>")
    driver = PlaywrightCDPDriver()
    try:
        check = await git_pr.check_changed_file(driver, "index.html", bad, good)
        assert check is not None and check.before >= 1 and check.after == 0
        assert await git_pr.check_changed_file(driver, "App.tsx", bad, good) is None
        assert await git_pr.check_changed_file(driver, "index.html", bad, '<div id="root"></div>') is None
        assert await git_pr.check_changed_file(driver, "index.html", bad, endless) is None
        assert await driver.check_html(good) == []  # the driver still works after the endless script
    finally:
        await driver.stop()

    body = git_pr._build_pr_body(SourceDiffRequest(patch=PatchProposal(summary="s", expected_impact="e")), check)
    assert f"{check.before} → 0, measured on the file" in body
    assert "Not measured" in git_pr._build_pr_body(SourceDiffRequest(patch=PatchProposal(summary="s", expected_impact="e")))
