from __future__ import annotations

import asyncio
import ctypes
import hashlib
import json
import logging
import os
import secrets
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from app.audit_log import shown_status
from app.auth_firebase import FirebaseUser, LoginRequired, check_login, get_current_user, get_optional_user
from app.auth_secrets import SecretVault
from app.cabinet_store import CabinetStore, FirestoreCabinetStore
from app.config import DEMOS_DIR, STATIC_DIR, settings
from app.drivers.playwright_cdp import PlaywrightCDPDriver
from app.engines.direct_gemini import DirectGeminiEngine
from app.git_pr import build_source_diff, create_github_pull_request
from app.models import (
    A2UIDataModelUpdate,
    A2UISurfaceUpdate,
    A2UIUserAction,
    AssistDescribeRequest,
    AssistDescribeResponse,
    AssistSimplifyRequest,
    AssistSimplifyResponse,
    AuthConfig,
    CreatePRRequest,
    CreatePRResponse,
    PreviewRequestPayload,
    SavedAuditDTO,
    SavedRunDTO,
    SavedSiteCreate,
    SavedSiteDTO,
    SavedSiteUpdate,
    SourceDiffRequest,
    SourceDiffResponse,
    StartRunPayload,
    TabHealRequest,
    TabHealResponse,
    VCSConnectionCreate,
    VCSConnectionDTO,
    VCSFileItem,
    VCSRepoItem,
)
from app.orchestrator import WayfinderSessionController
from app.personas import PERSONA_SPECS
from app.presets import DEMO_PRESETS, get_preset_by_id
from app.route_meta import ROUTE_META, render_route_meta, robots_txt, sitemap_xml
from app.run_helpers import describe_bad_request, service_error
from app.usage_guard import COST_CENTS, PaidLimitReached, PaidWork, extra_source_cents, service_guard
from app.vault_crypto import EnvelopeCrypto
from app.vcs import get_vcs_provider
from app.vcs.base import GITLAB_COM
from app.visitor_limits import Inbox, RequestGuard, TooMuchWork, Visit, VisitorLimits
from app.vcs.oauth import (
    build_gitlab_authorize_url,
    exchange_gitlab_code,
    issue_oauth_state,
    mint_github_installation_token,
    verify_github_user_owns_installation,
    verify_oauth_state,
)

logger = logging.getLogger(__name__)

_EPHEMERAL_OAUTH_SECRET = secrets.token_urlsafe(32)


browser_driver = PlaywrightCDPDriver()
agent_engine = DirectGeminiEngine()
session_semaphore = asyncio.Semaphore(settings.max_concurrent_sessions)
cabinet_store: CabinetStore = FirestoreCabinetStore()
vault_crypto = EnvelopeCrypto()
usage_guard = service_guard()
visitor_limits = VisitorLimits()
unattended: set[asyncio.Task[None]] = set()  # audits that continue without their person


async def signed_in(user: FirebaseUser | None = Depends(get_optional_user)) -> None:
    try:
        check_login(user)
    except LoginRequired as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc


async def pay(work: PaidWork, request: Request, user: FirebaseUser | None, cents: int | None = None) -> None:
    """Call it in the route and not as a dependency: then a request that is not valid costs nothing."""
    if not agent_engine.is_configured:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured on the server.")
    try:
        await usage_guard.charge(work, usage_guard.visitor_key(request.headers), account_of(user), cents=cents)
    except PaidLimitReached as limit:
        raise HTTPException(status_code=429, detail=limit.message) from limit


def account_of(user: FirebaseUser | None) -> str:
    return user.uid if user is not None and user.provider == "google.com" else ""


async def count_pull_request(request: Request) -> None:
    try:
        visitor_limits.count("pull_request", usage_guard.visitor_key(request.headers))
    except TooMuchWork as limit:
        raise HTTPException(status_code=429, detail=str(limit)) from limit


def _site_to_dto(doc: dict[str, Any]) -> SavedSiteDTO:
    """Project Firestore site record to a safe DTO — NEVER includes encrypted_auth ciphertext or secrets."""
    return SavedSiteDTO(
        id=str(doc.get("id", "")),
        name=str(doc.get("name", "")),
        url=str(doc.get("url", "")),
        default_goal=str(doc.get("default_goal", "")),
        default_device="mobile" if doc.get("default_device") == "mobile" else "desktop",
        default_persona=doc.get("default_persona") or "color_blind",
        has_auth=bool(doc.get("has_auth", False)),
        auth_summary=str(doc.get("auth_summary", "")),
        secret_names=list(doc.get("secret_names") or []),
        vcs_connection_id=doc.get("vcs_connection_id"),
        repo_full_name=str(doc.get("repo_full_name", "")),
        repo_branch=str(doc.get("repo_branch", "main")),
        repo_file_path=str(doc.get("repo_file_path", "")),
        last_run_at=doc.get("last_run_at"),
        last_before_issues=doc.get("last_before_issues"),
        last_after_issues=doc.get("last_after_issues"),
        last_status=str(doc.get("last_status", "")),
        created_at=int(doc.get("created_at") or 0),
        updated_at=int(doc.get("updated_at") or 0),
    )


def _resolve_public_origin(request: Request) -> str:
    if settings.public_base_url.strip():
        return settings.public_base_url.strip().rstrip("/")
    proto = (request.headers.get("x-forwarded-proto") or request.url.scheme or "https").split(",")[0].strip()
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc).split(",")[0].strip()
    return f"{proto}://{host}".rstrip("/")


def _oauth_state_key() -> str:
    if settings.oauth_state_secret.strip():
        return settings.oauth_state_secret.strip()
    seed = settings.github_app_client_secret or settings.gitlab_oauth_client_secret or settings.gemini_api_key
    if seed:
        return hashlib.sha256(f"wayfinder-oauth-state:{seed}".encode("utf-8")).hexdigest()
    return _EPHEMERAL_OAUTH_SECRET


def _vcs_to_dto(doc: dict[str, Any]) -> VCSConnectionDTO:
    """Project Firestore VCS record to a safe DTO — NEVER includes encrypted_token."""
    auth_mode = doc.get("auth_mode") or "pat"
    inst_id = int(doc["installation_id"]) if doc.get("installation_id") else None
    manage_url = str(doc.get("manage_url") or "")
    if not manage_url and auth_mode == "github_app" and inst_id:
        manage_url = f"https://github.com/settings/installations/{inst_id}"
    return VCSConnectionDTO(
        id=str(doc.get("id", "")),
        provider=doc["provider"],
        label=str(doc.get("label", "")),
        account_handle=str(doc.get("account_handle", "")),
        base_url=str(doc.get("base_url", "")),
        username=str(doc.get("username", "")),
        auth_mode=auth_mode,
        installation_id=inst_id,
        repo_selection=str(doc.get("repo_selection", "")),
        manage_url=manage_url,
        last_verified_at=doc.get("last_verified_at"),
        created_at=int(doc.get("created_at") or 0),
    )


async def _checked_network() -> str:
    """The same proxy as for Chromium: it connects only to public addresses."""
    await browser_driver.proxy.start()
    return browser_driver.proxy.address


async def _load_vcs_provider(uid: str, conn_id: str) -> tuple[dict[str, Any], Any]:
    doc = await cabinet_store.get_vcs(uid, conn_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Connected source code account not found.")
    if doc.get("auth_mode") == "github_app" and doc.get("installation_id"):
        if not settings.github_app_configured:
            raise HTTPException(status_code=503, detail="GitHub App is not configured on this server.")
        try:
            inst_token, _expires_at = await mint_github_installation_token(
                settings.github_app_id,
                settings.github_app_private_key,
                int(doc["installation_id"]),
            )
        except ValueError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        provider = get_vcs_provider(
            "github",
            token=inst_token,
            installation_mode=True,
            account_handle_hint=str(doc.get("account_handle") or ""),
        )
        return doc, provider

    if not doc.get("encrypted_token"):
        raise HTTPException(status_code=404, detail="Connected source code account not found.")
    aad = f"{uid}:vcs:{conn_id}"
    payload = await vault_crypto.decrypt_dict(doc["encrypted_token"], aad=aad)
    token = str(payload.get("token") or "")
    try:
        provider = get_vcs_provider(
            doc["provider"],
            token=token,
            base_url=str(doc.get("base_url") or ""),
            username=str(doc.get("username") or ""),
            proxy=await _checked_network(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return doc, provider


def hide_keys() -> None:
    """On Cloud Run, the keys stay only in this process, and no other process of the same user can read its memory."""
    if not os.environ.get("K_SERVICE"):
        return
    for name in type(settings).model_fields:
        if any(word in name for word in ("key", "secret")):
            os.environ.pop(name.upper(), None)
    try:
        ctypes.CDLL(None, use_errno=True).prctl(4, 0, 0, 0, 0)  # PR_SET_DUMPABLE = 0
    except (OSError, AttributeError):
        logger.warning("The process memory is not protected")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    hide_keys()
    # Warm up Chromium singleton so first judge session starts in ~40ms
    await browser_driver.start()
    try:
        yield
    finally:
        for task in unattended:  # each one saves what it has
            task.cancel()
        await asyncio.gather(*unattended, return_exceptions=True)
        await browser_driver.stop()


app = FastAPI(
    title="Wayfinder — Live Accessibility Simulator & Auto-Heal Studio",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.add_middleware(RequestGuard)


@app.exception_handler(RequestValidationError)
async def refuse_wrong_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """The first errors are enough, and without the wrong content: it can be very long, and it can be a password."""
    errors = [{"loc": list(e["loc"]), "msg": str(e["msg"])[:300], "type": e["type"]} for e in exc.errors()[:5]]
    return JSONResponse(status_code=422, content={"detail": errors})


class WebSocketRealtimeSink:
    """Thread-safe WebSocket implementation of RealtimeSink."""

    def __init__(self, ws: WebSocket) -> None:
        self._ws = ws
        self._lock = asyncio.Lock()

    async def send_json(self, payload: dict[str, Any]) -> None:
        async with self._lock:
            try:
                await self._ws.send_text(json.dumps(payload))
            except Exception:
                pass

    async def send_frame(self, jpeg_b64: str, width: int, height: int) -> None:
        await self.send_json(
            {
                "type": "cdp_frame",
                "data": jpeg_b64,
                "width": width,
                "height": height,
            }
        )

    async def send_surface(self, update: A2UISurfaceUpdate) -> None:
        await self.send_json(update.model_dump())

    async def send_data_update(self, update: A2UIDataModelUpdate) -> None:
        await self.send_json(update.model_dump())


# --- REST API ---
@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "app": "Wayfinder",
        "chromium_ready": browser_driver.is_ready,
        "gemini_configured": agent_engine.is_configured,
        "models": {
            "agent": settings.model_agent,
            "decision": settings.model_decision,
            "healer": settings.model_healer,
            "tts": settings.model_tts,
        },
        "max_concurrent_sessions": settings.max_concurrent_sessions,
    }


@app.get("/api/presets")
async def list_presets() -> dict[str, Any]:
    return {
        "presets": [p.model_dump() for p in DEMO_PRESETS],
        "personas": [
            {
                "id": spec.id.value,
                "category": spec.category,
                "label": spec.label,
                "short_label": spec.short_label,
                "description": spec.description,
                "who_it_helps": spec.who_it_helps,
                "try_it_prompt": spec.try_it_prompt,
                "wcag_focus": spec.wcag_focus,
                "simulation_badge": spec.simulation_badge,
            }
            for spec in PERSONA_SPECS.values()
        ],
    }


@app.get("/api/firebase-config")
async def firebase_config() -> dict[str, Any]:
    enabled = bool(settings.firebase_api_key and settings.firebase_auth_domain and settings.firebase_app_id)
    return {
        "enabled": enabled,
        "apiKey": settings.firebase_api_key,
        "authDomain": settings.firebase_auth_domain,
        "projectId": settings.gcp_project_id,
        "appId": settings.firebase_app_id,
    }


@app.get("/api/cabinet/me")
async def cabinet_me(user: FirebaseUser = Depends(get_current_user)) -> dict[str, Any]:
    return user.model_dump()


@app.get("/api/cabinet/sites", response_model=list[SavedSiteDTO])
async def list_cabinet_sites(user: FirebaseUser = Depends(get_current_user)) -> list[SavedSiteDTO]:
    docs = await cabinet_store.list_sites(user.uid)
    return [_site_to_dto(d) for d in docs]


@app.post("/api/cabinet/sites", response_model=SavedSiteDTO, status_code=201)
async def create_cabinet_site(req: SavedSiteCreate, user: FirebaseUser = Depends(get_current_user)) -> SavedSiteDTO:
    data = req.model_dump()
    data["default_persona"] = req.default_persona.value
    data["has_auth"] = False
    data["auth_summary"] = ""
    data["secret_names"] = []
    doc = await cabinet_store.create_site(user.uid, data)
    return _site_to_dto(doc)


@app.patch("/api/cabinet/sites/{site_id}", response_model=SavedSiteDTO)
async def update_cabinet_site(
    site_id: str,
    req: SavedSiteUpdate,
    user: FirebaseUser = Depends(get_current_user),
) -> SavedSiteDTO:
    patch = {k: v for k, v in req.model_dump(exclude_unset=True).items()}
    if "default_persona" in patch and patch["default_persona"] is not None:
        patch["default_persona"] = patch["default_persona"].value
    doc = await cabinet_store.update_site(user.uid, site_id, patch)
    if not doc:
        raise HTTPException(status_code=404, detail="Saved website not found.")
    return _site_to_dto(doc)


@app.delete("/api/cabinet/sites/{site_id}")
async def delete_cabinet_site(site_id: str, user: FirebaseUser = Depends(get_current_user)) -> dict[str, bool]:
    ok = await cabinet_store.delete_site(user.uid, site_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Saved website not found.")
    return {"deleted": True}


@app.put("/api/cabinet/sites/{site_id}/auth", response_model=SavedSiteDTO)
async def save_site_auth(
    site_id: str,
    auth: AuthConfig,
    user: FirebaseUser = Depends(get_current_user),
) -> SavedSiteDTO:
    existing = await cabinet_store.get_site(user.uid, site_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Saved website not found.")
    vault = SecretVault(auth)
    if not vault.has_any():
        doc = await cabinet_store.update_site(
            user.uid,
            site_id,
            {"encrypted_auth": None, "has_auth": False, "auth_summary": "", "secret_names": []},
        )
        return _site_to_dto(doc or existing)
    aad = f"{user.uid}:site:{site_id}"
    envelope = await vault_crypto.encrypt_dict(auth.model_dump(), aad=aad)
    doc = await cabinet_store.update_site(
        user.uid,
        site_id,
        {
            "encrypted_auth": envelope,
            "has_auth": True,
            "auth_summary": vault.summary(),
            "secret_names": vault.placeholder_names(),
        },
    )
    return _site_to_dto(doc or existing)


@app.delete("/api/cabinet/sites/{site_id}/auth", response_model=SavedSiteDTO)
async def clear_site_auth(site_id: str, user: FirebaseUser = Depends(get_current_user)) -> SavedSiteDTO:
    existing = await cabinet_store.get_site(user.uid, site_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Saved website not found.")
    doc = await cabinet_store.update_site(
        user.uid,
        site_id,
        {"encrypted_auth": None, "has_auth": False, "auth_summary": "", "secret_names": []},
    )
    return _site_to_dto(doc or existing)


@app.get("/api/cabinet/sites/{site_id}/runs", response_model=list[SavedRunDTO])
async def list_site_runs(site_id: str, user: FirebaseUser = Depends(get_current_user)) -> list[SavedRunDTO]:
    existing = await cabinet_store.get_site(user.uid, site_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Saved website not found.")
    docs = await cabinet_store.list_runs(user.uid, site_id)
    return [SavedRunDTO(**d) for d in docs]


@app.get("/api/audits", response_model=list[SavedAuditDTO])
async def list_audits(user: FirebaseUser = Depends(get_current_user)) -> list[SavedAuditDTO]:
    return [SavedAuditDTO(**{**d, "status": shown_status(d)}) for d in await cabinet_store.list_audits(user.uid)]


@app.get("/api/audits/{audit_id}", response_model=SavedAuditDTO)
async def get_audit(audit_id: str, user: FirebaseUser = Depends(get_current_user)) -> SavedAuditDTO:
    doc = await cabinet_store.get_audit(user.uid, audit_id)
    if not doc:
        raise HTTPException(status_code=404, detail="This audit is not in your history.")
    return SavedAuditDTO(**{**doc, "status": shown_status(doc)})


@app.get("/api/audits/{audit_id}/messages")
async def get_audit_messages(audit_id: str, user: FirebaseUser = Depends(get_current_user)) -> Response:
    packed = await cabinet_store.get_audit_messages(user.uid, audit_id)
    if not packed:
        raise HTTPException(status_code=404, detail="This audit is not in your history.")
    return Response(packed, media_type="application/json", headers={"content-encoding": "gzip", "cache-control": "no-store"})


@app.delete("/api/audits/{audit_id}")
async def delete_audit(audit_id: str, user: FirebaseUser = Depends(get_current_user)) -> dict[str, bool]:
    if not await cabinet_store.delete_audit(user.uid, audit_id):
        raise HTTPException(status_code=404, detail="This audit is not in your history.")
    return {"deleted": True}


def _clean_github_app_slug() -> str:
    return (
        settings.github_app_slug.strip()
        .removeprefix("https://github.com/apps/")
        .removeprefix("http://github.com/apps/")
        .strip("/")
    )


@app.get("/api/cabinet/vcs/providers")
async def get_vcs_oauth_providers(request: Request) -> dict[str, Any]:
    origin = _resolve_public_origin(request)
    return {
        "github_app": {
            "enabled": settings.github_app_configured,
            "slug": _clean_github_app_slug(),
            "callback_url": f"{origin}/api/cabinet/vcs/github/callback",
        },
        "gitlab_oauth": {
            "enabled": settings.gitlab_oauth_configured,
            "callback_url": f"{origin}/api/cabinet/vcs/gitlab/callback",
        },
    }


@app.post("/api/cabinet/vcs/github/start")
async def start_github_app_connect(
    body: dict[str, Any] | None = None,
    user: FirebaseUser = Depends(get_current_user),
) -> dict[str, str]:
    if not settings.github_app_configured:
        raise HTTPException(
            status_code=503,
            detail="GitHub App OAuth is not configured yet on this server.",
        )
    label = str((body or {}).get("label") or "").strip()[:80]
    state = issue_oauth_state(user.uid, "github", label=label, secret=_oauth_state_key())
    slug = quote(_clean_github_app_slug(), safe="-_")
    authorize_url = f"https://github.com/apps/{slug}/installations/new?state={quote(state, safe='')}"
    return {"authorize_url": authorize_url}


@app.get("/api/cabinet/vcs/github/callback")
async def github_app_callback(
    code: str = Query(default=""),
    state: str = Query(default=""),
    installation_id: int | None = Query(default=None),
    setup_action: str = Query(default=""),
) -> RedirectResponse:
    if not settings.github_app_configured:
        return RedirectResponse("/cabinet?vcs_error=GitHub+App+is+not+configured+on+this+server.", status_code=302)
    try:
        state_data = verify_oauth_state(state, "github", secret=_oauth_state_key())
        uid = str(state_data["uid"])
        label_override = str(state_data.get("label") or "").strip()
        if not installation_id or not code:
            raise ValueError("GitHub did not return an installation_id or authorization code.")
        account_handle, meta = await verify_github_user_owns_installation(
            code=code,
            installation_id=int(installation_id),
            client_id=settings.github_app_client_id,
            client_secret=settings.github_app_client_secret,
        )
        # Validate we can immediately mint a short-lived installation token
        await mint_github_installation_token(
            settings.github_app_id,
            settings.github_app_private_key,
            int(installation_id),
        )
        now_ms = int(time.time() * 1000)
        label = label_override or f"GitHub ({account_handle})"
        existing_list = await cabinet_store.list_vcs(uid)
        existing = next(
            (
                d
                for d in existing_list
                if d.get("provider") == "github"
                and d.get("auth_mode") == "github_app"
                and int(d.get("installation_id") or 0) == int(installation_id)
            ),
            None,
        )
        patch_data = {
            "provider": "github",
            "auth_mode": "github_app",
            "label": label,
            "account_handle": account_handle,
            "installation_id": int(installation_id),
            "repo_selection": meta.get("repository_selection", "selected"),
            "manage_url": meta.get("html_url", f"https://github.com/settings/installations/{int(installation_id)}"),
            "base_url": "",
            "username": "",
            "last_verified_at": now_ms,
        }
        if existing:
            await cabinet_store.update_vcs(uid, str(existing["id"]), patch_data)
        else:
            await cabinet_store.create_vcs(uid, {"id": f"vcs_{uuid.uuid4().hex[:12]}", **patch_data})
        return RedirectResponse("/cabinet?vcs_connected=github", status_code=302)
    except Exception as exc:
        msg = str(exc).strip()[:180] or "GitHub App connection failed."
        return RedirectResponse(f"/cabinet?vcs_error={quote(msg, safe='')}", status_code=302)


@app.post("/api/cabinet/vcs/gitlab/start")
async def start_gitlab_oauth_connect(
    request: Request,
    body: dict[str, Any] | None = None,
    user: FirebaseUser = Depends(get_current_user),
) -> dict[str, str]:
    if not settings.gitlab_oauth_configured:
        raise HTTPException(
            status_code=503,
            detail="GitLab OAuth is not configured yet on this server.",
        )
    label = str((body or {}).get("label") or "").strip()[:80]
    base_url = GITLAB_COM  # the secret of this app must go to no other server
    origin = _resolve_public_origin(request)
    redirect_uri = f"{origin}/api/cabinet/vcs/gitlab/callback"
    state = issue_oauth_state(user.uid, "gitlab", label=label, base_url=base_url, secret=_oauth_state_key())
    authorize_url = build_gitlab_authorize_url(
        settings.gitlab_oauth_client_id,
        redirect_uri,
        state,
        base_url=base_url,
    )
    return {"authorize_url": authorize_url}


@app.get("/api/cabinet/vcs/gitlab/callback")
async def gitlab_oauth_callback(
    request: Request,
    code: str = Query(default=""),
    state: str = Query(default=""),
) -> RedirectResponse:
    if not settings.gitlab_oauth_configured:
        return RedirectResponse("/cabinet?vcs_error=GitLab+OAuth+is+not+configured+on+this+server.", status_code=302)
    try:
        state_data = verify_oauth_state(state, "gitlab", secret=_oauth_state_key())
        uid = str(state_data["uid"])
        label_override = str(state_data.get("label") or "").strip()
        base_url = GITLAB_COM
        if not code:
            raise ValueError("GitLab did not return an authorization code.")
        origin = _resolve_public_origin(request)
        redirect_uri = f"{origin}/api/cabinet/vcs/gitlab/callback"
        tok_data = await exchange_gitlab_code(
            code=code,
            client_id=settings.gitlab_oauth_client_id,
            client_secret=settings.gitlab_oauth_client_secret,
            redirect_uri=redirect_uri,
            base_url=base_url,
        )
        access_token = str(tok_data["access_token"])
        refresh_token = str(tok_data.get("refresh_token") or "")
        provider = get_vcs_provider("gitlab", token=access_token, base_url=base_url)
        account_handle = await provider.verify_token()
        conn_id = f"vcs_{uuid.uuid4().hex[:12]}"
        aad = f"{uid}:vcs:{conn_id}"
        envelope = await vault_crypto.encrypt_dict(
            {"token": access_token, "refresh_token": refresh_token},
            aad=aad,
        )
        await cabinet_store.create_vcs(
            uid,
            {
                "id": conn_id,
                "provider": "gitlab",
                "auth_mode": "oauth",
                "label": label_override or f"GitLab ({account_handle})",
                "account_handle": account_handle,
                "base_url": "",
                "username": "",
                "encrypted_token": envelope,
                "last_verified_at": int(time.time() * 1000),
            },
        )
        return RedirectResponse("/cabinet?vcs_connected=gitlab", status_code=302)
    except Exception as exc:
        msg = str(exc).strip()[:180] or "GitLab OAuth connection failed."
        return RedirectResponse(f"/cabinet?vcs_error={quote(msg, safe='')}", status_code=302)


@app.get("/api/cabinet/vcs", response_model=list[VCSConnectionDTO])
async def list_vcs_connections(user: FirebaseUser = Depends(get_current_user)) -> list[VCSConnectionDTO]:
    docs = await cabinet_store.list_vcs(user.uid)
    return [_vcs_to_dto(d) for d in docs]


@app.post("/api/cabinet/vcs", response_model=VCSConnectionDTO, status_code=201)
async def create_vcs_connection(
    req: VCSConnectionCreate,
    user: FirebaseUser = Depends(get_current_user),
) -> VCSConnectionDTO:
    try:
        provider = get_vcs_provider(
            req.provider, token=req.token, base_url=req.base_url, username=req.username, proxy=await _checked_network()
        )
        account_handle = await provider.verify_token()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=400, detail="Wayfinder cannot reach this server. It must have a public address.") from exc

    import uuid as _uuid, time as _time
    conn_id = f"vcs_{_uuid.uuid4().hex[:12]}"
    aad = f"{user.uid}:vcs:{conn_id}"
    envelope = await vault_crypto.encrypt_dict({"token": req.token.strip()}, aad=aad)
    doc = await cabinet_store.create_vcs(
        user.uid,
        {
            "id": conn_id,
            "provider": req.provider,
            "label": req.label.strip(),
            "account_handle": account_handle,
            "base_url": req.base_url.strip().rstrip("/") if req.provider == "gitlab" else "",
            "username": req.username.strip(),
            "encrypted_token": envelope,
            "last_verified_at": int(_time.time() * 1000),
        },
    )
    return _vcs_to_dto(doc)


@app.post("/api/cabinet/vcs/{conn_id}/test", response_model=VCSConnectionDTO)
async def test_vcs_connection(conn_id: str, user: FirebaseUser = Depends(get_current_user)) -> VCSConnectionDTO:
    import time as _time
    doc, provider = await _load_vcs_provider(user.uid, conn_id)
    try:
        handle = await provider.verify_token()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    updated = await cabinet_store.update_vcs(
        user.uid,
        conn_id,
        {"account_handle": handle, "last_verified_at": int(_time.time() * 1000)},
    )
    return _vcs_to_dto(updated or doc)


@app.get("/api/cabinet/vcs/{conn_id}/repos", response_model=list[VCSRepoItem])
async def list_vcs_repos(conn_id: str, user: FirebaseUser = Depends(get_current_user)) -> list[VCSRepoItem]:
    _doc, provider = await _load_vcs_provider(user.uid, conn_id)
    try:
        return await provider.list_repos()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/cabinet/vcs/{conn_id}/files", response_model=list[VCSFileItem])
async def list_vcs_files(
    conn_id: str,
    repo: str = Query(..., min_length=1),
    branch: str = Query(default=""),
    path: str = Query(default=""),
    user: FirebaseUser = Depends(get_current_user),
) -> list[VCSFileItem]:
    _doc, provider = await _load_vcs_provider(user.uid, conn_id)
    try:
        return await provider.list_files(repo=repo, branch=branch, path=path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.delete("/api/cabinet/vcs/{conn_id}")
async def delete_vcs_connection(conn_id: str, user: FirebaseUser = Depends(get_current_user)) -> dict[str, bool]:
    ok = await cabinet_store.delete_vcs(user.uid, conn_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Connected source code account not found.")
    return {"deleted": True}


@app.post("/api/pr/diff", response_model=SourceDiffResponse, dependencies=[Depends(signed_in)])
async def generate_pr_diff(
    req: SourceDiffRequest,
    request: Request,
    user: FirebaseUser | None = Depends(get_optional_user),
) -> SourceDiffResponse:
    if not agent_engine.is_configured:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured on the server.")
    vcs_provider = None
    if req.vcs_connection_id:
        if user is None:
            raise HTTPException(status_code=401, detail="Sign in to use a connected source code account.")
        _doc, vcs_provider = await _load_vcs_provider(user.uid, req.vcs_connection_id)

    async def charge_size(chars: int) -> None:
        await pay("source_change", request, user, COST_CENTS["source_change"] + extra_source_cents(chars))

    try:
        return await build_source_diff(
            req, agent_engine, vcs_provider=vcs_provider, driver=browser_driver, charge_size=charge_size
        )
    except HTTPException:
        raise
    except (json.JSONDecodeError, ValidationError) as exc:
        raise service_error("The source change", exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise service_error("The source change", exc) from exc


@app.post("/api/pr/create", response_model=CreatePRResponse, dependencies=[Depends(signed_in), Depends(count_pull_request)])
async def create_pr(
    req: CreatePRRequest,
    user: FirebaseUser | None = Depends(get_optional_user),
) -> CreatePRResponse:
    vcs_provider = None
    if req.vcs_connection_id:
        if user is None:
            raise HTTPException(status_code=401, detail="Sign in to open a PR/MR with a connected account.")
        _doc, vcs_provider = await _load_vcs_provider(user.uid, req.vcs_connection_id)
    try:
        return await create_github_pull_request(req, vcs_provider=vcs_provider)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise service_error("The pull request", exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise service_error("The pull request", exc) from exc


@app.post("/api/heal/tab", response_model=TabHealResponse)
async def heal_live_tab(req: TabHealRequest, request: Request, user: FirebaseUser | None = Depends(get_optional_user)) -> TabHealResponse:
    """CSP-safe declarative live tab healer for the Wayfinder MV3 Companion Chrome Extension."""
    await pay("tab_repair", request, user)
    try:
        return await agent_engine.synthesize_declarative_tab_patch(req)
    except Exception as exc:
        raise service_error("The repair of this tab", exc) from exc


@app.post("/api/assist/describe", response_model=AssistDescribeResponse)
async def assist_describe(req: AssistDescribeRequest, request: Request, user: FirebaseUser | None = Depends(get_optional_user)) -> AssistDescribeResponse:
    """Describe unlabeled images, charts, and icon buttons in context for blind & low-vision users."""
    await pay("assist", request, user)
    try:
        return await agent_engine.assist_describe_elements(req)
    except Exception as exc:
        raise service_error("The description", exc) from exc


@app.post("/api/assist/simplify", response_model=AssistSimplifyResponse)
async def assist_simplify(req: AssistSimplifyRequest, request: Request, user: FirebaseUser | None = Depends(get_optional_user)) -> AssistSimplifyResponse:
    """Simplify dense text or explain confusing form fields in plain language."""
    await pay("assist", request, user)
    try:
        return await agent_engine.assist_simplify_content(req)
    except Exception as exc:
        raise service_error("The simple text", exc) from exc


# --- Built-in Inaccessible Demo Web Apps ---
@app.get("/demo/{demo_id}", response_class=HTMLResponse)
async def serve_demo(demo_id: str) -> HTMLResponse:
    preset = get_preset_by_id(demo_id)
    if not preset or not preset.demo_file:
        raise HTTPException(status_code=404, detail=f"Demo '{demo_id}' not found.")
    file_path = DEMOS_DIR / preset.demo_file
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Demo source file missing.")
    # The demo shops are not real, so a search engine must not list them
    return HTMLResponse(content=file_path.read_text(encoding="utf-8"), headers={"X-Robots-Tag": "noindex"})


# --- Bi-Directional WebSocket Studio Channel ---
@app.websocket("/ws/session/{session_id}")
async def session_websocket(ws: WebSocket, session_id: str) -> None:
    await ws.accept()
    sink = WebSocketRealtimeSink(ws)
    visitor = usage_guard.visitor_key(ws.headers)
    if not visitor_limits.enter("socket", visitor):
        message = "You have too many Wayfinder tabs open. Close one, and load this page again."
        await sink.send_json({"type": "error", "code": "too_many_tabs", "message": message})
        await ws.close(code=1008)
        return
    controller = WayfinderSessionController(
        session_id=session_id,
        sink=sink,
        driver=browser_driver,
        engine=agent_engine,
        semaphore=session_semaphore,
        cabinet_store=cabinet_store,
        vault_crypto=vault_crypto,
        charge_run=lambda user, count=True: usage_guard.charge("run", visitor, account_of(user), count=count),
        visit=Visit(visitor_limits, visitor),
    )

    async def heartbeat() -> None:
        while True:
            await asyncio.sleep(20)
            await sink.send_json({"type": "ping", "ts": asyncio.get_running_loop().time()})

    async def work(inbox: Inbox) -> None:
        while True:
            raw = await inbox.get()
            try:
                msg = json.loads(raw)
            except Exception:
                await sink.send_json({"type": "error", "code": "bad_message", "message": "Malformed WebSocket message."})
                continue
            msg_type = msg.get("type")

            if msg_type == "pong":
                continue
            elif msg_type == "authenticate":
                await controller.authenticate(str((msg.get("payload") or {}).get("id_token") or ""))
                continue
            elif msg_type == "load_saved_site":
                await controller.load_saved_site(str((msg.get("payload") or {}).get("site_id") or ""))
                continue
            elif msg_type == "set_auth":
                try:
                    raw_auth = (msg.get("payload") or {}).get("auth")
                    parsed_auth = AuthConfig.model_validate(raw_auth) if raw_auth is not None else None
                    await controller.set_auth(parsed_auth)
                except Exception as exc:
                    await sink.send_json({"type": "error", "code": "bad_auth", "message": describe_bad_request(exc)})
                continue
            elif msg_type == "preview_url":
                try:
                    preview_payload = PreviewRequestPayload.model_validate(msg.get("payload", {}))
                except Exception as exc:
                    await sink.send_json({"type": "error", "code": "bad_request", "message": describe_bad_request(exc)})
                    continue
                await controller.preview_url(preview_payload)
            elif msg_type == "quick_scan":
                try:
                    scan_payload = PreviewRequestPayload.model_validate(msg.get("payload", {}))
                except Exception as exc:
                    await sink.send_json({"type": "error", "code": "bad_request", "message": describe_bad_request(exc)})
                    continue
                await controller.quick_scan(scan_payload)
            elif msg_type == "update_lens":
                try:
                    lp = msg.get("payload", {})
                    from app.models import PersonaId as _PId
                    await controller.update_preview_lens(_PId(lp.get("persona", "screen_reader")), float(lp.get("severity", 0.7)))
                except Exception:
                    continue
            elif msg_type == "start_run":
                try:
                    payload = StartRunPayload.model_validate(msg.get("payload", {}))
                except Exception as exc:
                    await sink.send_json({"type": "error", "code": "bad_request", "message": describe_bad_request(exc)})
                    continue
                await controller.start_run(payload)
            elif msg_type == "stop_run":
                await controller.stop_run()
            elif msg_type == "a2ui.userAction":
                try:
                    action = A2UIUserAction.model_validate(msg)
                except ValidationError as exc:
                    await sink.send_json({"type": "error", "code": "bad_request", "message": describe_bad_request(exc)})
                    continue
                await controller.handle_a2ui_action(action)
            elif msg_type == "browser_input":
                await controller.handle_browser_input(msg.get("payload", {}))

    hb_task = asyncio.create_task(heartbeat())
    reader = worker = None
    try:
        await sink.send_json(
            {
                "type": "connected",
                "session_id": session_id,
                "gemini_configured": agent_engine.is_configured,
                "chromium_ready": browser_driver.is_ready,
                "login_required": settings.needs_login,
            }
        )
        inbox = Inbox()
        reader = asyncio.create_task(inbox.fill(ws.receive_text))
        worker = asyncio.create_task(work(inbox))
        done, _ = await asyncio.wait({reader, worker}, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        logger.warning("Session ended by an error: %s", type(exc).__name__)
    finally:
        visitor_limits.leave("socket", visitor)
        tasks = [task for task in (hb_task, reader, worker) if task is not None]

        async def end_session() -> None:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if controller.works_for_history:
                task = asyncio.create_task(controller.finish_alone())
                unattended.add(task)
                task.add_done_callback(unattended.discard)
            else:
                await controller.close()

        # The browser must get free also when the server ends this connection during the cleanup
        await asyncio.shield(asyncio.create_task(end_session()))


# --- Static Built Frontend Serving + Per-Route OpenGraph Meta Injection ---
@app.get("/showcase")
async def redirect_showcase() -> RedirectResponse:
    return RedirectResponse(url="/", status_code=302)


@app.get("/robots.txt")
async def robots() -> PlainTextResponse:
    return PlainTextResponse(robots_txt())


@app.get("/sitemap.xml")
async def sitemap() -> Response:
    return Response(sitemap_xml(), media_type="application/xml")


if STATIC_DIR.exists():
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str):
        candidate = (STATIC_DIR / full_path.lstrip("/")).resolve()
        # "..", or a second "/" at the start, must not open a file outside of the site
        if full_path and candidate.is_relative_to(STATIC_DIR.resolve()) and candidate.is_file():
            return FileResponse(str(candidate))
        index_html = STATIC_DIR / "index.html"
        if index_html.exists():
            route_key = "/" + full_path.strip("/")
            if route_key == "/showcase":
                return RedirectResponse(url="/", status_code=302)
            html = render_route_meta(index_html.read_text(encoding="utf-8"), route_key)
            return HTMLResponse(content=html, status_code=200 if route_key in ROUTE_META else 404)
        raise HTTPException(status_code=404, detail="Frontend build not found.")
