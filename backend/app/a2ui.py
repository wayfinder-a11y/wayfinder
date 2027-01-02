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


# One card for each kind in Quick Scan: the title for one element, the title for many, and what the rule asks for
FINDING_GROUPS: dict[str, tuple[str, str, str]] = {
    "keyboard_trap": ("The keyboard gets stuck", "The keyboard gets stuck in {n} places", "The Tab key must be able to leave each part of the page."),
    "focus_trap": ("The Tab order jumps", "The Tab order jumps in {n} places", "The Tab key must follow the order of the page."),
    "non_semantic_clickable": ("The keyboard cannot use 1 control", "The keyboard cannot use {n} controls", "Each control must work with the keyboard."),
    "unlabeled_control": ("1 control has no name", "{n} controls have no name", "A screen reader must be able to say what each control is."),
    "label_in_name": ("1 control has a different hidden name", "{n} controls have a different hidden name", "The hidden name must contain the words on the control."),
    "missing_alt": ("1 image has no text", "{n} images have no text", "An image needs a text that says what it shows."),
    "uncaptioned_media": ("1 video or sound has no captions", "{n} videos or sounds have no captions", "Speech needs captions."),
    "missing_lang_or_title": ("The page has no language or no title", "The page has no language and no title", "A screen reader needs both of them."),
    "duplicate_id": ("1 id is used twice", "{n} ids are used twice", "Each id must be used only once."),
    "broken_aria_ref": ("1 reference leads to nothing", "{n} references lead to nothing", "A label or a description must exist on the page."),
    "aria_hidden_focusable": ("1 hidden item gets the focus", "{n} hidden items get the focus", "The Tab key must not stop on an item that a screen reader cannot read."),
    "heading_hierarchy": ("The headings have a gap", "The headings have {n} gaps", "Heading levels must not jump, for example from 1 to 3."),
    "missing_landmark": ("The page has no main region", "{n} page regions are missing", "A main region lets people go past the menu."),
    "color_only_indicator": ("1 element shows its meaning by color only", "{n} elements show their meaning by color only", "Add a word or a sign to the color."),
    "low_contrast": ("1 text is too faint", "{n} texts are too faint", "Contrast of at least 4.5 to 1, or 3 to 1 for large text."),
    "tiny_target": ("1 control is too small", "{n} controls are too small", "At least 24×24 px."),
    "focus_outline_hidden": ("The focus is not visible on 1 control", "The focus is not visible on {n} controls", "People who use a keyboard must see where they are."),
    "reflow_or_zoom_lock": ("The page does not fit when zoomed", "{n} elements do not fit when zoomed", "The page must fit without a sideways scroll."),
    "hover_only_content": ("1 menu opens only with a mouse", "{n} menus open only with a mouse", "The content must open with the keyboard too."),
    "flash_hazard": ("1 area flashes dangerously", "{n} areas flash dangerously", "No more than three flashes in one second."),
    "uncontrolled_motion": ("1 element moves without a stop", "{n} elements move without a stop", "People need a way to pause or stop it."),
}
WHOLE_PAGE = {"html", "body", "document"}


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
    """Compile a scan without AI into one summary card and one card for each kind of problem."""
    severity_rank = {"critical": 0, "serious": 1, "moderate": 2}
    by_level: dict[str, int] = {"A": 0, "AA": 0, "AAA": 0}
    groups: dict[str, list[dict[str, str]]] = {}
    for issue in probe.issues:
        groups.setdefault(issue.kind, []).append({"selector": issue.selector, "text": issue.text, "detail": issue.detail})

    ka = probe.keyboard_audit
    if ka and ka.focus_trap_detected:
        groups.setdefault("keyboard_trap", []).append(
            {
                "selector": ka.trap_selectors[0] if ka.trap_selectors else "document",
                "text": "",
                "detail": f"The Tab key never leaves this part of the page ({ka.tab_stops_visited} presses).",
            }
        )

    cards: list[tuple[int, str, str, dict[str, object]]] = []
    for kind, items in groups.items():
        criterion, level, severity = WCAG_KIND_META.get(kind, ("WCAG 2.2 Review", "AA", "moderate"))
        by_level[level] += len(items)
        # The probe lists at most 8 of a kind. The title has the number of the whole page.
        total = max(len(items), probe.kind_totals.get(kind, 0))
        one, many, rule = FINDING_GROUPS.get(kind, ("1 barrier", "{n} barriers", ""))
        cards.append(
            (
                severity_rank[severity],
                level,
                kind,
                {
                    "kind": kind,
                    "title": one if total == 1 else many.format(n=total),
                    "wcagCriterion": f"{criterion} (Level {level})",
                    "rule": rule,
                    "total": total,
                    "items": items,
                    "onPage": any(i["selector"] not in WHOLE_PAGE for i in items),
                    "repairNote": FIX_LABELS.get(kind, ""),
                },
            )
        )
    cards.sort(key=lambda card: card[:3])

    listed = sum(len(items) for items in groups.values())
    components = [
        A2UIComponent(
            id="quick-scan-summary",
            component="QuickScanSummaryCard",
            props={
                "url": url,
                "title": probe.title or url,
                "totalIssues": listed,
                "notListed": sum(int(str(props["total"])) for *_, props in cards) - listed,
                "kindsCount": len(cards),
                "byLevel": by_level,
                "durationMs": duration_ms,
                "tabStopsVisited": ka.tab_stops_visited if ka else 0,
                "focusTrapDetected": bool(ka and ka.focus_trap_detected),
                "invisibleFocusCount": len(ka.invisible_focus_selectors) if ka else 0,
                "skippedClickablesCount": len(ka.skipped_clickable_selectors) if ka else 0,
            },
        )
    ]
    for number, (*_, props) in enumerate(cards, 1):
        components.append(A2UIComponent(id=f"qs-{props['kind']}", component="FindingGroupCard", props={"number": number, **props}))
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

    # During the audit the newest step is at the top. Then the result shows the story from the start
    for step in steps if summary else reversed(steps):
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
