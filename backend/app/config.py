from __future__ import annotations

import os
import shutil
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]
DEMOS_DIR = Path(__file__).resolve().parent / "demos"
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    port: int = 8080
    chromium_path: str = ""

    # Private Cabinet: Firebase Auth + Firestore + Cloud KMS Envelope Encryption
    gcp_project_id: str = "wayfinder-2027"
    kms_location: str = "us-central1"
    kms_keyring: str = "wayfinder-vault"
    kms_key: str = "cabinet-secrets"
    firebase_api_key: str = ""
    firebase_auth_domain: str = ""
    firebase_app_id: str = ""
    cabinet_local_fallback_key: str = ""

    # Optional OAuth / GitHub App VCS integration (per-repo selection + short-lived tokens)
    public_base_url: str = ""
    github_app_id: str = ""
    github_app_slug: str = ""
    github_app_client_id: str = ""
    github_app_client_secret: str = ""
    github_app_private_key: str = ""
    gitlab_oauth_client_id: str = ""
    gitlab_oauth_client_secret: str = ""
    oauth_state_secret: str = ""

    # Current 2026 Gemini API models (no deprecated models)
    model_agent: str = "gemini-helium"
    model_decision: str = "gemini-decision-2"
    model_repair: str = "gemini-helium"  # writes the live repair
    model_healer: str = "gemini-4-neon"  # repairs what is still open, and changes source files
    model_tts: str = "gemini-3.8-flash-tts"

    # Fast & reliable defaults
    viewport_width: int = 1280
    viewport_height: int = 800
    max_steps: int = 6
    max_concurrent_sessions: int = 3
    # Estimates in US cents. 0 = no limit
    daily_ai_budget_cents: int = 900  # for the service, for each day (UTC)
    visitor_ai_budget_cents: int = 180  # for each visitor, for each hour (about 12 audits)
    # The public service needs a Google login for live audits and for pages of visitors. None: only on Cloud Run
    google_login_required: bool | None = None
    guest_audits_per_day: int = 1  # without a login, on a demo page, for each visitor
    account_ai_budget_cents: int = 150  # for each account, for each day (about 10 audits)
    open_ai_budget_cents: int = 300  # for each day: all work without a login (guest audits, the extension), a part of the budget above
    open_visitor_ai_budget_cents: int = 40  # for each visitor without a login, for each hour
    tts_timeout_seconds: float = 8.0
    idle_session_timeout_seconds: float = 120.0

    @property
    def needs_login(self) -> bool:
        return bool(os.environ.get("K_SERVICE")) if self.google_login_required is None else self.google_login_required

    @property
    def local_demo_base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def github_app_configured(self) -> bool:
        return bool(
            self.github_app_id.strip()
            and self.github_app_slug.strip()
            and self.github_app_client_id.strip()
            and self.github_app_client_secret.strip()
            and self.github_app_private_key.strip()
        )

    @property
    def gitlab_oauth_configured(self) -> bool:
        return bool(
            self.gitlab_oauth_client_id.strip()
            and self.gitlab_oauth_client_secret.strip()
        )

    def resolved_chromium_path(self) -> str | None:
        if self.chromium_path and os.path.exists(self.chromium_path):
            return self.chromium_path
        for candidate in ("/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome"):
            if os.path.exists(candidate):
                return candidate
        return shutil.which("chromium") or shutil.which("google-chrome")


settings = Settings()
