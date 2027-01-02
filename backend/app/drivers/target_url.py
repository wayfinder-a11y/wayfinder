"""SSRF guard: only public web addresses and the built-in demo pages can be audited.

The address is checked before the visit. After that, egress_proxy.py checks each connection of Chromium (also for
redirects, frames, and images). The rules for Chromium below are a second barrier.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.config import settings

ALLOWED_DEMO_PATHS = {"/demo/checkout", "/demo/civic-portal", "/demo/saas-billing", "/demo/media-hub"}

class PageLoadError(ValueError):
    """The page cannot be audited. The message is plain and can go to the visitor."""


# Chromium finds no server for these addresses. 127.0.0.1 stays open, because the demo pages are there.
# Chromium cannot match an IPv6 address here, so only the check of the answering server covers IPv6.
_INTERNAL_HOSTS = (
    "10.*.*.*", "127.*.*.*", "169.254.*.*", "192.168.*.*", *(f"172.{n}.*.*" for n in range(16, 32)), "0.0.0.0",
    "*.internal", "*.local", "metadata",
)
BLOCK_INTERNAL_HOSTS_ARG = (
    "--host-resolver-rules=" + ", ".join(f"MAP {host} ~NOTFOUND" for host in _INTERNAL_HOSTS) + ", EXCLUDE 127.0.0.1"
)


def is_public_ip(address: str) -> bool:
    ip = ipaddress.ip_address(address.strip("[]").split("%", 1)[0])
    mapped = getattr(ip, "ipv4_mapped", None)
    ip = mapped or ip
    # is_global is also False for shared addresses such as 100.64.0.0/10
    return ip.is_global and not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified
    )


def validate_and_resolve_url(raw_url: str) -> str:
    """Validate public URLs with SSRF protection while allowing built-in /demo/* routes and normalizing bare domains."""
    url = raw_url.strip()
    if not url:
        raise PageLoadError("Target URL is required.")

    if url.startswith("/demo/"):
        path = url.split("?", 1)[0].rstrip("/")
        if path not in ALLOWED_DEMO_PATHS:
            raise PageLoadError(f"Unknown built-in demo route: {path}")
        return f"{settings.local_demo_base}{path}"

    lower = url.lower()
    if "://" not in url and not lower.startswith(("javascript:", "file:", "data:", "vbscript:", "mailto:", "tel:")) and " " not in url:
        # Auto-prepend https:// for bare domains like "example.com" or "example.com/pricing"
        url = f"https://{url}"

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise PageLoadError("Only http:// and https:// URLs (or built-in /demo/* presets) are supported.")
    if not parsed.hostname:
        raise PageLoadError("Invalid URL hostname.")

    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1") or host.endswith(".local") or host.endswith(".internal"):
        raise PageLoadError("Localhost and internal network addresses are blocked for security. Use a public URL or built-in demo.")

    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise PageLoadError(f"We cannot find the site {host}. Check the address.") from exc

    for info in infos:
        ip_str = info[4][0]
        if not is_public_ip(ip_str):
            raise PageLoadError(f"Blocked non-public IP address ({ip_str}) for SSRF protection.")

    return url
