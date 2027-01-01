from __future__ import annotations

import asyncio
import html as html_lib
import json
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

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
    AssistTTSRequest,
    AssistTTSResponse,
    AuthConfig,
    CreatePRRequest,
    CreatePRResponse,
    PreviewRequestPayload,
    SourceDiffRequest,
    SourceDiffResponse,
    StartRunPayload,
    TabHealRequest,
    TabHealResponse,
)
from app.orchestrator import WayfinderSessionController
from app.personas import PERSONA_SPECS
from app.presets import DEMO_PRESETS, get_preset_by_id


browser_driver = PlaywrightCDPDriver()
agent_engine = DirectGeminiEngine()
session_semaphore = asyncio.Semaphore(settings.max_concurrent_sessions)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Warm up Chromium singleton so first judge session starts in ~40ms
    await browser_driver.start()
    try:
        yield
    finally:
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


@app.post("/api/pr/diff", response_model=SourceDiffResponse)
async def generate_pr_diff(req: SourceDiffRequest) -> SourceDiffResponse:
    if not agent_engine.is_configured:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured on the server.")
    try:
        return await build_source_diff(req, agent_engine)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate source diff: {exc}") from exc


@app.post("/api/pr/create", response_model=CreatePRResponse)
async def create_pr(req: CreatePRRequest) -> CreatePRResponse:
    try:
        return await create_github_pull_request(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"GitHub PR creation failed: {exc}") from exc


@app.post("/api/heal/tab", response_model=TabHealResponse)
async def heal_live_tab(req: TabHealRequest) -> TabHealResponse:
    """CSP-safe declarative live tab healer for the Wayfinder MV3 Companion Chrome Extension."""
    if not agent_engine.is_configured:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured on the server.")
    try:
        return await agent_engine.synthesize_declarative_tab_patch(req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Tab heal failed: {exc}") from exc


@app.post("/api/assist/describe", response_model=AssistDescribeResponse)
async def assist_describe(req: AssistDescribeRequest) -> AssistDescribeResponse:
    """Describe unlabeled images, charts, and icon buttons in context for blind & low-vision users."""
    if not agent_engine.is_configured:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured on the server.")
    try:
        return await agent_engine.assist_describe_elements(req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Assist describe failed: {exc}") from exc


@app.post("/api/assist/simplify", response_model=AssistSimplifyResponse)
async def assist_simplify(req: AssistSimplifyRequest) -> AssistSimplifyResponse:
    """Simplify dense text or explain confusing form fields in plain language."""
    if not agent_engine.is_configured:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured on the server.")
    try:
        return await agent_engine.assist_simplify_content(req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Assist simplify failed: {exc}") from exc


@app.post("/api/assist/tts", response_model=AssistTTSResponse)
async def assist_tts(req: AssistTTSRequest) -> AssistTTSResponse:
    """Generate browser-playable WAV narration via Gemini 3.8 Flash TTS for Extension v2.0 Read Aloud."""
    if not agent_engine.is_configured:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is not configured on the server.")
    clean = (req.text or "").strip()[:800]
    if not clean:
        raise HTTPException(status_code=400, detail="Text must not be empty.")
    try:
        audio_b64 = await agent_engine.synthesize_speech(persona=req.persona, text=clean, mood="neutral")
        return AssistTTSResponse(audio_b64=audio_b64, mime_type="audio/wav")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Assist TTS failed: {exc}") from exc


# --- Built-in Inaccessible Demo Web Apps ---
@app.get("/demo/{demo_id}", response_class=HTMLResponse)
async def serve_demo(demo_id: str) -> HTMLResponse:
    preset = get_preset_by_id(demo_id)
    if not preset or not preset.demo_file:
        raise HTTPException(status_code=404, detail=f"Demo '{demo_id}' not found.")
    file_path = DEMOS_DIR / preset.demo_file
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Demo source file missing.")
    return HTMLResponse(content=file_path.read_text(encoding="utf-8"))


# --- Bi-Directional WebSocket Studio Channel ---
@app.websocket("/ws/session/{session_id}")
async def session_websocket(ws: WebSocket, session_id: str) -> None:
    await ws.accept()
    sink = WebSocketRealtimeSink(ws)
    controller = WayfinderSessionController(
        session_id=session_id,
        sink=sink,
        driver=browser_driver,
        engine=agent_engine,
        semaphore=session_semaphore,
    )

    async def heartbeat() -> None:
        while True:
            await asyncio.sleep(20)
            await sink.send_json({"type": "ping", "ts": asyncio.get_running_loop().time()})

    hb_task = asyncio.create_task(heartbeat())
    try:
        await sink.send_json(
            {
                "type": "connected",
                "session_id": session_id,
                "gemini_configured": agent_engine.is_configured,
                "chromium_ready": browser_driver.is_ready,
            }
        )
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except Exception:
                await sink.send_json({"type": "error", "code": "bad_message", "message": "Malformed WebSocket message."})
                continue
            msg_type = msg.get("type")

            if msg_type == "pong":
                continue
            elif msg_type == "set_auth":
                try:
                    raw_auth = (msg.get("payload") or {}).get("auth")
                    parsed_auth = AuthConfig.model_validate(raw_auth) if raw_auth is not None else None
                    await controller.set_auth(parsed_auth)
                except Exception as exc:
                    await sink.send_json({"type": "error", "code": "bad_auth", "message": f"Invalid auth config: {exc}"})
                continue
            elif msg_type == "preview_url":
                try:
                    preview_payload = PreviewRequestPayload.model_validate(msg.get("payload", {}))
                except Exception as exc:
                    await sink.send_json({"type": "error", "code": "bad_request", "message": f"Invalid preview request: {exc}"})
                    continue
                await controller.preview_url(preview_payload)
            elif msg_type == "quick_scan":
                try:
                    scan_payload = PreviewRequestPayload.model_validate(msg.get("payload", {}))
                except Exception as exc:
                    await sink.send_json({"type": "error", "code": "bad_request", "message": f"Invalid quick scan request: {exc}"})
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
                    await sink.send_json({"type": "error", "code": "bad_request", "message": f"Invalid run request: {exc}"})
                    continue
                await controller.start_run(payload)
            elif msg_type == "stop_run":
                await controller.stop_run()
            elif msg_type == "a2ui.userAction":
                action = A2UIUserAction.model_validate(msg)
                await controller.handle_a2ui_action(action)
            elif msg_type == "browser_input":
                await controller.handle_browser_input(msg.get("payload", {}))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        hb_task.cancel()
        await controller.close()


# --- Static Built Frontend Serving + Per-Route OpenGraph Meta Injection ---
ROUTE_META: dict[str, tuple[str, str, str]] = {
    "/": (
        "Wayfinder — Experience the Web in First Person",
        "Ten real sensory, hearing, motor & cognitive disability simulations, 0-AI Quick WCAG 2.2 Scan, live Chromium CDP streaming, Gemini auto-healing, and verified GitHub PRs.",
        "/brand/og-card.png",
    ),
    "/studio": (
        "Wayfinder Studio — Live Accessibility Simulator & Auto-Heal",
        "Experience any site through 10 real disability lenses, scan 20 WCAG 2.2 checks instantly, heal the DOM safely with Gemini 4 Neon, and open a real GitHub PR.",
        "/brand/og-card.png",
    ),
    "/impact": (
        "Why It Matters | Wayfinder — Business Case, Legal Deadlines & Fix Guide",
        "$13T–$18.3T global spending power, 95.9% WebAIM failure rate, 5,114 US ADA lawsuits, EAA & DOJ Title II deadlines, and how Wayfinder fixes every top barrier.",
        "/brand/og-card.png",
    ),
    "/how-it-works": (
        "How Wayfinder Works — 4-Model Gemini API Architecture",
        "Deep dive into Gemini Helium, Decision 2, 4 Neon, and 3.8 Flash TTS orchestrated behind provider-agnostic protocols, A2UI, and Cloud Run Gen2.",
        "/brand/og-card.png",
    ),
    "/extension": (
        "Wayfinder Accessibility Shield v2.0.0 — Assistive & Dev Chrome Extension",
        "User-owned assistive aids (Daltonization, tremor guard, focus ruler, reduced motion, switch scan), profile-aware Gemini healing, image descriptions, plain-language helper, and TTS read-aloud.",
        "/brand/extension-shield.png",
    ),
    "/brand": (
        "Wayfinder Brand & Design Language — Optical Broadcast Studio",
        "Download the Wayfinder optical reticle mark, WCAG-verified color tokens, typography specimens, and social share kit.",
        "/brand/og-card.png",
    ),
}


@app.get("/showcase")
async def redirect_showcase() -> RedirectResponse:
    return RedirectResponse(url="/", status_code=302)


if STATIC_DIR.exists():
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str):
        candidate = STATIC_DIR / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        index_html = STATIC_DIR / "index.html"
        if index_html.exists():
            route_key = "/" + full_path.strip("/")
            if route_key == "/showcase":
                return RedirectResponse(url="/", status_code=302)
            title, desc, og_img = ROUTE_META.get(route_key, ROUTE_META["/"])
            esc_title = html_lib.escape(title, quote=True)
            esc_desc = html_lib.escape(desc, quote=True)
            html = index_html.read_text(encoding="utf-8")
            html = html.replace(
                "<title>Wayfinder — Experience the Web in First Person</title>",
                f"<title>{esc_title}</title>",
            )
            html = html.replace(
                'name="description" content="Seven real sensory &amp; motor disability simulations, live Chromium CDP streaming, ~210ms barrier scoring, live DOM auto-healing, and verified GitHub PRs."',
                f'name="description" content="{esc_desc}"',
            )
            html = html.replace(
                'property="og:title" content="Wayfinder — Experience the Web in First Person"',
                f'property="og:title" content="{esc_title}"',
            )
            html = html.replace(
                'name="twitter:title" content="Wayfinder — Experience the Web in First Person"',
                f'name="twitter:title" content="{esc_title}"',
            )
            html = html.replace(
                'property="og:description" content="Seven real sensory &amp; motor disability simulations, live Chromium CDP streaming, ~210ms barrier scoring, live DOM auto-healing, and verified GitHub PRs."',
                f'property="og:description" content="{esc_desc}"',
            )
            html = html.replace(
                'name="twitter:description" content="Seven real sensory &amp; motor disability simulations, live Chromium CDP streaming, ~210ms barrier scoring, live DOM auto-healing, and verified GitHub PRs."',
                f'name="twitter:description" content="{esc_desc}"',
            )
            html = html.replace(
                'property="og:image" content="/brand/og-card.png"',
                f'property="og:image" content="{og_img}"',
            )
            html = html.replace(
                'name="twitter:image" content="/brand/og-card.png"',
                f'name="twitter:image" content="{og_img}"',
            )
            return HTMLResponse(content=html)
        raise HTTPException(status_code=404, detail="Frontend build not found.")
