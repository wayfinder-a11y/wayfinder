from __future__ import annotations

import base64
import time

import httpx

from app.models import CreatePRResponse, VCSFileItem, VCSRepoItem
from app.vcs.base import pick_preferred_file

BITBUCKET_API = "https://api.bitbucket.org/2.0"


class BitbucketProvider:
    """Bitbucket Cloud REST API 2.0 connector (supports username+app-password or Bearer token)."""

    def __init__(self, token: str, username: str = "") -> None:
        self._token = (token or "").strip()
        self._username = (username or "").strip()

    def _headers(self) -> dict[str, str]:
        h = {"User-Agent": "Wayfinder-A11y-Studio"}
        if self._username:
            basic = base64.b64encode(f"{self._username}:{self._token}".encode("utf-8")).decode("ascii")
            h["Authorization"] = f"Basic {basic}"
        elif self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    def _clean_repo(self, repo: str) -> str:
        clean = repo.strip().removeprefix("https://bitbucket.org/").removeprefix("http://bitbucket.org/").strip("/")
        if clean.count("/") != 1:
            raise ValueError("Bitbucket repository must be in 'workspace/repo_slug' format.")
        return clean

    def _err(self, action: str, resp: httpx.Response) -> str:
        msg = ""
        try:
            d = resp.json()
            if isinstance(d, dict):
                err = d.get("error")
                msg = str((err.get("message") if isinstance(err, dict) else err) or "")[:160]
        except Exception:
            pass
        suffix = f" ({msg})" if msg else ""
        if resp.status_code == 401:
            return f"Bitbucket authentication failed (HTTP 401){suffix}. Check your credentials."
        if resp.status_code == 403:
            return f"Bitbucket denied permission to {action} (HTTP 403){suffix}. Ensure repo write & pullrequest write scopes."
        if resp.status_code == 404:
            return f"Bitbucket resource not found while trying to {action} (HTTP 404){suffix}."
        return f"Bitbucket API error while trying to {action} (HTTP {resp.status_code}){suffix}."

    async def verify_token(self) -> str:
        if not self._token:
            raise ValueError("Bitbucket token or app password is required.")
        async with httpx.AsyncClient(timeout=12.0, headers=self._headers()) as client:
            r = await client.get(f"{BITBUCKET_API}/user")
            if r.status_code != 200:
                raise ValueError(self._err("verify account", r))
            data = r.json()
            return str(data.get("username") or data.get("display_name") or "bitbucket-user")

    async def list_repos(self, limit: int = 30) -> list[VCSRepoItem]:
        async with httpx.AsyncClient(timeout=15.0, headers=self._headers()) as client:
            r = await client.get(
                f"{BITBUCKET_API}/repositories",
                params={"role": "member", "pagelen": min(50, limit)},
            )
            if r.status_code != 200:
                raise ValueError(self._err("list repositories", r))
            items: list[VCSRepoItem] = []
            for it in (r.json().get("values") or []):
                if not isinstance(it, dict) or not it.get("full_name"):
                    continue
                mb = (it.get("mainbranch") or {}).get("name") or "main"
                html_url = ((it.get("links") or {}).get("html") or {}).get("href") or ""
                items.append(
                    VCSRepoItem(
                        full_name=str(it["full_name"]),
                        default_branch=str(mb),
                        private=bool(it.get("is_private", False)),
                        url=str(html_url),
                    )
                )
            return items

    async def list_files(self, repo: str, branch: str = "", path: str = "") -> list[VCSFileItem]:
        clean = self._clean_repo(repo)
        ref = branch or "HEAD"
        sub = f"/{path.strip().strip('/')}" if path.strip().strip("/") else ""
        async with httpx.AsyncClient(timeout=15.0, headers=self._headers()) as client:
            r = await client.get(f"{BITBUCKET_API}/repositories/{clean}/src/{ref}{sub}", params={"pagelen": 100})
            if r.status_code != 200:
                raise ValueError(self._err("list repository files", r))
            return [
                VCSFileItem(
                    path=str(it.get("path") or ""),
                    type="dir" if it.get("type") == "commit_directory" else "file",
                )
                for it in (r.json().get("values") or [])
                if isinstance(it, dict) and it.get("path")
            ]

    async def fetch_file(self, repo: str, file_path: str | None = None, branch: str = "") -> tuple[str, str]:
        clean = self._clean_repo(repo)
        ref = branch or "HEAD"
        async with httpx.AsyncClient(timeout=15.0, headers=self._headers()) as client:
            target = (file_path or "").strip().lstrip("/")
            if not target:
                tr = await client.get(f"{BITBUCKET_API}/repositories/{clean}/src/{ref}/", params={"pagelen": 100})
                if tr.status_code != 200:
                    raise ValueError(self._err("list repository files", tr))
                names = {
                    str(it.get("path", "")).split("/")[-1]: str(it.get("path", ""))
                    for it in (tr.json().get("values") or [])
                    if isinstance(it, dict) and it.get("type") == "commit_file"
                }
                target = pick_preferred_file(names) or ""
                if not target:
                    raise ValueError("Please specify a file path in the Bitbucket repository (e.g., src/App.tsx or index.html).")
            r = await client.get(f"{BITBUCKET_API}/repositories/{clean}/src/{ref}/{target}")
            if r.status_code != 200:
                raise ValueError(self._err(f"fetch '{target}'", r))
            return target, r.text

    async def create_pull_request(
        self,
        *,
        repo: str,
        base_branch: str,
        file_path: str,
        patched_content: str,
        commit_message: str,
        pr_title: str,
        pr_body: str,
    ) -> CreatePRResponse:
        clean = self._clean_repo(repo)
        branch_name = f"wayfinder/a11y-fix-{int(time.time())}"
        async with httpx.AsyncClient(timeout=20.0, headers=self._headers()) as client:
            br_ref = await client.get(f"{BITBUCKET_API}/repositories/{clean}/refs/branches/{base_branch}")
            if br_ref.status_code != 200:
                raise ValueError(self._err(f"resolve base branch '{base_branch}'", br_ref))
            base_hash = br_ref.json()["target"]["hash"]

            cb = await client.post(
                f"{BITBUCKET_API}/repositories/{clean}/refs/branches",
                json={"name": branch_name, "target": {"hash": base_hash}},
            )
            if cb.status_code not in (200, 201):
                raise ValueError(self._err(f"create branch '{branch_name}'", cb))

            # Commit file via multipart form-data on Bitbucket Cloud API 2.0
            cm = await client.post(
                f"{BITBUCKET_API}/repositories/{clean}/src",
                data={"branch": branch_name, "message": commit_message},
                files={file_path.lstrip("/"): (file_path.split("/")[-1], patched_content.encode("utf-8"), "text/plain")},
            )
            if cm.status_code not in (200, 201):
                raise ValueError(self._err(f"commit '{file_path}'", cm))

            pr = await client.post(
                f"{BITBUCKET_API}/repositories/{clean}/pullrequests",
                json={
                    "title": pr_title,
                    "description": pr_body,
                    "source": {"branch": {"name": branch_name}},
                    "destination": {"branch": {"name": base_branch}},
                },
            )
            if pr.status_code not in (200, 201):
                raise ValueError(self._err("open Pull Request", pr))
            data = pr.json()
            pr_url = ((data.get("links") or {}).get("html") or {}).get("href") or ""
            return CreatePRResponse(
                pr_url=str(pr_url),
                pr_number=int(data["id"]),
                branch=branch_name,
                title=str(data["title"]),
            )
