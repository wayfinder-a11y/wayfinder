"""The cards of Quick Scan: the correct rule, a plain name, and no promise that a repair cannot keep."""
from app.a2ui import compile_quick_scan_surface
from app.models import DOMProbeFacts, DOMProbeIssue


def _cards(*kinds: str) -> dict[str, dict]:
    issues = [DOMProbeIssue(wf_id=k, selector=f"#{k}", tag="div", kind=k, detail="d") for k in kinds]
    surface = compile_quick_scan_surface(probe=DOMProbeFacts(issues=issues), url="https://a.example/", duration_ms=1)
    return {c.props["selector"][1:]: c.props for c in surface.components if "wcagCriterion" in c.props}


def test_rules_for_mouse_menus_and_automatic_motion():
    cards = _cards("hover_only_content", "uncontrolled_motion")
    assert cards["hover_only_content"]["wcagCriterion"] == "2.1.1 Keyboard (Level A)"
    assert cards["uncontrolled_motion"]["wcagCriterion"] == "2.2.2 Pause, Stop, Hide (Level A)"


def test_captions_are_work_for_a_person():
    cards = _cards("uncaptioned_media", "non_semantic_clickable")
    assert cards["uncaptioned_media"]["fixLabel"] == "A person must write the captions"
    assert cards["non_semantic_clickable"]["title"] == "Keyboard cannot use this"
