from __future__ import annotations

import re

MAX_PATCH_BYTES = 65_536

_CSS_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
_CSS_STRING_RE = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')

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

_CSS_ESCAPE_RE = re.compile(r"\\(?:([0-9a-fA-F]{1,6})\s?|(.))", re.DOTALL)
_CSS_LOAD_RE = re.compile(r"@import\b|\bsrc\s*\(|image-set\s*\(", re.IGNORECASE)
_CSS_URL_RE = re.compile(r"url\s*\(\s*['\"]?\s*([^\s'\")]{0,20})", re.IGNORECASE)


def loads_a_file(css: str) -> bool:
    """A selector such as input[value^="a"] with a picture can send the content of a page to another server."""

    def character(m: re.Match[str]) -> str:
        code = int(m[1], 16) if m[1] else 0
        return m[2] or (chr(code) if 0 < code <= 0x10FFFF else "?")

    # Read it with and without comments: a string can hold "/*" and hide the rule after it
    for text in (css, _CSS_COMMENT_RE.sub("", css)):
        plain = _CSS_ESCAPE_RE.sub(character, text)
        if _CSS_LOAD_RE.search(plain) or any(not t.lower().startswith(("data:", "#")) for t in _CSS_URL_RE.findall(plain)):
            return True
    return False


_FORBIDDEN_JS_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bdocument\.write(?:ln)?\s*\("), "document.write() is forbidden"),
    (re.compile(r"\b(?:window\.)?location\.(?:href|assign|replace|reload)\b"), "page navigation via location is forbidden"),
    (re.compile(r"\blocation\s*=(?!=)"), "page redirect via location is forbidden"),
    (re.compile(r"\b(?:window|self|globalThis|top|parent|frames|document|navigator)\s*(?:\?\.)?\["), "computed access to browser globals is forbidden"),
    (re.compile(r"\bimport\s*\("), "dynamic import() is forbidden"),
    (re.compile(r"\bnew\s+Image\b"), "network requests through Image are forbidden"),
    (re.compile(r"createElement(?:NS)?\s*\([^)]*['\"`](?:script|iframe|object|embed|link|base|form)['\"`]", re.IGNORECASE), "adding script, frame, link, or form elements is forbidden"),
    (re.compile(r"\binsertAdjacentHTML\b|\bcreateContextualFragment\b|\bsetHTMLUnsafe\b|\bDOMParser\b"), "HTML parsing is forbidden (use createElement and textContent)"),
    (re.compile(r"['\"`](?:src|srcset|action|formaction|srcdoc|on[a-z]+)['\"`]\s*,", re.IGNORECASE), "setting resource, form, or inline handler attributes is forbidden"),
    (re.compile(r"\.(?:src|srcset|action|srcdoc)\s*=(?!=)"), "changing a resource or form target is forbidden"),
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
        if loads_a_file(css):
            violations.append("CSS loads an external resource")

    if js.strip():
        # Read the raw code: removing comments first would let a string such as "/*" hide a forbidden call
        for pat, reason in _FORBIDDEN_JS_PATTERNS:
            if pat.search(js):
                violations.append(reason)

    return len(violations) == 0, violations, css, js
