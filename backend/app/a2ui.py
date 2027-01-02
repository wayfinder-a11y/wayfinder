from __future__ import annotations

import re
from collections.abc import Iterable

from app.models import (
    A2UIComponent,
    A2UISurfaceUpdate,
    BarrierItem,
    DOMProbeFacts,
    PatchProposal,
    PhaseId,
    RunSummary,
    StepRecord,
)

# Deterministic WCAG 2.2 metadata mapping: kind -> (criterion label, conformance level, severity)
WCAG_KIND_META: dict[str, tuple[str, str, str]] = {
    "keyboard_trap": ("2.1.2 No Keyboard Trap", "A", "critical"),
    "focus_trap": ("2.4.3 Focus Order", "A", "serious"),
    "non_semantic_clickable": ("2.1.1 Keyboard", "A", "critical"),
    "unlabeled_control": ("4.1.2 Name, Role, Value", "A", "critical"),
    "label_in_name": ("2.5.3 Label in Name", "A", "serious"),
    "missing_alt": ("1.1.1 Non-text Content", "A", "serious"),
    "uncaptioned_media": ("1.2.2 Captions (Prerecorded)", "A", "critical"),
    "missing_lang_or_title": ("3.1.1 Language / 2.4.2 Title", "A", "serious"),
    "duplicate_id": ("4.1.2 Name, Role, Value", "A", "serious"),
    "broken_aria_ref": ("1.3.1 Info and Relationships", "A", "serious"),
    "aria_hidden_focusable": ("4.1.2 / 2.4.3 Aria-Hidden Focusable", "A", "serious"),
    "heading_hierarchy": ("1.3.1 Info and Relationships", "A", "moderate"),
    "missing_landmark": ("1.3.1 / 2.4.1 Bypass Blocks", "A", "moderate"),
    "color_only_indicator": ("1.4.1 Use of Color", "A", "serious"),
    "low_contrast": ("1.4.3 Contrast (Minimum)", "AA", "serious"),
    "tiny_target": ("2.5.8 Target Size (Minimum)", "AA", "serious"),
    "focus_outline_hidden": ("2.4.7 Focus Visible", "AA", "critical"),
    "reflow_or_zoom_lock": ("1.4.10 Reflow / 1.4.4 Resize", "AA", "serious"),
    "hover_only_content": ("2.1.1 Keyboard", "A", "serious"),
    "flash_hazard": ("2.3.1 Three Flashes or Below Threshold", "A", "critical"),
    "uncontrolled_motion": ("2.2.2 Pause, Stop, Hide", "A", "serious"),
}


# What a repair cannot do alone
FIX_LABELS: dict[str, str] = {
    "uncaptioned_media": "A person must write the captions",
    "missing_alt": "Gemini suggests a text. Check it",
}

# Short plain names for the labels on the live page
FINDING_NAMES: dict[str, str] = {
    "keyboard_trap": "Keyboard gets stuck",
    "focus_trap": "Tab order jumps",
    "non_semantic_clickable": "Keyboard cannot use this",
    "unlabeled_control": "No name",
    "label_in_name": "Hidden name is different",
    "missing_alt": "Image without a text",
    "uncaptioned_media": "No captions",
    "missing_lang_or_title": "No language or title",
    "duplicate_id": "Same id used twice",
    "broken_aria_ref": "Broken reference",
    "aria_hidden_focusable": "Focus on a hidden item",
    "heading_hierarchy": "Gap in the headings",
    "missing_landmark": "No main region",
    "color_only_indicator": "Meaning by color only",
    "low_contrast": "Text is too faint",
    "tiny_target": "Too small to click",
    "focus_outline_hidden": "Focus is not visible",
    "reflow_or_zoom_lock": "Does not fit when zoomed",
    "hover_only_content": "Opens only with a mouse",
    "flash_hazard": "Dangerous flashes",
    "uncontrolled_motion": "Motion without a stop",
}


def confirmed_fixes(barriers: list[BarrierItem], open_kinds: Iterable[str]) -> list[BarrierItem]:
    """Keep only the repairs that the checks support: drop a criterion that still has an open finding."""
    number = re.compile(r"\d+\.\d+\.\d+")
    still_open = {n for kind in open_kinds if kind in WCAG_KIND_META for n in number.findall(WCAG_KIND_META[kind][0])}
    return [b for b in barriers if not still_open.intersection(number.findall(b.wcag_criterion)[:1])]


def compile_quick_scan_surface(
    *,
    probe: DOMProbeFacts,
    url: str,
    duration_ms: int,
) -> A2UISurfaceUpdate:
    """Compile a zero-AI deterministic WCAG 2.2 A/AA/AAA scan into A2UI inspector cards."""
    severity_rank = {"critical": 0, "serious": 1, "moderate": 2}
    by_level: dict[str, int] = {"A": 0, "AA": 0, "AAA": 0}
    enriched: list[tuple[int, str, str, str, dict[str, object]]] = []

    for idx, issue in enumerate(probe.issues):
        criterion, level, sev = WCAG_KIND_META.get(
            issue.kind, ("WCAG 2.2 Review", "AA", "moderate")
        )
        by_level[level] = by_level.get(level, 0) + 1
        enriched.append(
            (
                severity_rank.get(sev, 2),
                level,
                issue.kind,
                issue.selector,
                {
                    "barrierId": f"qs-{idx + 1}",
                    "title": FINDING_NAMES.get(issue.kind, "Barrier"),
                    "wcagCriterion": f"{criterion} (Level {level})",
                    "wcagLevel": level,
                    "severity": sev,
                    "selector": issue.selector,
                    "explanation": issue.detail,
                    "fixLabel": FIX_LABELS.get(issue.kind, "Gemini can repair this"),
                },
            )
        )

    ka = probe.keyboard_audit
    if ka and ka.focus_trap_detected:
        by_level["A"] += 1
        enriched.append(
            (
                0,
                "A",
                "keyboard_trap",
                (ka.trap_selectors[0] if ka.trap_selectors else "document"),
                {
                    "barrierId": "qs-kb-trap",
                    "title": FINDING_NAMES["keyboard_trap"],
                    "wcagCriterion": "2.1.2 No Keyboard Trap (Level A)",
                    "wcagLevel": "A",
                    "severity": "critical",
                    "selector": ", ".join(ka.trap_selectors[:3]) or "document",
                    "explanation": f"The Tab key never leaves this part of the page ({ka.tab_stops_visited} presses).",
                    "fixLabel": "Gemini can repair this",
                },
            )
        )

    enriched.sort(key=lambda item: (item[0], item[1], item[2]))

    components: list[A2UIComponent] = [
        A2UIComponent(
            id="quick-scan-summary",
            component="QuickScanSummaryCard",
            props={
                "url": url,
                "title": probe.title or url,
                "totalIssues": len(enriched),
                "byLevel": by_level,
                "durationMs": duration_ms,
                "tabStopsVisited": ka.tab_stops_visited if ka else 0,
                "focusTrapDetected": bool(ka and ka.focus_trap_detected),
                "invisibleFocusCount": len(ka.invisible_focus_selectors) if ka else 0,
                "skippedClickablesCount": len(ka.skipped_clickable_selectors) if ka else 0,
            },
        )
    ]

    for _, _, _, _, props in enriched[:30]:
        components.append(
            A2UIComponent(
                id=str(props["barrierId"]),
                component="BarrierDiagnosisCard",
                props=props,
            )
        )

    return A2UISurfaceUpdate(surface_id="inspector", components=components)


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
                    "beforeNote": summary.before_note,
                    "afterNote": summary.after_note,
                    "barriersFixed": summary.barriers_fixed,
                    "wcagCriteriaFixed": summary.wcag_criteria_fixed,
                    "beforeGoalConfidence": round(summary.before_goal_confidence * 100),
                    "afterGoalConfidence": round(summary.after_goal_confidence * 100),
                    "beforeIssuesCount": summary.before_issues_count,
                    "afterIssuesCount": summary.after_issues_count,
                    "resolvedIssuesCount": summary.resolved_issues_count,
                    "beforeIssuesByKind": summary.before_issues_by_kind,
                    "afterIssuesByKind": summary.after_issues_by_kind,
                    "beforeAxeCount": summary.before_axe_count,
                    "afterAxeCount": summary.after_axe_count,
                    "remainingFindings": summary.remaining_findings,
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
