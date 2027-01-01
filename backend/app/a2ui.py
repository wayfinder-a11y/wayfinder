from __future__ import annotations

from app.models import (
    A2UIComponent,
    A2UISurfaceUpdate,
    PatchProposal,
    PhaseId,
    RunSummary,
    StepRecord,
)


def compile_inspector_surface(
    *,
    phase: PhaseId,
    steps: list[StepRecord],
    patch: PatchProposal | None,
    patch_enabled: bool,
    summary: RunSummary | None,
    before_wipe_b64: str | None = None,
    after_wipe_b64: str | None = None,
    take_control: bool = False,
    pr_url: str | None = None,
) -> A2UISurfaceUpdate:
    """Deterministically compiles current audit state into a strict A2UI declarative component catalog."""
    components: list[A2UIComponent] = []

    if summary is not None:
        components.append(
            A2UIComponent(
                id="verification-proof",
                component="VerificationProofCard",
                props={
                    "beforeStatus": summary.before_status,
                    "afterStatus": summary.after_status,
                    "beforeSteps": summary.before_steps,
                    "afterSteps": summary.after_steps,
                    "barriersFixed": summary.barriers_fixed,
                    "wcagCriteriaFixed": summary.wcag_criteria_fixed,
                    "beforeGoalConfidence": round(summary.before_goal_confidence * 100),
                    "afterGoalConfidence": round(summary.after_goal_confidence * 100),
                    "beforeIssuesCount": summary.before_issues_count,
                    "afterIssuesCount": summary.after_issues_count,
                    "resolvedIssuesCount": summary.resolved_issues_count,
                    "beforeIssuesByKind": summary.before_issues_by_kind,
                    "afterIssuesByKind": summary.after_issues_by_kind,
                    "repairAttempts": summary.repair_attempts,
                    "totalDurationS": round(summary.total_duration_s, 1),
                    "takeControl": take_control,
                    "patchEnabled": patch_enabled,
                },
            )
        )

    if patch is not None:
        components.append(
            A2UIComponent(
                id="patch-control-card",
                component="PatchDiffCard",
                props={
                    "summary": patch.summary,
                    "expectedImpact": patch.expected_impact,
                    "cssPatch": patch.css_patch,
                    "jsPatch": patch.js_patch,
                    "unifiedDiff": patch.unified_diff,
                    "patchEnabled": patch_enabled,
                    "selfCheckPassed": patch.self_check_passed,
                    "selfCheckNotes": patch.self_check_notes,
                    "hasWipeComparison": bool(before_wipe_b64 and after_wipe_b64),
                    "prUrl": pr_url,
                },
            )
        )

        for barrier in patch.barriers:
            components.append(
                A2UIComponent(
                    id=f"barrier-{barrier.id}",
                    component="BarrierDiagnosisCard",
                    props={
                        "barrierId": barrier.id,
                        "title": barrier.title,
                        "wcagCriterion": barrier.wcag_criterion,
                        "severity": barrier.severity,
                        "selector": barrier.selector,
                        "explanation": barrier.explanation,
                        "fixLabel": barrier.fix_label,
                    },
                )
            )

        components.append(
            A2UIComponent(
                id="code-pr-card",
                component="CodePRCard",
                props={
                    "prTitle": patch.pr_title or "fix(a11y): resolve WCAG 2.2 barriers detected by Wayfinder",
                    "barriersCount": len(patch.barriers),
                    "prUrl": pr_url,
                },
            )
        )

    # Newest steps first inside the live feed section (still ordered cleanly by phase)
    for step in reversed(steps):
        components.append(
            A2UIComponent(
                id=f"step-{step.step_id}",
                component="PersonaMonologueCard",
                props={
                    "stepId": step.step_id,
                    "phase": step.phase,
                    "stepNumber": step.step_number,
                    "actionSummary": step.action_summary,
                    "monologue": step.monologue,
                    "targetSlip": step.target_slip,
                    "hasAudio": bool(step.audio_b64),
                    "decision": step.decision.model_dump() if step.decision else None,
                },
            )
        )

    return A2UISurfaceUpdate(surface_id="inspector", components=components)
