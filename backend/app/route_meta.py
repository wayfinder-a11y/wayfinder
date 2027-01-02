"""Per-route title, description, and social share metadata for the single-page app."""
from __future__ import annotations

import html
import re

SITE_URL = "https://wayfinder.cloud.run"

# route -> (title, description, share image path)
ROUTE_META: dict[str, tuple[str, str, str]] = {
    "/": (
        "Wayfinder — Experience the Web in First Person",
        "Use any public web page through 12 disability lenses. Gemini tries a task, shows where a person gets stuck, repairs the live page, and tries again.",
        "/brand/og-card.png",
    ),
    "/studio": (
        "Wayfinder Studio — Live Accessibility Simulator & Auto-Heal",
        "Open a web page in a live browser, choose a disability lens, and start the audit. Get 22 WCAG 2.2 checks, a repaired page, and a GitHub pull request.",
        "/brand/og-card.png",
    ),
    "/cabinet": (
        "Private Cabinet | Wayfinder: saved sites, logins, and code repositories",
        "Save your web sites with encrypted login data, connect GitHub, GitLab, or Bitbucket, and see the results of your earlier audits.",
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
        "A Chrome side panel that helps on any page: clearer colors, larger text, a guard for a tremor, less motion, switch scanning, image descriptions, and read aloud.",
        "/brand/extension-shield.png",
    ),
    "/brand": (
        "Wayfinder Brand: logo, colors, and text to share",
        "Download the Wayfinder logo and the preview card, and copy the colors with their measured contrast.",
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
