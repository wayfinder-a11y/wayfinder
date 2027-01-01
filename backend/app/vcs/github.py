from __future__ import annotations

import base64
import time

import httpx

from app.models import CreatePRResponse, VCSFileItem, VCSRepoItem
from app.vcs.base import pick_preferred_file

GITHUB_API = "https://api.github.com"


class GitHubProvider:
    def __init__(
        self,
        token: str,
        base_url: str = "",
        *,
        installation_mode: bool = False,
        account_handle_hint: str = "",
    ) -> None:
        self._token = (token or "").strip()
        self._api = (base_url.strip().rstrip("/") or GITHUB_API)
        self._installation_mode = installation_mode
        self._account_handle_hint = (account_handle_hint or "").strip()

    def _headers(self) -> dict[str, str]:
        h = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Wayfinder-A11y-Studio",
        }
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    def _clean_repo(self, repo: str) -> str:
        clean = repo.strip().removeprefix("https://github.com/").removeprefix("http://github.com/").strip("/")
        if clean.count("/") != 1:
            raise ValueError("GitHub repository must be in 'owner/repo' format.")
        return clean

    def _err(self, action: str, resp: httpx.Response, repo: str = "") -> str:
        msg = ""
        try:
            d = resp.json()
            if isinstance(d, dict) and d.get("message"):
                msg = str(d["message"])[:160]
        except Exception:
            pass
        suffix = f" ({msg})" if msg else ""
        if resp.status_code == 401:
            return f"GitHub authentication failed (HTTP 401){suffix}. Check your token."
        if resp.status_code == 403:
            return f"GitHub denied permission to {action} (HTTP 403){suffix}. Ensure 'contents:write' and 'pull_requests:write' on '{repo}'."
        if resp.status_code == 404:
            return f"GitHub resource not found while trying to {action} (HTTP 404){suffix}."
        return f"GitHub error while trying to {action} (HTTP {resp.status_code}){suffix}."

    async def verify_token(self) -> str:
        if not self._token:
            raise ValueError("GitHub token is required.")
        async with httpx.AsyncClient(timeout=12.0, headers=self._headers()) as client:
            if self._installation_mode:
                r = await client.get(f"{self._api}/installation/repositories", params={"per_page": 1})
                if r.status_code != 200:
                    raise ValueError(self._err("verify GitHub App installation", r))
                return self._account_handle_hint or "github-app"
            r = await client.get(f"{self._api}/user")
            if r.status_code != 200:
                raise ValueError(self._err("verify account", r))
            return str(r.json().get("login") or "github-user")

    async def list_repos(self, limit: int = 30) -> list[VCSRepoItem]:
        async with httpx.AsyncClient(timeout=15.0, headers=self._headers()) as client:
            if self._installation_mode:
                r = await client.get(
                    f"{self._api}/installation/repositories",
                    params={"per_page": min(100, max(1, limit))},
                )
                if r.status_code != 200:
                    raise ValueError(self._err("list installed repositories", r))
                items = (r.json() or {}).get("repositories") or []
            else:
                r = await client.get(
                    f"{self._api}/user/repos",
                    params={"sort": "updated", "per_page": min(50, limit), "affiliation": "owner,collaborator,organization_member"},
                )
                if r.status_code != 200:
                    raise ValueError(self._err("list repositories", r))
                items = r.json() or []
            return [
                VCSRepoItem(
                    full_name=str(item["full_name"]),
                    default_branch=str(item.get("default_branch") or "main"),
                    private=bool(item.get("private", False)),
                    url=str(item.get("html_url") or ""),
                )
                for item in items
                if isinstance(item, dict) and item.get("full_name")
            ]

    async def list_files(self, repo: str, branch: str = "", path: str = "") -> list[VCSFileItem]:
        clean = self._clean_repo(repo)
        p = path.strip().lstrip("/")
        url = f"{self._api}/repos/{clean}/contents/{p}" if p else f"{self._api}/repos/{clean}/contents"
        params = {"ref": branch} if branch else None
        async with httpx.AsyncClient(timeout=15.0, headers=self._headers()) as client:
            r = await client.get(url, params=params)
            if r.status_code != 200:
                raise ValueError(self._err(f"list files in '{clean}'", r, clean))
            items = r.json()
            if not isinstance(items, list):
                return []
            return [
                VCSFileItem(
                    path=str(it.get("path") or ""),
                    type="dir" if it.get("type") == "dir" else "file",
                )
                for it in items
                if isinstance(it, dict) and it.get("path")
            ]

    async def fetch_file(self, repo: str, file_path: str | None = None, branch: str = "") -> tuple[str, str]:
        clean = self._clean_repo(repo)
        params = {"ref": branch} if branch else None
        async with httpx.AsyncClient(timeout=15.0, headers=self._headers()) as client:
            target_path = (file_path or "").strip().lstrip("/")
            if not target_path:
                tr = await client.get(f"{self._api}/repos/{clean}/contents", params=params)
                if tr.status_code != 200:
                    raise ValueError(self._err(f"read repo '{clean}'", tr, clean))
                names = {it.get("name"): it.get("path") for it in (tr.json() or []) if isinstance(it, dict) and it.get("type") == "file"}
                target_path = pick_preferred_file(names) or ""
                if not target_path:
                    raise ValueError("Please specify a file path in the repository (e.g., src/App.tsx or index.html).")
            r = await client.get(f"{self._api}/repos/{clean}/contents/{target_path}", params=params)
            if r.status_code != 200:
                raise ValueError(self._err(f"fetch '{target_path}'", r, clean))
            content = base64.b64decode(r.json().get("content", "")).decode("utf-8", errors="replace")
            return target_path, content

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
            ref_resp = await client.get(f"{self._api}/repos/{clean}/git/ref/heads/{base_branch}")
            if ref_resp.status_code != 200:
                raise ValueError(self._err(f"resolve base branch '{base_branch}'", ref_resp, clean))
            base_sha = ref_resp.json()["object"]["sha"]

            cr = await client.post(
                f"{self._api}/repos/{clean}/git/refs",
                json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
            )
            if cr.status_code not in (200, 201):
                raise ValueError(self._err(f"create branch '{branch_name}'", cr, clean))

            file_sha: str | None = None
            ex = await client.get(f"{self._api}/repos/{clean}/contents/{file_path}", params={"ref": branch_name})
            if ex.status_code == 200:
                file_sha = ex.json().get("sha")

            put_body: dict[str, str] = {
                "message": commit_message,
                "content": base64.b64encode(patched_content.encode("utf-8")).decode("ascii"),
                "branch": branch_name,
            }
            if file_sha:
                put_body["sha"] = file_sha
            cm = await client.put(f"{self._api}/repos/{clean}/contents/{file_path}", json=put_body)
            if cm.status_code not in (200, 201):
                raise ValueError(self._err(f"commit '{file_path}'", cm, clean))

            pr = await client.post(
                f"{self._api}/repos/{clean}/pulls",
                json={"title": pr_title, "body": pr_body, "head": branch_name, "base": base_branch},
            )
            if pr.status_code not in (200, 201):
                raise ValueError(self._err("open Pull Request", pr, clean))
            data = pr.json()
            return CreatePRResponse(
                pr_url=data["html_url"],
                pr_number=int(data["number"]),
                branch=branch_name,
                title=data["title"],
            )
