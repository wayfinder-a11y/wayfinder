"""Per-route title, description, and social share metadata for the single-page app."""
from __future__ import annotations

import html
import re

SITE_URL = "https://wayfinder.cloud.run"
PRIVATE_ROUTES = {"/cabinet"}  # needs a login, so it has no content for a search engine

# route -> (title, description, share image path)
ROUTE_META: dict[str, tuple[str, str, str]] = {
    "/": (
        "Wayfinder: see where people get stuck, repair it live",
        "Use any public web page through 12 disability lenses. Gemini tries a task, shows where it gets stuck, repairs the live page, and tries again.",
        "/brand/og-card.png",
    ),
    "/studio": (
        "Wayfinder Studio: try a disability lens on a live page",
        "Open a web page in a live browser, choose a disability lens, and start the audit. Get 22 WCAG 2.2 checks, a repaired page, and a GitHub pull request.",
        "/brand/og-card.png",
    ),
    "/cabinet": (
        "My sites: saved pages and results | Wayfinder",
        "Save your web sites with encrypted login data, connect GitHub, GitLab, or Bitbucket, and see the results of your earlier audits.",
        "/brand/og-card.png",
    ),
    "/impact": (
        "Why accessible sites are good business | Wayfinder",
        "95.9% of the top million home pages have accessibility errors. See who leaves, which laws have dates, and what Wayfinder does about nine common barriers.",
        "/brand/og-card.png",
    ),
    "/how-it-works": (
        "How Wayfinder works: four Gemini models and one real browser",
        "Gemini uses your page with the limits of a disability, repairs what stops it, and does the task again. Checks without AI measure the page before and after.",
        "/brand/og-card.png",
    ),
    "/extension": (
        "Wayfinder for Chrome: make a web page work for you",
        "A Chrome side panel that helps on any page: clearer colors, larger text, a guard for a tremor, less motion, switch scanning, image descriptions, and read aloud.",
        "/brand/og-card.png",
    ),
    "/brand": (
        "Wayfinder brand: logo, colors, and texts",
        "Download the Wayfinder logo and the preview card, and copy the colors with their measured contrast.",
        "/brand/og-card.png",
    ),
}


def render_route_meta(index_html: str, route: str) -> str:
    """Return index_html with the title and share tags of the route (an unknown route gets the home tags and noindex)."""
    key = route if route in ROUTE_META else "/"
    hidden = route not in ROUTE_META or route in PRIVATE_ROUTES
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
    page = re.sub(r"<noscript>\s*<h1>.*?</h1>\s*<p>.*?</p>", lambda _: f"<noscript><h1>{html.escape(title)}</h1><p>{html.escape(description)}</p>", page, count=1, flags=re.S)
    link = '<meta name="robots" content="noindex" />' if hidden else f'<link rel="canonical" href="{SITE_URL}{key}" />'
    page = re.sub(r'<link rel="canonical"[^>]*>', lambda _: link, page, count=1)
    return re.sub(r'(?P<head><meta (?:name|property)="(?P<key>[^"]+)" content=")[^"]*"', fill, page)


def robots_txt() -> str:
    return f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n"


def sitemap_xml() -> str:
    urls = "".join(f"  <url><loc>{SITE_URL}{route}</loc></url>\n" for route in ROUTE_META if route not in PRIVATE_ROUTES)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n'
