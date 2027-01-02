from __future__ import annotations

import time
from urllib.parse import quote

import httpx

from app.models import CreatePRResponse, VCSFileItem, VCSRepoItem
from app.vcs.base import GITLAB_COM, clean_server_address, pick_preferred_file


class GitLabProvider:
    """GitLab REST API v4 connector (supports gitlab.com and self-hosted GitLab instances)."""

    def __init__(self, token: str, base_url: str = "", proxy: str | None = None) -> None:
        self._token = (token or "").strip()
        host = clean_server_address(base_url) or GITLAB_COM
        self._proxy = None if host == GITLAB_COM else proxy
        self._base = host
        self._api = f"{host}/api/v4"

    def _headers(self) -> dict[str, str]:
        return {
            "PRIVATE-TOKEN": self._token,
            "User-Agent": "Wayfinder-A11y-Studio",
        }

    def _client(self, timeout: float) -> httpx.AsyncClient:
        """The proxy refuses an internal address. A person can enter any name for their own server."""
        return httpx.AsyncClient(timeout=timeout, headers=self._headers(), proxy=self._proxy)

    def _encode_project(self, repo: str) -> str:
        clean = repo.strip().removeprefix(self._base + "/").strip("/")
        if "/" not in clean:
            raise ValueError("GitLab project must be in 'group/project' format.")
        return quote(clean, safe="")

    def _err(self, action: str, resp: httpx.Response) -> str:
        msg = ""
        try:
            d = resp.json()
            if isinstance(d, dict):
                msg = str(d.get("message") or d.get("error") or "")[:160]
        except Exception:
            pass
        suffix = f" ({msg})" if msg else ""
        if resp.status_code == 401:
            return f"GitLab authentication failed (HTTP 401){suffix}. Check your access token."
        if resp.status_code == 403:
            return f"GitLab denied permission to {action} (HTTP 403){suffix}. Ensure 'api' scope is enabled."
        if resp.status_code == 404:
            return f"GitLab resource not found while trying to {action} (HTTP 404){suffix}."
        return f"GitLab API error while trying to {action} (HTTP {resp.status_code}){suffix}."

    async def verify_token(self) -> str:
        if not self._token:
            raise ValueError("GitLab access token is required.")
        async with self._client(12.0) as client:
            r = await client.get(f"{self._api}/user")
            if r.status_code != 200:
                raise ValueError(self._err("verify account", r))
            return str(r.json().get("username") or "gitlab-user")

    async def list_repos(self, limit: int = 30) -> list[VCSRepoItem]:
        async with self._client(15.0) as client:
            r = await client.get(
                f"{self._api}/projects",
                params={"membership": "true", "simple": "true", "order_by": "last_activity_at", "per_page": min(50, limit)},
            )
            if r.status_code != 200:
                raise ValueError(self._err("list projects", r))
            return [
                VCSRepoItem(
                    full_name=str(it["path_with_namespace"]),
                    default_branch=str(it.get("default_branch") or "main"),
                    private=(it.get("visibility") != "public"),
                    url=str(it.get("web_url") or ""),
                )
                for it in (r.json() or [])
                if isinstance(it, dict) and it.get("path_with_namespace")
            ]

    async def list_files(self, repo: str, branch: str = "", path: str = "") -> list[VCSFileItem]:
        pid = self._encode_project(repo)
        params: dict[str, str] = {"per_page": "100"}
        if branch:
            params["ref"] = branch
        if path.strip().strip("/"):
            params["path"] = path.strip().strip("/")
        async with self._client(15.0) as client:
            r = await client.get(f"{self._api}/projects/{pid}/repository/tree", params=params)
            if r.status_code != 200:
                raise ValueError(self._err("list repository files", r))
            return [
                VCSFileItem(
                    path=str(it.get("path") or ""),
                    type="dir" if it.get("type") == "tree" else "file",
                )
                for it in (r.json() or [])
                if isinstance(it, dict) and it.get("path")
            ]

    async def fetch_file(self, repo: str, file_path: str | None = None, branch: str = "") -> tuple[str, str]:
        pid = self._encode_project(repo)
        ref = branch or "HEAD"
        async with self._client(15.0) as client:
            target = (file_path or "").strip().lstrip("/")
            if not target:
                tr = await client.get(f"{self._api}/projects/{pid}/repository/tree", params={"ref": ref, "per_page": "100"})
                if tr.status_code != 200:
                    raise ValueError(self._err("list repository files", tr))
                names = {it.get("name"): it.get("path") for it in (tr.json() or []) if isinstance(it, dict) and it.get("type") == "blob"}
                target = pick_preferred_file(names) or ""
                if not target:
                    raise ValueError("Please specify a file path in the GitLab project (e.g., src/App.tsx or index.html).")
            encoded_file = quote(target, safe="")
            r = await client.get(f"{self._api}/projects/{pid}/repository/files/{encoded_file}/raw", params={"ref": ref})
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
        pid = self._encode_project(repo)
        branch_name = f"wayfinder/a11y-fix-{int(time.time())}"
        async with self._client(20.0) as client:
            br = await client.post(
                f"{self._api}/projects/{pid}/repository/branches",
                json={"branch": branch_name, "ref": base_branch},
            )
            if br.status_code not in (200, 201):
                raise ValueError(self._err(f"create branch '{branch_name}'", br))

            encoded_file = quote(file_path.lstrip("/"), safe="")
            ex = await client.get(f"{self._api}/projects/{pid}/repository/files/{encoded_file}", params={"ref": branch_name})
            method = "PUT" if ex.status_code == 200 else "POST"
            cm = await client.request(
                method,
                f"{self._api}/projects/{pid}/repository/files/{encoded_file}",
                json={
                    "branch": branch_name,
                    "content": patched_content,
                    "commit_message": commit_message,
                },
            )
            if cm.status_code not in (200, 201):
                raise ValueError(self._err(f"commit '{file_path}'", cm))

            mr = await client.post(
                f"{self._api}/projects/{pid}/merge_requests",
                json={
                    "source_branch": branch_name,
                    "target_branch": base_branch,
                    "title": pr_title,
                    "description": pr_body,
                },
            )
            if mr.status_code not in (200, 201):
                raise ValueError(self._err("open Merge Request", mr))
            data = mr.json()
            return CreatePRResponse(
                pr_url=str(data["web_url"]),
                pr_number=int(data["iid"]),
                branch=branch_name,
                title=str(data["title"]),
            )
