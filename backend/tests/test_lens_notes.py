"""The Deaf, Motion, and Motor Tremor lenses do not change the picture, so a note on the page shows what the person does not get."""
from app.models import DOMProbeFacts, DOMProbeIssue, PersonaId, Point, Rect
from app.run_helpers import lens_notes, missed_by


def _issue(kind: str, width: float) -> DOMProbeIssue:
    return DOMProbeIssue(wf_id=f"{kind}{width}", selector=f"#{kind}-{width:.0f}", tag="div", kind=kind, detail="d", rect=Rect(x=5, y=5, width=width, height=20))


def test_notes_belong_to_the_lens():
    probe = DOMProbeFacts(issues=[_issue("uncaptioned_media", 300), _issue("uncontrolled_motion", 40), _issue("uncontrolled_motion", 0)])
    assert [n["label"] for n in lens_notes(PersonaId.DEAF_HARD_OF_HEARING, probe)] == ["Sound plays here. No captions."]
    assert [n["selector"] for n in lens_notes(PersonaId.VESTIBULAR_MOTION, probe)] == ["#uncontrolled_motion-40"]
    assert lens_notes(PersonaId.SCREEN_READER, probe) == []


def test_at_most_four_notes_and_the_largest_first():
    notes = lens_notes(PersonaId.VESTIBULAR_MOTION, DOMProbeFacts(issues=[_issue("uncontrolled_motion", w) for w in (10, 50, 30, 20, 40)]))
    assert [n["rect"]["width"] for n in notes] == [50, 40, 30, 20]


def test_distance_of_a_missed_click():
    target = {"x": 1, "y": 1, "width": 14, "height": 14}
    assert missed_by(Point(x=13, y=14), Point(x=10, y=10), target)[0]["label"] == "Missed by 5 px"
    assert missed_by(Point(x=13, y=14), Point(x=10, y=10), None) == []
