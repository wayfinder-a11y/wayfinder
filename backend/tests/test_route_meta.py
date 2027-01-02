from __future__ import annotations

import html
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.main import app
from app.route_meta import PRIVATE_ROUTES, ROUTE_META, SITE_URL, render_route_meta

INDEX = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")


def _meta(page: str, attr: str, key: str) -> str:
    found = re.findall(rf'<meta {attr}="{re.escape(key)}" content="([^"]*)"', page)
    assert len(found) == 1, f"{key}: {found}"
    return html.unescape(found[0])


@pytest.mark.parametrize("route", sorted(ROUTE_META))
def test_each_route_gets_its_own_share_metadata(route: str) -> None:
    title, desc, image = ROUTE_META[route]
    page = render_route_meta(INDEX, route)
    assert f"<title>{html.escape(title)}</title>" in page
    assert _meta(page, "name", "description") == desc
    for attr, prefix in (("property", "og"), ("name", "twitter")):
        assert _meta(page, attr, f"{prefix}:title") == title
        assert _meta(page, attr, f"{prefix}:description") == desc
        assert _meta(page, attr, f"{prefix}:image") == f"{SITE_URL}{image}"
    assert _meta(page, "property", "og:url") == f"{SITE_URL}{route}"


@pytest.mark.parametrize("route", [*sorted(ROUTE_META), "/nope"])
def test_a_search_engine_gets_one_address_or_noindex(route: str) -> None:
    page = render_route_meta(INDEX, route)
    hidden = route in PRIVATE_ROUTES or route not in ROUTE_META
    assert ('name="robots" content="noindex"' in page) == hidden
    assert page.count('rel="canonical"') == (0 if hidden else 1)
    assert hidden or f'<link rel="canonical" href="{SITE_URL}{route}" />' in page
    title, desc, _ = ROUTE_META.get(route, ROUTE_META["/"])
    assert page.count("<h1>") == 1 and f"<h1>{html.escape(title)}</h1><p>{html.escape(desc)}</p>" in page


def test_robots_sitemap_and_unknown_addresses() -> None:
    client = TestClient(app)
    robots = client.get("/robots.txt")
    assert robots.headers["content-type"].startswith("text/plain") and f"Sitemap: {SITE_URL}/sitemap.xml" in robots.text
    places = re.findall(r"<loc>(.*?)</loc>", client.get("/sitemap.xml").text)
    assert set(places) == {f"{SITE_URL}{route}" for route in ROUTE_META if route not in PRIVATE_ROUTES}
    assert client.get("/nope").status_code == 404
