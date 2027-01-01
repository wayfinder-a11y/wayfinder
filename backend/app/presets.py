from __future__ import annotations

from app.models import DemoPreset, PersonaId

DEMO_PRESETS: list[DemoPreset] = [
    DemoPreset(
        id="checkout",
        title="Aurora Checkout",
        url="/demo/checkout",
        default_goal="Dismiss the promo popup, enter alex@example.com as the receipt email, and place the order.",
        recommended_persona=PersonaId.SCREEN_READER,
        tagline="Unlabeled modal close icon, div-only Place Order button, low-contrast hints",
        known_barriers_hint=[
            "Promo overlay traps users without Escape key or focusable close button",
            "Place Order is a non-focusable <div> with no keyboard handler",
            "Email input has placeholder only and ~2.0:1 low-contrast helper text",
        ],
        demo_file="checkout.html",
    ),
    DemoPreset(
        id="civic-portal",
        title="Metro Civic Portal",
        url="/demo/civic-portal",
        default_goal="Pick an available January date (like 14 or 15), enter Alex Rivera and alex@example.com, and confirm booking.",
        recommended_persona=PersonaId.MOTOR_TREMOR,
        tagline="14×14px tiny date cells, red/green color-only availability, hidden focus rings",
        known_barriers_hint=[
            "14×14px tightly packed date slots violate WCAG 2.5.8 (24×24px minimum target)",
            "Open vs Full slots rely solely on green vs red color (WCAG 1.4.1 color-blind barrier)",
            "Global *:focus { outline: none } hides keyboard focus and corner labels lack contrast",
        ],
        demo_file="civic_portal.html",
    ),
    DemoPreset(
        id="saas-billing",
        title="Nimbus Billing",
        url="/demo/saas-billing",
        default_goal="Dismiss cookies, open Workspace -> Billing & Plans, enable Auto-Renew, and save changes.",
        recommended_persona=PersonaId.SCREEN_READER,
        tagline="Cookie banner focus trap, hover-only dropdown menu, non-ARIA div toggle",
        known_barriers_hint=[
            "Cookie banner traps Tab focus with positive tabindex and keydown loop",
            "Workspace menu only opens on CSS :hover (unreachable by keyboard)",
            "Auto-Renew toggle is a <div> without role=switch, tabindex, or aria-checked",
        ],
        demo_file="saas_billing.html",
    ),
    DemoPreset(
        id="media-hub",
        title="Pulse Media Hub",
        url="/demo/media-hub",
        default_goal="Enter Jordan Lee and jordan@example.com, select a webinar track, and register for the webinar.",
        recommended_persona=PersonaId.DEAF_HARD_OF_HEARING,
        tagline="Uncaptioned autoplay video, infinite marquee ignoring reduced-motion, 980px overflow table",
        known_barriers_hint=[
            "Autoplay keynote <video> has no <track kind=\"captions\"> or transcript and relies on audio-only chime cues",
            "Infinite scrolling ticker and pulsing LIVE badge ignore prefers-reduced-motion",
            "Viewport sets user-scalable=no and schedule container enforces rigid 980px width overflowing 200% zoom",
        ],
        demo_file="media_hub.html",
    ),
]


def get_preset_by_id(preset_id: str) -> DemoPreset | None:
    for p in DEMO_PRESETS:
        if p.id == preset_id:
            return p
    return None


def get_preset_by_url(url: str) -> DemoPreset | None:
    cleaned = url.strip().rstrip("/")
    for p in DEMO_PRESETS:
        if cleaned == p.url or cleaned.endswith(p.url):
            return p
    return None
