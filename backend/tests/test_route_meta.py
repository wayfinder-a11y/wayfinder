from __future__ import annotations

import html
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.route_meta import ROUTE_META, SITE_URL, render_route_meta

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


def test_unknown_route_uses_home_metadata() -> None:
    assert render_route_meta(INDEX, "/nope") == render_route_meta(INDEX, "/")
