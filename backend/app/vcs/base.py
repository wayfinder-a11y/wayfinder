from __future__ import annotations

from typing import Protocol

from app.models import CreatePRResponse, VCSFileItem, VCSRepoItem


class VCSProvider(Protocol):
    """Provider-agnostic source code connector (GitHub, GitLab, Bitbucket)."""

    async def verify_token(self) -> str:
        """Verify credentials and return account handle/login. Raises ValueError on failure."""
        ...

    async def list_repos(self, limit: int = 30) -> list[VCSRepoItem]: ...

    async def list_files(self, repo: str, branch: str = "", path: str = "") -> list[VCSFileItem]: ...

    async def fetch_file(self, repo: str, file_path: str | None = None, branch: str = "") -> tuple[str, str]: ...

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
    ) -> CreatePRResponse: ...


def pick_preferred_file(names_to_paths: dict[str, str]) -> str | None:
    """Choose a sensible frontend entry file when user does not specify one."""
    for cand in ("index.html", "src/App.tsx", "app/page.tsx", "src/index.html", "checkout.html"):
        if cand in names_to_paths:
            return names_to_paths[cand]
    for name, path in names_to_paths.items():
        if name.endswith((".html", ".tsx", ".jsx", ".vue", ".svelte")):
            return path
    return None
