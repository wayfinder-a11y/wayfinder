"""Repairs, names, and simple text for the Chrome extension."""

from __future__ import annotations

import base64
import json
import time
from typing import Any

from google.genai import types

from app.config import settings
from app.engines.gemini_client import PAGE_IS_DATA, GeminiClient, _extract_json_block
from app.models import (
    AssistDescribeRequest,
    AssistDescribeResponse,
    AssistSimplifyRequest,
    AssistSimplifyResponse,
    BarrierItem,
    TabDomFix,
    TabHealRequest,
    TabHealResponse,
)


MAX_LIST_CHARS = 12_000  # about 3,000 tokens


def _list_for_prompt(items: list[dict[str, Any]]) -> str:
    """Keep whole items until the limit, and short values. Each character costs money, and a visitor can send very long ones."""
    kept: list[dict[str, str]] = []
    size = 0
    for item in items:
        short = {str(key)[:60]: str(value)[:600] for key, value in list(item.items())[:12]}
        size += len(json.dumps(short))
        if size > MAX_LIST_CHARS:
            break
        kept.append(short)
    return json.dumps(kept, indent=2)[: 2 * MAX_LIST_CHARS]


SAFE_ATTRIBUTES = {"alt", "controls", "dir", "for", "lang", "role", "scope", "tabindex", "title"}


def is_safe_attribute(fix: TabDomFix) -> bool:
    """A page can try to make Gemini change a link or a form. Only attributes that describe an element pass."""
    attr = fix.attr.strip().lower()
    zoom = attr == "content" and "viewport" in fix.selector.lower() and fix.value.lower().startswith("width=device-width")
    return attr in SAFE_ATTRIBUTES or attr.startswith("aria-") or zoom


class ExtensionEngine(GeminiClient):
    """Answers the requests of the Chrome extension."""

    async def synthesize_declarative_tab_patch(self, req: TabHealRequest) -> TabHealResponse:
        """Synthesize CSP-safe CSS + declarative DOM fixes (zero eval/JS execution) for the MV3 Chrome Extension."""
        client = self._get_client()
        t0 = time.perf_counter()

        profile_section = ""
        if req.profiles:
            joined = ", ".join(req.profiles)[:300]
            profile_section = (
                f"\nUser's active assistive profile(s): {joined}\n"
                f"Color vision correction mode: {req.color_vision_mode}\n"
                "Prioritize and tailor CSS + declarative DOM fixes strictly to barriers that block this user's "
                "profile(s) first, without breaking unrelated page design.\n"
            )

        prompt = f"""You are a WCAG 2.2 accessibility engineer powering the Wayfinder Chrome Extension.
Analyze this live browser tab and return ONLY safe, declarative fixes (NO arbitrary JavaScript strings).

URL: {req.url[:500]}
Title: {req.title[:300]}{profile_section}

Detected DOM probe issues:
{_list_for_prompt(req.issues[:25])}

HTML Excerpt:
```html
{req.html_excerpt[:6500]}
```

Return JSON matching the schema with:
- `summary`: 1 crisp sentence explaining what was fixed.
- `css_patch`: safe CSS restoring `:focus-visible` outlines (`3px solid #2563eb`), raising ALL low-contrast text (hints, footers, badges, muted labels) to ≥4.5:1 (`#1e293b` on light / `#f1f5f9` on dark), expanding tiny interactive controls to ≥32×32px (including calendar grids), pausing infinite animations under `@media (prefers-reduced-motion: reduce)`, enforcing `max-width: 100%` reflow safety, and making hover dropdowns open on `:focus-within` / `.wf-ext-open`.
- `dom_fixes`: list of declarative operations using only allowed `action` values:
  - `set_attr` (uses `selector`, `attr`, `value` — e.g. `controls=""`, `role="heading"`, `aria-level="2"`, `alt="..."`, `aria-label="..."` on color-only legend dots; for a zoom lock: `selector="meta[name='viewport']"`, `attr="content"`, `value="width=device-width, initial-scale=1"`)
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
                    system_instruction=PAGE_IS_DATA,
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
        result.dom_fixes = [f for f in result.dom_fixes if f.action != "set_attr" or is_safe_attribute(f)]
        result.latency_ms = int((time.perf_counter() - t0) * 1000)
        return result

    async def assist_describe_elements(self, req: AssistDescribeRequest) -> AssistDescribeResponse:
        """Describe unlabeled images, charts, or icon buttons in context for blind & low-vision users."""
        client = self._get_client()
        t0 = time.perf_counter()
        profiles_txt = ", ".join(req.profiles)[:300] if req.profiles else "screen_reader, low_vision"

        prompt = f"""You are a concise, accurate screen-reader assistant helping a user with profile(s): {profiles_txt}.
Page URL: {req.url[:500]}
Page Title: {req.title[:300]}

Unlabeled or cryptic elements detected on this page:
{_list_for_prompt([item.model_dump() for item in req.items[:15]])}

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
                    system_instruction=PAGE_IS_DATA,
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

Page URL: {req.url[:500]}
Page Title: {req.title[:300]}

Selected text (prioritize this if non-empty):
{req.selected_text[:4000]}

Form fields detected on this page:
{_list_for_prompt(req.form_fields[:20])}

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
                    system_instruction=PAGE_IS_DATA,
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
