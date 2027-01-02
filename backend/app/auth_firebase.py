from __future__ import annotations

import logging
from typing import Any

from fastapi import Header, HTTPException
from pydantic import BaseModel

from app.config import settings

logger = logging.getLogger(__name__)

_firebase_app: Any = None
_firebase_init_error: str | None = None


class FirebaseUser(BaseModel):
    uid: str
    email: str = ""
    name: str = ""
    picture: str = ""
    is_anonymous: bool = False
    provider: str = "unknown"


LOGIN_TEXT = "Sign in with Google to do this. The demo pages, the lenses, and the recorded audit need no login."
GUEST_LIMIT_TEXT = "You used the live audit without a login for today. Sign in with Google for more audits, or watch the recorded audit."


class LoginRequired(ValueError):
    """The message is plain and can go to the visitor."""

    def __init__(self, text: str = LOGIN_TEXT) -> None:
        super().__init__(text)


def has_access(user: FirebaseUser | None) -> bool:
    """A guest account or an email account costs nothing to make, so only a Google account opens the paid work."""
    return not settings.needs_login or (user is not None and user.provider == "google.com")


def check_login(user: FirebaseUser | None) -> None:
    if not has_access(user):
        raise LoginRequired


def _ensure_firebase_app() -> Any:
    global _firebase_app, _firebase_init_error
    if _firebase_app is not None:
        return _firebase_app
    if _firebase_init_error is not None:
        raise RuntimeError(_firebase_init_error)
    try:
        import firebase_admin

        if firebase_admin._apps:
            _firebase_app = firebase_admin.get_app()
            return _firebase_app
        options = {"projectId": settings.gcp_project_id} if settings.gcp_project_id else None
        _firebase_app = firebase_admin.initialize_app(options=options)
        return _firebase_app
    except Exception as exc:
        _firebase_init_error = f"Firebase Admin init failed: {exc}"
        logger.warning(_firebase_init_error)
        raise RuntimeError(_firebase_init_error) from exc


def verify_firebase_token(id_token: str) -> FirebaseUser:
    """Verify a Firebase ID Token and return normalized user claims."""
    tok = (id_token or "").strip()
    if not tok:
        raise ValueError("Missing Firebase ID token.")
    _ensure_firebase_app()
    from firebase_admin import auth as fb_auth

    decoded = fb_auth.verify_id_token(tok, check_revoked=False)
    fb_meta = decoded.get("firebase") or {}
    provider = str(fb_meta.get("sign_in_provider") or "unknown")
    return FirebaseUser(
        uid=str(decoded["uid"]),
        email=str(decoded.get("email") or ""),
        name=str(decoded.get("name") or ""),
        picture=str(decoded.get("picture") or ""),
        is_anonymous=(provider == "anonymous"),
        provider=provider,
    )


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return parts[1].strip() or None


async def get_current_user(authorization: str | None = Header(default=None)) -> FirebaseUser:
    """Require a valid Firebase ID token via Authorization: Bearer <token>."""
    token = _extract_bearer(authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required. Sign in to access your Private Cabinet.")
    try:
        return verify_firebase_token(token)
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Invalid or expired session token: {exc}") from exc


async def get_optional_user(authorization: str | None = Header(default=None)) -> FirebaseUser | None:
    """Return verified FirebaseUser if a valid Bearer token is present, else None."""
    token = _extract_bearer(authorization)
    if not token:
        return None
    try:
        return verify_firebase_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired session token.")
