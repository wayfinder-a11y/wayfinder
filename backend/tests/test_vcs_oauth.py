from __future__ import annotations

import base64
import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.auth_firebase import FirebaseUser, get_current_user
from app.cabinet_store import InMemoryCabinetStore
from app.config import settings
import app.main as main_mod
from app.vault_crypto import EnvelopeCrypto
from app.vcs.github import GitHubProvider
from app.vcs.oauth import (
    _b64url_decode,
    issue_oauth_state,
    make_github_app_jwt,
    parse_pem_private_key,
    verify_oauth_state,
)


def _gen_test_rsa_pem() -> tuple[rsa.RSAPrivateKey, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    return key, pem


def test_parse_pem_formats_and_rs256_github_app_jwt():
    priv, raw_pem = _gen_test_rsa_pem()
    escaped_pem = raw_pem.replace("\n", "\\n")
    b64_pem = base64.b64encode(raw_pem.encode("utf-8")).decode("ascii")

    for variant in (raw_pem, escaped_pem, b64_pem):
        parsed = parse_pem_private_key(variant)
        assert parsed.key_size == 2048

    now = int(time.time())
    jwt_tok = make_github_app_jwt("123456", escaped_pem, now=now)
    parts = jwt_tok.split(".")
    assert len(parts) == 3

    header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
    payload = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    assert header == {"alg": "RS256", "typ": "JWT"}
    assert payload["iss"] == "123456"
    assert payload["iat"] == now - 60
    assert payload["exp"] == now + 540

    # Verify cryptographic RS256 signature with the public key
    sig = _b64url_decode(parts[2])
    priv.public_key().verify(
        sig,
        f"{parts[0]}.{parts[1]}".encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )


def test_oauth_state_roundtrip_and_security_rejections():
    secret = "super-test-state-secret"
    now = 1_800_000_000
    state = issue_oauth_state(
        "uid_alice",
        "github",
        label="Personal GH",
        secret=secret,
        ttl_seconds=600,
        now=now,
    )
    data = verify_oauth_state(state, "github", secret=secret, now=now + 10)
    assert data["uid"] == "uid_alice"
    assert data["label"] == "Personal GH"

    # Tampered signature rejected
    with pytest.raises(ValueError):
        verify_oauth_state(state[:-2] + "AA", "github", secret=secret, now=now + 10)

    # Wrong provider rejected
    with pytest.raises(ValueError):
        verify_oauth_state(state, "gitlab", secret=secret, now=now + 10)

    # Expired token rejected
    with pytest.raises(ValueError):
        verify_oauth_state(state, "github", secret=secret, now=now + 601)

    # Wrong secret rejected
    with pytest.raises(ValueError):
        verify_oauth_state(state, "github", secret="different-secret", now=now + 10)


def test_github_app_install_callback_upsert_and_selected_repos(monkeypatch):
    _priv, pem = _gen_test_rsa_pem()
    store = InMemoryCabinetStore()
    crypto = EnvelopeCrypto(local_kek=os.urandom(32))
    monkeypatch.setattr(main_mod, "cabinet_store", store)
    monkeypatch.setattr(main_mod, "vault_crypto", crypto)
    monkeypatch.setattr(settings, "github_app_id", "98765")
    monkeypatch.setattr(settings, "github_app_slug", "wayfinder-a11y")
    monkeypatch.setattr(settings, "github_app_client_id", "Iv1.testclient")
    monkeypatch.setattr(settings, "github_app_client_secret", "test_client_secret")
    monkeypatch.setattr(settings, "github_app_private_key", pem)
    monkeypatch.setattr(settings, "oauth_state_secret", "state-secret-123")

    active_user = FirebaseUser(uid="alice_uid", email="alice@example.com")
    main_mod.app.dependency_overrides[get_current_user] = lambda: active_user

    try:
        client = TestClient(main_mod.app, follow_redirects=False)

        # Public providers endpoint never leaks secrets
        prov = client.get("/api/cabinet/vcs/providers")
        assert prov.status_code == 200
        pj = prov.json()
        assert pj["github_app"]["enabled"] is True
        assert pj["github_app"]["slug"] == "wayfinder-a11y"
        assert "test_client_secret" not in prov.text
        assert "BEGIN PRIVATE KEY" not in prov.text

        # Start install flow -> returns GitHub App installation URL with signed state
        start = client.post("/api/cabinet/vcs/github/start", json={"label": "Selected GH"})
        assert start.status_code == 200
        auth_url = start.json()["authorize_url"]
        assert auth_url.startswith("https://github.com/apps/wayfinder-a11y/installations/new?state=")
        state = auth_url.split("state=", 1)[1]
        from urllib.parse import unquote
        state = unquote(state)

        # Mock ownership verification + installation token mint
        verify_mock = AsyncMock(
            return_value=(
                "xSAVIKx",
                {
                    "repository_selection": "selected",
                    "target_type": "User",
                    "html_url": "https://github.com/settings/installations/77701",
                },
            )
        )
        mint_mock = AsyncMock(return_value=("ghs_ephemeral_inst_token", "2027-01-01T13:00:00Z"))
        monkeypatch.setattr(main_mod, "verify_github_user_owns_installation", verify_mock)
        monkeypatch.setattr(main_mod, "mint_github_installation_token", mint_mock)

        # First callback creates GitHub App connection with zero stored PAT
        cb = client.get(
            "/api/cabinet/vcs/github/callback",
            params={"code": "gh_code_1", "installation_id": 77701, "state": state},
        )
        assert cb.status_code == 302
        assert cb.headers["location"] == "/cabinet?vcs_connected=github"

        # Second callback for same installation_id upserts instead of duplicating
        cb2 = client.get(
            "/api/cabinet/vcs/github/callback",
            params={"code": "gh_code_2", "installation_id": 77701, "state": state},
        )
        assert cb2.status_code == 302
        assert cb2.headers["location"] == "/cabinet?vcs_connected=github"

        listed = client.get("/api/cabinet/vcs")
        assert listed.status_code == 200
        rows = listed.json()
        assert len(rows) == 1
        conn = rows[0]
        assert conn["auth_mode"] == "github_app"
        assert conn["installation_id"] == 77701
        assert conn["repo_selection"] == "selected"
        assert conn["manage_url"] == "https://github.com/settings/installations/77701"
        assert conn["account_handle"] == "xSAVIKx"
        assert conn["label"] == "Selected GH"
        assert "ghs_ephemeral_inst_token" not in listed.text

        # Verify raw DB record has NO stored encrypted_token / PAT
        raw_doc = store._vcs["alice_uid"][conn["id"]]
        assert "encrypted_token" not in raw_doc

        # Forged / unauthorized installation_id is rejected and redirected with vcs_error
        verify_mock.side_effect = ValueError("You do not have access to this GitHub App installation.")
        bad_cb = client.get(
            "/api/cabinet/vcs/github/callback",
            params={"code": "gh_code_evil", "installation_id": 99999, "state": state},
        )
        assert bad_cb.status_code == 302
        assert "vcs_error=" in bad_cb.headers["location"]
        assert len(client.get("/api/cabinet/vcs").json()) == 1

        # Listing repos uses /installation/repositories and returns ONLY selected repos
        mock_http_resp = type("Resp", (), {
            "status_code": 200,
            "json": lambda self: {
                "total_count": 1,
                "repositories": [
                    {
                        "full_name": "wayfinder-a11y/wayfinder",
                        "default_branch": "main",
                        "private": False,
                        "html_url": "https://github.com/wayfinder-a11y/wayfinder",
                    }
                ],
            },
        })()
        captured_urls: list[str] = []

        class FakeAsyncClient:
            def __init__(self, **_kw):
                pass
            async def __aenter__(self):
                return self
            async def __aexit__(self, *_a):
                return False
            async def get(self, url, params=None):
                captured_urls.append(url)
                return mock_http_resp

        monkeypatch.setattr("app.vcs.github.httpx.AsyncClient", FakeAsyncClient)
        repos = client.get(f"/api/cabinet/vcs/{conn['id']}/repos")
        assert repos.status_code == 200
        assert repos.json() == [
            {
                "full_name": "wayfinder-a11y/wayfinder",
                "default_branch": "main",
                "private": False,
                "url": "https://github.com/wayfinder-a11y/wayfinder",
            }
        ]
        assert any(u.endswith("/installation/repositories") for u in captured_urls)
    finally:
        main_mod.app.dependency_overrides.pop(get_current_user, None)


def test_gitlab_oauth_start_and_callback_encrypts_token(monkeypatch):
    store = InMemoryCabinetStore()
    crypto = EnvelopeCrypto(local_kek=os.urandom(32))
    monkeypatch.setattr(main_mod, "cabinet_store", store)
    monkeypatch.setattr(main_mod, "vault_crypto", crypto)
    monkeypatch.setattr(settings, "gitlab_oauth_client_id", "gl_client_id")
    monkeypatch.setattr(settings, "gitlab_oauth_client_secret", "gl_client_secret")
    monkeypatch.setattr(settings, "oauth_state_secret", "state-secret-gl")

    active_user = FirebaseUser(uid="alice_uid", email="alice@example.com")
    main_mod.app.dependency_overrides[get_current_user] = lambda: active_user

    try:
        client = TestClient(main_mod.app, follow_redirects=False)
        start = client.post("/api/cabinet/vcs/gitlab/start", json={"label": "My GitLab"})
        assert start.status_code == 200
        auth_url = start.json()["authorize_url"]
        assert auth_url.startswith("https://gitlab.com/oauth/authorize?")
        from urllib.parse import parse_qs, urlparse
        qs = parse_qs(urlparse(auth_url).query)
        state = qs["state"][0]

        monkeypatch.setattr(
            main_mod,
            "exchange_gitlab_code",
            AsyncMock(return_value={"access_token": "gl_secret_tok_999", "refresh_token": "gl_refresh_888"}),
        )

        class FakeGL:
            async def verify_token(self):
                return "xsavikx-gl"

        monkeypatch.setattr(main_mod, "get_vcs_provider", lambda *_a, **_kw: FakeGL())

        cb = client.get("/api/cabinet/vcs/gitlab/callback", params={"code": "gl_code", "state": state})
        assert cb.status_code == 302
        assert cb.headers["location"] == "/cabinet?vcs_connected=gitlab"

        listed = client.get("/api/cabinet/vcs")
        assert listed.status_code == 200
        assert "gl_secret_tok_999" not in listed.text
        assert "gl_refresh_888" not in listed.text
        row = listed.json()[0]
        assert row["provider"] == "gitlab"
        assert row["auth_mode"] == "oauth"
        assert row["account_handle"] == "xsavikx-gl"

        raw_doc = store._vcs["alice_uid"][row["id"]]
        assert "gl_secret_tok_999" not in json.dumps(raw_doc)
        decrypted = crypto.decrypt_dict_sync(raw_doc["encrypted_token"], aad=f"alice_uid:vcs:{row['id']}")
        assert decrypted["token"] == "gl_secret_tok_999"
        assert decrypted["refresh_token"] == "gl_refresh_888"
    finally:
        main_mod.app.dependency_overrides.pop(get_current_user, None)
