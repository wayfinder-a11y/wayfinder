from __future__ import annotations

import base64
import hashlib
import json
import re
from typing import Any
from urllib.parse import urlparse

from app.models import AuthConfig, DOMProbeFacts, DOMProbeIssue

FORBIDDEN_HEADERS = {"host", "content-length", "transfer-encoding", "connection", "upgrade"}
_SECRET_KEY_RE = re.compile(r"^[A-Z0-9_]{1,40}$")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_]{1,40})\s*\}\}")


def origin_tuple(url: str) -> tuple[str, str, int]:
    """Return normalized (scheme, hostname, port) for strict origin isolation checks."""
    parsed = urlparse((url or "").strip())
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if parsed.port is not None:
        port = parsed.port
    else:
        port = 443 if scheme == "https" else 80
    return (scheme, host, port)


def origin_string(url: str) -> str:
    """Return canonical scheme://host[:port] origin string for cookies and storage guards."""
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return ""
    scheme, host, port = origin_tuple(url)
    default_port = 443 if scheme == "https" else 80
    if port == default_port:
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def is_same_site(url: str, site: str) -> bool:
    """The same scheme or https, and the same host, a part of it, or the host above it."""
    (scheme, host, _), (site_scheme, site_host, _) = origin_tuple(url), origin_tuple(site)
    if not host or not site_host or scheme not in (site_scheme, "https"):
        return False
    return host == site_host or host.endswith("." + site_host) or (site_host.endswith("." + host) and "." in host)


class SecretVault:
    """In-memory ephemeral secret & auth store. Never logs or exposes raw values to Gemini."""

    def __init__(self, config: AuthConfig | None) -> None:
        cfg = config or AuthConfig()

        # 1. Sanitize custom HTTP headers + optional Basic Auth
        headers: dict[str, str] = {}
        for k, v in (cfg.headers or {}).items():
            ck = (k or "").strip()
            cv = str(v or "").strip()
            if not ck or not cv:
                continue
            if ck.lower() in FORBIDDEN_HEADERS:
                continue
            headers[ck] = cv

        basic_u = (cfg.basic_username or "").strip()
        basic_p = str(cfg.basic_password or "")
        if basic_u or basic_p:
            token = base64.b64encode(f"{basic_u}:{basic_p}".encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {token}"

        self.headers: dict[str, str] = headers
        self.cookie_header: str = (cfg.cookie_header or "").strip()
        self.local_storage: dict[str, str] = {
            str(k).strip(): str(v) for k, v in (cfg.local_storage or {}).items() if str(k).strip()
        }
        self.session_storage: dict[str, str] = {
            str(k).strip(): str(v) for k, v in (cfg.session_storage or {}).items() if str(k).strip()
        }

        # 2. Normalize {{SECRET_NAME}} vault entries
        secrets: dict[str, str] = {}
        for k, v in (cfg.secrets or {}).items():
            norm_k = str(k or "").strip().upper()
            sv = str(v or "")
            if norm_k and sv and _SECRET_KEY_RE.match(norm_k):
                secrets[norm_k] = sv
        self.secrets: dict[str, str] = secrets

        # 3. Precompute redaction needles (len >= 4, longest first)
        raw_values: list[str] = []
        raw_values.extend(self.headers.values())
        for hv in list(self.headers.values()):
            if " " in hv:
                raw_values.append(hv.split(" ", 1)[1].strip())
        if basic_p:
            raw_values.append(basic_p)
        for ck in self.parsed_cookies():
            raw_values.append(ck["value"])
        raw_values.extend(self.local_storage.values())
        raw_values.extend(self.session_storage.values())
        raw_values.extend(self.secrets.values())

        uniq = {val for val in raw_values if isinstance(val, str) and len(val) >= 4}
        self._redaction_needles: list[str] = sorted(uniq, key=len, reverse=True)

    def parsed_cookies(self) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        if not self.cookie_header:
            return out
        for part in self.cookie_header.split(";"):
            seg = part.strip()
            if not seg or "=" not in seg:
                continue
            name, val = seg.split("=", 1)
            name = name.strip()
            val = val.strip()
            if name:
                out.append({"name": name, "value": val})
        return out

    def has_any(self) -> bool:
        return bool(
            self.headers
            or self.parsed_cookies()
            or self.local_storage
            or self.session_storage
            or self.secrets
        )

    def placeholder_names(self) -> list[str]:
        return sorted(self.secrets.keys())

    def summary(self) -> str:
        parts: list[str] = []
        if self.headers:
            parts.append(f"{len(self.headers)} header{'s' if len(self.headers) != 1 else ''}")
        cookies = self.parsed_cookies()
        if cookies:
            parts.append(f"{len(cookies)} cookie{'s' if len(cookies) != 1 else ''}")
        storage_cnt = len(self.local_storage) + len(self.session_storage)
        if storage_cnt:
            parts.append(f"{storage_cnt} storage key{'s' if storage_cnt != 1 else ''}")
        if self.secrets:
            parts.append(f"{len(self.secrets)} secret{'s' if len(self.secrets) != 1 else ''}")
        return " · ".join(parts)

    def resolve_text(self, text: str) -> tuple[str, bool, str]:
        """Substitute {{KEY}} placeholders right before typing. Never returns raw values in display."""
        raw = str(text or "")
        had_secret = False

        def _repl(match: re.Match[str]) -> str:
            nonlocal had_secret
            key = match.group(1).upper()
            if key in self.secrets:
                had_secret = True
                return self.secrets[key]
            return match.group(0)

        resolved = _PLACEHOLDER_RE.sub(_repl, raw)
        if had_secret:
            return resolved, True, f"{raw} (masked)"
        return resolved, False, raw

    def redact(self, text: str) -> str:
        if not text or not self._redaction_needles:
            return text
        out = text
        for needle in self._redaction_needles:
            if needle in out:
                out = out.replace(needle, "[REDACTED]")
        return out

    def redact_probe(self, probe: DOMProbeFacts) -> DOMProbeFacts:
        if not self._redaction_needles:
            return probe
        redacted_issues = [
            DOMProbeIssue(
                **{
                    **issue.model_dump(),
                    "detail": self.redact(issue.detail),
                    "text": self.redact(issue.text),
                }
            )
            for issue in probe.issues
        ]
        return probe.model_copy(
            update={
                "active_name": self.redact(probe.active_name),
                "aria_snapshot": self.redact(probe.aria_snapshot),
                "compact_html": self.redact(probe.compact_html),
                "visible_text_excerpt": self.redact(probe.visible_text_excerpt),
                "issues": redacted_issues,
                "unlisted": [],
            }
        )

    def fingerprint(self, target_origin: str) -> str:
        if not self.has_any():
            return ""
        payload: dict[str, Any] = {
            "origin": target_origin,
            "headers": sorted(self.headers.items()),
            "cookies": sorted((c["name"], c["value"]) for c in self.parsed_cookies()),
            "local_storage": sorted(self.local_storage.items()),
            "session_storage": sorted(self.session_storage.items()),
            "secrets": sorted(self.secrets.items()),
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:20]
