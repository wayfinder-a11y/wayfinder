"""The cards of Quick Scan: one card for each kind, the correct rule, and boxes only where an element is visible."""
import asyncio

import pytest

from app.a2ui import FINDING_GROUPS, FINDING_NAMES, WCAG_KIND_META, compile_quick_scan_surface
from app.drivers.playwright_cdp import PlaywrightCDPDriver
from app.models import A2UIUserAction, DOMProbeFacts, DOMProbeIssue, PersonaId
from app.orchestrator import WayfinderSessionController


def _issue(kind: str, n: int = 1) -> DOMProbeIssue:
    return DOMProbeIssue(wf_id=f"{kind}{n}", selector=f"#{kind}{n}", tag="div", kind=kind, detail="d", text=f"Item {n}")


def _surface(issues: list[DOMProbeIssue], **facts):
    return compile_quick_scan_surface(probe=DOMProbeFacts(issues=issues, **facts), url="https://a.example/", duration_ms=1)


def _cards(*kinds: str) -> dict[str, dict]:
    return {c.props["kind"]: c.props for c in _surface([_issue(k) for k in kinds]).components[1:]}


def test_rules_for_mouse_menus_and_automatic_motion():
    cards = _cards("hover_only_content", "uncontrolled_motion")
    assert cards["hover_only_content"]["wcagCriterion"] == "2.1.1 Keyboard (Level A)"
    assert cards["uncontrolled_motion"]["wcagCriterion"] == "2.2.2 Pause, Stop, Hide (Level A)"


def test_captions_are_work_for_a_person():
    cards = _cards("uncaptioned_media", "non_semantic_clickable")
    assert cards["uncaptioned_media"]["repairNote"] == "A person must write the captions"
    assert cards["non_semantic_clickable"]["repairNote"] == ""


def test_one_card_for_each_kind_with_the_number_of_the_whole_page():
    issues = [_issue("tiny_target", n) for n in range(8)] + [_issue("unlabeled_control")]
    summary, first, second = (c.props for c in _surface(issues, kind_totals={"tiny_target": 30, "unlabeled_control": 1}).components)
    assert (summary["totalIssues"], summary["kindsCount"], summary["notListed"]) == (9, 2, 22)
    assert (first["number"], first["title"]) == (1, "1 control has no name")
    assert (second["number"], second["title"], len(second["items"])) == (2, "30 controls are too small", 8)


def test_each_kind_has_a_card_text():
    assert set(FINDING_GROUPS) == set(WCAG_KIND_META) == set(FINDING_NAMES)


def test_a_problem_of_the_whole_page_has_no_box():
    page = DOMProbeIssue(wf_id="p", selector="body", tag="body", kind="missing_landmark", detail="d")
    assert _surface([page]).components[1].props["onPage"] is False


PAGE = """<!doctype html><html lang="en"><title>T</title><body style="margin:0"><main><h1>T</h1>
<button id="a" style="width:12px;height:12px;padding:0">1</button>
<div style="height:3000px"></div><p id="far" style="color:#ccc;background:#fff">Faint text far down</p></main>
<div id="menu" style="display:none"><img id="pic" src="x.png" width="40" height="40"></div>"""


@pytest.mark.asyncio
async def test_boxes_follow_the_card_and_say_what_is_hidden():
    class Sink:
        def __init__(self) -> None:
            self.events: list[dict] = []

        async def send_json(self, data: dict) -> None:
            self.events.append(data)

        async def send_surface(self, surface) -> None:
            pass

        def last(self, kind: str) -> dict:
            return [e for e in self.events if e["type"] == kind][-1]

    driver = PlaywrightCDPDriver()
    await driver.start()
    session = await driver.new_session()
    try:
        await session._page.set_content(PAGE)
        sink = Sink()
        ctrl = WayfinderSessionController(session_id="t", sink=sink, driver=driver, engine=None, semaphore=asyncio.Semaphore(1))  # type: ignore[arg-type]
        ctrl._browser = session
        ctrl._scan_groups = {"tiny_target": (1, ["#a"]), "low_contrast": (2, ["#far"]), "missing_alt": (3, ["#pic"])}

        async def press(kind: str | None) -> tuple[dict, list[str]]:
            await ctrl.handle_a2ui_action(A2UIUserAction(action_name="show_scan_findings", context={"kind": kind}))
            return sink.last("scan_findings_shown"), [p["label"] for p in sink.last("overlay")["overlay"]["surgery_pins"]]

        result, labels = await press(None)
        assert (result["shown"], result["away"], result["hidden"], labels) == (1, 1, 1, ["1"])
        result, labels = await press("low_contrast")  # the page scrolls to it
        assert (result["shown"], labels) == (1, ["2"])
        result, labels = await press("missing_alt")
        assert (result["shown"], result["hidden"], labels) == (0, 1, [])
    finally:
        await session.close()
        await driver.stop()


@pytest.mark.asyncio
async def test_new_overlay_keeps_the_cover_of_a_flashing_area():
    class Page:
        async def probe_dom(self) -> DOMProbeFacts:
            flash = {**_issue("flash_hazard").model_dump(), "flash_rate": 8, "rect": {"x": 1, "y": 1, "width": 90, "height": 90}}
            return DOMProbeFacts(issues=[DOMProbeIssue.model_validate(flash)])

        async def get_rects_for_selectors(self, selectors):
            return [{"selector": s, "rect": {"x": 1, "y": 1, "width": 9, "height": 9}} for s in selectors]

        async def toggle_patch(self, enabled: bool) -> bool:
            return enabled

    class Sink:
        overlays: list[dict] = []

        async def send_json(self, data: dict) -> None:
            if data["type"] == "overlay":
                self.overlays.append(data["overlay"])

        async def send_surface(self, surface) -> None:
            pass

    ctrl = WayfinderSessionController(session_id="t", sink=Sink(), driver=None, engine=None, semaphore=asyncio.Semaphore(1))  # type: ignore[arg-type]
    ctrl._browser = Page()  # type: ignore[assignment]
    ctrl._preview_persona = PersonaId.PHOTOSENSITIVE_EPILEPSY
    ctrl._patch = object()  # type: ignore[assignment]
    ctrl._push_inspector = lambda: asyncio.sleep(0)  # type: ignore[assignment,method-assign]
    await ctrl.handle_a2ui_action(A2UIUserAction(action_name="highlight_selector", context={"selector": "#x"}))
    await ctrl.handle_a2ui_action(A2UIUserAction(action_name="toggle_patch", context={"enabled": False}))
    assert [o["flash_areas"][0]["rate"] for o in Sink.overlays] == [8, 8]
