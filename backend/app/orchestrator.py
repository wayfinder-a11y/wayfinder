from __future__ import annotations

import asyncio
import base64
import logging
from collections import Counter
from collections.abc import Awaitable, Callable, Coroutine
from itertools import cycle
import time
import uuid
from typing import Any, Literal

from app.a2ui import FINDING_NAMES, WHOLE_PAGE, compile_inspector_surface, compile_quick_scan_surface, confirmed_fixes
from app.audit_log import SAVE_EVERY_S, AuditLog, RecordingSink
from app.auth_firebase import FirebaseUser, LoginRequired, check_login, has_access, verify_firebase_token
from app.auth_secrets import SecretVault, origin_string
from app.config import settings
from app.drivers.target_url import PageLoadError, validate_and_resolve_url
from app.models import (
    A2UIUserAction,
    AgentAction,
    AuthConfig,
    DOMProbeFacts,
    DOMProbeIssue,
    DecisionMetrics,
    DeviceProfile,
    OverlayTelemetry,
    PatchProposal,
    PersonaId,
    PhaseId,
    Point,
    Rect,
    PreviewRequestPayload,
    RunSummary,
    StartRunPayload,
    StepRecord,
)
from app.personas import remap_magnifier_normalized_coords, transform_visual_for_persona
from app.presets import DEMO_PRESETS, get_preset_by_url
from app.protocols.agent import AgentEngine
from app.protocols.browser import BrowserDriver, BrowserSession
from app.protocols.channel import RealtimeSink
from app.run_helpers import (
    add_keyboard_trap,
    describe_load_error,
    describe_run_error,
    findings_to_show,
    focus_note,
    infer_goal,
    leave_flashing_page,
    lens_notes,
    measured_repairs,
    missed_by,
    open_findings,
    spoken_focus,
)
from app.stop_rules import StopRules, out_of_steps
from app.usage_guard import PaidLimitReached
from app.visitor_limits import Visit


logger = logging.getLogger(__name__)


# The slowest measured run, with a second repair, took about 160 s
BROWSER_WAIT_S = 60.0
RESULT_IDLE_S = 600.0  # a person reads the result, and then uses the repaired page
LONG_VISIT_S = 900.0  # after this time, a live page ends when all browsers are in use
RUN_LIMIT_S = 420.0
FINDING_SHOW_S = 3.0
MARKS_SHOW_S = 1.5  # the repaired places, with marks
REPAIRED_SHOW_S = 2.0  # the repaired page, without marks
# Two attempts of 12 s to open the page, then the first picture and the scan
PREVIEW_LIMIT_S = 45.0


def _is_demo(target_url: str) -> bool:
    """Strict: "https://example.com/demo/checkout" is not our page."""
    return target_url.strip().startswith("/demo/")


class WayfinderSessionController:
    """Orchestrates live Experience → Live Surgery Heal → Verify runs over a bi-directional WebSocket."""

    def __init__(
        self,
        *,
        session_id: str,
        sink: RealtimeSink,
        driver: BrowserDriver,
        engine: AgentEngine,
        semaphore: asyncio.Semaphore,
        cabinet_store: Any = None,
        vault_crypto: Any = None,
        charge_run: Callable[[FirebaseUser | None], Awaitable[None]] | None = None,
        visit: Visit | None = None,
    ) -> None:
        self.session_id = session_id
        self._sink: RealtimeSink = RecordingSink(sink, self._log_message)
        self._driver = driver
        self._engine = engine
        self._semaphore = semaphore
        self._cabinet_store = cabinet_store
        self._vault_crypto = vault_crypto
        self._charge_run = charge_run
        self._visit = visit
        self._user: FirebaseUser | None = None
        self._user_uid: str | None = None
        self._active_site_id: str | None = None

        self._browser: BrowserSession | None = None
        self._run_task: asyncio.Task[None] | None = None
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._cancel_event = asyncio.Event()
        self._semaphore_acquired = False

        # Live session state
        self._phase: PhaseId = PhaseId.IDLE
        self._payload: StartRunPayload | None = None
        self._steps: list[StepRecord] = []
        self._patch: PatchProposal | None = None
        self._patch_enabled: bool = False
        self._summary: RunSummary | None = None
        self._before_wipe_b64: str | None = None
        self._after_wipe_b64: str | None = None
        self._take_control: bool = False
        self._pr_url: str | None = None
        self._focus_trail: list[Point] = []
        self._preview_persona: PersonaId = PersonaId.SCREEN_READER
        self._scan_groups: dict[str, tuple[int, list[str]]] = {}  # the cards of the last Quick Scan: kind -> number, selectors
        self._preview_severity: float = 0.7
        self._device: DeviceProfile = "desktop"
        self._auth_config: AuthConfig | None = None
        self._vault: SecretVault | None = None
        self._active_session_key: tuple[str, str] = ("desktop", "")
        self._last_activity_ts: float = time.monotonic()
        self._idle_timeout_s: float = 240.0
        self._idle_task: asyncio.Task[None] | None = None
        self._browser_since = 0.0
        self._max_progress_pct: int = 0
        self._hold_picture = False  # no picture of the page while it loads again
        self._stop_notes: dict[str, str] = {}  # why a pass stopped before the goal
        # The saved form of the audit that runs now. Only a person with an account has a history.
        self._audit_log: AuditLog | None = None
        self._audit_id: str | None = None
        self._audit_status: Literal["running", "complete", "stopped", "failed"] = "running"
        self._audit_since_ms = 0
        self._audit_has_pictures = True
        self._audit_saved_at = 0.0
        self._audit_saving: asyncio.Task[None] | None = None

    def _log_message(self, message: dict[str, Any]) -> None:
        if self._audit_log is None:
            return
        self._audit_log.add(message)
        waits = self._audit_saving is not None and not self._audit_saving.done()
        if self._audit_id and not waits and time.monotonic() - self._audit_saved_at >= SAVE_EVERY_S:
            self._audit_saving = asyncio.create_task(self._save_audit())

    async def _save_audit(self) -> bool:
        log, audit_id, uid, payload = self._audit_log, self._audit_id, self._user_uid, self._payload
        if not (log and audit_id and uid and payload and self._cabinet_store):
            return False
        self._audit_saved_at = time.monotonic()
        result = self._summary
        preset = get_preset_by_url(payload.target_url)
        facts = {
            "target_url": self._safe_redact(payload.target_url),
            "goal": self._safe_redact(payload.goal),
            "persona": payload.persona.value,
            "device": payload.device,
            "demo_id": preset.id if preset else None,
            "status": self._audit_status,
            "before_status": result.before_status if result else "",
            "after_status": result.after_status if result else "",
            "before_issues_count": result.before_issues_count if result else None,
            "after_issues_count": result.after_issues_count if result else None,
            "has_pictures": self._audit_has_pictures,
            "created_at": self._audit_since_ms,
        }
        try:
            await self._cabinet_store.save_audit(uid, audit_id, facts, await asyncio.to_thread(log.pack))
            return True
        except Exception as exc:  # an audit never stops because of its history
            logger.warning("The audit was not saved: %s", type(exc).__name__)
            return False

    async def _begin_history(self) -> None:
        """The audit is paid for now, so its result must not get lost."""
        if not self._user_uid or not self._cabinet_store or self._audit_log is None:
            return
        self._audit_id = f"audit_{uuid.uuid4().hex[:16]}"
        self._audit_since_ms = int(time.time() * 1000)
        if await self._save_audit():
            await self._sink.send_json({"type": "audit_saved", "id": self._audit_id})
        else:
            self._audit_id = None

    async def _end_history(self) -> None:
        if self._audit_id:
            if self._audit_saving is not None:
                await asyncio.wait({self._audit_saving})
            if self._audit_status == "running":
                self._audit_status = "stopped"
            await self._save_audit()
        self._audit_log = self._audit_id = self._audit_saving = None

    @property
    def works_for_history(self) -> bool:
        """True: the audit must continue when the person leaves."""
        return self._audit_id is not None and self._run_task is not None and not self._run_task.done()

    async def finish_alone(self) -> None:
        """The person closed the tab or changed to another window. Finish the audit, save it, and free the browser."""
        try:
            if self._run_task and self._payload:
                self._payload.enable_tts = False  # nobody listens
                await asyncio.wait({self._run_task})
        finally:
            await self.close()

    def _touch_activity(self) -> None:
        self._last_activity_ts = time.monotonic()

    def _start_idle_reaper(self) -> None:
        if self._idle_task and not self._idle_task.done():
            return

        async def _reap() -> None:
            while True:
                await asyncio.sleep(30)
                if self._browser is None:
                    return
                if self._phase not in (PhaseId.IDLE, PhaseId.COMPLETE):
                    self._touch_activity()
                    continue
                now = time.monotonic()
                limit = self._idle_timeout_s if self._phase == PhaseId.IDLE else RESULT_IDLE_S
                idle = now - self._last_activity_ts >= limit
                others_wait = now - self._browser_since >= LONG_VISIT_S and self._semaphore.locked()
                if idle or others_wait:
                    await self._release_browser()
                    await self._sink.send_json(
                        {"type": "preview_idle", "message": "The live page is paused, so that other people can use the browser. Press Reload to open it again."}
                    )
                    return

        self._idle_task = asyncio.create_task(_reap())

    async def _release_browser(self) -> None:
        if self._browser:
            await self._browser.close()
            self._browser = None
        self._return_place()

    def _return_place(self) -> None:
        if self._semaphore_acquired:
            self._semaphore.release()
            self._semaphore_acquired = False
        if self._visit:
            self._visit.return_browser()

    def _count_page(self, target_url: str) -> None:
        if not _is_demo(target_url):
            check_login(self._user)
        if self._visit:
            self._visit.open_page()

    def _track_bg(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.create_task(coro)
        self._bg_tasks.add(task)
        task.add_done_callback(self._bg_tasks.discard)
        return task

    async def _emit_activity(self, model_key: str, state: str, latency_ms: int | None = None) -> None:
        await self._sink.send_json(
            {
                "type": "model_activity",
                "model": model_key,
                "state": state,
                "latency_ms": latency_ms,
            }
        )

    async def _set_phase(self, phase: PhaseId, message: str = "") -> None:
        self._phase = phase
        await self._sink.send_json(
            {
                "type": "phase_changed",
                "phase": phase.value,
                "message": message,
            }
        )

    async def _emit_progress(
        self,
        *,
        stage: str,
        substep: str,
        percent: int,
        started_at: float,
        before_issues: int | None = None,
        after_issues: int | None = None,
        repair_attempt: int = 0,
    ) -> None:
        clamped = max(self._max_progress_pct, max(0, min(100, int(percent))))
        self._max_progress_pct = clamped
        await self._sink.send_json(
            {
                "type": "progress_update",
                "stage": stage,
                "substep": substep,
                "percent": clamped,
                "elapsed_ms": max(0, int((time.perf_counter() - started_at) * 1000)),
                "before_issues": before_issues,
                "after_issues": after_issues,
                "repair_attempt": repair_attempt,
            }
        )

    async def _push_inspector(self) -> None:
        surface = compile_inspector_surface(
            phase=self._phase,
            steps=self._steps,
            patch=self._patch,
            patch_enabled=self._patch_enabled,
            summary=self._summary,
            before_wipe_b64=self._before_wipe_b64,
            after_wipe_b64=self._after_wipe_b64,
            take_control=self._take_control,
            pr_url=self._pr_url,
        )
        await self._sink.send_surface(surface)

    async def update_preview_lens(self, persona: PersonaId, severity: float) -> None:
        """Immediately sync Feel Mode persona/severity changes without reloading the browser."""
        self._touch_activity()
        self._preview_persona = persona
        self._preview_severity = max(0.2, min(1.0, float(severity)))
        if self._browser is None or self._phase != PhaseId.IDLE:
            return
        try:
            probe = await self._browser.probe_dom()
            announcement = spoken_focus(probe, on_page=" (press Tab to explore)")
            await self._sink.send_json(
                {
                    "type": "overlay",
                    "overlay": OverlayTelemetry(
                        persona=self._preview_persona,
                        phase=PhaseId.IDLE,
                        focused_rect=probe.active_rect,
                        a11y_announcement=announcement,
                        a11y_note=focus_note(probe),
                        focus_trail=list(self._focus_trail),
                        surgery_pins=lens_notes(self._preview_persona, probe),
                        flash_areas=probe.flash_areas(),
                    ).model_dump(),
                }
            )
        except Exception:
            pass

    async def set_auth(self, auth: AuthConfig | None) -> None:
        """Store ephemeral auth credentials in session memory only (never echo raw values)."""
        vault = SecretVault(auth) if auth is not None else None
        if vault is not None and vault.has_any():
            self._auth_config = auth
            self._vault = vault
            await self._sink.send_json(
                {
                    "type": "auth_updated",
                    "configured": True,
                    "summary": vault.summary(),
                    "secret_names": vault.placeholder_names(),
                }
            )
        else:
            self._auth_config = None
            self._vault = None
            await self._sink.send_json(
                {
                    "type": "auth_updated",
                    "configured": False,
                    "summary": "",
                    "secret_names": [],
                }
            )

    def _safe_redact(self, text: str) -> str:
        return self._vault.redact(text) if self._vault is not None else text

    def _safe_redact_probe(self, probe: DOMProbeFacts) -> DOMProbeFacts:
        return self._vault.redact_probe(probe) if self._vault is not None else probe

    async def authenticate(self, id_token: str) -> None:
        """Bind a verified Firebase UID to this WebSocket session for Cabinet access."""
        try:
            user = verify_firebase_token(id_token)
            self._user, self._user_uid = user, user.uid
            await self._sink.send_json(
                {
                    "type": "ws_authenticated",
                    "uid": user.uid,
                    "is_anonymous": user.is_anonymous,
                    "provider": user.provider,
                }
            )
        except Exception:
            await self._sink.send_json(
                {"type": "error", "code": "auth_failed", "message": "The sign-in did not work. Sign in again."}
            )

    async def load_saved_site(self, site_id: str) -> None:
        """Decrypt a user's saved website auth strictly into session RAM and open live preview."""
        if not self._user_uid or not self._cabinet_store:
            await self._sink.send_json(
                {"type": "error", "code": "unauthorized", "message": "Sign in to open a saved site."}
            )
            return
        site = await self._cabinet_store.get_site(self._user_uid, site_id)
        if not site:
            await self._sink.send_json(
                {"type": "error", "code": "not_found", "message": "Saved website not found."}
            )
            return

        decrypted_auth: AuthConfig | None = None
        if site.get("encrypted_auth") and self._vault_crypto:
            try:
                aad = f"{self._user_uid}:site:{site_id}"
                raw_auth = await self._vault_crypto.decrypt_dict(site["encrypted_auth"], aad=aad)
                decrypted_auth = AuthConfig.model_validate(raw_auth)
            except Exception:
                await self._sink.send_json(
                    {"type": "error", "code": "decrypt_failed", "message": "The saved sign-in data of this site cannot be read. Save it again in My sites."}
                )
                return

        self._active_site_id = site_id
        await self.set_auth(decrypted_auth)
        device: DeviceProfile = "mobile" if site.get("default_device") == "mobile" else "desktop"
        try:
            persona = PersonaId(site.get("default_persona") or "color_blind")
        except ValueError:
            persona = PersonaId.COLOR_BLIND

        await self._sink.send_json(
            {
                "type": "site_loaded",
                "site": {
                    "id": site_id,
                    "name": site.get("name", ""),
                    "url": site.get("url", ""),
                    "default_goal": site.get("default_goal", ""),
                    "default_device": device,
                    "default_persona": persona.value,
                    "has_auth": bool(site.get("has_auth")),
                    "auth_summary": site.get("auth_summary", ""),
                    "secret_names": site.get("secret_names", []),
                    "vcs_connection_id": site.get("vcs_connection_id"),
                    "repo_full_name": site.get("repo_full_name", ""),
                    "repo_branch": site.get("repo_branch", "main"),
                    "repo_file_path": site.get("repo_file_path", ""),
                },
            }
        )
        await self.preview_url(
            PreviewRequestPayload(
                target_url=str(site.get("url", "")),
                persona=persona,
                severity=self._preview_severity,
                device=device,
            )
        )

    async def _persist_run_summary(self, *, kind: str, persona: str, device: str, summary: RunSummary, pr_url: str = "") -> None:
        if not self._user_uid or not self._active_site_id or not self._cabinet_store:
            return
        try:
            run_doc = {
                "kind": kind,
                "persona": persona,
                "device": device,
                "before_status": self._safe_redact(summary.before_status),
                "after_status": self._safe_redact(summary.after_status),
                "before_issues_count": int(summary.before_issues_count),
                "after_issues_count": int(summary.after_issues_count),
                "barriers_fixed": int(summary.barriers_fixed),
                "wcag_criteria_fixed": [self._safe_redact(c) for c in summary.wcag_criteria_fixed[:20]],
                "pr_url": pr_url,
                "total_duration_s": float(summary.total_duration_s),
            }
            saved = await self._cabinet_store.add_run(self._user_uid, self._active_site_id, run_doc)
            await self._cabinet_store.update_site(
                self._user_uid,
                self._active_site_id,
                {
                    "last_run_at": saved.get("created_at"),
                    "last_before_issues": int(summary.before_issues_count),
                    "last_after_issues": int(summary.after_issues_count),
                    "last_status": summary.after_status,
                },
            )
        except Exception:
            pass

    async def preview_url(self, payload: PreviewRequestPayload) -> None:
        """Load target URL immediately in warm Chromium for zero-AI-wait interactive 'Feel It Yourself' mode."""
        await self.stop_run()
        self._touch_activity()
        self._preview_persona = payload.persona
        self._scan_groups = {}
        self._preview_severity = payload.severity
        self._device = payload.device
        if payload.auth is not None:
            await self.set_auth(payload.auth)
        self._focus_trail = []
        self._take_control = True
        try:
            self._count_page(payload.target_url)
            await asyncio.to_thread(validate_and_resolve_url, payload.target_url)
            browser = await self._ensure_browser(device=payload.device, target_url=payload.target_url)
            async with asyncio.timeout(PREVIEW_LIMIT_S):
                await browser.navigate(payload.target_url)
                vw = getattr(browser, "viewport_width", settings.viewport_width)
                vh = getattr(browser, "viewport_height", settings.viewport_height)
                first_jpeg = await browser.capture_jpeg(quality=68)
                await self._sink.send_frame(
                    base64.b64encode(first_jpeg).decode("ascii"),
                    vw,
                    vh,
                )
                probe = self._safe_redact_probe(await browser.probe_dom())
        except LoginRequired as exc:
            await self._sink.send_json({"type": "error", "code": "login_required", "message": str(exc)})
            return
        except Exception as exc:
            logger.warning("Preview failed: %s: %s", type(exc).__name__, self._safe_redact(str(exc)))
            await self._sink.send_json({"type": "error", "code": "preview_failed", "message": describe_load_error(exc)})
            return

        if probe.is_bot_challenge:
            await self._sink.send_json(
                {
                    "type": "error",
                    "code": "bot_challenge",
                    "message": (
                        f"{probe.bot_challenge_reason} "
                        "Wayfinder never bypasses anti-bot gates — try one of our instant demo apps or another public URL."
                    ),
                }
            )

        announcement = spoken_focus(probe, on_page=" (press Tab to explore)")
        await self._sink.send_json(
            {
                "type": "preview_ready",
                "target_url": payload.target_url,
                "persona": payload.persona.value,
                "severity": payload.severity,
                "device": payload.device,
                "issues_count": len(probe.issues),
                "title": probe.title,
            }
        )
        if get_preset_by_url(payload.target_url) is None:
            await self._sink.send_json(
                {
                    "type": "goal_suggestion",
                    "target_url": payload.target_url,
                    "suggested_goal": infer_goal(probe),
                }
            )
        await self._sink.send_json(
            {
                "type": "overlay",
                "overlay": OverlayTelemetry(
                    persona=payload.persona,
                    phase=PhaseId.IDLE,
                    focused_rect=probe.active_rect,
                    a11y_announcement=announcement,
                    a11y_note=focus_note(probe),
                    surgery_pins=lens_notes(payload.persona, probe),
                    flash_areas=probe.flash_areas(),
                ).model_dump(),
            }
        )

    async def quick_scan(self, payload: PreviewRequestPayload) -> None:
        """Run a fast zero-AI deterministic WCAG 2.2 scan (DOM + Tab order + motion + reflow) and emit A2UI cards."""
        if self._run_task and not self._run_task.done():
            await self._sink.send_json(
                {"type": "error", "code": "run_active", "message": "Stop the active AI audit before running Quick Scan."}
            )
            return
        try:
            resolved_url = await asyncio.to_thread(validate_and_resolve_url, payload.target_url)
        except ValueError as exc:
            await self._sink.send_json({"type": "error", "code": "invalid_url", "message": str(exc)})
            return

        t0 = time.perf_counter()
        self._touch_activity()
        if payload.auth is not None:
            await self.set_auth(payload.auth)
        try:
            browser = await self._ensure_browser(device=payload.device, target_url=payload.target_url)
            current_url = getattr(browser, "_current_url", "")
            if current_url != resolved_url:
                self._count_page(payload.target_url)
                await browser.navigate(payload.target_url)
            probe = self._safe_redact_probe(await browser.probe_dom())
            if probe.is_bot_challenge:
                await self._sink.send_json(
                    {
                        "type": "error",
                        "code": "bot_challenge",
                        "message": probe.bot_challenge_reason or "Target page presents an anti-bot or CAPTCHA challenge.",
                    }
                )
                return

            try:
                probe.keyboard_audit = await browser.audit_keyboard_navigation(max_tabs=40)
            except Exception:
                pass

            existing_keys = {(i.selector, i.kind) for i in probe.issues}
            if hasattr(browser, "audit_reduced_motion"):
                try:
                    for idx, off in enumerate((await browser.audit_reduced_motion())[:6]):
                        sel = str(off.get("selector", "body"))
                        if (sel, "uncontrolled_motion") not in existing_keys:
                            existing_keys.add((sel, "uncontrolled_motion"))
                            probe.issues.append(
                                DOMProbeIssue(
                                    wf_id=f"qs-rm-{idx + 1}",
                                    selector=sel,
                                    tag="div",
                                    kind="uncontrolled_motion",
                                    detail=str(off.get("detail", "Ignores prefers-reduced-motion")),
                                )
                            )
                except Exception:
                    pass
            if hasattr(browser, "audit_reflow_overflow"):
                try:
                    for idx, off in enumerate((await browser.audit_reflow_overflow(narrow_width=640))[:6]):
                        sel = str(off.get("selector", "html"))
                        if (sel, "reflow_or_zoom_lock") not in existing_keys:
                            existing_keys.add((sel, "reflow_or_zoom_lock"))
                            probe.issues.append(
                                DOMProbeIssue(
                                    wf_id=f"qs-rf-{idx + 1}",
                                    selector=sel,
                                    tag="html" if sel == "html" else "div",
                                    kind="reflow_or_zoom_lock",
                                    detail=str(off.get("detail", "Horizontal overflow at 200% zoom")),
                                )
                            )
                except Exception:
                    pass

            duration_ms = int((time.perf_counter() - t0) * 1000)
            surface = compile_quick_scan_surface(probe=probe, url=payload.target_url, duration_ms=duration_ms)
            await self._sink.send_surface(surface)
            self._scan_groups = {
                c.props["kind"]: (c.props["number"], [i["selector"] for i in c.props["items"] if i["selector"] not in WHOLE_PAGE])
                for c in surface.components
                if c.component == "FindingGroupCard"
            }
            self._preview_persona = payload.persona
            try:
                await self._show_scan_findings(browser, None)
            except Exception as exc:  # the cards are complete without the boxes
                logger.warning("Quick Scan boxes failed: %s", type(exc).__name__)
            summary_props = surface.components[0].props if surface.components else {}
            await self._sink.send_json(
                {
                    "type": "quick_scan_complete",
                    "target_url": payload.target_url,
                    "duration_ms": duration_ms,
                    "issues_count": summary_props.get("totalIssues", len(probe.issues)),
                    "kinds_count": summary_props.get("kindsCount", 0),
                    "by_level": summary_props.get("byLevel", {"A": 0, "AA": 0, "AAA": 0}),
                    "focus_trap_detected": summary_props.get("focusTrapDetected", False),
                }
            )
            self._touch_activity()
        except LoginRequired as exc:
            await self._sink.send_json({"type": "error", "code": "login_required", "message": str(exc)})
        except ValueError as exc:
            await self._sink.send_json({"type": "error", "code": "scan_failed", "message": str(exc)})
        except Exception as exc:
            logger.warning("Quick Scan failed: %s: %s", type(exc).__name__, self._safe_redact(str(exc)))
            await self._sink.send_json({"type": "error", "code": "scan_failed", "message": describe_load_error(exc)})

    async def _flash_areas(self, browser: BrowserSession) -> list[dict[str, Any]]:
        """Each new overlay replaces the old one, so it must bring the covers of the flashing areas again."""
        return (await browser.probe_dom()).flash_areas()

    async def _show_scan_findings(self, browser: BrowserSession, kind: str | None) -> None:
        """Draw red boxes with the number of the card: all kinds, or one kind."""
        groups = self._scan_groups if kind is None else {k: v for k, v in self._scan_groups.items() if k == kind}
        numbered = [(number, sel) for number, selectors in groups.values() for sel in selectors]
        places = await browser.locate_findings([sel for _, sel in numbered], scroll=kind is not None)
        pins = [
            {"id": f"scan-{n}", "selector": sel, "label": str(number), "rect": place["rect"], "tone": "finding"}
            for n, ((number, sel), place) in enumerate(zip(numbered, places, strict=True))
            if place["state"] == "shown"
        ]
        overlay = OverlayTelemetry(
            persona=self._preview_persona, phase=self._phase, surgery_pins=pins, flash_areas=await self._flash_areas(browser)
        )
        await self._sink.send_json({"type": "overlay", "overlay": overlay.model_dump()})
        states = [place["state"] for place in places]
        await self._sink.send_json(
            {"type": "scan_findings_shown", "kind": kind, "shown": len(pins), "away": states.count("away"), "hidden": states.count("hidden")}
        )

    async def start_run(self, payload: StartRunPayload) -> None:
        await self.stop_run()
        self._cancel_event.clear()
        self._steps = []
        self._patch = None
        self._patch_enabled = False
        self._summary = None
        self._before_wipe_b64 = None
        self._after_wipe_b64 = None
        self._take_control = False
        self._pr_url = None
        self._focus_trail = []
        self._scan_groups = {}
        self._max_progress_pct = 0
        self._payload = payload
        private = bool((self._vault and self._vault.has_any()) or (payload.auth and SecretVault(payload.auth).has_any()))
        self._audit_log = AuditLog(private=private, redact=self._safe_redact)
        self._audit_has_pictures, self._audit_status, self._audit_id = not private, "running", None

        self._run_task = asyncio.create_task(self._run_with_limit(payload))

    async def stop_run(self) -> None:
        self._cancel_event.set()
        if self._run_task and not self._run_task.done():
            self._run_task.cancel()
            try:
                await self._run_task
            except (asyncio.CancelledError, Exception):
                pass
        self._run_task = None
        for t in list(self._bg_tasks):
            t.cancel()
        self._bg_tasks.clear()

    async def _ensure_browser(self, *, device: DeviceProfile | None = None, target_url: str = "") -> BrowserSession:
        self._touch_activity()
        desired_device: DeviceProfile = device or self._device
        target_origin = ""
        if target_url:
            try:
                target_origin = origin_string(await asyncio.to_thread(validate_and_resolve_url, target_url))
            except Exception:
                target_origin = ""
        vault = self._vault if (self._vault is not None and self._vault.has_any()) else None
        desired_key = (desired_device, vault.fingerprint(target_origin) if vault else "")

        if self._browser is not None and desired_key != self._active_session_key:
            await self._browser.close()
            self._browser = None

        if self._browser is None:
            if self._visit:
                self._visit.take_browser()
            if not self._semaphore_acquired:
                if self._semaphore.locked():
                    await self._sink.send_json(
                        {
                            "type": "phase_changed",
                            "phase": self._phase.value,
                            "message": "All live browsers are in use. Yours starts when one is free.",
                            "waiting": True,
                        }
                    )
                try:
                    await asyncio.wait_for(self._semaphore.acquire(), BROWSER_WAIT_S)
                except TimeoutError as exc:
                    self._return_place()
                    raise PageLoadError("All live browsers are still in use. Try again in a few minutes.") from exc
                except BaseException:
                    self._return_place()
                    raise
                self._semaphore_acquired = True
            self._browser_since = time.monotonic()
            try:
                browser = await self._driver.new_session(
                    device=desired_device,
                    auth_vault=vault,
                    target_origin=target_origin,
                )
                try:
                    await browser.start_stream(self._stream_picture)
                except BaseException:
                    await browser.close()
                    raise
                self._browser = browser
                self._active_session_key = desired_key
            except BaseException:
                self._return_place()
                raise
            self._start_idle_reaper()
        return self._browser

    async def _run_with_limit(self, payload: StartRunPayload) -> None:
        try:
            await self._run_limited(payload)
        finally:
            await self._end_history()

    async def _run_limited(self, payload: StartRunPayload) -> None:
        """A visitor must always get a result or a message, also when a part of the run never returns."""
        if self._charge_run and self._engine.is_configured:
            try:
                # Only look: _pay_for_run() counts when the page is open
                if not has_access(self._user):
                    if not _is_demo(payload.target_url) or not self._visit:
                        raise LoginRequired
                    self._visit.check_guest_audit()
                await self._charge_run(self._user, count=False)
            except (LoginRequired, PaidLimitReached) as limit:
                await self._send_limit(limit)
                return
        try:
            await asyncio.wait_for(self._run_pipeline(payload), RUN_LIMIT_S)
        except TimeoutError:
            logger.error("Audit stopped after %.0f s", RUN_LIMIT_S)
            message = "The audit took too long on this page, so it stopped. Try again, or run Quick Scan, which needs no AI."
            await self._sink.send_json({"type": "error", "code": "run_failed", "message": message})

    async def _send_limit(self, limit: LoginRequired | PaidLimitReached) -> None:
        code = limit.code if isinstance(limit, PaidLimitReached) else "login_required"
        await self._sink.send_json({"type": "error", "code": code, "message": str(limit)})

    async def _pay_for_run(self) -> None:
        """Count the audit directly before the first Gemini call. An audit that does not start costs nothing."""
        if not self._charge_run:
            return
        guest = self._visit if not has_access(self._user) else None
        if guest:
            guest.guest_audit()
        try:
            await self._charge_run(self._user)
        except BaseException:
            if guest:
                guest.give_back_guest_audit()
            raise

    async def _run_pipeline(self, payload: StartRunPayload) -> None:
        t_start = time.perf_counter()
        try:
            if not self._engine.is_configured:
                await self._sink.send_json(
                    {
                        "type": "error",
                        "code": "missing_api_key",
                        "message": "GEMINI_API_KEY is not set on the server. Add your Gemini API key in .env and restart to run live AI audits.",
                    }
                )
                return

            preset = get_preset_by_url(payload.target_url)
            self._device = payload.device
            if payload.auth is not None:
                await self.set_auth(payload.auth)
            await self._sink.send_json(
                {
                    "type": "run_started",
                    "session_id": self.session_id,
                    "target_url": payload.target_url,
                    "goal": payload.goal,
                    "persona": payload.persona.value,
                    "device": payload.device,
                    "demo_id": preset.id if preset else None,
                }
            )

            self._count_page(payload.target_url)
            browser = await self._ensure_browser(device=payload.device, target_url=payload.target_url)
            await self._set_phase(PhaseId.EXPERIENCE, "Opening the page in a clean browser…")
            await self._emit_progress(stage="experience", substep="Loading target page…", percent=5, started_at=t_start)
            await browser.navigate(payload.target_url)
            await self._push_inspector()

            # Check for bot/CAPTCHA gate before starting
            initial_probe = self._safe_redact_probe(await browser.probe_dom())
            if initial_probe.is_bot_challenge:
                await self._sink.send_json(
                    {
                        "type": "error",
                        "code": "bot_challenge",
                        "message": (
                            f"{initial_probe.bot_challenge_reason} "
                            "Wayfinder never bypasses anti-bot gates—try one of our instant demo apps or another public URL."
                        ),
                    }
                )
                await self._set_phase(PhaseId.IDLE, "Stopped at anti-bot gate.")
                return

            if preset is None and payload.goal.strip() in {p.default_goal for p in DEMO_PRESETS}:
                # The task of a demo page has no meaning on another page, and its failure is not a barrier
                payload.goal = infer_goal(initial_probe)
                await self._sink.send_json({"type": "goal_changed", "goal": payload.goal})
            await self._pay_for_run()
            await self._begin_history()
            await add_keyboard_trap(browser, initial_probe)
            before_total = len(initial_probe.issues)
            before_axe = after_axe = await self._count_axe(browser)
            await self._emit_progress(
                stage="experience",
                substep=f"The scan found {before_total} findings",
                percent=12,
                started_at=t_start,
                before_issues=before_total,
            )

            # --- PHASE 1: EXPERIENCE (BEFORE PATCH) ---
            before_status, before_steps, last_probe, before_goal_conf = await self._execute_agent_pass(
                browser=browser,
                payload=payload,
                phase_tag="before",
                max_steps=max(payload.max_steps + 5, 11),
                started_at=t_start,
                before_issues=before_total,
            )

            if self._cancel_event.is_set():
                return

            await self._sink.send_json(
                {"type": "pass_result", "phase": "before", "status": before_status, "steps": before_steps, "reason": self._stop_notes.get("before", "")}
            )

            # --- PHASE 2: LIVE SURGERY AUTO-HEAL ---
            after_status: str = "skipped"
            after_steps: int = 0
            after_goal_conf: float = before_goal_conf

            if payload.auto_heal and (before_status != "completed" or len(last_probe.issues) > 0):
                await self._set_phase(
                    PhaseId.HEAL,
                    f"Diagnosing {len(last_probe.issues)} finding{'s' if len(last_probe.issues) != 1 else ''} and testing the Tab key…",
                )
                await self._emit_progress(
                    stage="heal",
                    substep="Testing the page with the Tab key…",
                    percent=42,
                    started_at=t_start,
                    before_issues=before_total,
                )
                await self._audit_for_persona(browser, payload.persona, last_probe)
                failing_jpeg = await browser.capture_jpeg(quality=70)
                self._before_wipe_b64 = base64.b64encode(failing_jpeg).decode("ascii")

                await self._emit_progress(
                    stage="heal",
                    substep="Gemini Helium writes the repair…",
                    percent=52,
                    started_at=t_start,
                    before_issues=before_total,
                )
                patch = await self._show_findings_during(
                    self._engine.synthesize_patch(
                        persona=payload.persona,
                        goal=payload.goal,
                        probe=last_probe,
                        steps=self._steps,
                        failing_jpeg=failing_jpeg,
                        on_activity=self._emit_activity,
                    ),
                    last_probe,
                    persona=payload.persona,
                    started_at=t_start,
                    before_issues=before_total,
                )

                await self._set_phase(
                    PhaseId.HEAL,
                    "Checking the patch and adding it to the live page…",
                )
                await self._emit_progress(
                    stage="heal",
                    substep="Checking the patch and adding it to the live page…",
                    percent=66,
                    started_at=t_start,
                    before_issues=before_total,
                )
                # Live Surgery injection directly on the stuck page + 50ms self-check (1 fast retry on JS error)
                ok, notes, _ = await browser.inject_patch(patch.css_patch, patch.js_patch)
                if not ok:
                    await self._set_phase(PhaseId.HEAL, "Self-check caught a JS issue — regenerating clean patch…")
                    patch = await self._engine.synthesize_patch(
                        persona=payload.persona,
                        goal=payload.goal,
                        probe=last_probe,
                        steps=self._steps,
                        failing_jpeg=failing_jpeg,
                        retry_error=notes,
                        expert=True,
                        on_activity=self._emit_activity,
                    )
                    ok, notes, _ = await browser.inject_patch(patch.css_patch, patch.js_patch)

                patch.self_check_passed = ok
                patch.self_check_notes = notes
                self._patch = patch
                self._patch_enabled = True

                await self._set_phase(PhaseId.HEAL, "Saving the page before and after the repair…")
                await self._emit_progress(
                    stage="heal",
                    substep="Saving the page before and after the repair…",
                    percent=72,
                    started_at=t_start,
                    before_issues=before_total,
                )

                # Capture Live Surgery pin rects + After Wipe frame right on the healed page!
                selectors = [b.selector for b in patch.barriers if b.selector]
                rect_matches = await browser.get_rects_for_selectors(selectors)
                rect_by_sel = {m["selector"]: m["rect"] for m in rect_matches}
                surgery_pins = []
                for b in patch.barriers:
                    if b.selector in rect_by_sel:
                        surgery_pins.append(
                            {
                                "id": b.id,
                                "selector": b.selector,
                                "label": b.fix_label,
                                "wcag": b.wcag_criterion,
                                "rect": rect_by_sel[b.selector],
                            }
                        )

                after_jpeg = await browser.capture_jpeg(quality=70)
                self._after_wipe_b64 = base64.b64encode(after_jpeg).decode("ascii")

                await self._sink.send_json(
                    {
                        "type": "patch_applied_live",
                        "patch": patch.model_dump(),
                        "surgery_pins": surgery_pins,
                        "before_wipe_b64": self._before_wipe_b64,
                        "after_wipe_b64": self._after_wipe_b64,
                    }
                )
                await self._sink.send_json(
                    {
                        "type": "overlay",
                        "overlay": OverlayTelemetry(
                            persona=payload.persona,
                            phase=PhaseId.HEAL,
                            surgery_pins=surgery_pins,
                        ).model_dump(),
                    }
                )
                await self._push_inspector()

                # Time to see what changed: first with the marks, then the repaired page alone
                await asyncio.sleep(MARKS_SHOW_S)
                await self._sink.send_json({"type": "overlay", "overlay": OverlayTelemetry(persona=payload.persona, phase=PhaseId.HEAL).model_dump()})
                await asyncio.sleep(REPAIRED_SHOW_S)

                if self._cancel_event.is_set():
                    return

                # --- PHASE 3: CLOSED-LOOP VERIFICATION ---
                await self._set_phase(PhaseId.VERIFY, "The page is repaired. The same user now tries the task again…")
                self._focus_trail = []
                self._patch_enabled, after_initial_probe = await self._open_repaired(browser, payload, patch)
                if open_findings(after_initial_probe):
                    patch, after_initial_probe = await self._repair_rest(
                        browser, payload, patch, after_initial_probe, started_at=t_start, before_issues=before_total
                    )
                after_axe = await self._count_axe(browser)
                await self._emit_progress(
                    stage="verify",
                    substep=f"Checking the repaired page ({before_total} → {len(after_initial_probe.issues)} findings)…",
                    percent=76,
                    started_at=t_start,
                    before_issues=before_total,
                    after_issues=len(after_initial_probe.issues),
                )

                after_status, after_steps, after_last_probe, after_goal_conf = await self._execute_agent_pass(
                    browser=browser,
                    payload=payload,
                    phase_tag="after",
                    max_steps=max(payload.max_steps + 5, 11),
                    started_at=t_start,
                    before_issues=before_total,
                    after_issues=len(after_initial_probe.issues),
                )

                # --- OPTIONAL TARGETED REPAIR PASS 2 (strictly capped at 1 retry!) ---
                repair_attempts = 0
                if after_status != "completed" and not self._cancel_event.is_set():
                    repair_attempts = 1
                    remaining_by_key = {f"{i.selector}:{i.kind}": i for i in [*after_initial_probe.issues, *after_last_probe.issues]}
                    remaining_summary = "; ".join(
                        f"{i.kind}({i.selector})" for i in list(remaining_by_key.values())[:10]
                    ) or "none"
                    last_after_steps = [s for s in self._steps if s.phase == "after"][-3:]
                    fail_note = " | ".join(f"{s.action_summary}: {s.monologue}" for s in last_after_steps)
                    repair_reason = (
                        f"Verification Pass 1 remained '{after_status}' after Patch 1. "
                        f"Remaining deterministic DOM issues: {remaining_summary}. "
                        f"Recent verification trace: {fail_note}. "
                        "Patch 1 stays active, and the page below already contains it. Return only the additional changes. "
                        "Use new dataset guard names that end in 2 (for example wfBound2), because Patch 1 already set its own."
                    )
                    await self._set_phase(
                        PhaseId.HEAL,
                        f"The user is still blocked. Gemini writes a second repair ({len(remaining_by_key)} findings)…",
                    )
                    await self._emit_progress(
                        stage="heal",
                        substep=f"Gemini 4 Neon writes a second repair ({len(remaining_by_key)} findings)…",
                        percent=84,
                        started_at=t_start,
                        before_issues=before_total,
                        after_issues=len(after_initial_probe.issues),
                        repair_attempt=1,
                    )
                    try:
                        after_last_probe.keyboard_audit = await browser.audit_keyboard_navigation(max_tabs=40)
                    except Exception:
                        pass
                    repair_jpeg = await browser.capture_jpeg(quality=70)
                    patch2 = await self._engine.synthesize_patch(
                        persona=payload.persona,
                        goal=payload.goal,
                        probe=after_last_probe,
                        steps=self._steps,
                        failing_jpeg=repair_jpeg,
                        retry_error=repair_reason,
                        expert=True,
                        on_activity=self._emit_activity,
                    )
                    patch2 = patch.followed_by(patch2)
                    r2_ok, r2_notes, _ = await browser.inject_patch(patch2.css_patch, patch2.js_patch)
                    if r2_ok:
                        patch2.self_check_passed = True
                        patch2.self_check_notes = r2_notes
                        self._patch = patch2
                        self._patch_enabled = True
                        patch = patch2
                        after_jpeg2 = await browser.capture_jpeg(quality=70)
                        self._after_wipe_b64 = base64.b64encode(after_jpeg2).decode("ascii")
                        await self._sink.send_json(
                            {
                                "type": "patch_applied_live",
                                "patch": patch.model_dump(),
                                "surgery_pins": [],
                                "before_wipe_b64": self._before_wipe_b64,
                                "after_wipe_b64": self._after_wipe_b64,
                            }
                        )
                        await self._push_inspector()

                        await self._set_phase(PhaseId.VERIFY, "The same user tries the task again with the second repair…")
                        self._focus_trail = []
                        self._patch_enabled, after_initial_probe = await self._open_repaired(browser, payload, patch)
                        after_axe = await self._count_axe(browser)
                        after_status, r2_steps, _, r2_conf = await self._execute_agent_pass(
                            browser=browser,
                            payload=payload,
                            phase_tag="after",
                            max_steps=max(payload.max_steps + 5, 11),
                            started_at=t_start,
                            before_issues=before_total,
                            after_issues=len(after_initial_probe.issues),
                            repair_attempt=1,
                        )
                        after_steps = r2_steps
                        after_goal_conf = max(after_goal_conf, r2_conf)
                    else:
                        # Keep Patch 1 intact if Patch 2 failed safety/rollback guard
                        await browser.navigate(payload.target_url)
                        p1_ok, _, _ = await browser.inject_patch(patch.css_patch, patch.js_patch)
                        self._patch_enabled = p1_ok
            else:
                after_initial_probe = initial_probe
                repair_attempts = 0

            self._summary = self._summarize_run(
                initial_probe,
                after_initial_probe,
                before_status=before_status,
                after_status=after_status,
                before_steps=before_steps,
                after_steps=after_steps,
                before_axe_count=before_axe,
                after_axe_count=after_axe,
                before_goal_confidence=before_goal_conf,
                after_goal_confidence=after_goal_conf,
                repair_attempts=repair_attempts,
                total_duration_s=time.perf_counter() - t_start,
            )
            await self._finish_run(payload, self._summary, started_at=t_start)

        except asyncio.CancelledError:
            await self._set_phase(PhaseId.IDLE, "Audit stopped.")
            raise
        except (LoginRequired, PaidLimitReached) as limit:
            await self._set_phase(PhaseId.IDLE, "")
            await self._send_limit(limit)
        except Exception as exc:
            self._audit_status = "failed"
            logger.error("Audit failed: %s: %s", type(exc).__name__, self._safe_redact(str(exc)))
            await self._sink.send_json(
                {
                    "type": "error",
                    "code": "run_failed",
                    "message": describe_run_error(exc),
                }
            )
            await self._set_phase(PhaseId.IDLE, "Error occurred.")

    async def _audit_for_persona(self, browser: BrowserSession, persona: PersonaId, probe: DOMProbeFacts) -> None:
        """Add the keyboard path and the findings that only this persona meets. The repair also works without them."""
        try:
            probe.keyboard_audit = await browser.audit_keyboard_navigation(max_tabs=40)
        except Exception:
            pass
        try:
            if persona == PersonaId.VESTIBULAR_MOTION and hasattr(browser, "audit_reduced_motion"):
                found = await browser.audit_reduced_motion()
                prefix, kind, default, detail = "wf-rm", "uncontrolled_motion", "body", "Ignores prefers-reduced-motion"
            elif persona == PersonaId.MAGNIFIER_REFLOW and hasattr(browser, "audit_reflow_overflow"):
                found = await browser.audit_reflow_overflow(narrow_width=640)
                prefix, kind, default, detail = "wf-rf", "reflow_or_zoom_lock", "html", "Horizontal overflow at 200% zoom"
            else:
                return
        except Exception:
            return
        known = {(i.selector, i.kind) for i in probe.issues}
        for number, item in enumerate(found[:8], 1):
            selector = str(item.get("selector", default))
            if (selector, kind) not in known:
                probe.issues.append(
                    DOMProbeIssue(
                        wf_id=f"{prefix}-{number}",
                        selector=selector,
                        tag="html" if selector == "html" else "div",
                        kind=kind,
                        detail=str(item.get("detail", detail)),
                    )
                )

    @staticmethod
    async def _count_axe(browser: BrowserSession) -> int | None:
        """axe-core is a second opinion. An audit never stops because of it."""
        return await browser.count_axe_failures() if hasattr(browser, "count_axe_failures") else None

    def _summarize_run(self, before: DOMProbeFacts, after: DOMProbeFacts, **outcome: Any) -> RunSummary:
        """Compare the findings of the first page with the findings of the repaired page."""
        after_by_kind = dict(Counter(i.kind for i in after.issues))
        fixed = confirmed_fixes(self._patch.barriers if self._patch else [], after_by_kind)
        return RunSummary(
            before_note=self._stop_notes.get("before", ""),
            after_note=self._stop_notes.get("after", ""),
            before_stops=[self._safe_redact(s) for s in before.keyboard_audit.spoken_stops] if before.keyboard_audit else [],
            after_stops=[self._safe_redact(s) for s in after.keyboard_audit.spoken_stops] if after.keyboard_audit else [],
            barriers_fixed=len(fixed),
            wcag_criteria_fixed=sorted({b.wcag_criterion for b in fixed}),
            before_issues_count=len(before.issues),
            after_issues_count=len(after.issues),
            resolved_issues_count=max(0, len(before.issues) - len(after.issues)),
            before_issues_by_kind=dict(Counter(i.kind for i in before.issues)),
            after_issues_by_kind=after_by_kind,
            remaining_findings=[f"{i.kind}: {i.selector}" for i in after.issues[:20]],
            **outcome,
        )

    async def _finish_run(self, payload: StartRunPayload, summary: RunSummary, *, started_at: float) -> None:
        self._audit_status = "complete"
        await self._emit_progress(
            stage="complete",
            substep=f"Complete · {summary.before_issues_count} → {summary.after_issues_count} findings",
            percent=100,
            started_at=started_at,
            before_issues=summary.before_issues_count,
            after_issues=summary.after_issues_count,
            repair_attempt=summary.repair_attempts,
        )
        await self._set_phase(PhaseId.COMPLETE, "Finished. Turn the repair off and on, or use the page yourself.")
        await self._sink.send_json(
            {
                "type": "run_complete",
                "summary": summary.model_dump(),
                "patch": self._patch.model_dump() if self._patch else None,
                "before_wipe_b64": self._before_wipe_b64,
                "after_wipe_b64": self._after_wipe_b64,
            }
        )
        await self._push_inspector()
        await self._persist_run_summary(
            kind="audit",
            persona=payload.persona.value,
            device=payload.device,
            summary=summary,
            pr_url=self._pr_url or "",
        )

    async def _show_findings_during(
        self, repair: Coroutine[Any, Any, PatchProposal], probe: DOMProbeFacts, *, persona: PersonaId, started_at: float, before_issues: int
    ) -> PatchProposal:
        """Gemini needs 20 to 40 s to write the repair. Point at the findings on the live page during this time."""
        task = asyncio.ensure_future(repair)
        try:
            shown = 0
            for issue in cycle(findings_to_show(probe)):
                done, _ = await asyncio.wait({task}, timeout=FINDING_SHOW_S)
                if done:
                    break
                shown += 1
                name = FINDING_NAMES.get(issue.kind, "Barrier")
                pin = {"id": f"finding-{shown}", "selector": issue.selector, "label": name, "rect": issue.rect.model_dump(), "tone": "finding"}
                overlay = OverlayTelemetry(persona=persona, phase=PhaseId.HEAL, surgery_pins=[pin], flash_areas=probe.flash_areas())
                await self._sink.send_json({"type": "overlay", "overlay": overlay.model_dump()})
                await self._emit_progress(
                    stage="heal",
                    substep=f"Gemini Helium writes the repair. Found: {name.lower()}",
                    percent=min(65, 52 + shown),
                    started_at=started_at,
                    before_issues=before_issues,
                )
            return await task
        finally:
            task.cancel()

    async def _repair_rest(
        self, browser: BrowserSession, payload: StartRunPayload, patch: PatchProposal, probe: DOMProbeFacts, *, started_at: float, before_issues: int
    ) -> tuple[PatchProposal, DOMProbeFacts]:
        """Gemini 4 Neon repairs what the first repair left open. Its patch stays only when fewer findings remain."""
        left = open_findings(probe)
        what = f"Gemini 4 Neon repairs {len(left)} open {'finding' if len(left) == 1 else 'findings'}…"
        await self._set_phase(PhaseId.HEAL, what)
        await self._emit_progress(
            stage="heal", substep=what, percent=74, started_at=started_at, before_issues=before_issues, after_issues=len(probe.issues)
        )
        try:
            rest = await self._engine.synthesize_patch(
                persona=payload.persona,
                goal=payload.goal,
                probe=self._safe_redact_probe(probe.model_copy(update={"issues": left})),
                steps=self._steps,
                failing_jpeg=await browser.capture_jpeg(quality=70),
                retry_error=(
                    "The first patch stays active, and the page below already contains it. Only the findings in the list are still open. "
                    "Return only the additional changes. Use new dataset guard names that end in Rest (for example wfBoundRest)."
                ),
                expert=True,
                on_activity=self._emit_activity,
            )
            both = patch.followed_by(rest)
            ok, new_probe = await self._open_repaired(browser, payload, both)
            if ok and len(open_findings(new_probe)) < len(left):
                both.self_check_passed, both.self_check_notes = True, patch.self_check_notes
                self._patch, self._patch_enabled = both, True
                self._after_wipe_b64 = base64.b64encode(await browser.capture_jpeg(quality=70)).decode("ascii")
                await self._sink.send_json(
                    {
                        "type": "patch_applied_live",
                        "patch": both.model_dump(),
                        "surgery_pins": [],
                        "before_wipe_b64": self._before_wipe_b64,
                        "after_wipe_b64": self._after_wipe_b64,
                    }
                )
                await self._push_inspector()
                patch, probe = both, new_probe
            else:
                self._patch_enabled, probe = await self._open_repaired(browser, payload, patch)
        except Exception as exc:
            # The first repair is good enough to continue
            logger.warning("The repair of the open findings failed: %s", type(exc).__name__)
            self._patch_enabled, probe = await self._open_repaired(browser, payload, patch)
        await self._set_phase(PhaseId.VERIFY, "The page is repaired. The same user now tries the task again…")
        return patch, probe

    async def _stream_picture(self, jpeg_b64: str, width: int, height: int) -> None:
        if not self._hold_picture:
            await self._sink.send_frame(jpeg_b64, width, height)

    async def _open_repaired(self, browser: BrowserSession, payload: StartRunPayload, patch: PatchProposal) -> tuple[bool, DOMProbeFacts]:
        """Load the page again and repair it. The visitor sees the repaired page all the time, and never the broken one."""
        self._hold_picture = True
        try:
            overlay = OverlayTelemetry(persona=payload.persona, phase=PhaseId.VERIFY)
            await self._sink.send_json({"type": "overlay", "overlay": overlay.model_dump()})
            await browser.navigate(payload.target_url)
            return await self._apply_and_probe(browser, patch)
        finally:
            self._hold_picture = False
            try:
                picture = base64.b64encode(await browser.capture_jpeg(quality=68)).decode("ascii")
                width, height = getattr(browser, "viewport_width", settings.viewport_width), getattr(browser, "viewport_height", settings.viewport_height)
                await self._sink.send_frame(picture, width, height)
            except Exception:
                pass  # the stream sends the next picture

    async def _apply_and_probe(self, browser: BrowserSession, patch: PatchProposal) -> tuple[bool, DOMProbeFacts]:
        """Apply the patch to the fresh page and measure it. Repair what the patch missed and the probe can solve."""
        ok, _, _ = await browser.inject_patch(patch.css_patch, patch.js_patch)
        probe = await browser.probe_dom()
        await add_keyboard_trap(browser, probe)
        extra_css, extra_js = measured_repairs(probe)
        if ok and (extra_css or extra_js):
            css = f"{patch.css_patch}\n\n{extra_css}" if extra_css else patch.css_patch
            js = f"{patch.js_patch}\n\n{extra_js}" if extra_js else patch.js_patch
            if (await browser.inject_patch(css, js))[0]:
                patch.css_patch, patch.js_patch = css, js
                probe = await browser.probe_dom()
                await add_keyboard_trap(browser, probe)
            else:
                ok, _, _ = await browser.inject_patch(patch.css_patch, patch.js_patch)
        return ok, probe

    async def _execute_agent_pass(
        self,
        *,
        browser: BrowserSession,
        payload: StartRunPayload,
        phase_tag: str,
        max_steps: int,
        started_at: float | None = None,
        before_issues: int | None = None,
        after_issues: int | None = None,
        repair_attempt: int = 0,
    ) -> tuple[str, int, DOMProbeFacts, float]:
        """Run one complete persona pass (Before or After) with parallel Decision 2 + 3.8 Flash TTS."""
        prev_interaction_id: str | None = None
        prev_call: AgentAction | None = None
        action_feedback = ""
        history: list[str] = []
        rules = StopRules()
        self._stop_notes[phase_tag] = ""
        steps_taken = 0
        best_goal_conf = 0.0
        vw = getattr(browser, "viewport_width", settings.viewport_width)
        vh = getattr(browser, "viewport_height", settings.viewport_height)
        secret_names = self._vault.placeholder_names() if self._vault is not None else []
        probe = self._safe_redact_probe(await browser.probe_dom())
        last_cursor: Point | None = None

        for step_num in range(1, max_steps + 1):
            if self._cancel_event.is_set():
                return "blocked", steps_taken, probe, best_goal_conf

            steps_taken = step_num
            if started_at is not None:
                if phase_tag == "before":
                    pct = 12 + int((step_num / max(1, max_steps)) * 26)
                    await self._emit_progress(
                        stage="experience",
                        substep=f"Before step {step_num}/{max_steps}…",
                        percent=min(38, pct),
                        started_at=started_at,
                        before_issues=before_issues,
                    )
                else:
                    base_pct = 86 if repair_attempt > 0 else 76
                    span = 10 if repair_attempt > 0 else 18
                    pct = base_pct + int((step_num / max(1, max_steps)) * span)
                    await self._emit_progress(
                        stage="verify",
                        substep=f"Verify{' (Pass 2)' if repair_attempt > 0 else ''} step {step_num}/{max_steps}…",
                        percent=min(96, pct),
                        started_at=started_at,
                        before_issues=before_issues,
                        after_issues=after_issues,
                        repair_attempt=repair_attempt,
                    )
            visual_jpeg: bytes | None = None
            is_keyboard_only = payload.persona in (PersonaId.SCREEN_READER, PersonaId.SWITCH_ACCESS)
            step_focus = last_cursor
            if not is_keyboard_only:
                raw_jpeg = await browser.capture_jpeg(quality=70)
                visual_jpeg = transform_visual_for_persona(
                    payload.persona,
                    raw_jpeg,
                    focus_point=step_focus,
                    severity=payload.severity,
                    viewport_width=vw,
                    viewport_height=vh,
                    color_mode=payload.color_mode,
                    vision_field=payload.vision_field,
                )

            next_kwargs: dict[str, Any] = dict(
                persona=payload.persona,
                goal=payload.goal,
                step_number=step_num,
                max_steps=max_steps,
                probe=probe,
                visual_jpeg=visual_jpeg,
                previous_interaction_id=prev_interaction_id,
                previous_call=prev_call,
                action_feedback=self._safe_redact(action_feedback),
                history=history,
                device=payload.device,
                secret_names=secret_names,
                vision_field=payload.vision_field,
                on_activity=self._emit_activity,
            )
            flash_areas = probe.flash_areas()
            if payload.persona == PersonaId.PHOTOSENSITIVE_EPILEPSY and flash_areas:
                action = leave_flashing_page(max(f["rate"] for f in flash_areas))
            else:
                action = await self._engine.next_action(**next_kwargs)

            action.monologue = self._safe_redact(action.monologue)
            action.summary = self._safe_redact(action.summary)

            prev_interaction_id = action.interaction_id or prev_interaction_id
            prev_call = action if action.kind == "computer_use" else None

            intended_pos: Point | None = None
            actual_pos: Point | None = None
            undersized_rect = None
            target_slip: str | None = None
            voice_rect: Rect | None = None
            voice_worked = True
            announcement = ""

            # Execute action on live browser
            if action.kind == "keyboard":
                action_feedback = await self._press_keys(browser, action, rules)
            elif action.kind == "voice":
                heard = str(action.arguments.get("say", ""))
                action_feedback, voice_rect, voice_worked = await browser.execute_voice(heard)
                announcement = f"“{self._safe_redact(heard)}” · {self._safe_redact(action_feedback)}"
            elif action.kind == "computer_use":
                exec_args = dict(action.arguments)
                if payload.persona == PersonaId.MAGNIFIER_REFLOW and "x" in exec_args and "y" in exec_args:
                    mx, my = remap_magnifier_normalized_coords(
                        exec_args["x"],
                        exec_args["y"],
                        focus_point=step_focus,
                        severity=payload.severity,
                        viewport_width=vw,
                        viewport_height=vh,
                    )
                    exec_args["x"] = mx
                    exec_args["y"] = my
                action_feedback, intended_pos, actual_pos, undersized_rect, target_slip = (
                    await browser.execute_computer_use(
                        action.name,
                        exec_args,
                        payload.persona,
                        step_seed=step_num * 37 + (0 if phase_tag == "before" else 999),
                        severity=payload.severity,
                    )
                )
                if actual_pos:
                    last_cursor = actual_pos
                elif (
                    payload.persona == PersonaId.MAGNIFIER_REFLOW
                    and action.name.lower().strip() in ("scroll", "scroll_document", "scroll_at")
                ):
                    direction = str(exec_args.get("direction", "down")).lower()
                    base_x = last_cursor.x if last_cursor else vw // 2
                    base_y = last_cursor.y if last_cursor else vh // 2
                    dx = -260 if direction == "left" else (260 if direction == "right" else 0)
                    dy = -180 if direction == "up" else (180 if direction == "down" else 0)
                    last_cursor = Point(
                        x=max(0, min(vw, base_x + dx)),
                        y=max(0, min(vh, base_y + dy)),
                    )
            else:
                action_feedback = action.summary

            action_feedback = self._safe_redact(action_feedback)
            # Re-probe immediately after action (~5ms)
            probe = self._safe_redact_probe(await browser.probe_dom())
            history.append(f"Step {step_num}: {action.summary} -> {action_feedback}")

            if probe.active_rect:
                cx = probe.active_rect.x + probe.active_rect.width / 2
                cy = probe.active_rect.y + probe.active_rect.height / 2
                self._focus_trail.append(Point(x=cx, y=cy))
                self._focus_trail = self._focus_trail[-8:]

            if action.kind == "keyboard" and "tab" in action.name.lower():
                rules.tab_stop(probe.active_selector, probe.active_many_stops)
            rules.try_result(voice_worked and not target_slip)

            if payload.persona in (PersonaId.SCREEN_READER, PersonaId.SWITCH_ACCESS):
                announcement = spoken_focus(probe, on_page=" (no interactive control focused)")

            overlay = OverlayTelemetry(
                persona=payload.persona,
                phase=PhaseId.EXPERIENCE if phase_tag == "before" else PhaseId.VERIFY,
                focused_rect=voice_rect or probe.active_rect,
                a11y_announcement=announcement,
                a11y_note=focus_note(probe),
                focus_trail=list(self._focus_trail),
                cursor_pos=actual_pos,
                intended_pos=intended_pos,
                undersized_rect=undersized_rect,
                flash_areas=probe.flash_areas(),
            )

            step_id = f"{phase_tag}-{step_num}-{uuid.uuid4().hex[:6]}"
            step_record = StepRecord(
                step_id=step_id,
                phase="before" if phase_tag == "before" else "after",
                step_number=step_num,
                action_summary=action.summary,
                monologue=action.monologue,
                overlay=overlay,
                target_slip=target_slip,
            )
            self._steps.append(step_record)

            # Immediately stream caption + overlay + inspector card (0ms wait for TTS!)
            await self._sink.send_json({"type": "overlay", "overlay": overlay.model_dump()})
            await self._sink.send_json(
                {
                    "type": "caption",
                    "step_id": step_id,
                    "phase": phase_tag,
                    "text": action.monologue,
                    "action_summary": action.summary,
                    "target_slip": target_slip,
                }
            )
            await self._push_inspector()

            # Fire Gemini 3.8 Flash TTS non-blocking in background
            if payload.enable_tts and action.monologue:
                self._track_bg(self._emit_tts_async(step_record, payload.persona, action.monologue))

            # Run fast ~143ms Decision 2 evaluation + emit step thumbnail for post-run timeline scrubbing
            post_jpeg = await browser.capture_jpeg(quality=58)
            await self._sink.send_json(
                {
                    "type": "step_frame",
                    "step_id": step_id,
                    "data": base64.b64encode(post_jpeg).decode("ascii"),
                    "overlay": overlay.model_dump(),
                }
            )
            decision = await self._engine.evaluate_step(
                persona=payload.persona,
                goal=payload.goal,
                probe=probe,
                monologue=action.monologue,
                action_summary=action.summary,
                target_slip=target_slip,
                visual_jpeg=post_jpeg,
                on_activity=self._emit_activity,
            )
            step_record.decision = decision
            best_goal_conf = max(best_goal_conf, decision.goal_completed)
            await self._sink.send_json(
                {
                    "type": "step_decision",
                    "step_id": step_id,
                    "decision": decision.model_dump(),
                }
            )
            await self._push_inspector()

            # Early exit checks
            if action.kind == "complete" or decision.goal_completed >= 0.85:
                return "completed", steps_taken, probe, max(best_goal_conf, 0.92 if action.kind == "complete" else best_goal_conf)

            reason = self._safe_redact(action.monologue)[:200] if action.kind == "blocked" else rules.reason()
            if reason is not None:
                self._stop_notes[phase_tag] = reason
                return "blocked", steps_taken, probe, best_goal_conf

        self._stop_notes[phase_tag] = out_of_steps(max_steps)
        return "blocked", steps_taken, probe, best_goal_conf

    async def _press_keys(self, browser: BrowserSession, action: AgentAction, rules: StopRules) -> str:
        """Run a keyboard action. Repeated Tab presses stop on each control, as they do for a real user."""
        presses = int(action.arguments.get("presses", 1))
        if presses <= 1:
            return await browser.execute_keyboard(action.name, str(action.arguments.get("text", "")))
        heard: list[str] = []
        for i in range(presses):
            await browser.execute_keyboard(action.name)
            probe = self._safe_redact_probe(await browser.probe_dom())
            heard.append(f"{probe.active_role} '{probe.active_name or 'no name'}'")
            if i < presses - 1 and "tab" in action.name.lower():  # the caller logs the last stop
                rules.tab_stop(probe.active_selector, probe.active_many_stops)
            if probe.active_tag == "body":
                break
        return f"Pressed {action.name} {len(heard)} times. Controls heard in order: {', '.join(heard)}."

    async def _emit_tts_async(
        self, step_record: StepRecord, persona: PersonaId, text: str
    ) -> None:
        wav_b64 = await self._engine.synthesize_speech(
            persona=persona,
            text=text,
            on_activity=self._emit_activity,
        )
        if self._cancel_event.is_set():
            return
        if not wav_b64:
            await self._sink.send_json({"type": "step_speech", "step_id": step_record.step_id, "text": text})
        else:
            step_record.audio_b64 = wav_b64
            await self._sink.send_json(
                {
                    "type": "step_audio",
                    "step_id": step_record.step_id,
                    "audio_b64": wav_b64,
                }
            )

    async def handle_a2ui_action(self, action: A2UIUserAction) -> None:
        """Handle structured A2UI userAction events sent back from the frontend catalog."""
        name = action.action_name
        ctx = action.context
        self._touch_activity()

        if name == "toggle_patch" and self._browser and self._patch:
            desired = bool(ctx.get("enabled", not self._patch_enabled))
            self._patch_enabled = await self._browser.toggle_patch(desired)
            await self._sink.send_json({"type": "patch_toggled", "enabled": self._patch_enabled})
            # The boxes on the page belong to the other version of the page
            persona = self._payload.persona if self._payload else self._preview_persona
            probe = await self._browser.probe_dom()
            overlay = OverlayTelemetry(persona=persona, phase=self._phase, surgery_pins=lens_notes(persona, probe), flash_areas=probe.flash_areas())
            await self._sink.send_json({"type": "overlay", "overlay": overlay.model_dump()})
            await self._push_inspector()

        elif name == "highlight_selector" and self._browser:
            sel = str(ctx.get("selector", "")).strip()
            label = str(ctx.get("label", sel))
            if sel:
                rects = await self._browser.get_rects_for_selectors([sel])
                pins = [{"id": "hl", "selector": sel, "label": label, "rect": r["rect"]} for r in rects]
                await self._sink.send_json(
                    {
                        "type": "overlay",
                        "overlay": OverlayTelemetry(
                            persona=self._payload.persona if self._payload else PersonaId.SCREEN_READER,
                            phase=self._phase,
                            surgery_pins=pins,
                            flash_areas=await self._flash_areas(self._browser),
                        ).model_dump(),
                    }
                )

        elif name == "show_scan_findings" and self._browser and self._scan_groups:
            kind = ctx.get("kind")
            await self._show_scan_findings(self._browser, str(kind) if kind else None)

        elif name == "set_control_mode":
            self._take_control = bool(ctx.get("enabled", not self._take_control))
            await self._sink.send_json({"type": "control_mode", "enabled": self._take_control})
            await self._push_inspector()

        elif name == "pr_created":
            self._pr_url = str(ctx.get("pr_url", "")) or None
            await self._push_inspector()

    async def handle_browser_input(self, payload: dict[str, Any]) -> None:
        """Forward live keyboard/click events when user interacts in 'Feel It Yourself' or 'Take Control' mode."""
        self._touch_activity()
        if not self._take_control or not self._browser:
            return
        telemetry = await self._browser.forward_user_input(payload)
        probe = await self._browser.probe_dom()

        raw_persona = payload.get("persona")
        try:
            persona = PersonaId(raw_persona) if raw_persona else (self._payload.persona if self._payload else self._preview_persona)
        except ValueError:
            persona = self._preview_persona

        if probe.active_rect:
            cx = probe.active_rect.x + probe.active_rect.width / 2
            cy = probe.active_rect.y + probe.active_rect.height / 2
            self._focus_trail.append(Point(x=cx, y=cy))
            self._focus_trail = self._focus_trail[-8:]

        announcement = spoken_focus(probe, on_page="")

        voice_feedback = telemetry.get("voice_feedback") if telemetry else None
        if telemetry and voice_feedback:
            announcement = self._safe_redact(voice_feedback)
            await self._sink.send_json(
                {"type": "voice_result", "message": announcement, "worked": bool(telemetry.get("voice_worked"))}
            )
        cursor_pos = Point(**telemetry["cursor_pos"]) if telemetry and telemetry.get("cursor_pos") else None
        intended_pos = Point(**telemetry["intended_pos"]) if telemetry and telemetry.get("intended_pos") else None
        undersized = telemetry.get("undersized_rect") if telemetry else None
        slip_msg = telemetry.get("slip_message") if telemetry else None

        await self._sink.send_json(
            {
                "type": "overlay",
                "overlay": OverlayTelemetry(
                    persona=persona,
                    phase=self._phase,
                    focused_rect=(telemetry or {}).get("voice_rect") or probe.active_rect,
                    a11y_announcement=announcement,
                    a11y_note=focus_note(probe),
                    focus_trail=list(self._focus_trail),
                    cursor_pos=cursor_pos,
                    intended_pos=intended_pos,
                    undersized_rect=undersized,
                    surgery_pins=lens_notes(persona, probe) + missed_by(cursor_pos, intended_pos, undersized if slip_msg else None),
                    flash_areas=probe.flash_areas(),
                ).model_dump(),
            }
        )
        if slip_msg:
            await self._sink.send_json({"type": "preview_slip", "message": slip_msg})

    async def close(self) -> None:
        await self.stop_run()
        if self._idle_task and not self._idle_task.done():
            self._idle_task.cancel()
        self._idle_task = None
        await self._release_browser()
        self._auth_config = None
        self._vault = None
        self._user = self._user_uid = None
        self._active_site_id = None
