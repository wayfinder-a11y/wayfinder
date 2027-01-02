"""The side panel tells the audit from the newest step while it runs, and from the first step when it is finished."""
from app.a2ui import compile_inspector_surface
from app.models import PhaseId, RunSummary, StepRecord


def _step_ids(summary: RunSummary | None) -> list[str]:
    steps = [StepRecord(step_id=f"s{n}", phase="before", step_number=n, action_summary="Tab", monologue="m") for n in (1, 2, 3)]
    surface = compile_inspector_surface(phase=PhaseId.COMPLETE, steps=steps, patch=None, patch_enabled=False, summary=summary)
    return [c.props["stepId"] for c in surface.components if c.component == "PersonaMonologueCard"]


def test_order_of_the_steps():
    assert _step_ids(None) == ["s3", "s2", "s1"]
    summary = RunSummary(before_status="blocked", after_status="completed", before_steps=3, after_steps=0, barriers_fixed=0)
    assert _step_ids(summary) == ["s1", "s2", "s3"]
