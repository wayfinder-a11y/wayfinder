from __future__ import annotations

from app.models import VCSProviderType
from app.vcs.base import VCSProvider
from app.vcs.bitbucket import BitbucketProvider
from app.vcs.github import GitHubProvider
from app.vcs.gitlab import GitLabProvider


def get_vcs_provider(
    provider: VCSProviderType,
    *,
    token: str,
    base_url: str = "",
    username: str = "",
    installation_mode: bool = False,
    account_handle_hint: str = "",
    proxy: str | None = None,
) -> VCSProvider:
    if provider == "github":
        return GitHubProvider(
            token=token,
            installation_mode=installation_mode,
            account_handle_hint=account_handle_hint,
        )
    if provider == "gitlab":
        return GitLabProvider(token=token, base_url=base_url, proxy=proxy)
    if provider == "bitbucket":
        return BitbucketProvider(token=token, username=username)
    raise ValueError(f"Unsupported VCS provider: {provider}")
