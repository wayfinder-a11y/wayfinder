from __future__ import annotations

from typing import Awaitable, Callable, Protocol

from app.models import (
    AgentAction,
    DOMProbeFacts,
    DecisionMetrics,
    PatchProposal,
    PersonaId,
    StepRecord,
)

ModelActivityCallback = Callable[[str, str, int | None], Awaitable[None]]


class AgentEngine(Protocol):
    """Provider-agnostic interface for accessibility exploration, scoring, patching, and voice."""

    @property
    def is_configured(self) -> bool: ...

    async def next_action(
        self,
        *,
        persona: PersonaId,
        goal: str,
        step_number: int,
        max_steps: int,
        probe: DOMProbeFacts,
        visual_jpeg: bytes | None,
        previous_interaction_id: str | None,
        previous_call: AgentAction | None,
        action_feedback: str,
        history: list[str],
        device: str = "desktop",
        secret_names: list[str] | tuple[str, ...] = (),
        on_activity: ModelActivityCallback | None = None,
    ) -> AgentAction: ...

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
    ) -> DecisionMetrics: ...

    async def synthesize_patch(
        self,
        *,
        persona: PersonaId,
        goal: str,
        probe: DOMProbeFacts,
        steps: list[StepRecord],
        failing_jpeg: bytes | None,
        retry_error: str | None = None,
        expert: bool = False,
        on_activity: ModelActivityCallback | None = None,
    ) -> PatchProposal: ...

    async def synthesize_speech(
        self,
        *,
        persona: PersonaId,
        text: str,
        mood: str = "neutral",
        on_activity: ModelActivityCallback | None = None,
    ) -> str | None: ...

    async def generate_source_patch(
        self,
        *,
        file_path: str,
        source_code: str,
        patch: PatchProposal,
        on_activity: ModelActivityCallback | None = None,
    ) -> tuple[str, str, str]: ...
