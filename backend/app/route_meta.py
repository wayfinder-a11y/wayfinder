"""Per-route title, description, and social share metadata for the single-page app."""
from __future__ import annotations

import html
import re

SITE_URL = "https://wayfinder.cloud.run"

# route -> (title, description, share image path)
ROUTE_META: dict[str, tuple[str, str, str]] = {
    "/": (
        "Wayfinder — Experience the Web in First Person",
        "Twelve real sensory, hearing, motor & cognitive disability simulations, 0-AI Quick WCAG 2.2 Scan, live Chromium CDP streaming, Gemini auto-healing, and verified GitHub PRs.",
        "/brand/og-card.png",
    ),
    "/studio": (
        "Wayfinder Studio — Live Accessibility Simulator & Auto-Heal",
        "Experience any site through 12 real disability lenses, scan 22 WCAG 2.2 checks instantly, heal the DOM safely with Gemini 4 Neon, and open a real GitHub PR.",
        "/brand/og-card.png",
    ),
    "/cabinet": (
        "Private Cabinet | Wayfinder — Saved Sites, Encrypted Auth & VCS Repos",
        "Save websites with Cloud KMS envelope-encrypted credentials, connect GitHub, GitLab, or Bitbucket, and track verified WCAG 2.2 run history.",
        "/brand/og-card.png",
    ),
    "/impact": (
        "Why It Matters | Wayfinder — Business Case, Legal Deadlines & Fix Guide",
        "$13T–$18.3T global spending power, 95.9% WebAIM failure rate, 5,114 US ADA lawsuits, EAA & DOJ Title II deadlines, and how Wayfinder fixes every top barrier.",
        "/brand/og-card.png",
    ),
    "/how-it-works": (
        "How Wayfinder Works: four Gemini models and one real browser",
        "Gemini uses your page with the limits of a disability, repairs what stops it, and does the task again. Checks without AI measure the page before and after.",
        "/brand/og-card.png",
    ),
    "/extension": (
        "Wayfinder Accessibility Shield v2.0.0 — Assistive & Dev Chrome Extension",
        "User-owned assistive aids (Daltonization, tremor guard, focus ruler, reduced motion, switch scan), profile-aware Gemini healing, image descriptions, plain-language helper, and TTS read-aloud.",
        "/brand/extension-shield.png",
    ),
    "/brand": (
        "Wayfinder Brand & Design Language — Optical Broadcast Studio",
        "Download the Wayfinder optical reticle mark, WCAG-verified color tokens, typography specimens, and social share kit.",
        "/brand/og-card.png",
    ),
}


def render_route_meta(index_html: str, route: str) -> str:
    """Return index_html with the title and share tags of the route (unknown routes use the home tags)."""
    key = route if route in ROUTE_META else "/"
    title, description, image = ROUTE_META[key]
    values = {
        "description": description,
        "og:title": title,
        "og:description": description,
        "og:image": f"{SITE_URL}{image}",
        "og:url": f"{SITE_URL}{key}",
        "twitter:title": title,
        "twitter:description": description,
        "twitter:image": f"{SITE_URL}{image}",
    }

    def fill(match: re.Match[str]) -> str:
        value = values.get(match["key"])
        return match[0] if value is None else f'{match["head"]}{html.escape(value)}"'

    page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{html.escape(title)}</title>", index_html, count=1, flags=re.S)
    return re.sub(r'(?P<head><meta (?:name|property)="(?P<key>[^"]+)" content=")[^"]*"', fill, page)
