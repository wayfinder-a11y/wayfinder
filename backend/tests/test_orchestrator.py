from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models import (
    AgentAction,
    BarrierItem,
    DOMProbeFacts,
    DOMProbeIssue,
    DecisionMetrics,
    KeyboardAuditSummary,
    PatchProposal,
    PersonaId,
    PreviewRequestPayload,
    Rect,
    StartRunPayload,
)
from app.engines.gemini_navigation import describe_action
from app.orchestrator import WayfinderSessionController
from app.stop_rules import StopRules


class FakeSink:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.frames: int = 0
        self.surfaces: int = 0
        self.last_surface: Any = None

    async def send_json(self, payload: dict[str, Any]) -> None:
        self.events.append(payload)

    async def send_frame(self, jpeg_b64: str, width: int, height: int) -> None:
        self.frames += 1

    async def send_surface(self, update: Any) -> None:
        self.surfaces += 1
        self.last_surface = update

    async def send_data_update(self, update: Any) -> None:
        pass


class FakeBrowserSession:
    def __init__(self, *, bot_challenge: bool = False, fail_first_inject: bool = False, slow_delay: float = 0.0) -> None:
        self.bot_challenge = bot_challenge
        self.fail_first_inject = fail_first_inject
        self.inject_calls = 0
        self.slow_delay = slow_delay
        self.patched = False
        self.closed = False

    async def navigate(self, url: str) -> None:
        if self.slow_delay:
            await asyncio.sleep(self.slow_delay)
        self.url = url

    async def start_stream(self, on_frame: Any) -> None:
        pass

    async def stop_stream(self) -> None:
        pass

    async def capture_jpeg(self, quality: int = 72) -> bytes:
        return b"\xff\xd8\xff\xe0fakejpeg"

    async def count_axe_failures(self) -> int | None:
        return 1 if self.patched else 6

    async def probe_dom(self) -> DOMProbeFacts:
        if self.bot_challenge:
            return DOMProbeFacts(
                url="https://example.com",
                title="Just a moment...",
                is_bot_challenge=True,
                bot_challenge_reason="CAPTCHA detected.",
            )
        if not self.patched:
            issues = [
                DOMProbeIssue(wf_id="wf-1", selector="#close", tag="span", kind="unlabeled_control", detail="unlabeled"),
                DOMProbeIssue(wf_id="wf-2", selector="#pay", tag="div", kind="non_semantic_clickable", detail="div btn"),
                DOMProbeIssue(wf_id="wf-3", selector=".hint", tag="p", kind="low_contrast", detail="2.1:1"),
            ]
        else:
            issues = [
                DOMProbeIssue(wf_id="wf-3", selector="#talk", tag="video", kind="uncaptioned_media", detail="needs a person"),
            ]
        return DOMProbeFacts(url="/demo/checkout", title="Aurora Checkout", issues=issues, aria_snapshot="- document")

    async def audit_keyboard_navigation(self, max_tabs: int = 12) -> KeyboardAuditSummary:
        stops = ["Close, button", "Pay, button"] if self.patched else ["No name, no role"]
        return KeyboardAuditSummary(tab_stops_visited=4, focus_trap_detected=not self.patched, spoken_stops=stops)

    async def execute_computer_use(self, name: str, arguments: dict[str, Any], persona: PersonaId, step_seed: int, severity: float = 0.7):
        return "Clicked.", None, None, None, None

    async def execute_keyboard(self, action: str, text: str = "") -> str:
        if self.slow_delay:
            await asyncio.sleep(self.slow_delay)
        return f"Pressed {action}."

    async def forward_user_input(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        return None

    async def inject_patch(self, css_patch: str, js_patch: str) -> tuple[bool, str, list[dict[str, Any]]]:
        self.inject_calls += 1
        if self.fail_first_inject and self.inject_calls == 1:
            return False, "Patch rolled back: body became hidden", []
        self.patched = True
        return True, "OK", []

    async def toggle_patch(self, enabled: bool) -> bool:
        self.patched = enabled
        return enabled

    async def get_rects_for_selectors(self, selectors: list[str]) -> list[dict[str, Any]]:
        return [{"selector": s, "rect": {"x": 10, "y": 10, "width": 80, "height": 36}} for s in selectors]

    async def close(self) -> None:
        self.closed = True


class FakeBrowserDriver:
    def __init__(self, session: FakeBrowserSession) -> None:
        self._session = session
        self.new_calls = 0

    @property
    def is_ready(self) -> bool:
        return True

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def new_session(self, **_kw: Any) -> FakeBrowserSession:
        self.new_calls += 1
        return self._session


class FakeAgentEngine:
    def __init__(self) -> None:
        self.synthesize_calls = 0
        self.retry_errors_seen: list[str | None] = []
        self.phase_call_idx = 0

    @property
    def is_configured(self) -> bool:
        return True

    async def next_action(self, **kwargs: Any) -> AgentAction:
        self.phase_call_idx += 1
        if self.phase_call_idx == 1:
            return AgentAction(kind="blocked", name="blocked", monologue="Stuck on modal.", summary="Blocked")
        return AgentAction(kind="complete", name="complete", monologue="Order placed!", summary="Completed")

    async def evaluate_step(self, **kwargs: Any) -> DecisionMetrics:
        is_done = kwargs.get("action_summary") == "Completed"
        return DecisionMetrics(
            is_focus_trapped=0.0 if is_done else 0.9,
            goal_completed=0.98 if is_done else 0.02,
            barrier_severity=0.0 if is_done else 3.0,
            primary_barrier_type="none" if is_done else "focus_trap",
            latency_ms=120,
        )

    async def synthesize_patch(self, **kwargs: Any) -> PatchProposal:
        self.synthesize_calls += 1
        self.retry_errors_seen.append(kwargs.get("retry_error"))
        return PatchProposal(
            summary="Fixed modal and button",
            expected_impact="Unblocked checkout",
            barriers=[
                BarrierItem(
                    id="b1",
                    title="Unlabeled close",
                    wcag_criterion="4.1.2 Name, Role, Value",
                    selector="#close",
                    explanation="Added label",
                    fix_label="+ aria-label",
                ),
                BarrierItem(
                    id="b2",
                    title="Non-semantic pay div",
                    wcag_criterion="2.1.1 Keyboard",
                    selector="#pay",
                    explanation="Made keyboard operable",
                    fix_label="+ role=button",
                ),
            ],
            css_patch="button:focus-visible { outline: 3px solid blue; }",
            js_patch="",
        )

    async def synthesize_speech(self, **kwargs: Any) -> str | None:
        return None

    async def generate_source_patch(self, **kwargs: Any) -> tuple[str, str, str]:
        return "", "", ""


@pytest.mark.asyncio
async def test_orchestrator_full_loop_computes_deterministic_delta_and_retries_rollback():
    sink = FakeSink()
    browser = FakeBrowserSession(fail_first_inject=True)
    driver = FakeBrowserDriver(browser)
    engine = FakeAgentEngine()
    sem = asyncio.Semaphore(1)

    ctrl = WayfinderSessionController(session_id="t1", sink=sink, driver=driver, engine=engine, semaphore=sem)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Place order", persona=PersonaId.SCREEN_READER, enable_tts=False))
    assert ctrl._run_task is not None
    await ctrl._run_task
    await ctrl.close()

    # Rollback triggered 1 clean retry with retry_error passed to Gemini 4 Neon
    assert engine.synthesize_calls == 2
    assert engine.retry_errors_seen[0] is None
    assert "rolled back" in (engine.retry_errors_seen[1] or "").lower()

    complete_ev = [e for e in sink.events if e.get("type") == "run_complete"]
    assert len(complete_ev) == 1
    summary = complete_ev[0]["summary"]
    assert summary["before_status"] == "blocked"
    assert summary["after_status"] == "completed"
    assert summary["before_issues_count"] == 3
    assert summary["after_issues_count"] == 1
    assert (summary["before_axe_count"], summary["after_axe_count"]) == (6, 1)
    assert summary["resolved_issues_count"] == 2
    assert summary["before_issues_by_kind"] == {"unlabeled_control": 1, "non_semantic_clickable": 1, "low_contrast": 1}
    assert summary["after_issues_by_kind"] == {"uncaptioned_media": 1}
    assert summary["before_stops"] == ["No name, no role"] and summary["after_stops"] == ["Close, button", "Pay, button"]
    assert not sem.locked() and browser.closed is True


@pytest.mark.asyncio
async def test_the_visitor_never_sees_the_broken_page_again_after_the_repair():
    """The page loads again for the second try. Its pictures stay away until the repair is in it."""
    shown: list[bool] = []

    class StreamingPage(FakeBrowserSession):
        async def start_stream(self, on_frame: Any) -> None:
            self.on_frame = on_frame

        async def navigate(self, url: str) -> None:
            again, self.patched = self.patched, False
            await super().navigate(url)
            before = sink.frames
            await self.on_frame("picture", 1280, 800)
            if again:
                shown.append(sink.frames > before)

    sink = FakeSink()
    ctrl = WayfinderSessionController(
        session_id="t2", sink=sink, driver=FakeBrowserDriver(StreamingPage()), engine=FakeAgentEngine(), semaphore=asyncio.Semaphore(1)
    )
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Place order", persona=PersonaId.SCREEN_READER, enable_tts=False))
    await ctrl._run_task
    await ctrl.close()
    assert shown == [False]
    kinds = [e["type"] for e in sink.events]
    assert kinds.index("pass_result") < kinds.index("patch_applied_live") < kinds.index("run_complete")
    assert sink.events[kinds.index("pass_result")]["status"] == "blocked"


@pytest.mark.asyncio
async def test_text_that_the_patch_left_faint_gets_the_measured_color():
    class FaintHint(FakeBrowserSession):
        css = ""

        async def inject_patch(self, css_patch: str, js_patch: str):
            self.css = css_patch
            return await super().inject_patch(css_patch, js_patch)

        async def probe_dom(self) -> DOMProbeFacts:
            facts = await super().probe_dom()
            if self.patched:
                fixed = ".hint { color: #64748b !important; }" in self.css
                facts.issues = [] if fixed else [DOMProbeIssue(wf_id="wf-3", selector=".hint", tag="p", kind="low_contrast", detail="4.1:1")]
            for issue in facts.issues:
                if issue.kind == "low_contrast":
                    issue.readable_color = "#64748b"
            return facts

    sink = FakeSink()
    ctrl = WayfinderSessionController(
        session_id="t9", sink=sink, driver=FakeBrowserDriver(FaintHint()), engine=FakeAgentEngine(), semaphore=asyncio.Semaphore(1)
    )
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Place order", persona=PersonaId.SCREEN_READER, enable_tts=True))
    await ctrl._run_task
    await ctrl.close()
    done = next(e for e in sink.events if e.get("type") == "run_complete")
    spoken = [e["text"] for e in sink.events if e.get("type") == "step_speech"]
    assert StartRunPayload(target_url="/demo/checkout", goal="x").enable_tts is False  # a paid voice must be selected
    assert spoken[:1] == ["Stuck on modal."]  # no Gemini voice, so the browser gets the words
    assert done["summary"]["after_issues_count"] == 0
    assert ".hint { color: #64748b !important; }" in done["patch"]["css_patch"]


@pytest.mark.asyncio
async def test_orchestrator_blocks_bot_challenge_and_rejects_bad_preview_without_slot():
    sink = FakeSink()
    browser = FakeBrowserSession(bot_challenge=True)
    driver = FakeBrowserDriver(browser)
    engine = FakeAgentEngine()
    sem = asyncio.Semaphore(1)

    ctrl = WayfinderSessionController(session_id="t2", sink=sink, driver=driver, engine=engine, semaphore=sem)
    await ctrl.preview_url(PreviewRequestPayload(target_url="http://127.0.0.1:9999/secret", persona=PersonaId.SCREEN_READER))
    assert driver.new_calls == 0
    assert any(e.get("type") == "error" and e.get("code") == "preview_failed" for e in sink.events)

    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Test", persona=PersonaId.SCREEN_READER, enable_tts=False))
    assert ctrl._run_task is not None
    await ctrl._run_task
    assert any(e.get("type") == "error" and e.get("code") == "bot_challenge" for e in sink.events)
    assert engine.synthesize_calls == 0
    await ctrl.close()
    assert not sem.locked()


@pytest.mark.asyncio
async def test_a_run_that_never_returns_ends_with_a_message(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.orchestrator.RUN_LIMIT_S", 0.3)
    sink = FakeSink()
    sem = asyncio.Semaphore(1)
    driver = FakeBrowserDriver(FakeBrowserSession(slow_delay=60))
    ctrl = WayfinderSessionController(session_id="t8", sink=sink, driver=driver, engine=FakeAgentEngine(), semaphore=sem)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="x", persona=PersonaId.SCREEN_READER, enable_tts=False))
    await asyncio.wait_for(ctrl._run_task, 5)
    await ctrl.close()
    assert any(e.get("code") == "run_failed" and "took too long" in e["message"] for e in sink.events)
    assert not sem.locked()


@pytest.mark.asyncio
async def test_orchestrator_cancellation_releases_semaphore():
    sink = FakeSink()
    browser = FakeBrowserSession(slow_delay=0.4)
    driver = FakeBrowserDriver(browser)
    engine = FakeAgentEngine()
    sem = asyncio.Semaphore(1)

    ctrl = WayfinderSessionController(session_id="t3", sink=sink, driver=driver, engine=engine, semaphore=sem)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Test", persona=PersonaId.SCREEN_READER, enable_tts=False))
    await asyncio.sleep(0.05)
    await ctrl.stop_run()
    await ctrl.close()
    assert browser.closed is True
    assert not sem.locked()


class _RepairTestEngine(FakeAgentEngine):
    def __init__(self, *, complete_on_call: int) -> None:
        super().__init__()
        self.complete_on_call = complete_on_call

    async def next_action(self, **kwargs: Any) -> AgentAction:
        self.phase_call_idx += 1
        if self.phase_call_idx == self.complete_on_call:
            return AgentAction(kind="complete", name="complete", monologue="Fixed on retry!", summary="Completed")
        return AgentAction(kind="blocked", name="blocked", monologue=f"Blocked attempt {self.phase_call_idx}.", summary="Blocked")

    async def synthesize_patch(self, **kwargs: Any) -> PatchProposal:
        prop = await super().synthesize_patch(**kwargs)
        prop.css_patch = f"/* patch-{self.synthesize_calls} */ button:focus-visible {{ outline: 3px solid blue; }}"
        return prop


@pytest.mark.asyncio
async def test_orchestrator_phase3_repair_pass2_recovers_once():
    sink = FakeSink()
    browser = FakeBrowserSession()
    driver = FakeBrowserDriver(browser)
    engine = _RepairTestEngine(complete_on_call=3)  # Before=blocked(1), Verify1=blocked(2), Verify2=completed(3)
    sem = asyncio.Semaphore(1)

    ctrl = WayfinderSessionController(session_id="t4", sink=sink, driver=driver, engine=engine, semaphore=sem)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Place order", persona=PersonaId.SCREEN_READER, enable_tts=False))
    assert ctrl._run_task is not None
    await ctrl._run_task
    await ctrl.close()

    assert engine.synthesize_calls == 2
    assert "Verification Pass 1 remained 'blocked'" in (engine.retry_errors_seen[1] or "")
    complete_ev = [e for e in sink.events if e.get("type") == "run_complete"][0]["summary"]
    assert complete_ev["before_status"] == "blocked"
    assert complete_ev["after_status"] == "completed"
    assert complete_ev["repair_attempts"] == 1
    assert not sem.locked()


@pytest.mark.asyncio
@pytest.mark.parametrize(("second_helps", "left"), [(True, 0), (False, 2)])
async def test_the_expert_model_gets_only_the_open_findings(second_helps, left):
    """The first model repairs the page. The expert gets the rest, and its patch stays only when fewer findings remain."""
    rest = [DOMProbeIssue(wf_id=f"wf-{n}", selector=f"#left{n}", tag="a", kind="tiny_target", detail="16px") for n in (1, 2)]

    class _Page(FakeBrowserSession):
        css = ""

        async def inject_patch(self, css_patch: str, js_patch: str):
            self.css = css_patch
            return await super().inject_patch(css_patch, js_patch)

        async def probe_dom(self) -> DOMProbeFacts:
            probe = await super().probe_dom()
            if self.patched:
                probe.issues = [] if second_helps and "patch-2" in self.css else list(rest)
            return probe

    class _Engine(_RepairTestEngine):
        calls: list[tuple[bool, int]] = []

        async def synthesize_patch(self, **kwargs: Any) -> PatchProposal:
            self.calls = [*self.calls, (kwargs.get("expert", False), len(kwargs["probe"].issues))]
            return await super().synthesize_patch(**kwargs)

    sink, browser, engine = FakeSink(), _Page(), _Engine(complete_on_call=2)
    ctrl = WayfinderSessionController(session_id="t7", sink=sink, driver=FakeBrowserDriver(browser), engine=engine, semaphore=asyncio.Semaphore(1))
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Place order", persona=PersonaId.SCREEN_READER, enable_tts=False))
    assert ctrl._run_task is not None
    await ctrl._run_task
    await ctrl.close()

    assert engine.calls == [(False, 3), (True, 2)]
    assert ("patch-2" in browser.css) is second_helps and "patch-1" in browser.css
    summary = [e for e in sink.events if e.get("type") == "run_complete"][0]["summary"]
    assert (summary["after_status"], summary["after_issues_count"], summary["repair_attempts"]) == ("completed", left, 0)


@pytest.mark.asyncio
async def test_orchestrator_repair_pass2_never_loops_infinitely():
    sink = FakeSink()
    browser = FakeBrowserSession()
    driver = FakeBrowserDriver(browser)
    engine = _RepairTestEngine(complete_on_call=999)  # Always blocked
    sem = asyncio.Semaphore(1)

    ctrl = WayfinderSessionController(session_id="t5", sink=sink, driver=driver, engine=engine, semaphore=sem)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Place order", persona=PersonaId.SCREEN_READER, enable_tts=False))
    assert ctrl._run_task is not None
    await ctrl._run_task
    await ctrl.close()

    assert engine.synthesize_calls == 2  # Strictly 1 initial + 1 repair retry
    complete_ev = [e for e in sink.events if e.get("type") == "run_complete"][0]["summary"]
    assert complete_ev["after_status"] == "blocked"
    assert complete_ev["repair_attempts"] == 1


@pytest.mark.asyncio
async def test_orchestrator_repair_pass2_rejected_keeps_patch1():
    class _FailSecondInject(FakeBrowserSession):
        async def inject_patch(self, css_patch: str, js_patch: str):
            self.inject_calls += 1
            if "patch-2" in css_patch:
                return False, "Blocked by patch safety guard: forbidden sink", []
            self.patched = True
            return True, "OK", []

    sink = FakeSink()
    browser = _FailSecondInject()
    driver = FakeBrowserDriver(browser)
    engine = _RepairTestEngine(complete_on_call=999)
    sem = asyncio.Semaphore(1)

    ctrl = WayfinderSessionController(session_id="t6", sink=sink, driver=driver, engine=engine, semaphore=sem)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Place order", persona=PersonaId.SCREEN_READER, enable_tts=False))
    assert ctrl._run_task is not None
    await ctrl._run_task
    await ctrl.close()

    assert engine.synthesize_calls == 2
    assert browser.patched is True  # Patch 1 remained active cleanly!
    assert ctrl._patch is not None and "patch-1" in ctrl._patch.css_patch


@pytest.mark.asyncio
async def test_orchestrator_emits_monotonic_structured_progress_updates():
    sink = FakeSink()
    browser = FakeBrowserSession()
    driver = FakeBrowserDriver(browser)
    engine = _RepairTestEngine(complete_on_call=3)
    sem = asyncio.Semaphore(1)

    ctrl = WayfinderSessionController(session_id="t7", sink=sink, driver=driver, engine=engine, semaphore=sem)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Place order", persona=PersonaId.SCREEN_READER, enable_tts=False))
    assert ctrl._run_task is not None
    await ctrl._run_task
    await ctrl.close()

    updates = [e for e in sink.events if e.get("type") == "progress_update"]
    assert len(updates) >= 7, updates
    percents = [u["percent"] for u in updates]
    assert percents[0] == 5 and percents[-1] == 100, percents
    assert percents == sorted(percents), f"Progress regressed: {percents}"
    assert any(u.get("before_issues") == 3 for u in updates)
    assert any(u.get("after_issues") == 1 for u in updates)
    assert any(u.get("repair_attempt") == 1 for u in updates)
    assert all(u.get("elapsed_ms", -1) >= 0 for u in updates)


@pytest.mark.asyncio
async def test_quick_scan_runs_zero_ai_calls_and_emits_wcag_levels():
    from app.models import KeyboardAuditSummary

    class _ScanBrowser(FakeBrowserSession):
        def __init__(self) -> None:
            super().__init__()
            self._current_url = ""

        async def navigate(self, url: str) -> None:
            self._current_url = url

        async def probe_dom(self) -> DOMProbeFacts:
            return DOMProbeFacts(
                url="https://example.com",
                title="Scan Fixture",
                issues=[
                    DOMProbeIssue(wf_id="1", selector="#img", tag="img", kind="missing_alt", detail="Missing alt"),
                    DOMProbeIssue(wf_id="2", selector="#btn", tag="button", kind="low_contrast", detail="Contrast 2.1:1"),
                ],
            )

        async def audit_keyboard_navigation(self, max_tabs: int = 12) -> KeyboardAuditSummary:
            return KeyboardAuditSummary(tab_stops_visited=4, focus_trap_detected=True, trap_selectors=["#modal-close"])

        async def audit_reduced_motion(self):
            return [{"selector": ".ticker", "detail": "Infinite ticker ignores prefers-reduced-motion"}]

        async def audit_reflow_overflow(self, narrow_width: int = 640):
            return [{"selector": "html", "detail": "Overflow 980px > 640px"}]

        async def close(self) -> None:
            pass

    class _ScanDriver:
        is_ready = True

        async def new_session(self, **_kw):
            return _ScanBrowser()

    class _NoCallEngine:
        is_configured = True

        async def next_action(self, **kwargs):
            raise AssertionError("Quick scan must NOT call Gemini next_action")

        async def evaluate_step(self, **kwargs):
            raise AssertionError("Quick scan must NOT call Gemini evaluate_step")

        async def synthesize_patch(self, **kwargs):
            raise AssertionError("Quick scan must NOT call Gemini synthesize_patch")

    sink = FakeSink()
    ctrl = WayfinderSessionController(
        session_id="test-qs",
        sink=sink,
        driver=_ScanDriver(),
        engine=_NoCallEngine(),
        semaphore=asyncio.Semaphore(2),
    )
    await ctrl.quick_scan(PreviewRequestPayload(target_url="/demo/media-hub", persona=PersonaId.DEAF_HARD_OF_HEARING))
    await ctrl.close()

    complete_events = [m for m in sink.events if m.get("type") == "quick_scan_complete"]
    assert len(complete_events) == 1
    ev = complete_events[0]
    assert ev["issues_count"] == 5  # 2 static + 1 motion + 1 reflow + 1 keyboard trap
    assert ev["by_level"]["A"] == 3  # missing_alt + focus_trap + uncontrolled_motion
    assert ev["by_level"]["AA"] == 2  # low_contrast + reflow_or_zoom_lock
    assert ev["by_level"]["AAA"] == 0
    assert ev["focus_trap_detected"] is True
    assert sink.last_surface is not None and sink.last_surface.components[0].component == "QuickScanSummaryCard"




def test_repair_is_added_to_the_first_patch():
    def patch(n: int, selector: str) -> PatchProposal:
        return PatchProposal(
            summary=f"s{n}",
            expected_impact="",
            barriers=[BarrierItem(id=f"b{n}", title="t", wcag_criterion="4.1.2", selector=selector, explanation="e", fix_label="f")],
            css_patch=f".p{n} {{ color: #111; }}",
            js_patch=f"const el = {n}; // patch {n}",
            pr_title=f"title {n}",
        )

    merged = patch(1, "#a").followed_by(patch(2, "#b"))
    assert ".p1" in merged.css_patch and ".p2" in merged.css_patch
    assert merged.js_patch.count("(() => {") == 2  # separate scopes, so that equal const names do not collide
    assert [b.selector for b in merged.barriers] == ["#a", "#b"]
    assert merged.pr_title == "title 1"
    assert len(patch(1, "#a").followed_by(patch(2, "#a")).barriers) == 1


@pytest.mark.asyncio
async def test_repeated_tab_hears_each_control_and_stops_at_the_end_of_the_page():
    class _Page(FakeBrowserSession):
        names = iter(["Close", "Room 1", ""])

        async def probe_dom(self):
            probe = await super().probe_dom()
            name = next(self.names)
            return probe.model_copy(update={"active_name": name, "active_role": "button", "active_tag": "button" if name else "body", "active_selector": f"#{name}"})

    ctrl = WayfinderSessionController(session_id="t9", sink=FakeSink(), driver=None, engine=None, semaphore=asyncio.Semaphore(1))  # type: ignore[arg-type]
    action = AgentAction(kind="keyboard", name="Tab", arguments={"presses": 6}, monologue="", summary="")
    rules = StopRules()
    heard = await ctrl._press_keys(_Page(), action, rules)  # type: ignore[arg-type]
    assert "3 times" in heard and "'Close'" in heard and "'Room 1'" in heard
    assert rules._tab_stops[:2] == ["#Close", "#Room 1"]


@pytest.mark.asyncio
async def test_findings_show_on_the_page_while_gemini_writes_the_repair(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.orchestrator.FINDING_SHOW_S", 0.02)

    class SlowRepair(FakeAgentEngine):
        async def synthesize_patch(self, **kwargs: Any) -> PatchProposal:
            await asyncio.sleep(0.2)
            return await super().synthesize_patch(**kwargs)

    class WithRects(FakeBrowserSession):
        async def probe_dom(self) -> DOMProbeFacts:
            facts = await super().probe_dom()
            for n, issue in enumerate(facts.issues):
                issue.rect = Rect(x=10, y=40 * n, width=100, height=30)
            return facts

    sink = FakeSink()
    ctrl = WayfinderSessionController(
        session_id="t10", sink=sink, driver=FakeBrowserDriver(WithRects()), engine=SlowRepair(), semaphore=asyncio.Semaphore(1)
    )
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Place order", persona=PersonaId.SCREEN_READER, enable_tts=False))
    await ctrl._run_task
    await ctrl.close()
    pins = [p for e in sink.events if e.get("type") == "overlay" for p in e["overlay"]["surgery_pins"] if p.get("tone") == "finding"]
    assert [p["label"] for p in pins[:3]] == ["No name", "Keyboard cannot use this", "Text is too faint"]
    assert any(e.get("type") == "run_complete" for e in sink.events)


def test_step_names_are_plain():
    assert describe_action("click_at", {"intent": "I click it", "x": 322, "y": 310}) == "Click"
    assert describe_action("type_text_at", {"intent": "I type", "text": "Alex Rivera"}) == 'Type "Alex Rivera"'
    assert describe_action("scroll_document", {"direction": "up"}) == "Scroll up"
    assert describe_action("key_combination", {"keys": ["Control", "A"]}) == "Press Control+A"
    assert describe_action("press_key", {"key": "Enter"}) == "Press Enter"
