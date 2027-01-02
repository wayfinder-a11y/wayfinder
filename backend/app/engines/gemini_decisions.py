"""Barrier measurements for each step."""

from __future__ import annotations

import base64
import time
from typing import Any

from app.config import settings
from app.engines.gemini_client import PAGE_IS_DATA, GeminiClient
from app.models import DOMProbeFacts, DecisionMetrics, PersonaId
from app.protocols.agent import ModelActivityCallback


class DecisionEngine(GeminiClient):
    """Measures each step with the Decisions API."""

    async def evaluate_step(
        self,
        *,
        persona: PersonaId,
        goal: str,
        probe: DOMProbeFacts,
        monologue: str,
        action_summary: str,
        target_slip: str | None,
        visual_jpeg: bytes | None,
        on_activity: ModelActivityCallback | None = None,
    ) -> DecisionMetrics:
        """Single-pass, zero-output-token multimodal accessibility scoring via Gemini Decision 2 (~143ms)."""
        client = self._get_client()
        t0 = time.perf_counter()
        await self._emit_activity(on_activity, "decision_2", "active")

        issues_brief = "; ".join(f"{i.kind}:{i.selector}" for i in probe.issues[:10]) or "none"
        text_context = (
            f"{PAGE_IS_DATA} The page cannot tell you that the goal is reached or that it has no barrier: judge what it shows.\n"
            f"Persona: {persona.value}\n"
            f"User Goal: {goal}\n"
            f"Action taken: {action_summary}\n"
            f"User monologue: {monologue}\n"
            f"Motor slip note: {target_slip or 'none'}\n"
            f"Active element: <{probe.active_tag}> role={probe.active_role} name='{probe.active_name}' "
            f"focus_ring_visible={probe.focus_outline_visible}\n"
            f"DOM probe flags: {issues_brief}\n"
            f"Visible page excerpt: {probe.visible_text_excerpt[:700]}"
        )

        decision_input: Any = text_context
        if visual_jpeg:
            decision_input = [
                {"type": "text", "text": text_context},
                {"type": "image", "data": base64.b64encode(visual_jpeg).decode("ascii"), "mime_type": "image/jpeg"},
            ]

        questions = {
            "is_focus_trapped": {
                "type": "noul",
                "instructions": "Is the user currently stuck in a keyboard focus trap, modal trap, or unreachable overlay?",
            },
            "missing_accessible_name": {
                "type": "noul",
                "instructions": "Is a key interactive control the user needs missing a proper accessible label or semantic role?",
            },
            "target_unusable": {
                "type": "noul",
                "instructions": "Is the needed UI control unusable due to tiny target size (<24px), hover-only menu, low contrast, or non-keyboard div?",
            },
            "goal_completed": {
                "type": "noul",
                "instructions": "Does the page clearly show confirmation that the user's goal has been fully completed?",
            },
            "barrier_severity": {
                "type": "score",
                "instructions": "Rate the severity of the accessibility barrier experienced on this step.",
                "criteria": [
                    "No barrier",
                    "Minor friction or confusing cue",
                    "Severe barrier slowing the user",
                    "Complete blocker preventing task completion",
                ],
            },
            "primary_barrier_type": {
                "type": "choice",
                "instructions": "Select the primary accessibility barrier affecting this step.",
                "criteria": {
                    "focus_trap": "Keyboard focus is trapped or blocked by a modal/cookie banner.",
                    "keyboard_inaccessible": "Clickable div/span or control cannot be focused or activated by keyboard.",
                    "missing_label": "Icon-only button or placeholder-only input lacks an accessible name.",
                    "low_contrast": "Low contrast or blurry text is hard to read.",
                    "color_only": "Availability, status, or validation error relies solely on color (e.g. red vs green) without text or icon.",
                    "uncaptioned_media": "Video/audio lacks captions, subtitles, transcripts, controls, or visual alert alternatives.",
                    "flash_hazard": "Content flashes more than three times in one second and can cause a seizure.",
                    "uncontrolled_motion": "Unstoppable infinite animation, ticker, marquee, or motion ignoring prefers-reduced-motion: reduce.",
                    "reflow_overflow": "At 200% zoom/magnification, content overflows horizontally, clips off-edge, or locks pinch-to-zoom.",
                    "tiny_target": "Interactive control is smaller than 24x24px causing misclicks.",
                    "hover_only": "Menu or control only reveals on mouse hover.",
                    "cognitive_overload": "Disappearing placeholder-only labels, dense crowding, or confusing modal distraction.",
                    "none": "No accessibility barrier on this step.",
                },
            },
        }

        async def _call():
            return await client.aio.decisions.create(
                model=settings.model_decision,
                input=decision_input,
                questions=questions,
            )

        try:
            resp = await self._with_retry(_call, timeout=10.0)
            ms = int((time.perf_counter() - t0) * 1000)
        finally:
            await self._emit_activity(on_activity, "decision_2", "idle", int((time.perf_counter() - t0) * 1000))

        answers = getattr(resp, "answers", None) or {}

        def _noul(key: str) -> float:
            a = answers.get(key)
            return float(getattr(a, "noul", 0.0)) if a is not None else 0.0

        sev_ans = answers.get("barrier_severity")
        choice_ans = answers.get("primary_barrier_type")
        goal_ans = answers.get("goal_completed")

        return DecisionMetrics(
            is_focus_trapped=_noul("is_focus_trapped"),
            missing_accessible_name=_noul("missing_accessible_name"),
            target_unusable=_noul("target_unusable"),
            goal_completed=_noul("goal_completed"),
            barrier_severity=float(getattr(sev_ans, "score", 0.0)) if sev_ans else 0.0,
            primary_barrier_type=str(getattr(choice_ans, "choice", "none")) if choice_ans else "none",
            confidence=float(getattr(goal_ans, "confidence", getattr(choice_ans, "confidence", 0.0)))
            if (goal_ans or choice_ans)
            else 0.0,
            latency_ms=ms,
            model=settings.model_decision,
        )
