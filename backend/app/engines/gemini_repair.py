"""The repair of a page, and the same repair in the source file."""

from __future__ import annotations

import difflib
import json
import time
from typing import Any

from google.genai import types

from app.config import settings
from app.engines.gemini_client import EmptyAnswer, GeminiClient, _extract_json_block
from app.models import DOMProbeFacts, PatchAnswer, PatchProposal, PersonaId, StepRecord
from app.observer_guard import guard_observers
from app.personas import PERSONA_SPECS
from app.protocols.agent import ModelActivityCallback

# A changed source file with less than this part of the original text is not complete.
MIN_KEPT_SOURCE = 0.6


class RepairEngine(GeminiClient):
    """Writes the live patch and the source change with Gemini."""

    # (planner, coder) for the live patch. Without a planner, the coder works from the findings alone.
    repair_models: tuple[str, str] = ("", settings.model_healer)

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

        facts = f"""An AI user simulating '{PERSONA_SPECS[persona].label}' tried to achieve: "{goal}"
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
{retry_note}"""
        picture = [types.Part.from_bytes(data=failing_jpeg, mime_type="image/jpeg")] if failing_jpeg else []
        planner, coder = self.repair_models
        plan = await self._plan_repair(planner, facts, picture) if planner else ""

        prompt = f"""You are a principal web accessibility engineer (WCAG 2.2 AA/AAA + Modern Web Guidance).
{facts}{plan}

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
   - For COLOR-ONLY statuses or availability (two states that differ only in color, color-only legend dots, or a colored error border, WCAG 1.4.1): read the page script and styles to learn which class or attribute means which state, then add clear non-color cues. Mark each unavailable item with a visible `✕` or strikethrough plus `aria-disabled="true"`, and each available item with a visible `✓` or a solid border. Put the state in the `aria-label` of every item (for example "Room 3, available"). Put a visible symbol inside every EMPTY `color_only_indicator` element (via `textContent`, guarded by `dataset.wfCueAdded`). When the element has text, keep the text, add the symbol beside it, and do this for all items of the same set. Also add a visible `role="alert"` error message right beside a failed field.
   - For a set of items where the user picks one: show the choice with more than color, and keep `aria-pressed` or `aria-selected` in sync after each click.
   - For COGNITIVE/DYSLEXIA clarity (WCAG 3.3.2 & 1.4.12): inject persistent visible `<label for="...">` elements directly above placeholder-only inputs (guarded with `dataset.wfLabelAdded`) and improve line-height (`1.6`) and contrast on muted helper text.
   - For TUNNEL VISION & SWITCH ACCESS: keep error feedback and dismiss buttons high-contrast and near the main focal content, preserve natural linear `Tab` order with zero positive `tabindex` or traps.
   - For UNCAPTIONED MEDIA / DEAF & HARD OF HEARING (WCAG 1.2.2 / 1.4.2): regardless of persona, pause or mute unmuted `autoplay` media, call `media.setAttribute("controls", "")`, and surface high-contrast visual `role="status"` alerts for sound-only notifications. You have NOT heard the audio: NEVER add a `<track>` element, and NEVER invent captions or a transcript. Instead add one visible note directly below the media (`document.createElement` + `textContent`, guarded by `dataset.wfCaptionNoteAdded`) that says "Captions are not available for this media yet." Do not list WCAG 1.2.2 as fixed in `barriers`; in `summary`, say that a person must add real captions.
   - FLASHES (WCAG 2.3.1): for each `flash_hazard` finding, set `animation: none !important` on that selector, for ALL users and never only inside `@media (prefers-reduced-motion)`. Keep the content visible and readable (contrast of 4.5:1 or more) in its static state.
   - For VESTIBULAR / MOTION SENSITIVITY (WCAG 2.2.2 / 2.3.3): neutralize infinite CSS animations/transitions/smooth-scroll globally under `@media (prefers-reduced-motion: reduce)` AND pause offending infinite tickers/spinners (`animation: none !important; animation-play-state: paused !important; transition: none !important;`), keeping a calm static layout without hiding text/controls.
   - For 200% MAGNIFIER / REFLOW (WCAG 1.4.10 / 1.4.4): enforce `max-width: 100% !important; box-sizing: border-box; flex-wrap: wrap;` on wide containers/tables, wrap fixed-width tables in `overflow-x: auto`, avoid clipping text, and remove `user-scalable=no` / `maximum-scale=1` from `<meta name="viewport">` via safe DOM `setAttribute`.
   - For HEADING HIERARCHY skips (e.g. h1 -> h3, WCAG 1.3.1 / 2.4.6): set `role="heading"` and `aria-level="2"` (or sequential level) via `setAttribute` without replacing DOM nodes.
3. For each item in `barriers`, provide a REAL CSS selector matching an element currently in the DOM (copy it from the findings or the DOM snapshot) and a short `fix_label` (max 28 chars, e.g. `+ role=dialog & Escape`, `+ 34px WCAG targets`) for our Live Surgery overlay!
4. Keep `summary`, `expected_impact`, and each `explanation` to one or two short sentences. Write `pr_title` as a short commit title.
"""

        async def _call() -> PatchProposal:
            resp = await client.aio.models.generate_content(
                model=coder,
                contents=[prompt, *picture],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=PatchAnswer,
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                ),
            )
            answer = PatchAnswer.model_validate(_extract_json_block(resp.text or ""))
            if probe.issues and not (answer.css_patch.strip() or answer.js_patch.strip()):
                raise EmptyAnswer("Gemini returned a repair without code")
            return PatchProposal(**answer.model_dump())

        try:
            proposal = await self._with_retry(
                lambda: self._first_answer(_call, backup_after=28.0), retries=3, timeout=65.0
            )
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            await self._emit_activity(on_activity, "neon_4", "idle", ms)

        proposal.js_patch = guard_observers(proposal.js_patch)
        return proposal

    async def _plan_repair(self, model: str, facts: str, picture: list[types.Part]) -> str:
        """Ask the planner what to change. The coder then writes the code."""
        prompt = f"""You are the lead accessibility engineer. Another engineer writes the code from your plan.
{facts}

Write the plan: at most 20 short lines. Group findings that need the same change. For each group give the selectors, the exact change
(role, name, state, key handling, color, or size), and what can break on this page (for example a handler that must still run, a part that
the page draws again, or a state that only a class shows). Think about the goal of the user first. Write no code."""

        async def _call() -> str:
            resp = await self._get_client().aio.models.generate_content(
                model=model,
                contents=[prompt, *picture],
                config=types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_level="low"), max_output_tokens=2500),
            )
            if not (resp.text or "").strip():
                raise EmptyAnswer("Gemini returned no plan")
            return resp.text.strip()

        plan = await self._with_retry(_call, retries=2, timeout=40.0)
        return f"\n### Plan of the lead engineer (follow it, and also obey all rules below)\n{plan}\n"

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

        async def _call() -> dict[str, Any]:
            resp = await client.aio.models.generate_content(
                model=settings.model_healer,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                ),
            )
            answer = _extract_json_block(resp.text or "")  # a cut-off answer raises here and is retried
            # A pull request replaces the whole file. A much shorter file means that the model left code out.
            if len(str(answer.get("patched_content") or "").strip()) < len(source_code.strip()) * MIN_KEPT_SOURCE:
                raise EmptyAnswer("Gemini returned no source file, or only a part of it")
            return answer

        try:
            data = await self._with_retry(_call, retries=2, timeout=50.0)
        finally:
            ms = int((time.perf_counter() - t0) * 1000)
            await self._emit_activity(on_activity, "neon_4", "idle", ms)

        patched_content = str(data["patched_content"])
        commit_message = str(data.get("commit_message") or "fix(a11y): resolve WCAG 2.2 barriers verified by Wayfinder")

        diff_lines = difflib.unified_diff(
            source_code.splitlines(keepends=True),
            patched_content.splitlines(keepends=True),
            fromfile=f"a/{file_path}",
            tofile=f"b/{file_path}",
        )
        unified = "".join(diff_lines)
        return patched_content, unified, commit_message
