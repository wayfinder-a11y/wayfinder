from __future__ import annotations

import re

MAX_PATCH_BYTES = 65_536

_CSS_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
_CSS_STRING_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
_JS_BLOCK_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
_JS_LINE_COMMENT_RE = re.compile(r"//[^\n\r]*")

_DESTRUCTIVE_CSS_RULES: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"(?:^|[},;])\s*(?:html|body|:root|\*)\s*\{[^}]*(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\s*;|\s*!|\s*\}))", re.IGNORECASE),
        "CSS attempts to hide the entire page (html/body/:root/*)",
    ),
    (
        re.compile(r"</style", re.IGNORECASE),
        "CSS contains a </style> tag breakout sequence",
    ),
    (
        re.compile(r"expression\s*\(", re.IGNORECASE),
        "CSS contains legacy expression() execution",
    ),
    (
        re.compile(r"url\s*\(\s*['\"]?\s*javascript:", re.IGNORECASE),
        "CSS contains a javascript: URL",
    ),
]

_FORBIDDEN_JS_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bdocument\.write(?:ln)?\s*\("), "document.write() is forbidden"),
    (re.compile(r"\b(?:window\.)?location\.(?:href|assign|replace|reload)\b"), "page navigation via location is forbidden"),
    (re.compile(r"\bwindow\.location\s*="), "page redirect via window.location is forbidden"),
    (re.compile(r"\bfetch\s*\("), "network fetch() is forbidden in live accessibility patches"),
    (re.compile(r"\bXMLHttpRequest\b"), "XMLHttpRequest is forbidden in live accessibility patches"),
    (re.compile(r"\bnavigator\.sendBeacon\b"), "sendBeacon() is forbidden"),
    (re.compile(r"\bWebSocket\b|\bEventSource\b"), "persistent network sockets are forbidden"),
    (re.compile(r"\beval\s*\(|\bnew\s+Function\b"), "dynamic code execution (eval/Function) is forbidden"),
    (re.compile(r"\.(?:innerHTML|outerHTML)\s*="), "raw innerHTML/outerHTML assignment is forbidden (use textContent or DOM APIs)"),
    (re.compile(r"\bdocument\.cookie\b"), "document.cookie access is forbidden"),
    (re.compile(r"\b(?:localStorage|sessionStorage)\.clear\s*\("), "clearing web storage is forbidden"),
    (re.compile(r"\bwindow\.open\s*\("), "window.open() popups are forbidden"),
    (
        re.compile(r"createElement\s*\(\s*['\"`]track|WEBVTT", re.IGNORECASE),
        "invented caption tracks are forbidden (nobody has listened to the audio, so real captions need a person)",
    ),
]


def _check_balanced_braces(css_text: str) -> bool:
    stripped = _CSS_STRING_RE.sub("", _CSS_COMMENT_RE.sub("", css_text))
    depth = 0
    for ch in stripped:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _strip_js_comments(js_text: str) -> str:
    # Remove block comments and standalone line comments without touching string literals carelessly
    out = _JS_BLOCK_COMMENT_RE.sub(" ", js_text)
    cleaned_lines: list[str] = []
    for line in out.splitlines():
        if line.lstrip().startswith("//"):
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines)


def validate_patch_safety(css_patch: str, js_patch: str) -> tuple[bool, list[str], str, str]:
    """Static safety validator for Gemini-generated live DOM accessibility patches.

    Returns (is_safe, violations, css_patch, js_patch).
    """
    css = css_patch or ""
    js = js_patch or ""
    violations: list[str] = []

    if len(css.encode("utf-8")) > MAX_PATCH_BYTES:
        violations.append(f"CSS patch exceeds {MAX_PATCH_BYTES} byte limit")
    if len(js.encode("utf-8")) > MAX_PATCH_BYTES:
        violations.append(f"JS patch exceeds {MAX_PATCH_BYTES} byte limit")

    if css.strip():
        if not _check_balanced_braces(css):
            violations.append("CSS patch has unbalanced curly braces")
        css_no_comments = _CSS_COMMENT_RE.sub("", css)
        for pat, reason in _DESTRUCTIVE_CSS_RULES:
            if pat.search(css_no_comments):
                violations.append(reason)

    if js.strip():
        js_no_comments = _strip_js_comments(js)
        for pat, reason in _FORBIDDEN_JS_PATTERNS:
            if pat.search(js_no_comments):
                violations.append(reason)

    return len(violations) == 0, violations, css, js
