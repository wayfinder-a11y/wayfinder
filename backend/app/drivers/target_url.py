"""SSRF guard: only public web addresses and the built-in demo pages can be audited."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.config import settings

ALLOWED_DEMO_PATHS = {"/demo/checkout", "/demo/civic-portal", "/demo/saas-billing", "/demo/media-hub"}


def validate_and_resolve_url(raw_url: str) -> str:
    """Validate public URLs with SSRF protection while allowing built-in /demo/* routes and normalizing bare domains."""
    url = raw_url.strip()
    if not url:
        raise ValueError("Target URL is required.")

    if url.startswith("/demo/"):
        path = url.split("?", 1)[0].rstrip("/")
        if path not in ALLOWED_DEMO_PATHS:
            raise ValueError(f"Unknown built-in demo route: {path}")
        return f"{settings.local_demo_base}{path}"

    lower = url.lower()
    if "://" not in url and not lower.startswith(("javascript:", "file:", "data:", "vbscript:", "mailto:", "tel:")) and " " not in url:
        # Auto-prepend https:// for bare domains like "example.com" or "example.com/pricing"
        url = f"https://{url}"

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("Only http:// and https:// URLs (or built-in /demo/* presets) are supported.")
    if not parsed.hostname:
        raise ValueError("Invalid URL hostname.")

    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1") or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("Localhost and internal network addresses are blocked for security. Use a public URL or built-in demo.")

    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname '{host}': {exc}") from exc

    for info in infos:
        ip_str = info[4][0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError(f"Blocked non-public IP address ({ip_str}) for SSRF protection.")

    return url
