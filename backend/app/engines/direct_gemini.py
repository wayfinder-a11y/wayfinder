from __future__ import annotations

import asyncio
import base64
import difflib
import hashlib
import io
import json
import logging
import random
import re
import time
import wave
from typing import Any, Callable, Coroutine, TypeVar

from google import genai
from google.genai import types
from pydantic import ValidationError

from app.config import settings
from app.models import (
    AgentAction,
    AssistDescribeRequest,
    AssistDescribeResponse,
    AssistSimplifyRequest,
    AssistSimplifyResponse,
    BarrierItem,
    DOMProbeFacts,
    DecisionMetrics,
    PatchProposal,
    PersonaId,
    StepRecord,
    TabHealRequest,
    TabHealResponse,
)
from app.observer_guard import guard_observers
from app.personas import PERSONA_SPECS
from app.protocols.agent import ModelActivityCallback

logger = logging.getLogger(__name__)

T = TypeVar("T")


def _pcm_to_wav_b64(pcm_bytes: bytes, channels: int = 1, rate: int = 24000, sample_width: int = 2) -> str:
    """Wrap raw 24kHz 16-bit mono PCM bytes from Gemini 3.8 Flash TTS into a browser-playable WAV."""
    if pcm_bytes[:4] == b"RIFF":
        return base64.b64encode(pcm_bytes).decode("ascii")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(rate)
        wf.writeframes(pcm_bytes)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _normalize_unified_diff(diff: str) -> str:
    """Restore line breaks when a model returns a unified diff collapsed onto a single line."""
    s = (diff or "").strip()
    if not s or "\n" in s:
        return diff or ""
    if "+++ " not in s and "@@ " not in s:
        return diff

    out = re.sub(r"\s+(\+\+\+\s+)", r"\n\1", s)
    out = re.sub(r"\s+(@@\s+-\d+(?:,\d+)?\s+\+\d+(?:,\d+)?\s+@@)\s*", r"\n\1\n", out)

    result: list[str] = []
    in_hunk = False
    for line in out.split("\n"):
        if re.match(r"^@@\s+-\d+(?:,\d+)?\s+\+\d+(?:,\d+)?\s+@@", line):
            in_hunk = True
            result.append(line)
        elif line.startswith("--- ") or line.startswith("+++ "):
            in_hunk = False
            result.append(line)
        elif in_hunk:
            result.append(re.sub(r"([};>\"'*/)])\s+(?=[+-](?=[^\s]))", r"\1\n", line))
        else:
            result.append(line)
    return "\n".join(result).strip()


def _extract_json_block(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        lines = raw.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end > start:
            return json.loads(raw[start : end + 1])
        raise


def describe_action(name: str, args: dict[str, Any]) -> str:
    """A short step name for a person, for example: Type "Alex Rivera"."""
    words = name.removesuffix("_at").replace("_", " ").strip()
    if words.startswith(("type", "input")):
        return f'Type "{str(args.get("text", ""))[:60]}"'
    if words.startswith("scroll"):
        return f"Scroll {args.get('direction') or 'down'}"
    if "key" in words:
        keys = args.get("keys") or args.get("key") or ""
        return f"Press {'+'.join(map(str, keys)) if isinstance(keys, list) else keys}".strip()
    return words[:1].upper() + words[1:]


class EmptyAnswer(Exception):
    """A Gemini call ended without an action and without text."""


def measured_motion(probe: DOMProbeFacts) -> str:
    """A screenshot cannot show motion, so tell the user what moves on the live page."""
    moving = [i.selector for i in probe.issues if i.kind == "uncontrolled_motion"]
    if not moving:
        return " The screenshot cannot show motion. Measured on the live page: nothing moves without end."
    return f" The screenshot cannot show motion. Measured on the live page: these parts move without end: {', '.join(moving[:5])}."


def _action_and_text(interaction: Any) -> tuple[Any, str]:
    """Return the first browser action of an interaction, and its words."""
    call_step = None
    text_parts: list[str] = []
    for st in getattr(interaction, "steps", None) or []:
        stype = getattr(st, "type", None)
        if stype == "function_call" and call_step is None:
            call_step = st
        elif stype == "text" and getattr(st, "text", None):
            text_parts.append(str(st.text))
        elif stype == "model_output":
            for c in getattr(st, "content", None) or []:
                if getattr(c, "type", None) == "text" and getattr(c, "text", None):
                    text_parts.append(str(c.text))
    return call_step, (getattr(interaction, "output_text", "") or " ".join(text_parts)).strip()


class DirectGeminiEngine:
    """
    Fast, direct google-genai implementation of AgentEngine using:
    - Interactions API (gemini-helium) for Computer Use + Blindfolded Screen-Reader navigation
    - Decisions API (gemini-decision-2) for ~143ms zero-output-token barrier detection
    - Gemini 4 Neon (gemini-4-neon) for surgical DOM + source-code auto-healing
    - Gemini 3.8 Flash TTS (gemini-3.8-flash-tts) for expressive first-person voice narration
    """

    def __init__(self, api_key: str | None = None) -> None:
        self._api_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
        self._client: genai.Client | None = None
        self._tts_cache: dict[str, str] = {}

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    def _get_client(self) -> genai.Client:
        if not self._api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured. Add it to .env to run live Gemini audits.")
        if self._client is None:
            self._client = genai.Client(api_key=self._api_key, http_options={"api_version": "v1beta"})
        return self._client

    async def _with_retry(self, fn: Callable[[], Coroutine[Any, Any, T]], retries: int = 3, timeout: float = 30.0) -> T:
        """Run one Gemini call with a time limit for each attempt, and retry when the failure is temporary."""
        delay = 0.6
        for attempt in range(retries):
            try:
                return await asyncio.wait_for(fn(), timeout=timeout)
            except Exception as exc:
                msg = str(exc).lower()
                transient = isinstance(exc, (TimeoutError, EmptyAnswer, json.JSONDecodeError, ValidationError)) or any(
                    code in msg for code in ("429", "503", "504", "resource_exhausted", "overloaded", "unavailable")
                )
                if not transient or attempt == retries - 1:
                    raise
                logger.warning("Gemini call failed (%s), attempt %d of %d", type(exc).__name__, attempt + 1, retries)
                await asyncio.sleep(delay + random.uniform(0.05, 0.35))
                delay *= 2.0
        raise RuntimeError("Unreachable retry loop")

    async def _first_answer(self, fn: Callable[[], Coroutine[Any, Any, T]], *, backup_after: float) -> T:
        """Start a second identical call when the first is unusually slow, and use the answer that arrives first."""
        tasks = [asyncio.create_task(fn())]
        try:
            done, _ = await asyncio.wait(tasks, timeout=backup_after)
            if not done:
                logger.warning("Gemini call is slow, starting a backup call")
                tasks.append(asyncio.create_task(fn()))
            pending = set(tasks)
            while True:
                done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
                good = [task for task in done if task.exception() is None]
                if good or not pending:
                    return (good or list(done))[0].result()
        finally:
            for task in tasks:
                task.cancel()

    async def _emit_activity(
        self, cb: ModelActivityCallback | None, model_key: str, state: str, latency_ms: int | None = None
    ) -> None:
        if cb:
            try:
                await cb(model_key, state, latency_ms)
            except Exception:
                pass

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
        vision_field: str = "tunnel",
        on_activity: ModelActivityCallback | None = None,
    ) -> AgentAction:
        if persona in (PersonaId.SCREEN_READER, PersonaId.SWITCH_ACCESS):
            return await self._next_screen_reader_action(
                persona=persona,
                goal=goal,
                step_number=step_number,
                max_steps=max_steps,
                probe=probe,
                previous_interaction_id=previous_interaction_id,
                action_feedback=action_feedback,
                history=history,
                device=device,
                secret_names=secret_names,
                on_activity=on_activity,
            )
        if persona == PersonaId.VOICE_CONTROL:
            return await self._next_voice_action(
                goal=goal,
                step_number=step_number,
                max_steps=max_steps,
                visual_jpeg=visual_jpeg,
                action_feedback=action_feedback,
                history=history,
                secret_names=secret_names,
                on_activity=on_activity,
            )
        return await self._next_visual_computer_use_action(
            persona=persona,
            goal=goal,
            step_number=step_number,
            max_steps=max_steps,
            probe=probe,
            visual_jpeg=visual_jpeg,
            previous_interaction_id=previous_interaction_id,
            previous_call=previous_call,
            action_feedback=action_feedback,
            device=device,
            secret_names=secret_names,
            vision_field=vision_field,
            on_activity=on_activity,
        )

    async def _next_screen_reader_action(
        self,
        *,
        persona: PersonaId = PersonaId.SCREEN_READER,
        goal: str,
        step_number: int,
        max_steps: int,
        probe: DOMProbeFacts,
        previous_interaction_id: str | None,
        action_feedback: str,
        history: list[str],
        device: str = "desktop",
        secret_names: list[str] | tuple[str, ...] = (),
        on_activity: ModelActivityCallback | None,
    ) -> AgentAction:
        client = self._get_client()
        t0 = time.perf_counter()
        await self._emit_activity(on_activity, "helium", "active")

        is_switch = persona == PersonaId.SWITCH_ACCESS
        if is_switch:
            allowed_actions = ["Tab", "Enter", "Space", "type_text", "complete", "blocked"]
            sys_instruction = (
                "You are a motor-impaired single-switch access user scanning forward linearly through interactive controls. "
                "You CANNOT use a mouse, Shift+Tab, Escape, or Arrow keys — only forward Tab, Enter, Space, or typing via on-screen keyboard. "
                "Respond strictly as compact JSON with keys: "
                '{"action": "Tab|Enter|Space|type_text|complete|blocked", '
                '"text": "text to type when action is type_text else empty string", '
                '"presses": number of Tab presses in a row, 1 to 6 (1 for every other action), '
                '"monologue": "1 short vivid first-person sentence (max 22 words) describing scanning forward and what blocks you", '
                '"summary": "3-6 word action label"}. '
                "Rules: "
                "1) If the goal confirmation clearly appears in the accessibility tree, return action='complete'. "
                "2) If a modal/cookie banner loops Tab focus, or a required button/menu/close control is skipped in linear Tab order, return action='blocked'. "
                "3) When the accessibility tree shows that you must pass several controls, count them and set 'presses' so that you stop ON the control you need. "
                "You cannot go back, so never count past it."
            )
        else:
            allowed_actions = [
                "Tab",
                "Shift+Tab",
                "Enter",
                "Space",
                "Escape",
                "ArrowDown",
                "ArrowUp",
                "type_text",
                "complete",
                "blocked",
            ]
            sys_instruction = (
                "You are a blind screen-reader and keyboard-only user navigating a web page. "
                "You CANNOT see visual layout or click with a mouse. You ONLY perceive the Accessibility Tree "
                "(ARIA snapshot) and the currently focused element announced by your screen reader. "
                "You can ONLY use keyboard keys: Tab, Shift+Tab, Enter, Space, Escape, ArrowDown, ArrowUp, or type_text. "
                "Respond strictly as compact JSON with keys: "
                '{"action": "Tab|Shift+Tab|Enter|Space|Escape|ArrowDown|ArrowUp|type_text|complete|blocked", '
                '"text": "text to type when action is type_text else empty string", '
                '"presses": number of Tab presses in a row, 1 to 6 (1 for every other action), '
                '"monologue": "1 short vivid first-person sentence (max 22 words) describing what you hear and try", '
                '"summary": "3-6 word action label"}. '
                "Rules: "
                "1) If the goal confirmation clearly appears in the accessibility tree, return action='complete'. "
                "2) If a popup/modal/cookie banner traps focus, or required controls (like close, menu, toggle, or submit) "
                "are missing from the focusable tree / unresponsive after 2-3 attempts, return action='blocked' and explain why in monologue. "
                "3) Be honest and realistic: never invent mouse clicks. "
                "4) When the accessibility tree shows that you must pass several controls, count them and set 'presses' so that you stop ON the control you need."
            )

        if device == "mobile":
            sys_instruction += (
                " You are testing a 390×844 mobile touch viewport — pay extra attention to <44px tap targets, "
                "horizontal overflow, hover-only menus, and tiny input text."
            )
        if secret_names:
            placeholders = ", ".join(f"{{{{{n}}}}}" for n in secret_names)
            sys_instruction += (
                f" Auth placeholders available for typing into login forms: {placeholders}. "
                "Type the literal placeholder token (never guess real credentials); the browser substitutes it securely."
            )

        focus_desc = (
            f"Currently focused: <{probe.active_tag}> role='{probe.active_role}' "
            f"accessible_name='{probe.active_name or '(UNLABELED)'}' "
            f"focus_ring_visible={probe.focus_outline_visible}"
        )
        prompt = (
            f"Goal: {goal}\n"
            f"Step {step_number} of {max_steps}\n"
            f"Last action result: {action_feedback or 'Page just loaded.'}\n"
            f"{focus_desc}\n"
            f"Recent history: {'; '.join(history[-4:]) or 'None'}\n\n"
            f"Accessibility Tree (ARIA snapshot):\n{probe.aria_snapshot or '(empty accessibility tree)'}"
        )

        screen_reader_schema = {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": allowed_actions,
                },
                "text": {"type": "string"},
                "presses": {"type": "integer", "minimum": 1, "maximum": 6},
                "monologue": {"type": "string"},
                "summary": {"type": "string"},
            },
            "required": ["action", "monologue", "summary"],
        }

        async def _call(use_prev: bool = True):
            kwargs: dict[str, Any] = {
                "model": settings.model_agent,
                "input": prompt,
                "system_instruction": sys_instruction,
                "response_mime_type": "application/json",
                "response_format": screen_reader_schema,
                "generation_config": {"thinking_level": "low", "max_output_tokens": 800},
                "api_version": "v1beta",
            }
            if use_prev and previous_interaction_id:
                kwargs["previous_interaction_id"] = previous_interaction_id
            result = await client.aio.interactions.create(**kwargs)
            _extract_json_block(getattr(result, "output_text", "") or "")  # a cut-off answer raises here and is retried
            return result

        try:
            try:
                interaction = await self._with_retry(lambda: _call(use_prev=True))
            except Exception as exc:
                low = str(exc).lower()
                if previous_interaction_id and ("previous_interaction_id" in low or "incomplete or in-progress" in low):
                    interaction = await self._with_retry(lambda: _call(use_prev=False))
                else:
                    raise
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            await self._emit_activity(on_activity, "helium", "idle", ms)

        text_out = getattr(interaction, "output_text", "") or ""
        parsed = _extract_json_block(text_out)
        act = str(parsed.get("action", "Tab")).strip()
        monologue = str(parsed.get("monologue", f"Pressing {act}.")).strip()
        summary = str(parsed.get("summary", act)).strip()
        typed = str(parsed.get("text", ""))

        if act.lower() == "complete":
            return AgentAction(
                kind="complete",
                name="complete",
                monologue=monologue,
                summary="Goal completed",
                interaction_id=getattr(interaction, "id", None),
            )
        if act.lower() == "blocked":
            return AgentAction(
                kind="blocked",
                name="blocked",
                monologue=monologue,
                summary="Blocked by accessibility barrier",
                interaction_id=getattr(interaction, "id", None),
            )

        arguments: dict[str, Any] = {"text": typed} if typed else {}
        try:
            presses = max(1, min(6, int(parsed.get("presses") or 1)))
        except (TypeError, ValueError):
            presses = 1
        if act.lower() in ("tab", "shift+tab") and presses > 1:
            arguments["presses"] = presses

        return AgentAction(
            kind="keyboard",
            name=act,
            arguments=arguments,
            monologue=monologue,
            summary=summary or (f"Type '{typed}'" if act == "type_text" else f"Press {act}"),
            interaction_id=getattr(interaction, "id", None),
        )

    async def _next_voice_action(
        self,
        *,
        goal: str,
        step_number: int,
        max_steps: int,
        visual_jpeg: bytes | None,
        action_feedback: str,
        history: list[str],
        secret_names: list[str] | tuple[str, ...] = (),
        on_activity: ModelActivityCallback | None = None,
    ) -> AgentAction:
        """The user sees the page and speaks. The model gets the picture only, never the names of the controls."""
        client = self._get_client()
        instruction = (
            "You control a web page only with your voice, because you cannot use your hands. You see the page, and you say the words "
            "that you SEE on a control. You have no mouse, no keyboard, and no knowledge of hidden names. "
            "Respond strictly as JSON. Put one spoken command in `say`. The commands are: "
            '"click <visible words>", "type <text>" (after you click a text field), "scroll down", "scroll up", '
            '"press escape", "press enter". '
            "`monologue`: one short first-person sentence (max 22 words) about what you see, say, and notice. `summary`: 3-6 words. "
            "Rules: 1) Set status to 'completed' only when the page visibly confirms the goal. "
            "2) When a command does nothing, try ONE other wording of visible words. When that also fails, and the goal needs "
            "that control, set status to 'blocked' and say which visible words did not work. "
            "3) An icon without words: say what a person would call it, for example \"click close\". "
            "4) When numbers appeared, say \"click\" and the number. 5) Otherwise, set status to 'continue'."
        )
        if secret_names:
            tokens = ", ".join(f"{{{{{n}}}}}" for n in secret_names)
            instruction += f" To log in, type these exact tokens, never real credentials: {tokens}."
        parts: list[dict[str, Any]] = [
            {
                "type": "text",
                "text": (
                    f"Goal: {goal}\nStep {step_number} of {max_steps}\n"
                    f"Result of the last command: {action_feedback or 'The page is open.'}\n"
                    f"What you did: {'; '.join(history[-6:]) or 'Nothing yet.'}"
                ),
            }
        ]
        if visual_jpeg:
            parts.append({"type": "image", "data": base64.b64encode(visual_jpeg).decode("ascii"), "mime_type": "image/jpeg"})
        schema = {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["continue", "completed", "blocked"]},
                "say": {"type": "string"},
                "monologue": {"type": "string"},
                "summary": {"type": "string"},
            },
            "required": ["status", "say", "monologue", "summary"],
        }

        async def _call() -> dict[str, Any]:
            result = await client.aio.interactions.create(
                model=settings.model_agent,
                input=parts,
                system_instruction=instruction,
                response_mime_type="application/json",
                response_format=schema,
                generation_config={"thinking_level": "low", "max_output_tokens": 800},
                api_version="v1beta",
            )
            return _extract_json_block(getattr(result, "output_text", "") or "")

        t0 = time.perf_counter()
        await self._emit_activity(on_activity, "helium", "active")
        try:
            answer = await self._with_retry(_call)
        finally:
            await self._emit_activity(on_activity, "helium", "idle", int((time.perf_counter() - t0) * 1000))

        status, say = str(answer.get("status", "continue")), str(answer.get("say", "")).strip()
        monologue = str(answer.get("monologue", "")).strip() or f"I say: {say}."
        if status == "completed":
            return AgentAction(kind="complete", name="complete", monologue=monologue, summary="Goal completed")
        if status == "blocked" or not say:
            return AgentAction(kind="blocked", name="blocked", monologue=monologue, summary="Blocked by accessibility barrier")
        return AgentAction(kind="voice", name="say", arguments={"say": say}, monologue=monologue, summary=f'Say "{say[:60]}"')

    async def _next_visual_computer_use_action(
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
        device: str = "desktop",
        secret_names: list[str] | tuple[str, ...] = (),
        vision_field: str = "tunnel",
        on_activity: ModelActivityCallback | None,
    ) -> AgentAction:
        client = self._get_client()
        spec = PERSONA_SPECS[persona]
        t0 = time.perf_counter()
        await self._emit_activity(on_activity, "helium", "active")

        persona_hints = {
            PersonaId.COLOR_BLIND: (
                "You have a color vision deficiency. The screenshot shows the colors as you see them. "
                "If open/closed availability, validation errors, or statuses rely solely on color without text labels, "
                "icons, or patterns, honestly call out that you cannot tell them apart!"
            ),
            PersonaId.TUNNEL_VISION: (
                "You have glaucoma tunnel vision and only see a narrow circular cone at the center of the screen. "
                "Corner close buttons, distant labels, and far-away validation banners are hidden in darkness until you scan."
            ),
            PersonaId.DEAF_HARD_OF_HEARING: (
                "You are Deaf / Hard of Hearing and perceive ZERO audio. You cannot hear autoplay videos, audio cues, "
                "or spoken instructions. Call out any video/audio lacking captions, subtitles, transcripts, controls, "
                "or visual alert alternatives!"
            ),
            PersonaId.COGNITIVE_DYSLEXIA: (
                "You experience dyslexia and cognitive visual crowding. Call out dense low-contrast fine print, "
                "disappearing placeholder-only labels, ambiguous CTAs, and confusing popup distractions."
            ),
            PersonaId.VESTIBULAR_MOTION: (
                "You have vestibular motion sensitivity (vertigo/migraine triggers). Call out unstoppable spinning, "
                "bouncing, parallax, scrolling tickers, or infinite animations that ignore prefers-reduced-motion: reduce "
                "and lack a pause/stop control!"
            ),
            PersonaId.PHOTOSENSITIVE_EPILEPSY: (
                "You have photosensitive epilepsy. The page no longer flashes, or you could not look at it. "
                "Do the task in a calm way, and say whether anything blinks or pulses."
            ),
            PersonaId.MAGNIFIER_REFLOW: (
                "You are viewing at 200% browser zoom / magnification. Fixed-width layouts clip off the right edge "
                "and force awkward horizontal scrolling. Call out horizontal overflow, clipped controls, or disabled pinch-zoom."
            ),
            PersonaId.LOW_VISION: (
                "You have low vision with cataracts and glare. Call out faint low-contrast text, tiny links, and hidden focus indicators."
            ),
            PersonaId.MOTOR_TREMOR: (
                "You have a hand motor tremor. Small <24×24px or tightly packed controls cause your clicks to slip."
            ),
        }
        extra_hint = persona_hints.get(persona, "")
        if persona == PersonaId.TUNNEL_VISION and vision_field == "central":
            extra_hint = (
                "You have macular degeneration. A gray patch covers the point that you look at, which is the place of your last click. "
                "You see only what is around it. Use the parts around the patch, and call out small or faint text, "
                "and messages that appear exactly where you look."
            )
        if device == "mobile":
            extra_hint += (
                " You are using a 390×844 mobile touch viewport (taps instead of mouse hover). "
                "Call out <44px tap targets, horizontal overflow, hover-only controls, and unreadable small text."
            )
        if persona == PersonaId.VESTIBULAR_MOTION:
            extra_hint += measured_motion(probe)
        if secret_names:
            placeholders = ", ".join(f"{{{{{n}}}}}" for n in secret_names)
            extra_hint += (
                f" Available auth secret placeholders to type verbatim when logging in: {placeholders}. "
                "Never guess credentials — emit the placeholder token and the browser injects it privately."
            )

        sys_instruction = (
            f"You are simulating a real user with {spec.label} trying to complete a task in a web browser. "
            f"{extra_hint} "
            "On every step, invoke a single browser action using the computer_use tool with a brief vivid first-person "
            "sentence in `intent` (max 22 words) describing what you see or struggle with. "
            "Attempt to interact with the UI first (do NOT give up on step 1 before trying a real action!). "
            "If the goal is visibly confirmed on screen (e.g. a confirmation banner appears), do NOT call a tool — reply starting with 'COMPLETED: ' and a short relief sentence. "
            "Only if you actually tried and were blocked by an accessibility barrier (e.g. indistinguishable red/green color-only UI, tremor slip off tiny target, unreachable hover-only menu, unreadable low-contrast text, or stuck overlay), "
            "do NOT call a tool — reply starting with 'BLOCKED: ' and a short first-person sentence explaining what stopped you."
        )

        img_b64 = base64.b64encode(visual_jpeg).decode("ascii") if visual_jpeg else ""

        async def _call(use_prev: bool = True):
            tools = [{"type": "computer_use", "environment": "browser"}]
            gen_cfg = {"thinking_level": "low", "max_output_tokens": 1024}

            if use_prev and previous_interaction_id and previous_call and previous_call.call_id:
                result_payload = json.dumps(
                    {
                        "url": probe.url or "about:blank",
                        "step": f"{step_number}/{max_steps}",
                        "output": action_feedback,
                        "visible_text": probe.visible_text_excerpt[:400],
                    }
                )
                result_items: list[dict[str, Any]] = [
                    {
                        "type": "text",
                        "text": result_payload,
                    }
                ]
                if img_b64:
                    result_items.append({"type": "image", "data": img_b64, "mime_type": "image/jpeg"})
                return await client.aio.interactions.create(
                    model=settings.model_agent,
                    previous_interaction_id=previous_interaction_id,
                    input=[
                        {
                            "type": "function_result",
                            "call_id": previous_call.call_id,
                            "name": previous_call.name,
                            "result": result_items,
                        }
                    ],
                    tools=tools,
                    system_instruction=sys_instruction,
                    generation_config=gen_cfg,
                    api_version="v1beta",
                )

            extra_fb = f"\nPrevious action result: {action_feedback}" if action_feedback else ""
            initial_input: list[dict[str, Any]] = [
                {
                    "type": "text",
                    "text": (
                        f"Goal: {goal}\n"
                        f"Step {step_number}/{max_steps}. Examine the viewport as a {spec.label} user and take the next step.{extra_fb}"
                    ),
                }
            ]
            if img_b64:
                initial_input.append({"type": "image", "data": img_b64, "mime_type": "image/jpeg"})

            return await client.aio.interactions.create(
                model=settings.model_agent,
                input=initial_input,
                tools=tools,
                system_instruction=sys_instruction,
                generation_config=gen_cfg,
                api_version="v1beta",
            )

        async def _answered(use_prev: bool):
            # An answer without an action and without words is a failed call, not a user who gives up.
            answer = await _call(use_prev=use_prev)
            if _action_and_text(answer) == (None, ""):
                raise EmptyAnswer("Gemini returned no action and no text")
            return answer

        try:
            try:
                interaction = await self._with_retry(lambda: _answered(use_prev=True))
            except Exception as exc:
                low = str(exc).lower()
                if previous_interaction_id and (
                    isinstance(exc, EmptyAnswer) or "previous_interaction_id" in low or "incomplete or in-progress" in low
                ):
                    interaction = await self._with_retry(lambda: _answered(use_prev=False))
                else:
                    raise
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            await self._emit_activity(on_activity, "helium", "idle", ms)

        call_step, out_text = _action_and_text(interaction)
        inter_id = getattr(interaction, "id", None)

        if call_step is not None:
            name = str(getattr(call_step, "name", "click_at"))
            args = dict(getattr(call_step, "arguments", None) or {})
            cid = str(getattr(call_step, "id", "")) or None
            monologue = out_text or args.get("intent") or f"Trying {name.replace('_', ' ')} on the page."
            if len(monologue) > 180:
                monologue = monologue[:177].rstrip() + "..."
            summary = describe_action(name, args)
            return AgentAction(
                kind="computer_use",
                name=name,
                arguments=args,
                call_id=cid,
                monologue=monologue,
                summary=summary,
                interaction_id=inter_id,
            )

        upper = out_text.upper()
        clean_mono = out_text.replace("COMPLETED:", "").replace("BLOCKED:", "").strip() or "Stopping navigation."
        if "COMPLETED" in upper and "BLOCKED" not in upper:
            return AgentAction(
                kind="complete",
                name="complete",
                monologue=clean_mono,
                summary="Goal completed",
                interaction_id=inter_id,
            )
        return AgentAction(
            kind="blocked",
            name="blocked",
            monologue=clean_mono,
            summary="Blocked by accessibility barrier",
            interaction_id=inter_id,
        )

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

    async def synthesize_patch(
        self,
        *,
        persona: PersonaId,
        goal: str,
        probe: DOMProbeFacts,
        steps: list[StepRecord],
        failing_jpeg: bytes | None,
        retry_error: str | None = None,
        on_activity: ModelActivityCallback | None = None,
    ) -> PatchProposal:
        """Synthesize a surgical, idempotent live CSS + ARIA/JS accessibility patch via Gemini 4 Neon."""
        client = self._get_client()
        t0 = time.perf_counter()
        await self._emit_activity(on_activity, "neon_4", "active")

        trace_lines = []
        for s in steps:
            dec = ""
            if s.decision:
                dec = (
                    f" [Decision2: barrier={s.decision.primary_barrier_type}, "
                    f"sev={s.decision.barrier_severity:.2f}, trap={s.decision.is_focus_trapped:.2f}, "
                    f"unlabeled={s.decision.missing_accessible_name:.2f}, unusable={s.decision.target_unusable:.2f}]"
                )
            slip = f" [SLIP: {s.target_slip}]" if s.target_slip else ""
            trace_lines.append(f"Step {s.step_number} ({s.action_summary}): {s.monologue}{slip}{dec}")

        issues_json = json.dumps([i.model_dump(exclude={"wf_id", "rect"}, exclude_defaults=True) for i in probe.issues], indent=1)
        kb_block = ""
        if probe.keyboard_audit:
            ka = probe.keyboard_audit
            kb_block = (
                f"\n### Empirical Keyboard Tab Audit ({ka.tab_stops_visited} Tab presses, {ka.duration_ms}ms)\n"
                f"- Focus trap detected: {ka.focus_trap_detected} {ka.trap_selectors or ''}\n"
                f"- Invisible focus ring controls: {ka.invisible_focus_selectors or 'none'}\n"
                f"- Skipped custom clickable controls: {ka.skipped_clickable_selectors or 'none'}\n"
            )
        retry_note = f"\nREPORT ABOUT THE PREVIOUS PATCH (act on it): {retry_error}\n" if retry_error else ""

        prompt = f"""You are a principal web accessibility engineer (WCAG 2.2 AA/AAA + Modern Web Guidance).
An AI user simulating '{PERSONA_SPECS[persona].label}' tried to achieve: "{goal}"
and encountered accessibility barriers.

### Failing User Trace
{chr(10).join(trace_lines)}

### Deterministic DOM Probe Findings (with real CSS selectors on the page)
{issues_json}
{kb_block}
### Current Accessibility Tree
{probe.aria_snapshot}

### Page DOM Snapshot
```html
{probe.compact_html}
```
{retry_note}

Generate a SURGICAL, IDEMPOTENT live patch (css_patch + js_patch) that fixes ALL real accessibility barriers on this page so the exact same disabled persona can complete the goal effortlessly!

STRICT ENGINEERING RULES (Modern Web Guidance):
1. CSS (`css_patch`):
   - Restore crisp `:focus-visible` outlines (`outline: 3px solid #2563eb !important; outline-offset: 3px !important;`).
   - Raise EVERY `low_contrast` selector listed in Deterministic DOM Probe Findings (including hints, fine print, notes, placeholders, and badges) to ≥4.5:1. Use the `readable_color` of the finding with `!important`: it is the nearest color that passes, so the design stays the same. When you change a background, choose the text color again. Every symbol or text that you add also needs ≥4.5:1.
   - Ensure interactive hit targets (especially tiny buttons, icon buttons, and grid or calendar cells) are at least `32px × 32px` (`min-width: 32px; min-height: 32px;`) with a gap of 6px or more (widen the columns of a grid, and keep its column count) so Motor Tremor users never slip.
   - Make `:hover`-only dropdown menus also open on `:focus-within` and `.wf-open` class!
2. JS (`js_patch`):
   - Do NOT create a `MutationObserver`: Wayfinder runs `js_patch` again when the page changes. An observer that sees its own changes hangs the page.
   - MUST be completely IDEMPOTENT (safe if it runs many times). Guard every `addEventListener` using `if (!el.dataset.wfBound) {{ el.dataset.wfBound = "1"; ... }}`.
   - SAFETY: NEVER use `.innerHTML =`, `.outerHTML =`, `document.write()`, `eval()`, `new Function()`, `fetch()`, `window.location`, `document.cookie`, `new Image()`, `import()`, `insertAdjacentHTML`, bracket access such as `window["x"]`, or any change to `src`, `action`, or `on*` attributes. NEVER create `<script>`, `<iframe>`, `<link>`, or `<form>` elements, and never load an external URL in CSS. The patch is rejected if it contains one of these, also inside a comment — always use safe DOM APIs (`textContent`, `createElement`, `setAttribute`, `appendChild`, `insertBefore`).
   - Copy the selectors from the findings: they also work after a reload. Never use `data-wf-id`. When a selector has `:nth-of-type`, never insert a new element of the same tag before that element.
   - NEVER break existing `onclick` handlers — invoke `el.click()` on `Enter` (`keydown`) and `Space` (`keyup`, with `e.preventDefault()` on `keydown`) for custom clickable `<div>`/`<span>` buttons/toggles/menu items! SVG elements have no `click()` method: for an icon, call `el.dispatchEvent(new MouseEvent("click", {{ bubbles: true }}))`.
   - For modal overlays: set `role="dialog"`, `aria-modal="true"`, make close icon focusable (`role="button"`, `tabindex="0"`, and an `aria-label` that says what it closes; an `<svg>` icon that acts as a button needs the same), bind `Escape` key to close it, and move initial focus into the dialog if visible (only once via `dataset.wfFocused`).
   - LABEL IN NAME (WCAG 2.5.3): people who use voice control say the words that they see. Every `aria-label` that you set or keep on a control with visible text must contain that text in the same order (for example visible "Delete", name "Delete invoice 12"). For each `label_in_name` finding, correct the `aria-label`, or remove it when the visible text is sufficient. A custom control needs a real role, or voice control cannot find it.
   - For positive `tabindex` / focus traps: set `tabindex="0"` or remove positive `tabindex`, neutralize any keydown focus trap by replacing or intercepting in capture phase (`addEventListener("keydown", ..., true)`), and make sure that no banner blocks the Tab flow!
   - For placeholder-only `<input>` elements: set clear `aria-label` (matching placeholder/purpose) and visible/accessible error feedback (`aria-live="polite"` error text if validation fails).
   - For custom switches: add `role="switch"`, `tabindex="0"`, `aria-label`, keep `aria-checked` synced with the state class or attribute that the page uses, and bind `Enter`/`Space` to `el.click()`.
   - For hover-only menus: make the trigger focusable (`role="button"`, `tabindex="0"`, `aria-haspopup="menu"`, `aria-expanded`), toggle `.wf-open` on click/Enter/Space, and make every menu entry focusable (`role="menuitem"`, `tabindex="0"`) with `Enter`/`Space` calling `item.click()`.
   - For icon-only buttons (`‹`, `›`, `×`): add clear descriptive `aria-label`s.
   - For COLOR-ONLY statuses or availability (two states that differ only in color, color-only legend dots, or a colored error border, WCAG 1.4.1): read the page script and styles to learn which class or attribute means which state, then add clear non-color cues. Mark each unavailable item with a visible `✕` or strikethrough plus `aria-disabled="true"`, and each available item with a visible `✓` or a solid border. Put the state in the `aria-label` of every item (for example "Room 3, available"). Put a visible symbol inside every `color_only_indicator` element (via `textContent`, guarded by `dataset.wfCueAdded`), and add a visible `role="alert"` error message right beside a failed field.
   - For a set of items where the user picks one: show the choice with more than color, and keep `aria-pressed` or `aria-selected` in sync after each click.
   - For COGNITIVE/DYSLEXIA clarity (WCAG 3.3.2 & 1.4.12): inject persistent visible `<label for="...">` elements directly above placeholder-only inputs (guarded with `dataset.wfLabelAdded`) and improve line-height (`1.6`) and contrast on muted helper text.
   - For TUNNEL VISION & SWITCH ACCESS: keep error feedback and dismiss buttons high-contrast and near the main focal content, preserve natural linear `Tab` order with zero positive `tabindex` or traps.
   - For UNCAPTIONED MEDIA / DEAF & HARD OF HEARING (WCAG 1.2.2 / 1.4.2): regardless of persona, pause or mute unmuted `autoplay` media, call `media.setAttribute("controls", "")`, and surface high-contrast visual `role="status"` alerts for sound-only notifications. You have NOT heard the audio: NEVER add a `<track>` element, and NEVER invent captions or a transcript. Instead add one visible note directly below the media (`document.createElement` + `textContent`, guarded by `dataset.wfCaptionNoteAdded`) that says "Captions are not available for this media yet." Do not list WCAG 1.2.2 as fixed in `barriers`; in `pr_body`, say that a person must add real captions.
   - FLASHES (WCAG 2.3.1): for each `flash_hazard` finding, set `animation: none !important` on that selector, for ALL users and never only inside `@media (prefers-reduced-motion)`. Keep the content visible and readable (contrast of 4.5:1 or more) in its static state.
   - For VESTIBULAR / MOTION SENSITIVITY (WCAG 2.2.2 / 2.3.3): neutralize infinite CSS animations/transitions/smooth-scroll globally under `@media (prefers-reduced-motion: reduce)` AND pause offending infinite tickers/spinners (`animation: none !important; animation-play-state: paused !important; transition: none !important;`), keeping a calm static layout without hiding text/controls.
   - For 200% MAGNIFIER / REFLOW (WCAG 1.4.10 / 1.4.4): enforce `max-width: 100% !important; box-sizing: border-box; flex-wrap: wrap;` on wide containers/tables, wrap fixed-width tables in `overflow-x: auto`, avoid clipping text, and remove `user-scalable=no` / `maximum-scale=1` from `<meta name="viewport">` via safe DOM `setAttribute`.
   - For HEADING HIERARCHY skips (e.g. h1 -> h3, WCAG 1.3.1 / 2.4.6): set `role="heading"` and `aria-level="2"` (or sequential level) via `setAttribute` without replacing DOM nodes.
3. For each item in `barriers`, provide a REAL CSS selector matching an element currently in the DOM (copy it from the findings or the DOM snapshot) and a short `fix_label` (max 28 chars, e.g. `+ role=dialog & Escape`, `+ 34px WCAG targets`) for our Live Surgery overlay!
4. Also provide a concise `unified_diff`, `pr_title`, and `pr_body` summarizing the WCAG 2.2 fixes.
"""

        contents: list[Any] = [prompt]
        if failing_jpeg:
            contents.append(types.Part.from_bytes(data=failing_jpeg, mime_type="image/jpeg"))

        async def _call() -> PatchProposal:
            resp = await client.aio.models.generate_content(
                model=settings.model_healer,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=PatchProposal,
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                ),
            )
            return PatchProposal.model_validate(_extract_json_block(resp.text or ""))

        try:
            proposal = await self._with_retry(
                lambda: self._first_answer(_call, backup_after=32.0), retries=2, timeout=65.0
            )
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            await self._emit_activity(on_activity, "neon_4", "idle", ms)

        proposal.unified_diff = _normalize_unified_diff(proposal.unified_diff)
        proposal.js_patch = guard_observers(proposal.js_patch)
        return proposal

    async def synthesize_speech(
        self,
        *,
        persona: PersonaId,
        text: str,
        mood: str = "neutral",
        on_activity: ModelActivityCallback | None = None,
    ) -> str | None:
        """Generate expressive first-person speech via Gemini 3.8 Flash TTS with caching & timeout."""
        clean = (text or "").strip()
        if not clean or not self.is_configured:
            return None

        spec = PERSONA_SPECS[persona]
        if mood == "blocked":
            styled = f"Speak with mild, authentic human frustration and a brief sigh: <sigh> {clean}"
        elif mood == "relieved":
            styled = f"Speak with genuine warmth and relief: {clean}"
        else:
            styled = f"Speak naturally and concisely as someone navigating a website: {clean}"

        cache_key = hashlib.sha256(f"{spec.voice_name}:{styled}".encode()).hexdigest()
        if cache_key in self._tts_cache:
            return self._tts_cache[cache_key]

        client = self._get_client()
        t0 = time.perf_counter()
        await self._emit_activity(on_activity, "tts_38", "active")

        async def _call():
            return await client.aio.models.generate_content(
                model=settings.model_tts,
                contents=styled,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(
                        voice_config=types.VoiceConfig(
                            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=spec.voice_name)
                        )
                    ),
                ),
            )

        try:
            resp = await asyncio.wait_for(self._with_retry(_call, retries=2), timeout=settings.tts_timeout_seconds)
            candidates = getattr(resp, "candidates", None) or []
            if not candidates:
                return None
            parts = getattr(candidates[0].content, "parts", None) or []
            for part in parts:
                inline = getattr(part, "inline_data", None)
                if inline and getattr(inline, "data", None):
                    raw_data = inline.data
                    if isinstance(raw_data, str):
                        raw_bytes = base64.b64decode(raw_data)
                    else:
                        raw_bytes = bytes(raw_data)
                    wav_b64 = _pcm_to_wav_b64(raw_bytes)
                    if len(self._tts_cache) > 128:
                        self._tts_cache.clear()
                    self._tts_cache[cache_key] = wav_b64
                    return wav_b64
            return None
        except Exception:
            # Never stall the browser run on TTS failure/timeout — degrade cleanly to captions
            return None
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            await self._emit_activity(on_activity, "tts_38", "idle", ms)

    async def generate_source_patch(
        self,
        *,
        file_path: str,
        source_code: str,
        patch: PatchProposal,
        on_activity: ModelActivityCallback | None = None,
    ) -> tuple[str, str, str]:
        """Apply the verified accessibility fixes cleanly to real source code and compute an exact git unified diff."""
        client = self._get_client()
        t0 = time.perf_counter()
        await self._emit_activity(on_activity, "neon_4", "active")

        barriers_text = "\n".join(
            f"- [{b.wcag_criterion}] {b.title} ({b.selector}): {b.explanation}" for b in patch.barriers
        )
        prompt = f"""You are updating a real source file `{file_path}` to permanently fix verified WCAG 2.2 accessibility barriers.

### Verified Barriers & Runtime Patch
{barriers_text}

Runtime CSS patch that solved the barriers:
```css
{patch.css_patch}
```

Runtime JS patch that solved the barriers:
```js
{patch.js_patch}
```

### Original Source File (`{file_path}`)
```
{source_code}
```

Return JSON with keys:
- `patched_content`: the COMPLETE updated source file with idiomatic, native semantic HTML/CSS/JS fixes (prefer native `<button>`, `<label for>`, `<dialog>`/`role="dialog"`, `:focus-visible`, ≥32px targets, ≥4.5:1 contrast, clean keyboard support). Never add a `MutationObserver` that changes what it observes: that hangs the page. Keep existing IDs, visual design, and business logic intact!
- `commit_message`: concise conventional commit message (e.g. `fix(a11y): resolve keyboard focus trap and WCAG 2.2 barriers`).
- `pr_title`: crisp Pull Request title.
"""

        async def _call():
            return await client.aio.models.generate_content(
                model=settings.model_healer,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                ),
            )

        try:
            resp = await self._with_retry(_call, retries=2, timeout=50.0)
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            await self._emit_activity(on_activity, "neon_4", "idle", ms)

        data = _extract_json_block(resp.text or "{}")
        patched_content = str(data.get("patched_content") or source_code)
        commit_message = str(data.get("commit_message") or "fix(a11y): resolve WCAG 2.2 barriers verified by Wayfinder")
        pr_title = str(data.get("pr_title") or patch.pr_title or commit_message)

        diff_lines = difflib.unified_diff(
            source_code.splitlines(keepends=True),
            patched_content.splitlines(keepends=True),
            fromfile=f"a/{file_path}",
            tofile=f"b/{file_path}",
        )
        unified = "".join(diff_lines)
        return patched_content, unified, commit_message

    async def synthesize_declarative_tab_patch(self, req: TabHealRequest) -> TabHealResponse:
        """Synthesize CSP-safe CSS + declarative DOM fixes (zero eval/JS execution) for the MV3 Chrome Extension."""
        client = self._get_client()
        t0 = time.perf_counter()

        profile_section = ""
        if req.profiles:
            joined = ", ".join(req.profiles)
            profile_section = (
                f"\nUser's active assistive profile(s): {joined}\n"
                f"Color vision correction mode: {req.color_vision_mode}\n"
                "Prioritize and tailor CSS + declarative DOM fixes strictly to barriers that block this user's "
                "profile(s) first, without breaking unrelated page design.\n"
            )

        prompt = f"""You are a WCAG 2.2 accessibility engineer powering the Wayfinder Chrome Extension.
Analyze this live browser tab and return ONLY safe, declarative fixes (NO arbitrary JavaScript strings).

URL: {req.url}
Title: {req.title}{profile_section}

Detected DOM probe issues:
{json.dumps(req.issues[:25], indent=2)}

HTML Excerpt:
```html
{req.html_excerpt[:6500]}
```

Return JSON matching the schema with:
- `summary`: 1 crisp sentence explaining what was fixed.
- `css_patch`: safe CSS restoring `:focus-visible` outlines (`3px solid #2563eb`), raising ALL low-contrast text (hints, footers, badges, muted labels) to ≥4.5:1 (`#1e293b` on light / `#f1f5f9` on dark), expanding tiny interactive controls to ≥32×32px (including calendar grids), pausing infinite animations under `@media (prefers-reduced-motion: reduce)`, enforcing `max-width: 100%` reflow safety, and making hover dropdowns open on `:focus-within` / `.wf-ext-open`.
- `dom_fixes`: list of declarative operations using only allowed `action` values:
  - `set_attr` (uses `selector`, `attr`, `value` — e.g. `controls=""`, `role="heading"`, `aria-level="2"`, `alt="..."`, `aria-label="..."` on color-only legend dots)
  - `remove_positive_tabindex` (uses `selector`)
  - `make_button_keyboard` (uses `selector`, optional `label` for `aria-label`)
  - `make_toggle_switch` (uses `selector`, optional `label`)
  - `add_escape_close` (uses `selector` for the overlay, `value` for the close button selector)
  - `enhance_hover_menu` (uses `selector` for the trigger, `value` for dropdown container selector)
  - `add_aria_label` (uses `selector`, `label`)
- `barriers`: concise list of BarrierItem objects with WCAG 2.2 criterion, severity, selector, explanation, and short `fix_label` (max 28 chars).
"""

        async def _call():
            return await client.aio.models.generate_content(
                model=settings.model_healer,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=TabHealResponse,
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                ),
            )

        resp = await self._with_retry(_call, retries=2, timeout=50.0)
        data = _extract_json_block(resp.text or "{}")
        result = TabHealResponse.model_validate(data)
        from app.patch_safety import validate_patch_safety

        safe_ok, safe_violations, _, _ = validate_patch_safety(result.css_patch, "")
        if not safe_ok:
            result.css_patch = ""
            result.summary = f"{result.summary} (CSS dropped by safety guard: {'; '.join(safe_violations)})"
        # Strip any unsafe inline event-handler attributes from declarative DOM fixes
        result.dom_fixes = [
            f for f in result.dom_fixes
            if not (f.action == "set_attr" and (f.attr or "").lower().startswith("on"))
        ]
        result.latency_ms = int((time.perf_counter() - t0) * 1000)
        return result

    async def assist_describe_elements(self, req: AssistDescribeRequest) -> AssistDescribeResponse:
        """Describe unlabeled images, charts, or icon buttons in context for blind & low-vision users."""
        client = self._get_client()
        t0 = time.perf_counter()
        profiles_txt = ", ".join(req.profiles) if req.profiles else "screen_reader, low_vision"

        prompt = f"""You are a concise, accurate screen-reader assistant helping a user with profile(s): {profiles_txt}.
Page URL: {req.url}
Page Title: {req.title}

Unlabeled or cryptic elements detected on this page:
{json.dumps([item.model_dump() for item in req.items[:15]], indent=2)}

Return JSON matching the schema with:
- `summary`: 1 brief sentence summarizing how many items were labeled.
- `descriptions`: array with one entry per element that can be meaningfully described:
  - `selector`: exact selector from the input list
  - `kind`: `"alt"` for `<img>` elements, `"aria_label"` for buttons/links/controls
  - `label`: concise screen-reader-safe text (max 110 characters, no quotes, no "image of" prefix)
  - `detail`: 1 short sentence of helpful extra context for the user
Use the attached screenshot (if provided) together with `nearby_text`, `src`, `role`, and page title.
"""
        contents: list[Any] = [prompt]
        if req.screenshot_b64:
            raw_b64 = req.screenshot_b64.split(",", 1)[-1].strip()
            try:
                img_bytes = base64.b64decode(raw_b64)
                mime = "image/png" if img_bytes[:4] == b"\x89PNG" else "image/jpeg"
                contents.append(types.Part.from_bytes(data=img_bytes, mime_type=mime))
            except Exception:
                pass

        async def _call():
            return await client.aio.models.generate_content(
                model=settings.model_healer,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=AssistDescribeResponse,
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                ),
            )

        resp = await self._with_retry(_call, retries=2, timeout=50.0)
        data = _extract_json_block(resp.text or "{}")
        result = AssistDescribeResponse.model_validate(data)
        for item in result.descriptions:
            item.label = (item.label or "").strip()[:125]
        result.latency_ms = int((time.perf_counter() - t0) * 1000)
        return result

    async def assist_simplify_content(self, req: AssistSimplifyRequest) -> AssistSimplifyResponse:
        """Translate dense legal/civic/medical text or confusing forms into plain English."""
        client = self._get_client()
        t0 = time.perf_counter()
        target_level = (
            "very simple everyday English (6th-grade reading level, short active sentences)"
            if req.reading_level == "simple"
            else "clear, concise plain English"
        )
        prompt = f"""You are a cognitive accessibility reading & form assistant.
Rewrite the content below in {target_level}. Preserve every important date, fee, warning, or deadline accurately.

Page URL: {req.url}
Page Title: {req.title}

Selected text (prioritize this if non-empty):
{req.selected_text[:4000]}

Form fields detected on this page:
{json.dumps(req.form_fields[:20], indent=2)}

Fallback page excerpt:
{req.page_excerpt[:3500]}

Return JSON matching the schema with:
- `headline`: short clear title (max 8 words)
- `plain_summary`: 2–3 calm, easy-to-scan sentences explaining what this text or page is asking for
- `bullet_points`: 3–5 short key takeaways or steps
- `form_guide`: if form fields are present, briefly explain what each confusing field expects (with a safe fictional example if helpful).
"""

        async def _call():
            return await client.aio.models.generate_content(
                model=settings.model_healer,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=AssistSimplifyResponse,
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                ),
            )

        resp = await self._with_retry(_call, retries=2, timeout=50.0)
        data = _extract_json_block(resp.text or "{}")
        result = AssistSimplifyResponse.model_validate(data)
        result.latency_ms = int((time.perf_counter() - t0) * 1000)
        return result
