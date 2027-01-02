"""An audit of a person with an account continues without the person, and the history keeps it."""
import asyncio
import gzip
import json
import time

import pytest
from fastapi.testclient import TestClient
from test_concurrency import _CountingDriver, _SlowHealEngine
from test_orchestrator import FakeSink

from app import main
from app.audit_log import LOST_AFTER_MS, AuditLog, shown_status
from app.auth_firebase import FirebaseUser, get_current_user
from app.cabinet_store import MAX_AUDITS, InMemoryCabinetStore
from app.models import AuthConfig, StartRunPayload
from app.orchestrator import WayfinderSessionController
from app.presets import DEMO_PRESETS

ANNA = FirebaseUser(uid="anna", provider="google.com")
PICTURE = "A" * 400


def unpack(packed: bytes) -> dict:
    return json.loads(gzip.decompress(packed))


def controller(store, user: FirebaseUser | None = ANNA):
    entered, release, slots = asyncio.Event(), asyncio.Event(), asyncio.Semaphore(1)
    sink, driver = FakeSink(), _CountingDriver()
    ctrl = WayfinderSessionController(
        session_id="h", sink=sink, driver=driver, engine=_SlowHealEngine(entered, release), semaphore=slots, cabinet_store=store
    )
    ctrl._user, ctrl._user_uid = user, user.uid if user else None
    return ctrl, sink, driver, entered, release, slots


@pytest.mark.asyncio
async def test_the_audit_finishes_and_is_saved_when_the_person_leaves(monkeypatch):
    monkeypatch.setattr("app.orchestrator.MARKS_SHOW_S", 0)
    monkeypatch.setattr("app.orchestrator.REPAIRED_SHOW_S", 0)
    store = InMemoryCabinetStore()
    ctrl, sink, driver, entered, release, slots = controller(store)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Buy"))
    await asyncio.wait_for(entered.wait(), 3)
    assert ctrl.works_for_history
    saved = next(e["id"] for e in sink.events if e["type"] == "audit_saved")
    assert (await store.get_audit("anna", saved))["status"] == "running"

    alone = asyncio.create_task(ctrl.finish_alone())
    await asyncio.sleep(0.05)
    assert driver.active == 1  # the work goes on
    release.set()
    await asyncio.wait_for(alone, 10)

    facts = await store.get_audit("anna", saved)
    assert facts["status"] == "complete" and facts["before_status"] == "blocked" and facts["goal"] == "Buy"
    kinds = [m["type"] for m in unpack(await store.get_audit_messages("anna", saved))["messages"]]
    assert kinds[0] == "run_started" and {"run_complete", "patch_applied_live", "a2ui.surfaceUpdate"} <= set(kinds)
    assert driver.active == 0 and slots._value == 1


@pytest.mark.asyncio
async def test_a_stopped_audit_keeps_its_steps_and_a_visitor_without_an_account_has_no_history():
    store = InMemoryCabinetStore()
    ctrl, *_, entered, _release, _slots = controller(store)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Buy"))
    await asyncio.wait_for(entered.wait(), 3)
    await ctrl.stop_run()
    assert [a["status"] for a in await store.list_audits("anna")] == ["stopped"]
    assert not ctrl.works_for_history
    await ctrl.close()

    ctrl, sink, _driver, entered, _release, _slots = controller(store, None)
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Buy"))
    await asyncio.wait_for(entered.wait(), 3)
    assert not ctrl.works_for_history and not any(e["type"] == "audit_saved" for e in sink.events)
    await ctrl.close()


@pytest.mark.asyncio
async def test_a_page_of_a_visitor_never_gets_the_task_of_a_demo_page():
    store = InMemoryCabinetStore()
    ctrl, sink, _driver, entered, _release, _slots = controller(store)
    demo_goal = next(p.default_goal for p in DEMO_PRESETS if p.id == "civic-portal")
    await ctrl.start_run(StartRunPayload(target_url="https://example.com/", goal=demo_goal))
    await asyncio.wait_for(entered.wait(), 5)
    goal = next(e["goal"] for e in sink.events if e["type"] == "goal_changed")
    assert goal != demo_goal and (await store.list_audits("anna"))[0]["goal"] == goal
    await ctrl.close()


@pytest.mark.asyncio
async def test_login_data_and_its_pictures_do_not_go_into_the_history():
    store = InMemoryCabinetStore()
    ctrl, _sink, _driver, entered, _release, _slots = controller(store)
    auth = AuthConfig(secrets={"PASSWORD": "hunter2-very-secret"})
    await ctrl.start_run(StartRunPayload(target_url="/demo/checkout", goal="Type hunter2-very-secret", auth=auth))
    await asyncio.wait_for(entered.wait(), 3)
    await ctrl.stop_run()
    facts = (await store.list_audits("anna"))[0]
    saved = unpack(await store.get_audit_messages("anna", facts["id"]))
    assert "hunter2" not in json.dumps([facts, saved])
    assert saved["pictures"] == {} and facts["has_pictures"] is False
    await ctrl.close()


def test_the_log_saves_a_picture_one_time_and_drops_the_oldest_steps_first(monkeypatch):
    log = AuditLog()
    log.add({"type": "run_started"})
    log.add({"type": "model_activity"})
    for n in range(4):
        log.add({"type": "step_frame", "step_id": str(n), "data": str(n) * 400})
        log.add({"type": "cdp_frame", "data": PICTURE})
    for kind in ("patch_applied_live", "run_complete"):
        log.add({"type": kind, "before_wipe_b64": "B" * 400, "after_wipe_b64": "C" * 400})
    full = unpack(log.pack())
    assert len(full["pictures"]) == 7 and [m["type"] for m in full["messages"]].count("cdp_frame") == 1
    monkeypatch.setattr("app.audit_log.MAX_PICTURE_CHARS", 2000)
    small = unpack(log.pack())
    assert [m["step_id"] for m in small["messages"] if m["type"] == "step_frame"] == ["2", "3"]
    assert small["messages"][-1]["before_wipe_b64"] in small["pictures"]


def test_only_the_owner_can_read_and_delete_an_audit(monkeypatch):
    store = InMemoryCabinetStore()
    monkeypatch.setattr(main, "cabinet_store", store)
    facts = {"target_url": "https://example.com", "status": "running", "created_at": 1}
    asyncio.run(store.save_audit("anna", "a1", facts, AuditLog().pack()))
    client = TestClient(main.app)
    assert client.get("/api/audits").status_code == 401
    try:
        main.app.dependency_overrides[get_current_user] = lambda: FirebaseUser(uid="boris")
        assert client.get("/api/audits").json() == []
        assert [client.get(f"/api/audits/a1{end}").status_code for end in ("", "/messages")] == [404, 404]
        assert client.delete("/api/audits/a1").status_code == 404
        main.app.dependency_overrides[get_current_user] = lambda: ANNA
        assert client.get("/api/audits/a1").json()["status"] == "running"
        assert client.get("/api/audits/a1/messages").json() == {"messages": [], "pictures": {}}
        assert client.delete("/api/audits/a1").json() == {"deleted": True} and client.get("/api/audits").json() == []
    finally:
        main.app.dependency_overrides.clear()


def test_old_audits_go_away_and_a_silent_audit_is_stopped():
    store = InMemoryCabinetStore()
    for n in range(MAX_AUDITS + 2):
        asyncio.run(store.save_audit("anna", f"a{n}", {"created_at": n}, b"x"))
    left = asyncio.run(store.list_audits("anna"))
    assert len(left) == MAX_AUDITS and left[-1]["id"] == "a2"
    now = time.time() * 1000
    assert shown_status({"status": "running", "updated_at": now}) == "running"
    assert shown_status({"status": "running", "updated_at": now - LOST_AFTER_MS - 1000}) == "stopped"
