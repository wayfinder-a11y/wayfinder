from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.auth_firebase import FirebaseUser, get_current_user
from app.cabinet_store import InMemoryCabinetStore
import app.main as main_mod
from app.models import AuthConfig, CreatePRResponse, RunSummary, VCSFileItem, VCSRepoItem
from app.orchestrator import WayfinderSessionController
from app.vault_crypto import EnvelopeCrypto


def test_envelope_crypto_roundtrip_and_aad_tamper_rejection():
    crypto = EnvelopeCrypto(local_kek=os.urandom(32))
    secret_payload = {"headers": {"Authorization": "Bearer ULTRA_SECRET_123"}, "secrets": {"PASS": "TopSecret!9"}}
    env = crypto.encrypt_dict_sync(secret_payload, aad="uid_alice:site:site_1")
    dumped = json.dumps(env)
    assert "ULTRA_SECRET_123" not in dumped
    assert "TopSecret!9" not in dumped

    decrypted = crypto.decrypt_dict_sync(env, aad="uid_alice:site:site_1")
    assert decrypted == secret_payload

    # Wrong user UID must fail AES-GCM authentication
    with pytest.raises(Exception):
        crypto.decrypt_dict_sync(env, aad="uid_bob:site:site_1")

    # Wrong resource ID must fail
    with pytest.raises(Exception):
        crypto.decrypt_dict_sync(env, aad="uid_alice:site:site_2")

    # Bit-flipped ciphertext must fail
    bad_env = {**env, "ciphertext": "AAAA" + env["ciphertext"][4:]}
    with pytest.raises(Exception):
        crypto.decrypt_dict_sync(bad_env, aad="uid_alice:site:site_1")


def test_cabinet_cross_tenant_isolation_and_zero_plaintext_leaks(monkeypatch):
    store = InMemoryCabinetStore()
    crypto = EnvelopeCrypto(local_kek=os.urandom(32))
    monkeypatch.setattr(main_mod, "cabinet_store", store)
    monkeypatch.setattr(main_mod, "vault_crypto", crypto)

    active_user = {"u": FirebaseUser(uid="alice_uid", email="alice@example.com")}
    main_mod.app.dependency_overrides[get_current_user] = lambda: active_user["u"]

    try:
        client = TestClient(main_mod.app)

        # Alice creates a site and stores encrypted auth
        r_site = client.post(
            "/api/cabinet/sites",
            json={
                "name": "Alice Staging",
                "url": "https://staging.alice.example",
                "default_goal": "Log in with {{ALICE_PASS}}",
                "default_device": "mobile",
                "default_persona": "motor_tremor",
            },
        )
        assert r_site.status_code == 201
        site_id = r_site.json()["id"]

        r_auth = client.put(
            f"/api/cabinet/sites/{site_id}/auth",
            json={
                "headers": {"Authorization": "Bearer ALICE_BEARER_999"},
                "secrets": {"ALICE_PASS": "AliceRawSecret#1"},
            },
        )
        assert r_auth.status_code == 200
        dto_text = r_auth.text
        assert "ALICE_BEARER_999" not in dto_text
        assert "AliceRawSecret#1" not in dto_text
        assert "encrypted_auth" not in dto_text
        assert r_auth.json()["has_auth"] is True
        assert r_auth.json()["secret_names"] == ["ALICE_PASS"]

        # Verify Firestore document contains ZERO plaintext secrets
        raw_doc = asyncio.run(store.get_site("alice_uid", site_id))
        raw_dump = json.dumps(raw_doc)
        assert "ALICE_BEARER_999" not in raw_dump
        assert "AliceRawSecret#1" not in raw_dump
        assert raw_doc["encrypted_auth"]["v"] == 1

        # Bob attempts to access / modify / delete / read auth of Alice's site -> blocked!
        active_user["u"] = FirebaseUser(uid="bob_uid", email="bob@example.com")
        assert client.get("/api/cabinet/sites").json() == []
        assert client.patch(f"/api/cabinet/sites/{site_id}", json={"name": "Hacked"}).status_code == 404
        assert client.put(f"/api/cabinet/sites/{site_id}/auth", json={"headers": {"X-Evil": "1"}}).status_code == 404
        assert client.delete(f"/api/cabinet/sites/{site_id}").status_code == 404
        assert client.get(f"/api/cabinet/sites/{site_id}/runs").status_code == 404
    finally:
        main_mod.app.dependency_overrides.clear()


def test_cabinet_multi_provider_vcs_connections_and_isolation(monkeypatch):
    store = InMemoryCabinetStore()
    crypto = EnvelopeCrypto(local_kek=os.urandom(32))
    monkeypatch.setattr(main_mod, "cabinet_store", store)
    monkeypatch.setattr(main_mod, "vault_crypto", crypto)

    class FakeVCS:
        async def verify_token(self):
            return "octo-alice"

        async def list_repos(self, limit=30):
            return [VCSRepoItem(full_name="acme/web-app", default_branch="main", private=True)]

        async def list_files(self, repo, branch="", path=""):
            return [VCSFileItem(path="src/App.tsx", type="file")]

        async def fetch_file(self, repo, file_path=None, branch=""):
            return "src/App.tsx", "export default function App() { return <div>Hi</div>; }"

        async def create_pull_request(self, **kw):
            return CreatePRResponse(pr_url="https://gitlab.example/mr/7", pr_number=7, branch="wayfinder/a11y", title=kw["pr_title"])

    monkeypatch.setattr(main_mod, "get_vcs_provider", lambda *_a, **_kw: FakeVCS())

    active_user = {"u": FirebaseUser(uid="alice_uid", email="alice@example.com")}
    main_mod.app.dependency_overrides[get_current_user] = lambda: active_user["u"]
    try:
        client = TestClient(main_mod.app)
        for prov, extra in [
            ("github", {}),
            ("gitlab", {"base_url": "https://gitlab.company.example"}),
            ("bitbucket", {"username": "alice-bb"}),
        ]:
            resp = client.post(
                "/api/cabinet/vcs",
                json={"provider": prov, "label": f"My {prov}", "token": f"TOKEN_{prov}_SECRET", **extra},
            )
            assert resp.status_code == 201
            assert f"TOKEN_{prov}_SECRET" not in resp.text
            assert "encrypted_token" not in resp.text
            cid = resp.json()["id"]
            assert client.get(f"/api/cabinet/vcs/{cid}/repos").json()[0]["full_name"] == "acme/web-app"
            assert client.get(f"/api/cabinet/vcs/{cid}/files?repo=acme/web-app").json()[0]["path"] == "src/App.tsx"

        # Cross-tenant Bob cannot list or delete Alice's VCS connections
        conns = client.get("/api/cabinet/vcs").json()
        assert len(conns) == 3
        active_user["u"] = FirebaseUser(uid="bob_uid", email="bob@example.com")
        assert client.get("/api/cabinet/vcs").json() == []
        assert client.delete(f"/api/cabinet/vcs/{conns[0]['id']}").status_code == 404
        assert client.get(f"/api/cabinet/vcs/{conns[0]['id']}/repos").status_code == 404
    finally:
        main_mod.app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_controller_load_saved_site_decrypts_in_ram_only_and_saves_redacted_run():
    store = InMemoryCabinetStore()
    crypto = EnvelopeCrypto(local_kek=os.urandom(32))
    env = await crypto.encrypt_dict(
        AuthConfig(secrets={"SITE_PASS": "SuperHidden#42"}).model_dump(),
        aad="uid_1:site:site_demo",
    )
    await store.create_site(
        "uid_1",
        {
            "id": "site_demo",
            "name": "Demo App",
            "url": "/demo/checkout",
            "default_goal": "Login with {{SITE_PASS}}",
            "default_device": "mobile",
            "default_persona": "screen_reader",
            "has_auth": True,
            "auth_summary": "1 secret",
            "secret_names": ["SITE_PASS"],
            "encrypted_auth": env,
        },
    )

    sent: list[dict] = []

    class DummySink:
        async def send_json(self, p):
            sent.append(p)
        async def send_frame(self, *_a):
            pass
        async def send_surface(self, *_a):
            pass
        async def send_data_update(self, *_a):
            pass

    class DummyDriver:
        is_ready = True
        async def start(self):
            pass
        async def stop(self):
            pass
        async def new_session(self, **_kw):
            raise RuntimeError("skip preview launch")

    class DummyEngine:
        is_configured = True

    ctrl = WayfinderSessionController(
        session_id="s-cab",
        sink=DummySink(),
        driver=DummyDriver(),
        engine=DummyEngine(),
        semaphore=asyncio.Semaphore(1),
        cabinet_store=store,
        vault_crypto=crypto,
    )
    ctrl._user_uid = "uid_1"
    await ctrl.load_saved_site("site_demo")
    assert ctrl._vault is not None and ctrl._vault.placeholder_names() == ["SITE_PASS"]
    assert "SuperHidden#42" not in json.dumps(sent)

    await ctrl._persist_run_summary(
        kind="audit",
        persona="screen_reader",
        device="mobile",
        summary=RunSummary(
            before_status="blocked",
            after_status="completed",
            before_steps=3,
            after_steps=2,
            barriers_fixed=4,
            wcag_criteria_fixed=["2.1.1 Keyboard SuperHidden#42"],
            before_issues_count=10,
            after_issues_count=1,
            total_duration_s=42.5,
        ),
    )
    runs = await store.list_runs("uid_1", "site_demo")
    assert len(runs) == 1
    assert "SuperHidden#42" not in json.dumps(runs[0])
    assert "[REDACTED]" in json.dumps(runs[0])

    await ctrl.close()
    assert ctrl._vault is None and ctrl._user_uid is None
