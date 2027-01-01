from __future__ import annotations

import base64
import time
from pathlib import Path

import httpx

from app.config import DEMOS_DIR
from app.models import (
    CreatePRRequest,
    CreatePRResponse,
    RunSummary,
    SourceDiffRequest,
    SourceDiffResponse,
)
from app.presets import get_preset_by_id
from app.protocols.agent import AgentEngine


GITHUB_API = "https://api.github.com"


def _github_headers(token: str | None = None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Wayfinder-A11y-Studio",
    }
    if token and token.strip():
        headers["Authorization"] = f"Bearer {token.strip()}"
    return headers


def _format_github_error(action: str, resp: httpx.Response, repo: str = "") -> str:
    """Turn GitHub API failures into clear, secret-free diagnostic errors."""
    status = resp.status_code
    gh_msg = ""
    try:
        data = resp.json()
        if isinstance(data, dict) and data.get("message"):
            gh_msg = str(data["message"]).strip()[:180]
    except Exception:
        pass
    suffix = f" ({gh_msg})" if gh_msg else ""

    if status == 401:
        return f"GitHub authentication failed (HTTP 401){suffix}. Check that your Personal Access Token is valid and not expired."
    if status == 403:
        rem = resp.headers.get("x-ratelimit-remaining", "")
        if rem == "0" or "rate limit" in gh_msg.lower():
            return f"GitHub API rate limit reached (HTTP 403){suffix}. Retry later or provide a Personal Access Token."
        return f"GitHub denied permission to {action} (HTTP 403){suffix}. Ensure the token has 'contents:write' and 'pull_requests:write' on '{repo}'."
    if status == 404:
        return f"GitHub resource not found while trying to {action} (HTTP 404){suffix}. Verify repository '{repo}', branch, and file path."
    if status == 422:
        return f"GitHub rejected request while trying to {action} (HTTP 422){suffix}."
    return f"GitHub API error while trying to {action} (HTTP {status}){suffix}."


def _build_pr_body(req: SourceDiffRequest) -> str:
    lines = [
        "## Wayfinder Verified Accessibility Fix",
        "",
        req.patch.summary,
        "",
        "### WCAG 2.2 Barriers Resolved",
    ]
    for b in req.patch.barriers:
        lines.append(f"- **{b.wcag_criterion}** — **{b.title}** (`{b.selector}`): {b.explanation}")

    if req.summary:
        lines.extend(
            [
                "",
                "### Closed-Loop Browser Verification",
                f"- **Before Patch:** `{req.summary.before_status}` ({req.summary.before_steps} steps)",
                f"- **After Patch:** `{req.summary.after_status}` ({req.summary.after_steps} steps)",
                f"- **Barriers Fixed:** {req.summary.barriers_fixed}",
                f"- **Gemini Decision 2 Goal Confidence:** {round(req.summary.before_goal_confidence * 100)}% → **{round(req.summary.after_goal_confidence * 100)}%**",
            ]
        )
        if req.summary.before_issues_count > 0:
            lines.append(
                f"- **Deterministic DOM Checks:** {req.summary.before_issues_count} → {req.summary.after_issues_count} (−{req.summary.resolved_issues_count} resolved)"
            )

    lines.extend(["", "---", "*Generated and verified live by Wayfinder powered by the Gemini API.*"])
    return "\n".join(lines)


async def fetch_github_file(repo: str, file_path: str | None, token: str | None = None) -> tuple[str, str]:
    """Fetch a source file from a GitHub repo (auto-detecting index/main HTML/TSX if file_path omitted)."""
    clean_repo = repo.strip().removeprefix("https://github.com/").removeprefix("http://github.com/").strip("/")
    if clean_repo.count("/") != 1:
        raise ValueError("Repository must be in 'owner/repo' format.")

    async with httpx.AsyncClient(timeout=15.0, headers=_github_headers(token)) as client:
        target_path = (file_path or "").strip().lstrip("/")
        if not target_path:
            # Inspect repo root to pick a sensible frontend entry file
            tree_resp = await client.get(f"{GITHUB_API}/repos/{clean_repo}/contents")
            if tree_resp.status_code != 200:
                raise ValueError(_format_github_error(f"read repo '{clean_repo}'", tree_resp, clean_repo))
            items = tree_resp.json()
            preferred = ["index.html", "src/App.tsx", "app/page.tsx", "checkout.html"]
            names = {item.get("name"): item.get("path") for item in items if isinstance(item, dict)}
            for cand in preferred:
                if cand in names:
                    target_path = names[cand]
                    break
            if not target_path:
                for item in items:
                    if isinstance(item, dict) and item.get("type") == "file" and str(item.get("name", "")).endswith((".html", ".tsx", ".jsx")):
                        target_path = item["path"]
                        break
            if not target_path:
                raise ValueError("Please specify a file_path in the repository (e.g., src/App.tsx or index.html).")

        resp = await client.get(f"{GITHUB_API}/repos/{clean_repo}/contents/{target_path}")
        if resp.status_code != 200:
            raise ValueError(_format_github_error(f"fetch '{target_path}'", resp, clean_repo))
        payload = resp.json()
        content_b64 = payload.get("content", "")
        content = base64.b64decode(content_b64).decode("utf-8", errors="replace")
        return target_path, content


async def build_source_diff(
    req: SourceDiffRequest,
    engine: AgentEngine,
    *,
    vcs_provider: object | None = None,
) -> SourceDiffResponse:
    """Resolve source file (local demo, pasted code, or connected GitHub/GitLab/Bitbucket repo) and produce a real git-applyable diff."""
    file_path = "index.html"
    source_code = ""

    if req.source_code and req.source_code.strip():
        file_path = (req.file_path or "component.html").strip()
        source_code = req.source_code
    elif vcs_provider is not None and req.repo and req.repo.strip():
        file_path, source_code = await vcs_provider.fetch_file(req.repo, req.file_path, req.base_branch)  # type: ignore[attr-defined]
    elif req.repo and req.repo.strip():
        file_path, source_code = await fetch_github_file(req.repo, req.file_path)
    elif req.demo_id:
        preset = get_preset_by_id(req.demo_id)
        if not preset or not preset.demo_file:
            raise ValueError(f"Unknown demo_id: {req.demo_id}")
        demo_path: Path = DEMOS_DIR / preset.demo_file
        file_path = f"backend/app/demos/{preset.demo_file}"
        source_code = demo_path.read_text(encoding="utf-8")
    else:
        raise ValueError("Provide demo_id, repo ('owner/repo'), or source_code to generate a source diff.")

    patched_content, unified_diff, commit_message = await engine.generate_source_patch(
        file_path=file_path,
        source_code=source_code,
        patch=req.patch,
    )
    pr_title = req.patch.pr_title or commit_message
    pr_body = _build_pr_body(req)
    return SourceDiffResponse(
        file_path=file_path,
        unified_diff=unified_diff,
        patched_content=patched_content,
        commit_message=commit_message,
        pr_title=pr_title,
        pr_body=pr_body,
    )


async def create_github_pull_request(
    req: CreatePRRequest,
    *,
    vcs_provider: object | None = None,
) -> CreatePRResponse:
    """Create a branch, commit the patched file, and open a real PR/MR (token used in-memory only)."""
    if vcs_provider is not None:
        return await vcs_provider.create_pull_request(  # type: ignore[attr-defined]
            repo=req.repo,
            base_branch=req.base_branch,
            file_path=req.file_path,
            patched_content=req.patched_content,
            commit_message=req.commit_message,
            pr_title=req.pr_title,
            pr_body=req.pr_body,
        )
    clean_repo = req.repo.strip().removeprefix("https://github.com/").removeprefix("http://github.com/").strip("/")
    if clean_repo.count("/") != 1:
        raise ValueError("Repository must be in 'owner/repo' format.")
    if not req.github_token.strip():
        raise ValueError("A GitHub Personal Access Token (contents:write + pull_requests:write) is required.")

    branch_name = f"wayfinder/a11y-fix-{int(time.time())}"
    headers = _github_headers(req.github_token)

    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        # 1. Get base branch SHA
        ref_resp = await client.get(f"{GITHUB_API}/repos/{clean_repo}/git/ref/heads/{req.base_branch}")
        if ref_resp.status_code != 200:
            raise ValueError(_format_github_error(f"resolve base branch '{req.base_branch}'", ref_resp, clean_repo))
        base_sha = ref_resp.json()["object"]["sha"]

        # 2. Create new branch
        create_ref = await client.post(
            f"{GITHUB_API}/repos/{clean_repo}/git/refs",
            json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
        )
        if create_ref.status_code not in (200, 201):
            raise ValueError(_format_github_error(f"create branch '{branch_name}'", create_ref, clean_repo))

        # 3. Get existing file SHA if present
        file_sha: str | None = None
        existing = await client.get(
            f"{GITHUB_API}/repos/{clean_repo}/contents/{req.file_path}",
            params={"ref": branch_name},
        )
        if existing.status_code == 200:
            file_sha = existing.json().get("sha")

        # 4. Commit patched file content
        put_body: dict[str, str] = {
            "message": req.commit_message,
            "content": base64.b64encode(req.patched_content.encode("utf-8")).decode("ascii"),
            "branch": branch_name,
        }
        if file_sha:
            put_body["sha"] = file_sha

        commit_resp = await client.put(
            f"{GITHUB_API}/repos/{clean_repo}/contents/{req.file_path}",
            json=put_body,
        )
        if commit_resp.status_code not in (200, 201):
            raise ValueError(_format_github_error(f"commit '{req.file_path}'", commit_resp, clean_repo))

        # 5. Open Pull Request
        pr_resp = await client.post(
            f"{GITHUB_API}/repos/{clean_repo}/pulls",
            json={
                "title": req.pr_title,
                "body": req.pr_body,
                "head": branch_name,
                "base": req.base_branch,
            },
        )
        if pr_resp.status_code not in (200, 201):
            raise ValueError(_format_github_error("open Pull Request", pr_resp, clean_repo))

        pr_data = pr_resp.json()
        return CreatePRResponse(
            pr_url=pr_data["html_url"],
            pr_number=int(pr_data["number"]),
            branch=branch_name,
            title=pr_data["title"],
        )
