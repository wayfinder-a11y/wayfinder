from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter

from app.models import PersonaId, Point


@dataclass(frozen=True)
class PersonaSpec:
    id: PersonaId
    category: Literal["vision", "hearing", "motor", "cognitive"]
    label: str
    short_label: str
    description: str
    who_it_helps: str
    try_it_prompt: str
    wcag_focus: list[str] = field(default_factory=list)
    voice_name: str = "Aoede"
    uses_visual_input: bool = True
    simulation_badge: str = ""


PERSONA_SPECS: dict[PersonaId, PersonaSpec] = {
    PersonaId.SCREEN_READER: PersonaSpec(
        id=PersonaId.SCREEN_READER,
        category="vision",
        label="Screen Reader & Keyboard Only",
        short_label="Screen Reader",
        description="The picture is dark. You use only the keyboard, and you hear the name of each control. Gemini gets no picture either. A real screen reader can do more, for example jump from heading to heading.",
        who_it_helps="Blind people who use a screen reader, for example VoiceOver, NVDA, or JAWS, and people who use only the keyboard. About 43 million people are blind.",
        try_it_prompt="On Aurora, click the page, then press Tab. Try to close the pop-up.",
        wcag_focus=["2.1.1 Keyboard", "4.1.2 Name, Role, Value", "2.4.7 Focus Visible"],
        voice_name="Aoede",
        uses_visual_input=False,
        simulation_badge="No picture · Keyboard only",
    ),
    PersonaId.LOW_VISION: PersonaSpec(
        id=PersonaId.LOW_VISION,
        category="vision",
        label="Low Vision (Cataract Blur + Loupe)",
        short_label="Low Vision",
        description="The page is blurred and pale, as with a cataract. A magnifier follows your pointer.",
        who_it_helps="People with a cataract, with macular degeneration, or with weak eyesight in old age. About 295 million people have a moderate or severe vision loss.",
        try_it_prompt="Move your pointer over the small gray text to read it with the magnifier. Then select Split to see the original.",
        wcag_focus=["1.4.3 Contrast (Minimum)", "1.4.4 Resize Text", "2.4.7 Focus Visible"],
        voice_name="Puck",
        uses_visual_input=True,
        simulation_badge="Blur · Less contrast · Magnifier",
    ),
    PersonaId.COLOR_BLIND: PersonaSpec(
        id=PersonaId.COLOR_BLIND,
        category="vision",
        label="Color Blindness (Deuteranopia)",
        short_label="Color Blind",
        description="Red and green look almost the same, from a published vision model (Machado 2009). You can select the type: green-blind, red-blind, or blue-blind.",
        who_it_helps="About 1 in 12 men and 1 in 200 women. That is about 300 million people.",
        try_it_prompt="On Metro Civic, find a date that is still open. Then select Split, and drag the line over the calendar.",
        wcag_focus=["1.4.1 Use of Color", "1.4.3 Contrast (Minimum)", "3.3.1 Error Identification"],
        voice_name="Fenrir",
        uses_visual_input=True,
        simulation_badge="Red and green look alike",
    ),
    PersonaId.TUNNEL_VISION: PersonaSpec(
        id=PersonaId.TUNNEL_VISION,
        category="vision",
        label="Tunnel Vision & Center Loss",
        short_label="Tunnel Vision",
        description="Tunnel: you see only a circle around your pointer. Center loss: a gray patch covers the point that you look at.",
        who_it_helps="People with glaucoma or retinitis pigmentosa (tunnel), and people with macular degeneration (center loss).",
        try_it_prompt="Move your pointer to find the close button. Then change Tunnel to Center loss, and try to read a label.",
        wcag_focus=["1.4.10 Reflow", "3.3.1 Error Identification", "2.4.11 Focus Not Obscured"],
        voice_name="Leda",
        uses_visual_input=True,
        simulation_badge="Tunnel or Center Loss · Follows Your Pointer",
    ),
    PersonaId.DEAF_HARD_OF_HEARING: PersonaSpec(
        id=PersonaId.DEAF_HARD_OF_HEARING,
        category="hearing",
        label="Deaf / Hard of Hearing (Captions & Alerts)",
        short_label="Deaf / HoH",
        description="There is no sound. Videos without captions, and alerts that only make a noise, become barriers.",
        who_it_helps="Deaf people and people who hear badly. About 430 million people have a disabling hearing loss.",
        try_it_prompt="On Pulse Media, find out what the video says, and when an alert sounds. You can use only what you see.",
        wcag_focus=["1.2.2 Captions (Prerecorded)", "1.2.1 Audio-only & Video-only", "1.4.2 Audio Control"],
        voice_name="Orus",
        uses_visual_input=True,
        simulation_badge="No sound",
    ),
    PersonaId.MOTOR_TREMOR: PersonaSpec(
        id=PersonaId.MOTOR_TREMOR,
        category="motor",
        label="Motor Tremor & Precision",
        short_label="Motor Tremor",
        description="Your pointer shakes, and your clicks land up to 15 px beside the point that you aim at. Small buttons are easy to miss.",
        who_it_helps="People with Parkinson's disease, essential tremor, arthritis, or cerebral palsy.",
        try_it_prompt="On Metro Civic, try to click January 14.",
        wcag_focus=["2.5.8 Target Size (Minimum)", "2.5.5 Target Size (Enhanced)", "2.1.1 Keyboard"],
        voice_name="Kore",
        uses_visual_input=True,
        simulation_badge="Shaking pointer · Clicks can miss",
    ),
    PersonaId.SWITCH_ACCESS: PersonaSpec(
        id=PersonaId.SWITCH_ACCESS,
        category="motor",
        label="Switch Access (Single-Switch Scan)",
        short_label="Switch Access",
        description="One button moves forward through the page, and one selects. You cannot go back, and you have no mouse.",
        who_it_helps="People who can press only one or two buttons, for example with ALS or a high spinal cord injury.",
        try_it_prompt="Select Start Auto-Scan. When the light reaches the control that you want, select Activate Switch or press Space.",
        wcag_focus=["2.1.2 No Keyboard Trap", "2.4.3 Focus Order", "2.4.1 Bypass Blocks"],
        voice_name="Charon",
        uses_visual_input=False,
        simulation_badge="Forward and select only",
    ),
    PersonaId.VOICE_CONTROL: PersonaSpec(
        id=PersonaId.VOICE_CONTROL,
        category="motor",
        label="Voice Control",
        short_label="Voice Control",
        description="You say the words that you see, for example “Click Save changes”. A control with a different hidden name does not react.",
        who_it_helps="People who cannot use their hands well, for example with a spinal cord injury, repetitive strain injury, or arthritis.",
        try_it_prompt="On Nimbus Billing, say or type “Click Accept”: it works. Then say “Click Workspace”: nothing happens, because the page does not tell your software that it is a button.",
        wcag_focus=["2.5.3 Label in Name", "4.1.2 Name, Role, Value", "2.1.1 Keyboard"],
        voice_name="Orus",
        uses_visual_input=True,
        simulation_badge="Spoken Commands · Visible Words Only",
    ),
    PersonaId.COGNITIVE_DYSLEXIA: PersonaSpec(
        id=PersonaId.COGNITIVE_DYSLEXIA,
        category="cognitive",
        label="Cognitive & Dyslexia Load",
        short_label="Dyslexia",
        description="Dyslexia is different for each person. This lens shows one effect: letters crowd together, and the text has less contrast.",
        who_it_helps="People with dyslexia (up to 1 in 10, an estimate), ADHD, or trouble with concentration.",
        try_it_prompt="On Aurora, read the small print and fill in the form. Then turn on the Focus Ruler and compare.",
        wcag_focus=["3.3.2 Labels or Instructions", "1.4.12 Text Spacing", "3.2.2 On Input"],
        voice_name="Zephyr",
        uses_visual_input=True,
        simulation_badge="Crowded letters · Less contrast",
    ),
    PersonaId.VESTIBULAR_MOTION: PersonaSpec(
        id=PersonaId.VESTIBULAR_MOTION,
        category="cognitive",
        label="Vestibular & Motion Sensitivity",
        short_label="Motion",
        description="The system setting for less motion is on. Wayfinder lists each animation that ignores it.",
        who_it_helps="People who get dizzy or sick from motion on a screen, for example with a vestibular disorder.",
        try_it_prompt="On Pulse Media, look for text that scrolls by itself, icons that turn, and banners that move.",
        wcag_focus=["2.3.3 Animation from Interactions", "2.2.2 Pause, Stop, Hide", "2.3.1 Three Flashes"],
        voice_name="Leda",
        uses_visual_input=True,
        simulation_badge="Less motion is on",
    ),
    PersonaId.PHOTOSENSITIVE_EPILEPSY: PersonaSpec(
        id=PersonaId.PHOTOSENSITIVE_EPILEPSY,
        category="cognitive",
        label="Photosensitive Epilepsy",
        short_label="Epilepsy",
        description="Finds content that flashes more than three times in one second. Wayfinder holds these animations, in every lens. It does not check videos or GIF files.",
        who_it_helps="People with photosensitive epilepsy. Fast flashes can cause a seizure.",
        try_it_prompt="Open Pulse Media. A cover shows where the page flashes, and how many times in one second.",
        wcag_focus=["2.3.1 Three Flashes or Below Threshold", "2.2.2 Pause, Stop, Hide"],
        voice_name="Kore",
        uses_visual_input=True,
        simulation_badge="Flash Meter · Animations Held",
    ),
    PersonaId.MAGNIFIER_REFLOW: PersonaSpec(
        id=PersonaId.MAGNIFIER_REFLOW,
        category="vision",
        label="200% Magnifier & Reflow",
        short_label="Reflow 200%",
        description="The page is enlarged to 200%, and only a part of it fits. Wayfinder also measures what gets cut off in a narrow window.",
        who_it_helps="People with low vision who enlarge the page, and everybody with a small window.",
        try_it_prompt="On Pulse Media, move your pointer to see the rest of the page. Look for parts that are cut off on the right.",
        wcag_focus=["1.4.10 Reflow", "1.4.4 Resize Text", "1.4.12 Text Spacing"],
        voice_name="Puck",
        uses_visual_input=True,
        simulation_badge="200% zoom",
    ),
}


def _clamp_severity(severity: float) -> float:
    return max(0.2, min(1.0, float(severity)))


def degrade_for_low_vision(jpeg_bytes: bytes, severity: float = 0.7) -> bytes:
    """Apply cataract blur, contrast wash, and mild glare scaled by severity (0.2..1.0)."""
    s = _clamp_severity(severity)
    img = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB")
    blur_r = 1.4 + s * 3.1  # 2.02..4.5px
    contrast = 0.80 - s * 0.36  # 0.73..0.44
    brightness = 1.02 + s * 0.10

    blurred = img.filter(ImageFilter.GaussianBlur(radius=blur_r))
    washed = ImageEnhance.Contrast(blurred).enhance(contrast)
    bright = ImageEnhance.Brightness(washed).enhance(brightness)

    out = io.BytesIO()
    bright.save(out, format="JPEG", quality=68, optimize=True)
    return out.getvalue()


# Machado, Oliveira & Fernandes (2009), severity 1.0. The matrices apply to linear RGB, not to sRGB values.
COLOR_VISION_MATRICES: dict[str, tuple[float, ...]] = {
    "deuteranopia": (
        0.367322, 0.860646, -0.227968,
        0.280085, 0.672501, 0.047413,
        -0.01182, 0.04294, 0.968881,
    ),
    "protanopia": (
        0.152286, 1.05258, -0.204868,
        0.114503, 0.786281, 0.099216,
        -0.003882, -0.048116, 1.052,
    ),
    "tritanopia": (
        1.25553, -0.076749, -0.178779,
        -0.078411, 0.930809, 0.147602,
        0.004733, 0.691367, 0.3039,
    ),
}


def _to_linear(v: float) -> float:
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _to_srgb(v: float) -> float:
    v = min(1.0, max(0.0, v))
    return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


@lru_cache(maxsize=24)
def _color_vision_table(color_mode: str, severity: float) -> ImageFilter.Color3DLUT:
    """Lookup table for the whole conversion: sRGB to linear RGB, deficiency matrix, and back to sRGB."""
    target = COLOR_VISION_MATRICES.get(color_mode, COLOR_VISION_MATRICES["deuteranopia"])
    identity = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)
    m = [i + (t - i) * severity for i, t in zip(identity, target)]

    def convert(r: float, g: float, b: float) -> tuple[float, float, float]:
        r, g, b = _to_linear(r), _to_linear(g), _to_linear(b)
        return (
            _to_srgb(m[0] * r + m[1] * g + m[2] * b),
            _to_srgb(m[3] * r + m[4] * g + m[5] * b),
            _to_srgb(m[6] * r + m[7] * g + m[8] * b),
        )

    return ImageFilter.Color3DLUT.generate(33, convert)


def degrade_for_color_blind(
    jpeg_bytes: bytes,
    severity: float = 0.7,
    color_mode: str = "deuteranopia",
) -> bytes:
    """Show the page as a person with a color vision deficiency sees it (Machado 2009), blended by severity."""
    img = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB")
    converted = img.filter(_color_vision_table(color_mode, round(_clamp_severity(severity), 2)))

    out = io.BytesIO()
    converted.save(out, format="JPEG", quality=72, optimize=True)
    return out.getvalue()


def degrade_for_tunnel_vision(
    jpeg_bytes: bytes,
    focus_point: Point | None = None,
    severity: float = 0.7,
    viewport_width: int = 1280,
    viewport_height: int = 800,
) -> bytes:
    """Apply a real radial glaucoma keyhole mask centered on focus_point or viewport center."""
    s = _clamp_severity(severity)
    img = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB")
    w, h = img.size

    if focus_point is not None:
        cx = int((focus_point.x / max(1, viewport_width)) * w)
        cy = int((focus_point.y / max(1, viewport_height)) * h)
    else:
        cx, cy = w // 2, h // 2

    # Aperture shrinks smoothly from ~310px (mild) down to ~145px (severe)
    radius = int(310 - s * 165)
    feather = max(24, int(radius * 0.35))

    mask = Image.new("L", (w, h), 8)
    draw = ImageDraw.Draw(mask)
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=feather))

    dark = Image.new("RGB", (w, h), (6, 8, 12))
    composited = Image.composite(img, dark, mask)

    out = io.BytesIO()
    composited.save(out, format="JPEG", quality=70, optimize=True)
    return out.getvalue()


def degrade_for_central_loss(
    jpeg_bytes: bytes,
    focus_point: Point | None = None,
    severity: float = 0.7,
    viewport_width: int = 1280,
    viewport_height: int = 800,
) -> bytes:
    """Cover the point of gaze with a soft gray patch, as macular degeneration does. The edges stay visible."""
    img = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB")
    w, h = img.size
    gaze = focus_point or Point(x=viewport_width / 2, y=viewport_height / 2)
    cx, cy = gaze.x / max(1, viewport_width) * w, gaze.y / max(1, viewport_height) * h
    radius = (75 + _clamp_severity(severity) * 115) * w / max(1, viewport_width)  # 98px mild -> 190px severe

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=radius * 0.18))
    out = io.BytesIO()
    Image.composite(Image.new("RGB", (w, h), (139, 143, 150)), img, mask).save(out, format="JPEG", quality=70, optimize=True)
    return out.getvalue()


def degrade_for_cognitive(jpeg_bytes: bytes, severity: float = 0.7) -> bytes:
    """Simulate subtle horizontal visual crowding/ghosting + contrast fatigue for dense low-contrast text."""
    s = _clamp_severity(severity)
    img = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB")
    w, h = img.size

    shift = max(2, int(round(1.5 + s * 4.5)))
    shifted = ImageChops.offset(img, shift, 0)
    # Crop-wrap seam on left edge cleanly
    shifted.paste(img.crop((0, 0, shift, h)), (0, 0))
    crowded = Image.blend(img, shifted, alpha=0.22 + s * 0.22)
    fatigued = ImageEnhance.Contrast(crowded).enhance(0.92 - s * 0.16)

    out = io.BytesIO()
    fatigued.save(out, format="JPEG", quality=70, optimize=True)
    return out.getvalue()


def compute_magnifier_crop_rect(
    w: int,
    h: int,
    focus_point: Point | None = None,
    severity: float = 0.7,
    viewport_width: int = 1280,
    viewport_height: int = 800,
) -> tuple[int, int, int, int]:
    """Return (left, top, crop_w, crop_h) for the 1.35x..2.2x magnifier sub-viewport."""
    s = _clamp_severity(severity)
    zoom = 1.35 + s * 0.85  # ~1.52x mild -> 2.2x severe
    crop_w = max(160, int(round(w / zoom)))
    crop_h = max(120, int(round(h / zoom)))
    if focus_point is not None:
        cx = int((focus_point.x / max(1, viewport_width)) * w)
        cy = int((focus_point.y / max(1, viewport_height)) * h)
    else:
        cx, cy = w // 2, h // 2
    left = max(0, min(w - crop_w, cx - crop_w // 2))
    top = max(0, min(h - crop_h, cy - crop_h // 2))
    return left, top, crop_w, crop_h


def remap_magnifier_normalized_coords(
    nx: float,
    ny: float,
    focus_point: Point | None = None,
    severity: float = 0.7,
    viewport_width: int = 1280,
    viewport_height: int = 800,
) -> tuple[float, float]:
    """Map normalized [0..1000] coordinates from the cropped magnifier view back to full viewport [0..1000]."""
    left, top, crop_w, crop_h = compute_magnifier_crop_rect(
        viewport_width,
        viewport_height,
        focus_point=focus_point,
        severity=severity,
        viewport_width=viewport_width,
        viewport_height=viewport_height,
    )
    clamped_nx = max(0.0, min(1000.0, float(nx)))
    clamped_ny = max(0.0, min(1000.0, float(ny)))
    mapped_x = ((left + (clamped_nx / 1000.0) * crop_w) / max(1, viewport_width)) * 1000.0
    mapped_y = ((top + (clamped_ny / 1000.0) * crop_h) / max(1, viewport_height)) * 1000.0
    return (
        max(0.0, min(1000.0, round(mapped_x, 2))),
        max(0.0, min(1000.0, round(mapped_y, 2))),
    )


def degrade_for_magnifier_reflow(
    jpeg_bytes: bytes,
    focus_point: Point | None = None,
    severity: float = 0.7,
    viewport_width: int = 1280,
    viewport_height: int = 800,
) -> bytes:
    """Crop a 1.4x..2.2x zoomed sub-viewport centered on focus_point to simulate 200% magnification."""
    img = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB")
    w, h = img.size
    left, top, crop_w, crop_h = compute_magnifier_crop_rect(
        w,
        h,
        focus_point=focus_point,
        severity=severity,
        viewport_width=viewport_width,
        viewport_height=viewport_height,
    )
    zoomed = img.crop((left, top, left + crop_w, top + crop_h)).resize((w, h), Image.Resampling.BILINEAR)
    out = io.BytesIO()
    zoomed.save(out, format="JPEG", quality=70, optimize=True)
    return out.getvalue()


def transform_visual_for_persona(
    persona: PersonaId,
    jpeg_bytes: bytes,
    focus_point: Point | None = None,
    severity: float = 0.7,
    viewport_width: int = 1280,
    viewport_height: int = 800,
    color_mode: str = "deuteranopia",
    vision_field: str = "tunnel",
) -> bytes:
    """Unified sensory-transformation dispatcher for visual Gemini Computer Use personas."""
    if persona == PersonaId.LOW_VISION:
        return degrade_for_low_vision(jpeg_bytes, severity=severity)
    if persona == PersonaId.COLOR_BLIND:
        return degrade_for_color_blind(jpeg_bytes, severity=severity, color_mode=color_mode)
    if persona == PersonaId.TUNNEL_VISION:
        degrade = degrade_for_central_loss if vision_field == "central" else degrade_for_tunnel_vision
        return degrade(
            jpeg_bytes,
            focus_point=focus_point,
            severity=severity,
            viewport_width=viewport_width,
            viewport_height=viewport_height,
        )
    if persona == PersonaId.COGNITIVE_DYSLEXIA:
        return degrade_for_cognitive(jpeg_bytes, severity=severity)
    if persona == PersonaId.MAGNIFIER_REFLOW:
        return degrade_for_magnifier_reflow(
            jpeg_bytes,
            focus_point=focus_point,
            severity=severity,
            viewport_width=viewport_width,
            viewport_height=viewport_height,
        )
    return jpeg_bytes


def apply_motor_tremor(
    x: int,
    y: int,
    step_seed: int,
    viewport_width: int = 1280,
    viewport_height: int = 800,
    severity: float = 0.7,
    radius_px: int | None = None,
) -> tuple[int, int]:
    """Deterministic seeded pointer tremor scaled by severity (5px mild -> 15px severe)."""
    s = _clamp_severity(severity)
    rad = radius_px if radius_px is not None else int(round(5 + s * 10))
    digest = hashlib.sha256(f"wf-tremor:{step_seed}:{x}:{y}".encode()).digest()
    dx_raw = (digest[0] / 255.0) * 2.0 - 1.0
    dy_raw = (digest[1] / 255.0) * 2.0 - 1.0
    dx = int(round(dx_raw * rad))
    dy = int(round(dy_raw * rad))
    min_disp = max(3, int(rad * 0.45))
    if abs(dx) < min_disp:
        dx = min_disp if dx >= 0 else -min_disp
    if abs(dy) < min_disp:
        dy = min_disp if dy >= 0 else -min_disp

    nx = max(1, min(viewport_width - 2, x + dx))
    ny = max(1, min(viewport_height - 2, y + dy))
    return nx, ny
