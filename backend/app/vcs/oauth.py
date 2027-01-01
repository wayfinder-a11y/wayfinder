from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

GITHUB_OAUTH_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_API_BASE = "https://api.github.com"


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    pad = "=" * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode(data + pad)


def issue_oauth_state(
    uid: str,
    provider: str,
    *,
    label: str = "",
    base_url: str = "",
    secret: str,
    ttl_seconds: int = 600,
    now: int | None = None,
) -> str:
    """Issue an HMAC-SHA256 signed stateless OAuth state parameter."""
    if not uid or not secret:
        raise ValueError("uid and secret are required to issue OAuth state.")
    ts = int(time.time() if now is None else now)
    payload = {
        "uid": uid,
        "provider": provider,
        "label": (label or "").strip()[:80],
        "base_url": (base_url or "").strip().rstrip("/"),
        "iat": ts,
        "exp": ts + ttl_seconds,
    }
    raw = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    sig = hmac.new(secret.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).digest()
    return f"{raw}.{_b64url_encode(sig)}"


def verify_oauth_state(
    state: str,
    expected_provider: str,
    *,
    secret: str,
    now: int | None = None,
) -> dict[str, Any]:
    """Verify HMAC signature, expiry, and provider of an OAuth state token."""
    if not state or "." not in state or not secret:
        raise ValueError("Invalid OAuth state parameter.")
    parts = state.split(".", 1)
    if len(parts) != 2:
        raise ValueError("Malformed OAuth state parameter.")
    raw, sig_b64 = parts
    expected_sig = hmac.new(secret.encode("utf-8"), raw.encode("ascii"), hashlib.sha256).digest()
    try:
        actual_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise ValueError("Malformed OAuth state signature.") from exc
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("OAuth state signature verification failed.")

    try:
        payload = json.loads(_b64url_decode(raw).decode("utf-8"))
    except Exception as exc:
        raise ValueError("Malformed OAuth state payload.") from exc

    if not isinstance(payload, dict) or not payload.get("uid"):
        raise ValueError("OAuth state is missing user identity.")
    if payload.get("provider") != expected_provider:
        raise ValueError("OAuth state provider mismatch.")
    ts = int(time.time() if now is None else now)
    if int(payload.get("exp") or 0) < ts:
        raise ValueError("OAuth state has expired. Please try connecting again.")
    return payload


def parse_pem_private_key(raw: str) -> rsa.RSAPrivateKey:
    """Parse raw PEM, literal \\n-escaped PEM, or base64-encoded PEM into an RSA private key."""
    text = (raw or "").strip().strip('"').strip("'")
    if not text:
        raise ValueError("GitHub App private key is empty.")

    candidates: list[bytes] = []
    if "BEGIN" in text:
        candidates.append(text.replace("\\n", "\n").replace("\\r", "").encode("utf-8"))
    else:
        # Try base64-encoded PEM
        try:
            decoded = base64.b64decode(text)
            if b"BEGIN" in decoded:
                candidates.append(decoded)
        except Exception:
            pass
        candidates.append(text.replace("\\n", "\n").encode("utf-8"))

    last_err: Exception | None = None
    for blob in candidates:
        try:
            key = serialization.load_pem_private_key(blob, password=None)
            if not isinstance(key, rsa.RSAPrivateKey):
                raise ValueError("GitHub App private key must be an RSA key.")
            return key
        except Exception as exc:
            last_err = exc
    raise ValueError(f"Could not parse GitHub App private key: {last_err}") from last_err


def make_github_app_jwt(
    app_id: str,
    private_key_pem: str,
    *,
    now: int | None = None,
) -> str:
    """Create a short-lived RS256 JWT for authenticating as a GitHub App (max 10 min TTL)."""
    ts = int(time.time() if now is None else now)
    key = parse_pem_private_key(private_key_pem)
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {
        "iat": ts - 60,
        "exp": ts + 540,
        "iss": str(app_id).strip(),
    }
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    signature = key.sign(
        signing_input.encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return f"{signing_input}.{_b64url_encode(signature)}"


async def verify_github_user_owns_installation(
    code: str,
    installation_id: int,
    client_id: str,
    client_secret: str,
) -> tuple[str, dict[str, Any]]:
    """
    Exchange the GitHub OAuth code for a user access token and confirm the authenticated
    GitHub user genuinely has access to `installation_id` (prevents ID-spoofing attacks).
    """
    if not code or not installation_id:
        raise ValueError("Missing GitHub authorization code or installation_id.")

    async with httpx.AsyncClient(timeout=15.0) as client:
        tok_resp = await client.post(
            GITHUB_OAUTH_TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": client_id.strip(),
                "client_secret": client_secret.strip(),
                "code": code.strip(),
            },
        )
        if tok_resp.status_code != 200:
            raise ValueError(f"GitHub OAuth token exchange failed (HTTP {tok_resp.status_code}).")
        tok_data = tok_resp.json()
        user_token = str(tok_data.get("access_token") or "")
        if not user_token:
            desc = tok_data.get("error_description") or tok_data.get("error") or "no access_token returned"
            raise ValueError(f"GitHub OAuth failed: {desc}")

        gh_headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Wayfinder-A11y-Studio",
            "Authorization": f"Bearer {user_token}",
        }
        inst_resp = await client.get(
            f"{GITHUB_API_BASE}/user/installations",
            headers=gh_headers,
            params={"per_page": 100},
        )
        if inst_resp.status_code != 200:
            raise ValueError(f"Could not verify GitHub App installation ownership (HTTP {inst_resp.status_code}).")

        installations = (inst_resp.json() or {}).get("installations") or []
        matched = next(
            (it for it in installations if isinstance(it, dict) and int(it.get("id") or 0) == int(installation_id)),
            None,
        )
        if not matched:
            raise ValueError("You do not have access to this GitHub App installation.")

        account = matched.get("account") or {}
        login = str(account.get("login") or "github-account")
        meta = {
            "repository_selection": str(matched.get("repository_selection") or "selected"),
            "target_type": str(matched.get("target_type") or "User"),
            "html_url": str(matched.get("html_url") or f"https://github.com/settings/installations/{installation_id}"),
        }
        return login, meta


async def mint_github_installation_token(
    app_id: str,
    private_key_pem: str,
    installation_id: int,
) -> tuple[str, str]:
    """Mint a short-lived (~1 hour) GitHub App installation access token."""
    app_jwt = make_github_app_jwt(app_id, private_key_pem)
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Wayfinder-A11y-Studio",
        "Authorization": f"Bearer {app_jwt}",
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            f"{GITHUB_API_BASE}/app/installations/{int(installation_id)}/access_tokens",
            headers=headers,
        )
        if r.status_code not in (200, 201):
            msg = ""
            try:
                msg = str((r.json() or {}).get("message") or "")[:140]
            except Exception:
                pass
            suffix = f" ({msg})" if msg else ""
            raise ValueError(f"Could not mint GitHub App token (HTTP {r.status_code}){suffix}.")
        data = r.json() or {}
        token = str(data.get("token") or "")
        expires_at = str(data.get("expires_at") or "")
        if not token:
            raise ValueError("GitHub App did not return an installation access token.")
        return token, expires_at


def build_gitlab_authorize_url(
    client_id: str,
    redirect_uri: str,
    state: str,
    base_url: str = "https://gitlab.com",
) -> str:
    host = (base_url.strip().rstrip("/") or "https://gitlab.com")
    params = urlencode(
        {
            "client_id": client_id.strip(),
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "state": state,
            "scope": "api read_user",
        }
    )
    return f"{host}/oauth/authorize?{params}"


async def exchange_gitlab_code(
    code: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    base_url: str = "https://gitlab.com",
) -> dict[str, Any]:
    host = (base_url.strip().rstrip("/") or "https://gitlab.com")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            f"{host}/oauth/token",
            data={
                "client_id": client_id.strip(),
                "client_secret": client_secret.strip(),
                "code": code.strip(),
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
            },
        )
        if r.status_code != 200:
            raise ValueError(f"GitLab OAuth token exchange failed (HTTP {r.status_code}).")
        data = r.json() or {}
        if not data.get("access_token"):
            raise ValueError("GitLab OAuth did not return an access_token.")
        return data


async def refresh_gitlab_token(
    refresh_token: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    base_url: str = "https://gitlab.com",
) -> dict[str, Any]:
    host = (base_url.strip().rstrip("/") or "https://gitlab.com")
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.post(
            f"{host}/oauth/token",
            data={
                "client_id": client_id.strip(),
                "client_secret": client_secret.strip(),
                "refresh_token": refresh_token.strip(),
                "grant_type": "refresh_token",
                "redirect_uri": redirect_uri,
            },
        )
        if r.status_code != 200:
            raise ValueError(f"GitLab OAuth token refresh failed (HTTP {r.status_code}).")
        data = r.json() or {}
        if not data.get("access_token"):
            raise ValueError("GitLab OAuth refresh did not return an access_token.")
        return data
