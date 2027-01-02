from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
import websockets

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models import (
    AgentAction,
    BarrierItem,
    DecisionMetrics,
    PatchProposal,
    PersonaId,
    PreviewRequestPayload,
    StartRunPayload,
)
from app.orchestrator import WayfinderSessionController
from app.usage_guard import PaidLimitReached
from test_orchestrator import FakeBrowserSession, FakeSink


class _CountingDriver:
    def __init__(self) -> None:
        self.is_ready = True
        self.active = 0
        self.peak = 0
        self.created = 0
        self.closed = 0

    async def new_session(self, **_kw):
        driver = self

        class _TrackedSession(FakeBrowserSession):
            async def close(self) -> None:
                if not self.closed:
                    driver.active -= 1
                    driver.closed += 1
                await super().close()

        self.active += 1
        self.created += 1
        if self.active > self.peak:
            self.peak = self.active
        return _TrackedSession()


class _SlowHealEngine:
    def __init__(self, heal_entered: asyncio.Event, release_heal: asyncio.Event) -> None:
        self.is_configured = True
        self.heal_entered = heal_entered
        self.release_heal = release_heal

    async def next_action(self, **kwargs):
        if kwargs.get("step_number", 1) == 1 and not getattr(self, "_patched", False):
            return AgentAction(kind="blocked", name="blocked", monologue="Stuck on barrier", summary="Blocked")
        return AgentAction(kind="complete", name="complete", monologue="Done", summary="Done")

    async def evaluate_step(self, **kwargs):
        return DecisionMetrics(goal_completed=0.01, barrier_severity=2.5, primary_barrier_type="focus_trap", latency_ms=50)

    async def synthesize_patch(self, **kwargs):
        self.heal_entered.set()
        await self.release_heal.wait()
        return PatchProposal(
            summary="Healed barrier",
            barriers=[BarrierItem(id="b1", title="Trap", wcag_criterion="2.1.2", selector="#m", explanation="Trap", fix_label="Fixed")],
            css_patch="#m { outline: 2px solid blue; }",
            js_patch="",
            expected_impact="Fixed",
        )


@pytest.mark.asyncio
async def test_four_clients_against_three_slots_queues_and_releases_cleanly():
    sem = asyncio.Semaphore(3)
    driver = _CountingDriver()
    never_set = asyncio.Event()
    never_set.set()
    engine = _SlowHealEngine(asyncio.Event(), never_set)

    sinks = [FakeSink() for _ in range(4)]
    ctrls = [
        WayfinderSessionController(session_id=f"c-{i}", sink=sinks[i], driver=driver, engine=engine, semaphore=sem)
        for i in range(4)
    ]
    personas = [
        PersonaId.SCREEN_READER,
        PersonaId.DEAF_HARD_OF_HEARING,
        PersonaId.VESTIBULAR_MOTION,
        PersonaId.MAGNIFIER_REFLOW,
    ]
    demos = ["/demo/checkout", "/demo/media-hub", "/demo/civic-portal", "/demo/saas-billing"]

    # First 3 hold all 3 Chromium slots
    await asyncio.gather(
        *[ctrls[i].preview_url(PreviewRequestPayload(target_url=demos[i], persona=personas[i])) for i in range(3)]
    )
    assert driver.active == 3 and driver.peak == 3

    # 4th client queues until slot 0 closes
    task4 = asyncio.create_task(
        ctrls[3].preview_url(PreviewRequestPayload(target_url=demos[3], persona=personas[3]))
    )
    await asyncio.sleep(0.08)
    queued_msgs = [e.get("message", "") for e in sinks[3].events if e.get("type") == "phase_changed"]
    assert any("All live browsers are in use" in m for m in queued_msgs), sinks[3].events
    assert driver.active == 3 and driver.peak == 3

    await ctrls[0].close()
    await asyncio.wait_for(task4, timeout=3.0)
    assert driver.peak == 3  # Strictly respected max_concurrent_sessions=3!

    for i in range(1, 4):
        await ctrls[i].close()

    assert driver.active == 0 and driver.created == driver.closed == 4
    assert sem._value == 3


@pytest.mark.asyncio
async def test_mid_heal_cancellation_releases_slot_and_allows_queued_client():
    sem = asyncio.Semaphore(1)
    driver = _CountingDriver()
    heal_entered = asyncio.Event()
    release_heal = asyncio.Event()
    engine = _SlowHealEngine(heal_entered, release_heal)

    s1, s2 = FakeSink(), FakeSink()
    c1 = WayfinderSessionController(session_id="mh-1", sink=s1, driver=driver, engine=engine, semaphore=sem)
    c2 = WayfinderSessionController(session_id="mh-2", sink=s2, driver=driver, engine=engine, semaphore=sem)

    await c1.start_run(StartRunPayload(target_url="/demo/checkout", goal="Buy", persona=PersonaId.SCREEN_READER, enable_tts=False))
    await asyncio.wait_for(heal_entered.wait(), timeout=3.0)

    # Client 2 queues behind Client 1 while Client 1 is blocked inside synthesize_patch()
    t2 = asyncio.create_task(c2.preview_url(PreviewRequestPayload(target_url="/demo/media-hub", persona=PersonaId.DEAF_HARD_OF_HEARING)))
    await asyncio.sleep(0.08)
    assert any("All live browsers are in use" in e.get("message", "") for e in s2.events)

    # Cancel Client 1 mid-heal and close session
    await c1.stop_run()
    await c1.close()

    # Client 2 must immediately acquire the freed slot and complete
    await asyncio.wait_for(t2, timeout=3.0)
    assert any(e.get("type") == "preview_ready" for e in s2.events)

    await c2.close()
    assert driver.active == 0 and driver.created == driver.closed == 2
    assert sem._value == 1


@pytest.mark.asyncio
async def test_ensure_browser_releases_slot_if_new_session_fails():
    class _BoomDriver:
        is_ready = True

        async def new_session(self, **_kw):
            raise RuntimeError("Chromium launch OOM")

    sem = asyncio.Semaphore(1)
    ctrl = WayfinderSessionController(
        session_id="boom",
        sink=FakeSink(),
        driver=_BoomDriver(),
        engine=_SlowHealEngine(asyncio.Event(), asyncio.Event()),
        semaphore=sem,
    )
    with pytest.raises(RuntimeError, match="OOM"):
        await ctrl._ensure_browser()
    assert sem._value == 1  # Slot must NOT leak!


@pytest.mark.asyncio
async def test_four_real_websocket_clients_against_live_uvicorn_zero_leaks():
    port = 18096
    base = f"http://127.0.0.1:{port}"
    ws_base = f"ws://127.0.0.1:{port}/ws/session"
    proc = subprocess.Popen(
        [str(ROOT / ".venv/bin/uvicorn"), "app.main:app", "--app-dir", "backend", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        env={**os.environ, "PORT": str(port)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        for _ in range(160):
            if proc.poll() is not None:
                out = proc.stdout.read() if proc.stdout else ""
                raise RuntimeError(f"Uvicorn concurrency server exited early ({proc.returncode}): {out[-1500:]}")
            try:
                if httpx.get(f"{base}/api/health", timeout=1.5).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.25)
        else:
            proc.terminate()
            out = ""
            try:
                out, _ = proc.communicate(timeout=5)
            except Exception:
                pass
            raise RuntimeError(f"Uvicorn concurrency server failed to start within 40s: {out[-1500:]}")

        async def open_and_preview(cid: str, url: str, persona: str):
            ws = await websockets.connect(f"{ws_base}/{cid}", max_size=16 * 1024 * 1024)
            await ws.recv()  # connected
            await ws.send(json.dumps({"type": "preview_url", "payload": {"target_url": url, "persona": persona, "severity": 0.8}}))
            return ws

        ws_list = await asyncio.gather(
            open_and_preview("sc-1", "/demo/checkout", "screen_reader"),
            open_and_preview("sc-2", "/demo/civic-portal", "color_blind"),
            open_and_preview("sc-3", "/demo/media-hub", "deaf_hard_of_hearing"),
        )
        # Wait for first 3 to hold all 3 real Chromium contexts
        for ws in ws_list:
            for _ in range(40):
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=15.0))
                if msg.get("type") == "preview_ready":
                    break

        # Open 4th client and confirm queue message arrives
        ws4 = await open_and_preview("sc-4", "/demo/saas-billing", "switch_access")
        saw_queue = False
        for _ in range(5):
            msg = json.loads(await asyncio.wait_for(ws4.recv(), timeout=8.0))
            if msg.get("type") == "phase_changed" and "All live browsers are in use" in msg.get("message", ""):
                saw_queue = True
                break
        assert saw_queue, "4th real WS client did not receive queue message"

        # Close client 1 -> client 4 acquires slot and completes preview
        await ws_list[0].close()
        got_ready_4 = False
        for _ in range(40):
            msg = json.loads(await asyncio.wait_for(ws4.recv(), timeout=15.0))
            if msg.get("type") == "preview_ready":
                got_ready_4 = True
                break
        assert got_ready_4, "4th real WS client did not finish after slot freed"

        await ws4.close()
        await ws_list[1].close()
        await ws_list[2].close()
        await asyncio.sleep(0.2)

        rh = httpx.get(f"{base}/api/health", timeout=5.0)
        assert rh.status_code == 200 and rh.json()["chromium_ready"] is True
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.mark.asyncio
async def test_an_audit_is_counted_after_the_page_opens_and_before_gemini_works():
    driver, log, full = _CountingDriver(), [], True
    heal_entered, release_heal = asyncio.Event(), asyncio.Event()

    async def charge(_user, count=True):
        log.append((count, driver.active))
        if count and full:
            raise PaidLimitReached("daily_limit", "used up")

    sink = FakeSink()
    ctrl = WayfinderSessionController(
        session_id="pay", sink=sink, driver=driver, engine=_SlowHealEngine(heal_entered, release_heal), semaphore=asyncio.Semaphore(1), charge_run=charge
    )
    audit = StartRunPayload(target_url="/demo/checkout", goal="Buy", persona=PersonaId.SCREEN_READER, enable_tts=False)
    await ctrl.start_run(audit)
    await asyncio.wait_for(ctrl._run_task, timeout=3.0)
    assert log == [(False, 0), (True, 1)] and not heal_entered.is_set()
    assert [e["code"] for e in sink.events if e.get("type") == "error"] == ["daily_limit"]

    full = False
    await ctrl.start_run(audit)
    await asyncio.wait_for(heal_entered.wait(), timeout=3.0)
    assert log[2:] == [(False, 1), (True, 1)]
    await ctrl.close()
