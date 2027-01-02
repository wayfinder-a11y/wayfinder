"""How a persona uses the page: screen reader, voice, and computer use."""

from __future__ import annotations

import base64
import json
import time
from typing import Any

from app.config import settings
from app.engines.gemini_client import PAGE_IS_DATA, EmptyAnswer, GeminiClient, _extract_json_block
from app.models import AgentAction, DOMProbeFacts, PersonaId
from app.personas import PERSONA_SPECS
from app.protocols.agent import ModelActivityCallback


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


class NavigationEngine(GeminiClient):
    """Selects the next action of a persona with the Interactions API."""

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
                '"monologue": "1 short plain first-person sentence (max 22 words): where the focus is, what you try, and what stops you. No feelings.", '
                '"summary": "3-6 word action label"}. '
                "Rules: "
                "1) If the goal confirmation clearly appears in the accessibility tree, return action='complete'. "
                "2) If a modal/cookie banner loops Tab focus, or a required button/menu/close control is skipped in linear Tab order, return action='blocked'. "
                "3) When the accessibility tree shows that you must pass several controls, count them and set 'presses' so that you stop ON the control you need. "
                "You cannot go back, so never count past it. "
                "4) Try before you give up: never return 'blocked' before you pressed at least one key on this page."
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
                '"monologue": "1 short plain first-person sentence (max 22 words): what you hear, and what you try. No feelings.", '
                '"summary": "3-6 word action label"}. '
                "Rules: "
                "1) If the goal confirmation clearly appears in the accessibility tree, return action='complete'. "
                "2) If a popup/modal/cookie banner traps focus, or required controls (like close, menu, toggle, or submit) "
                "are missing from the focusable tree / unresponsive after 2-3 attempts, return action='blocked' and explain why in monologue. "
                "3) Be honest and realistic: never invent mouse clicks. "
                "4) When the accessibility tree shows that you must pass several controls, count them and set 'presses' so that you stop ON the control you need. "
                "5) Try before you give up: never return 'blocked' before you pressed at least one key on this page."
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
            f"accessible_name='{probe.active_name or '(no name)'}' "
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
                "system_instruction": f"{sys_instruction} {PAGE_IS_DATA}",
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
            "`monologue`: one short plain first-person sentence (max 22 words) about what you see, say, and notice. No feelings. `summary`: 3-6 words. "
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
                system_instruction=f"{instruction} {PAGE_IS_DATA}",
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
            "On every step, invoke a single browser action using the computer_use tool with one plain first-person "
            "sentence in `intent` (max 22 words): what you try, and what happened. Do not write about pain, fear, relief, or your body. "
            "Attempt to interact with the UI first (do NOT give up on step 1 before trying a real action!). "
            "If the goal is visibly confirmed on screen (e.g. a confirmation banner appears), do NOT call a tool — reply starting with 'COMPLETED: ' and one short sentence that says what the page confirms. "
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
                    system_instruction=f"{sys_instruction} {PAGE_IS_DATA}",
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
                system_instruction=f"{sys_instruction} {PAGE_IS_DATA}",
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
