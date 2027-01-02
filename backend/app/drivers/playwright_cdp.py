from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
import logging
import socket
import time
from collections.abc import Awaitable
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import Browser, BrowserContext, CDPSession, Page, Playwright, async_playwright
from playwright.async_api import TimeoutError as PlaywrightTimeoutError

from app.auth_secrets import SecretVault, origin_string, origin_tuple
from app.config import settings
from app.control_rules import CONTROL_RULES_JS
from app.flash_guard import FLASH_GUARD_JS, FLASH_PROBE_JS
from app.models import DOMProbeFacts, DOMProbeIssue, DeviceProfile, KeyboardAuditSummary, PersonaId, Point, Rect
from app.patch_safety import validate_patch_safety
from app.personas import apply_motor_tremor
from app.protocols.browser import FrameCallback
from app.voice_control import VoiceControl, command_feedback

logger = logging.getLogger(__name__)

# A script that we run in a page normally ends in less than a second
PAGE_SCRIPT_LIMIT_S = 8.0
VOICE_LIMIT_S = 12.0

DEVICE_PROFILES: dict[str, dict[str, Any]] = {
    "desktop": {
        "width": settings.viewport_width,
        "height": settings.viewport_height,
        "is_mobile": False,
        "has_touch": False,
        "user_agent": None,
    },
    "mobile": {
        "width": 390,
        "height": 844,
        "is_mobile": True,
        "has_touch": True,
        "user_agent": (
            "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
            "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
        ),
    },
}


ALLOWED_DEMO_PATHS = {"/demo/checkout", "/demo/civic-portal", "/demo/saas-billing", "/demo/media-hub"}

PLAYWRIGHT_KEY_MAP = {
    "return": "Enter",
    "enter": "Enter",
    "tab": "Tab",
    "escape": "Escape",
    "esc": "Escape",
    "space": "Space",
    " ": "Space",
    "backspace": "Backspace",
    "delete": "Delete",
    "control": "Control",
    "ctrl": "Control",
    "shift": "Shift",
    "alt": "Alt",
    "meta": "Meta",
    "arrowdown": "ArrowDown",
    "down": "ArrowDown",
    "arrowup": "ArrowUp",
    "up": "ArrowUp",
    "arrowleft": "ArrowLeft",
    "left": "ArrowLeft",
    "arrowright": "ArrowRight",
    "right": "ArrowRight",
    "home": "Home",
    "end": "End",
    "pageup": "PageUp",
    "pagedown": "PageDown",
}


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


# Selector that still finds the element after a reload, so that patches and source diffs can use it
STABLE_SELECTOR_JS = r"""
  function selectorFor(el) {
    if (!el || el.nodeType !== 1) return "";
    const unique = (sel) => document.querySelectorAll(sel).length === 1;
    const ownName = (node) => {
      if (node.id) return `#${CSS.escape(node.id)}`;
      for (const cls of node.classList) {
        if (/^(wf-|is-|has-|js-)|^(active|open|selected|current|hover|focus|disabled|hidden|show|on)$/.test(cls)) continue;
        if (unique(`.${CSS.escape(cls)}`)) return `.${CSS.escape(cls)}`;
      }
      return "";
    };
    // Walk up to the nearest element with its own name, and describe the path down by position
    const path = [];
    for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
      const name = ownName(node);
      if (name) return [name, ...path].join(" > ");
      const tag = node.tagName.toLowerCase();
      if (!node.parentElement || tag === "body") return [tag, ...path].join(" > ");
      const same = Array.from(node.parentElement.children).filter((c) => c.tagName === node.tagName);
      path.unshift(same.length > 1 ? `${tag}:nth-of-type(${same.indexOf(node) + 1})` : tag);
    }
    return path.join(" > ");
  }
"""


DOM_PROBE_SCRIPT = r"""
() => {
  const vw = window.innerWidth || 1280;
  const vh = window.innerHeight || 800;

  function parseRGB(str) {
    if (!str) return null;
    const m = str.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/);
    if (!m) return null;
    return { r: +m[1], g: +m[2], b: +m[3], a: m[4] === undefined ? 1 : +m[4] };
  }

  function luminance(c) {
    const f = (v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
  }

  function contrastRatio(fg, bg) {
    const l1 = luminance(fg);
    const l2 = luminance(bg);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
  }

  function blend(top, under) {
    const mix = (k) => top[k] * top.a + under[k] * (1 - top.a);
    return { r: mix("r"), g: mix("g"), b: mix("b"), a: 1 };
  }

  // Solid color behind the element, or null when it cannot be known (image, gradient, unsupported color syntax)
  function effectiveBg(el) {
    const layers = [];
    for (let cur = el; cur && cur.nodeType === 1; cur = cur.parentElement) {
      const st = getComputedStyle(cur);
      if (st.backgroundImage !== "none") return null;
      const c = parseRGB(st.backgroundColor);
      if (!c) return null;
      if (c.a > 0) layers.push(c);
      if (c.a === 1) break;
    }
    return layers.reduceRight((under, top) => blend(top, under), { r: 255, g: 255, b: 255, a: 1 });
  }

  // Contrast result for an element that owns text, or null when it passes, is exempt, or cannot be measured
  function contrastFailure(el) {
    if (el.closest("[disabled], [aria-disabled='true']")) return null;
    const st = getComputedStyle(el);
    const fg = parseRGB(st.color);
    const bg = effectiveBg(el);
    if (!fg || !bg) return null;
    let opacity = 1;
    for (let cur = el; cur; cur = cur.parentElement) {
      const cs = getComputedStyle(cur);
      // A fading animation changes the value on each frame, so measure animated elements at full opacity
      if (cs.animationName === "none") opacity *= parseFloat(cs.opacity);
    }
    const solid = blend(fg, bg);
    fg.a *= opacity;
    const px = parseFloat(st.fontSize);
    const isLarge = px >= 24 || (px >= 18.66 && parseInt(st.fontWeight, 10) >= 700);
    const required = isLarge ? 3 : 4.5;
    const ratio = contrastRatio(blend(fg, bg), bg);
    return ratio < required ? { ratio, required, readable: readableColor(solid, opacity, bg, required) } : null;
  }

  // The nearest color of the same hue that passes, or "" when a color change alone cannot fix the text
  function readableColor(start, opacity, bg, required) {
    for (const end of luminance(bg) > 0.18 ? [0, 255] : [255, 0]) {
      for (let step = 1; step <= 20; step++) {
        const mix = (k) => Math.round(start[k] + ((end - start[k]) * step) / 20);
        const c = { r: mix("r"), g: mix("g"), b: mix("b"), a: opacity };
        if (contrastRatio(blend(c, bg), bg) >= required + 0.1) {
          return "#" + [c.r, c.g, c.b].map((v) => v.toString(16).padStart(2, "0")).join("");
        }
      }
    }
    return "";
  }

  function isVisible(el) {
    if (!el || el.nodeType !== 1) return false;
    const st = getComputedStyle(el);
    if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.bottom > 0 && r.right > 0 && r.top < vh && r.left < vw;
  }

  function accessibleName(el) {
    if (!el) return "";
    const aria = el.getAttribute("aria-label");
    if (aria && aria.trim()) return aria.trim();
    const labelledBy = el.getAttribute("aria-labelledby");
    if (labelledBy) {
      const parts = labelledBy.split(/\s+/).map((id) => document.getElementById(id)?.innerText?.trim() || "").filter(Boolean);
      if (parts.length) return parts.join(" ");
    }
    if (el.id) {
      const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (lbl && lbl.innerText.trim()) return lbl.innerText.trim();
    }
    const parentLabel = el.closest("label");
    if (parentLabel && parentLabel.innerText.trim()) return parentLabel.innerText.trim();
    const alt = el.getAttribute("alt");
    if (alt && alt.trim()) return alt.trim();
    const txt = (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
    return txt.slice(0, 80);
  }

/*STABLE_SELECTOR*/
/*CONTROL_RULES*/
  function toRect(r) {
    return { x: Math.round(r.left), y: Math.round(r.top), width: Math.round(r.width), height: Math.round(r.height) };
  }

  // Tag visible notable elements deterministically
  let counter = 1;
  const CONTROLS = "a, button, input, select, textarea, [role], [onclick], [tabindex]";
  // A pointer cursor marks a custom control on any site. Children inherit the cursor, so keep the outermost element.
  const looksClickable = (el) =>
    getComputedStyle(el).cursor === "pointer" && (!el.parentElement || getComputedStyle(el.parentElement).cursor !== "pointer");
  const all = Array.from(document.querySelectorAll("body *"))
    .slice(0, 4000)
    .filter((el) => el.matches(CONTROLS) || looksClickable(el))
    .slice(0, 320);
  const targets = all.filter((el) => isVisible(el) && (NATIVE_CONTROL.test(el.tagName) || el.hasAttribute("onclick") || getComputedStyle(el).cursor === "pointer"));
  const found = [];
  const seenIssueKeys = new Set();
  const MAX_ISSUES = 45;
  const MAX_PER_KIND = 8;

  function addIssue(el, kind, detail, extra = {}) {
    const target = el && el.nodeType === 1 ? el : document.body;
    if (!target.getAttribute("data-wf-id")) {
      target.setAttribute("data-wf-id", `wf-${counter++}`);
    }
    const wfId = target.getAttribute("data-wf-id");
    const key = `${wfId}:${kind}`;
    if (seenIssueKeys.has(key) || found.length >= 400) return;
    seenIssueKeys.add(key);
    const r = target.getBoundingClientRect();
    found.push({
      wf_id: wfId,
      selector: selectorFor(target),
      tag: target.tagName.toLowerCase(),
      kind,
      detail,
      rect: toRect(r),
      text: (target.innerText || target.getAttribute("placeholder") || "").replace(/\s+/g, " ").trim().slice(0, 60),
      look: `${kind}|${target.tagName}|${target.getAttribute("class") || target.id}`,
      ...extra,
    });
  }

  // Keep the list short, but never let repeated items (30 calendar cells) hide a different one (the submit button)
  function selectIssues() {
    const lookCounts = new Map();
    for (const issue of found) {
      issue.nth = (lookCounts.get(issue.look) || 0) + 1;
      lookCounts.set(issue.look, issue.nth);
    }
    const kindCounts = Object.create(null);
    const kept = new Set();
    for (const issue of [...found].sort((a, b) => a.nth - b.nth)) {
      if (kept.size >= MAX_ISSUES) break;
      if ((kindCounts[issue.kind] || 0) >= MAX_PER_KIND) continue;
      kindCounts[issue.kind] = (kindCounts[issue.kind] || 0) + 1;
      kept.add(issue);
    }
    return found
      .filter((issue) => kept.has(issue))
      .map(({ look, nth, ...issue }) => {
        const total = lookCounts.get(look);
        return nth === 1 && total > 1 ? { ...issue, detail: `${issue.detail} The page has ${total} elements like this.` } : issue;
      });
  }

  for (const el of all) {
    if (!el.getAttribute("data-wf-id")) {
      el.setAttribute("data-wf-id", `wf-${counter++}`);
    }
    if (!isVisible(el)) continue;

    const tag = el.tagName.toLowerCase();
    const st = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    const role = el.getAttribute("role") || "";
    const isNativeInteractive = NATIVE_CONTROL.test(tag);
    const hasClick = el.hasAttribute("onclick") || typeof el.onclick === "function" || st.cursor === "pointer";

    // 1. Non-semantic clickable div/span missing keyboard tabindex
    if (!isNativeInteractive && hasClick && !keyboardUsesAnotherElement(el) && !el.hasAttribute("tabindex")) {
      addIssue(el, "non_semantic_clickable", `<${tag}> looks/acts clickable (${selectorFor(el)}) but has no tabindex or keyboard handler (WCAG 2.1.1).`);
    }

    // 2. Unlabeled interactive control (empty or single symbol like ×, ›, ‹)
    if (isNativeInteractive || hasClick || role) {
      const name = accessibleName(el) || nameWithoutText(el);
      const symbolOnly = /^[×xX›‹<>+−\-•·✕✖]+$/.test(name);
      if (tag === "input" && !inputHasName(el)) {
        addIssue(el, "unlabeled_control", `Input ${selectorFor(el)} relies on placeholder only with no programmatic <label> (WCAG 3.3.2 / 4.1.2).`);
      } else if ((tag === "button" || hasClick) && (!name || symbolOnly)) {
        addIssue(el, "unlabeled_control", `Interactive control ${selectorFor(el)} has missing or icon-only accessible name "${name}" (WCAG 4.1.2).`);
      }
    }

    // 2b. Visible words that are not in the accessible name (WCAG 2.5.3): voice control cannot find the control
    if (el.hasAttribute("aria-label") || el.hasAttribute("aria-labelledby")) {
      const words = (s) => (s || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
      const shown = words(tag === "input" || tag === "select" || tag === "textarea" ? el.labels?.[0]?.innerText : el.innerText);
      const isControl = isNativeInteractive || /^(button|link|checkbox|radio|switch|menuitem|tab|option)$/.test(role);
      if (isControl && shown.length > 1 && shown.length <= 60 && !words(accessibleName(el)).includes(shown)) {
        addIssue(el, "label_in_name", `Control ${selectorFor(el)} shows "${shown}" but its accessible name is "${accessibleName(el)}", so the voice command "click ${shown}" does not work (WCAG 2.5.3).`);
      }
    }

    // 3. Undersized hit target (<24x24px), with the spacing and inline exceptions of WCAG 2.5.8
    const sizeProblem = isNativeInteractive || hasClick ? targetSizeProblem(el, targets) : "";
    if (sizeProblem) {
      const size = `${Math.round(r.width)}×${Math.round(r.height)}px`;
      const why = sizeProblem === "crowded" ? "below 24×24px minimum (WCAG 2.5.8)" : "hard to hit with a tremor; 24×24px or more is easier (WCAG 2.5.8 allows it because of the free space around it)";
      addIssue(el, "tiny_target", `Target ${selectorFor(el)} is ${size}, ${why}.`);
    }

    // 4. Positive tabindex trap
    const ti = parseInt(el.getAttribute("tabindex") || "0", 10);
    if (ti > 0) {
      addIssue(el, "focus_trap", `Element ${selectorFor(el)} uses positive tabindex="${ti}", disrupting natural focus order (WCAG 2.4.3).`);
    }

    // 6. Explicitly suppressed focus outline on focused control
    if ((isNativeInteractive || hasClick) && (st.outlineStyle === "none" || parseFloat(st.outlineWidth) === 0) && st.boxShadow === "none") {
      if (document.activeElement === el) {
        addIssue(el, "focus_outline_hidden", `Focused control ${selectorFor(el)} hides its visible focus ring (WCAG 2.4.7).`);
      }
    }
  }

  // 5. Low text contrast on every visible element that owns text (WCAG 1.4.3)
  const textOwners = new Set();
  const textWalker = document.createTreeWalker(document.body || document.documentElement, NodeFilter.SHOW_TEXT);
  for (let n = textWalker.nextNode(), i = 0; n && i < 4000 && textOwners.size < 600; n = textWalker.nextNode(), i++) {
    if (n.data.trim()) textOwners.add(n.parentElement);
  }
  for (const el of textOwners) {
    if (/^(script|style|noscript|template|option)$/i.test(el.tagName) || !isVisible(el)) continue;
    const fail = contrastFailure(el);
    if (fail) {
      addIssue(el, "low_contrast", `Text in ${selectorFor(el)} has contrast ${fail.ratio.toFixed(2)}:1 (needs ${fail.required}:1, WCAG 1.4.3).`, { readable_color: fail.readable });
    }
  }

  // 7. Missing image alt text (WCAG 1.1.1)
  for (const img of Array.from(document.querySelectorAll("img")).slice(0, 120)) {
    if (!isVisible(img)) continue;
    const r = img.getBoundingClientRect();
    if (r.width < 24 || r.height < 24) continue;
    if (img.getAttribute("role") === "presentation" || img.getAttribute("aria-hidden") === "true") continue;
    if (!img.hasAttribute("alt")) {
      addIssue(img, "missing_alt", `Image ${selectorFor(img)} is missing an alt attribute (WCAG 1.1.1).`);
    }
  }

  // 8. Missing <main> landmark (WCAG 1.3.1 / 2.4.1)
  if (!document.querySelector("main, [role='main']")) {
    addIssue(document.body, "missing_landmark", "Page is missing a semantic <main> or role='main' landmark (WCAG 1.3.1 / 2.4.1).");
  }

  // 9. Missing <html lang> or <title> (WCAG 3.1.1 / 2.4.2)
  const docLang = (document.documentElement.getAttribute("lang") || "").trim();
  const docTitle = (document.title || "").trim();
  if (!docLang) {
    addIssue(document.documentElement, "missing_lang_or_title", "Document <html> is missing a valid lang attribute (WCAG 3.1.1).");
  }
  if (!docTitle) {
    addIssue(document.body, "missing_lang_or_title", "Document is missing a descriptive <title> element (WCAG 2.4.2).");
  }

  // 10. Heading hierarchy (missing h1 or skipped levels e.g. h1 -> h3; honors WAI-ARIA role="heading" + aria-level) (WCAG 1.3.1 / 2.4.6)
  const headingLevel = (el) => {
    const ariaLvl = parseInt(el.getAttribute("aria-level") || "", 10);
    if (!isNaN(ariaLvl) && ariaLvl >= 1 && ariaLvl <= 6) return ariaLvl;
    const tagLvl = parseInt(el.tagName[1], 10);
    return isNaN(tagLvl) ? null : tagLvl;
  };
  const headings = Array.from(document.querySelectorAll("h1, h2, h3, h4, h5, h6, [role='heading'][aria-level]")).filter((h) => isVisible(h) && headingLevel(h) !== null);
  if (headings.length > 0) {
    const hasH1 = headings.some((h) => headingLevel(h) === 1);
    if (!hasH1) {
      addIssue(headings[0], "heading_hierarchy", `Page has ${headings.length} heading(s) starting at <${headings[0].tagName.toLowerCase()}> (level ${headingLevel(headings[0])}) but no visible <h1> (WCAG 1.3.1 / 2.4.6).`, { heading_level: 1 });
    }
    let prevLvl = 0;
    for (const h of headings) {
      const lvl = headingLevel(h);
      if (prevLvl > 0 && lvl > prevLvl + 1) {
        addIssue(h, "heading_hierarchy", `Heading jumps from level ${prevLvl} directly to level ${lvl} (${selectorFor(h)}) (WCAG 1.3.1 / 2.4.6).`, { heading_level: prevLvl + 1 });
      }
      prevLvl = lvl;
    }
  }

  // 11. Duplicate non-empty IDs (WCAG 4.1.2)
  const idMap = new Map();
  for (const el of Array.from(document.querySelectorAll("[id]")).slice(0, 600)) {
    const idVal = (el.id || "").trim();
    if (!idVal) continue;
    idMap.set(idVal, (idMap.get(idVal) || 0) + 1);
  }
  for (const [idVal, count] of idMap.entries()) {
    if (count > 1) {
      const first = document.getElementById(idVal);
      addIssue(first || document.body, "duplicate_id", `Duplicate id="${idVal}" appears ${count} times, breaking labels and ARIA references (WCAG 4.1.2).`);
    }
  }

  // 12. Broken aria-labelledby, aria-describedby, or label[for] references (WCAG 4.1.2)
  for (const el of Array.from(document.querySelectorAll("[aria-labelledby], [aria-describedby]")).slice(0, 200)) {
    for (const attr of ["aria-labelledby", "aria-describedby"]) {
      const rawRef = (el.getAttribute(attr) || "").trim();
      if (!rawRef) continue;
      const missing = rawRef.split(/\s+/).filter((rid) => rid && !document.getElementById(rid));
      if (missing.length > 0) {
        addIssue(el, "broken_aria_ref", `${selectorFor(el)} ${attr} references missing ID(s): ${missing.join(", ")} (WCAG 4.1.2).`);
      }
    }
  }
  for (const lbl of Array.from(document.querySelectorAll("label[for]")).slice(0, 120)) {
    const targetId = (lbl.getAttribute("for") || "").trim();
    if (targetId && !document.getElementById(targetId)) {
      addIssue(lbl, "broken_aria_ref", `<label for="${targetId}"> points to a nonexistent element ID (WCAG 4.1.2 / 3.3.2).`);
    }
  }

  // 13. Color-only indicator (prose links without underline/border & <3:1 vs parent text, or bare status dots) (WCAG 1.4.1)
  for (const a of Array.from(document.querySelectorAll("p a, li a")).slice(0, 100)) {
    if (!isVisible(a) || !a.parentElement) continue;
    const ast = getComputedStyle(a);
    const pst = getComputedStyle(a.parentElement);
    const hasUnderline = ast.textDecorationLine.includes("underline") || parseFloat(ast.borderBottomWidth) >= 1;
    if (!hasUnderline) {
      const fg = parseRGB(ast.color);
      const pfg = parseRGB(pst.color);
      if (fg && pfg && contrastRatio(fg, pfg) < 3.0) {
        addIssue(a, "color_only_indicator", `Inline link "${(a.innerText || "").trim().slice(0, 32)}" relies on color alone (<3:1 contrast vs surrounding text, no underline) (WCAG 1.4.1).`);
      }
    }
  }
  // A dot has a symbol when it holds text, an icon, or generated text such as "✓".
  function dotHasSymbol(dot) {
    if ((dot.textContent || "").trim() || dot.querySelector("svg, img")) return true;
    return ["::before", "::after"].some((part) => /[^\s"']/.test(getComputedStyle(dot, part).content.replace(/^(none|normal)$/, "")));
  }
  const colorDots = new Set(
    Array.from(document.querySelectorAll(".legend-dot, [data-status-color]")).slice(0, 40).filter((dot) => isVisible(dot) && !dotHasSymbol(dot))
  );
  // Any page: small round marks in two or more strong colors, each alone in its box. Text beside the mark gives the meaning.
  // Two or more marks in one box are decoration, for example a picture of window buttons.
  const loneMarks = [];
  for (const el of Array.from(document.querySelectorAll("span, i, b, em, div, td")).slice(0, 3000)) {
    if (el.childElementCount || !el.parentElement || (el.textContent || "").trim()) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 5 || r.width > 24 || Math.abs(r.width - r.height) > 2 || !isVisible(el)) continue;
    const st = getComputedStyle(el);
    const bg = parseRGB(st.backgroundColor);
    if (!bg || bg.a < 0.5 || Math.max(bg.r, bg.g, bg.b) - Math.min(bg.r, bg.g, bg.b) < 60) continue;
    if (!/%$/.test(st.borderTopLeftRadius) && parseFloat(st.borderTopLeftRadius) < r.width / 3) continue;
    if (el.parentElement.childElementCount > 1 || (el.parentElement.innerText || "").trim() || dotHasSymbol(el)) continue;
    loneMarks.push({ el, color: `${bg.r},${bg.g},${bg.b}` });
  }
  if (new Set(loneMarks.map((m) => m.color)).size >= 2) {
    for (const m of loneMarks.slice(0, 40)) colorDots.add(m.el);
  }
  for (const dot of colorDots) {
    addIssue(dot, "color_only_indicator", `Status indicator ${selectorFor(dot)} appears color-only with no text symbol or icon (WCAG 1.4.1).`);
  }

  // A track counts only when it can hold real captions. An empty inline file would hide the problem, not solve it.
  function hasCaptions(media) {
    return Array.from(media.querySelectorAll('track[kind="captions"], track[kind="subtitles"]')).some((track) => {
      const src = (track.getAttribute("src") || "").trim();
      if (!src) return false;
      if (!/^data:/i.test(src)) return true;
      let body = src.slice(src.indexOf(",") + 1);
      try {
        body = /^data:[^,]*;base64,/i.test(src) ? atob(body) : decodeURIComponent(body);
      } catch {
        return false;
      }
      return body.includes("-->");
    });
  }

  // 14. Uncaptioned or unmuted autoplay media (WCAG 1.2.2 / 1.4.2)
  for (const vid of Array.from(document.querySelectorAll("video")).slice(0, 20)) {
    if (!isVisible(vid)) continue;
    if (!hasCaptions(vid)) {
      addIssue(vid, "uncaptioned_media", `<video> (${selectorFor(vid)}) has no real captions. A person must write or check them (WCAG 1.2.2).`);
    }
    if (vid.hasAttribute("autoplay") && !vid.hasAttribute("muted") && !vid.muted) {
      addIssue(vid, "uncaptioned_media", `<video> (${selectorFor(vid)}) autoplays without muted attribute (WCAG 1.4.2).`);
    }
  }
  for (const aud of Array.from(document.querySelectorAll("audio")).slice(0, 20)) {
    if (aud.hasAttribute("autoplay") && !aud.hasAttribute("muted") && !aud.muted) {
      addIssue(aud, "uncaptioned_media", `<audio> (${selectorFor(aud)}) autoplays without muted attribute (WCAG 1.4.2).`);
    } else if (!aud.hasAttribute("controls")) {
      addIssue(aud, "uncaptioned_media", `<audio> (${selectorFor(aud)}) lacks visible user controls (WCAG 1.4.2 / 2.1.1).`);
    }
  }

  // 14b. Flashes (WCAG 2.3.1)
/*FLASH_PROBE*/
  // 15. Uncontrolled motion (<marquee>/<blink> or infinite CSS animations) (WCAG 2.3.1 / 2.3.3)
  for (const m of Array.from(document.querySelectorAll("marquee, blink")).slice(0, 10)) {
    if (isVisible(m)) {
      addIssue(m, "uncontrolled_motion", `Deprecated <${m.tagName.toLowerCase()}> creates unstoppable moving content (WCAG 2.2.2 / 2.3.1).`);
    }
  }
  for (const el of Array.from(document.querySelectorAll("body *")).slice(0, 280)) {
    if (!isVisible(el)) continue;
    const st = getComputedStyle(el);
    if (
      st.animationName &&
      st.animationName !== "none" &&
      st.animationIterationCount === "infinite" &&
      st.animationPlayState !== "paused" &&
      parseFloat(st.animationDuration || "0") > 0 &&
      !seenIssueKeys.has(`${el.getAttribute("data-wf-id")}:flash_hazard`)
    ) {
      addIssue(el, "uncontrolled_motion", `Element ${selectorFor(el)} runs infinite animation "${st.animationName}" (${st.animationDuration}) without pause control (WCAG 2.2.2 / 2.3.3).`);
    }
  }

  // 16. Reflow overflow & zoom lock (WCAG 1.4.4 / 1.4.10)
  const devW = Math.min(vw, (window.screen && window.screen.width) || vw);
  const isMobileLike = vw <= 480 || (navigator.maxTouchPoints > 0 && devW <= 480);
  const vpMeta = document.querySelector('meta[name="viewport"]');
  if (vpMeta) {
    const content = (vpMeta.getAttribute("content") || "").toLowerCase();
    if (/user-scalable\s*=\s*(no|0)/.test(content) || /maximum-scale\s*=\s*1(\.0+)?(\b|,|$)/.test(content)) {
      addIssue(document.documentElement, "reflow_or_zoom_lock", `Viewport meta disables pinch-to-zoom ("${content.slice(0, 80)}") (WCAG 1.4.4).`);
    }
  }
  const reflowLimit = isMobileLike ? devW : window.innerWidth;
  if (document.documentElement.scrollWidth > reflowLimit + 4) {
    addIssue(
      document.documentElement,
      "reflow_or_zoom_lock",
      `Horizontal overflow detected: scrollWidth=${document.documentElement.scrollWidth}px exceeds viewport=${reflowLimit}px (WCAG 1.4.10).`,
    );
  }

  // 17. Hover-only reveal CSS rules missing :focus / :focus-within (recurses into @media/@supports/@layer) (WCAG 1.4.13 / 2.1.1)
  const hoverSelectors = [];
  const focusSelectors = [];
  let visitedRulesCount = 0;
  function visitRules(ruleList, depth) {
    if (!ruleList || depth > 3 || visitedRulesCount >= 300) return;
    for (const rule of Array.from(ruleList)) {
      if (visitedRulesCount >= 300) break;
      visitedRulesCount++;
      if (rule.cssRules && rule.cssRules.length > 0 && !rule.selectorText) {
        visitRules(rule.cssRules, depth + 1);
        continue;
      }
      if (!rule.selectorText || !rule.style) continue;
      const sel = rule.selectorText;
      const reveals =
        (rule.style.display && rule.style.display !== "none") ||
        rule.style.visibility === "visible" ||
        (rule.style.opacity && parseFloat(rule.style.opacity) > 0);
      if (!reveals) continue;
      if (sel.includes(":focus")) {
        focusSelectors.push(sel);
      } else if (sel.includes(":hover")) {
        hoverSelectors.push(sel);
      }
    }
  }
  for (const sheet of Array.from(document.styleSheets).slice(0, 12)) {
    let rules;
    try {
      rules = sheet.cssRules;
    } catch {
      continue;
    }
    visitRules(rules, 0);
  }
  for (const hsel of hoverSelectors.slice(0, 8)) {
    const base = hsel.split(":hover")[0].trim();
    const hasFocusPair = focusSelectors.some((fs) => base && fs.includes(base));
    if (!hasFocusPair && !hsel.includes(":focus")) {
      const sampleEl = (() => { try { return document.querySelector(base); } catch { return null; } })();
      addIssue(
        sampleEl || document.body,
        "hover_only_content",
        `CSS rule "${hsel.slice(0, 70)}" reveals content on :hover without a matching :focus/:focus-within rule (WCAG 1.4.13 / 2.1.1).`,
      );
    }
  }

  // 18. Visible <iframe> missing descriptive title (WCAG 4.1.2)
  for (const frame of Array.from(document.querySelectorAll("iframe")).slice(0, 20)) {
    if (!isVisible(frame)) continue;
    const fr = frame.getBoundingClientRect();
    if (fr.width <= 4 || fr.height <= 4) continue;
    if (frame.getAttribute("aria-hidden") === "true" || frame.getAttribute("tabindex") === "-1") continue;
    const fTitle = (frame.getAttribute("title") || frame.getAttribute("aria-label") || "").trim();
    if (!fTitle) {
      addIssue(
        frame,
        "unlabeled_control",
        `Visible <iframe> (${selectorFor(frame)}) is missing a descriptive title attribute (WCAG 4.1.2).`,
      );
    }
  }

  // 19. Open Shadow-DOM probe for Web Component barriers (unlabeled controls & missing alt)
  let shadowHostsChecked = 0;
  for (const host of Array.from(document.querySelectorAll("*"))) {
    if (!host.shadowRoot) continue;
    if (++shadowHostsChecked > 40) break;
    const sr = host.shadowRoot;
    for (const el of Array.from(sr.querySelectorAll("button, input, select, textarea, img")).slice(0, 40)) {
      const r = el.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) continue;
      const tag = el.tagName.toLowerCase();
      if (tag === "img") {
        if (!el.hasAttribute("alt")) {
          addIssue(host, "missing_alt", `Image inside shadow DOM of ${selectorFor(host)} is missing an alt attribute (WCAG 1.1.1).`);
        }
      } else {
        const type = (el.getAttribute("type") || "").toLowerCase();
        if (type === "hidden") continue;
        const name = (
          el.getAttribute("aria-label") ||
          el.getAttribute("title") ||
          el.textContent ||
          ""
        ).trim();
        if (!name) {
          addIssue(host, "unlabeled_control", `Interactive <${tag}> inside shadow DOM of ${selectorFor(host)} lacks an accessible name (WCAG 4.1.2).`);
        }
      }
    }
  }

  // 20. Focusable elements trapped inside aria-hidden="true" containers (WCAG 4.1.2 / 2.4.3)
  for (const container of Array.from(document.querySelectorAll("[aria-hidden='true']")).slice(0, 40)) {
    for (const el of Array.from(container.querySelectorAll("a[href], button, input, select, textarea, [tabindex]")).slice(0, 20)) {
      if (el.disabled) continue;
      if (el.tabIndex < 0) continue;
      const r = el.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) continue;
      const st = getComputedStyle(el);
      if (st.display === "none" || st.visibility === "hidden") continue;
      addIssue(
        el,
        "aria_hidden_focusable",
        `Focusable <${el.tagName.toLowerCase()}> (${selectorFor(el)}) is nested inside an aria-hidden="true" container (WCAG 4.1.2 / 2.4.3).`,
      );
    }
  }

  // 21–24. Mobile touch & readability usability checks (run on mobile viewports even when wide body zooms layout viewport)
  if (isMobileLike) {
    for (const el of Array.from(document.querySelectorAll("a, button, input, select, textarea, [role='button'], [onclick]")).slice(0, 160)) {
      if (!isVisible(el)) continue;
      const tag = el.tagName.toLowerCase();
      const st = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      const isInlineLink = tag === "a" && st.display === "inline" && Boolean(el.closest("p, li, dd, td, blockquote"));
      if (!isInlineLink && (r.width >= 24 && r.height >= 24) && (r.width < 44 || r.height < 44)) {
        addIssue(
          el,
          "mobile_tiny_target",
          `Mobile tap target ${selectorFor(el)} is ${Math.round(r.width)}×${Math.round(r.height)}px (<44×44px recommended touch area, WCAG 2.5.5).`,
        );
      }
      if (tag === "input" || tag === "select" || tag === "textarea") {
        const type = (el.getAttribute("type") || "").toLowerCase();
        if (type !== "hidden" && type !== "checkbox" && type !== "radio") {
          const fs = parseFloat(st.fontSize || "16");
          if (fs > 0 && fs < 16) {
            addIssue(
              el,
              "mobile_input_zoom",
              `Mobile <${tag}> (${selectorFor(el)}) uses ${fs.toFixed(1)}px font-size (<16px triggers iOS Safari auto-zoom).`,
            );
          }
          if (tag === "input" && (type === "text" || !type)) {
            const hint = `${el.getAttribute("name") || ""} ${el.getAttribute("id") || ""} ${el.getAttribute("placeholder") || ""}`.toLowerCase();
            const im = (el.getAttribute("inputmode") || "").toLowerCase();
            if (!im && /email|e-mail/.test(hint)) {
              addIssue(el, "mobile_keyboard_hint", `Email-like input ${selectorFor(el)} uses type="text" without inputmode="email".`);
            } else if (!im && /\b(phone|tel|mobile|zip|postal)\b/.test(hint)) {
              addIssue(el, "mobile_keyboard_hint", `Numeric/phone input ${selectorFor(el)} uses type="text" without inputmode="tel"/"numeric".`);
            }
          }
        }
      }
    }
    for (const txtEl of Array.from(document.querySelectorAll("p, li, label, span, a, button, small")).slice(0, 180)) {
      if (!isVisible(txtEl)) continue;
      const t = (txtEl.innerText || "").trim();
      if (!t || t.length < 3) continue;
      const fs = parseFloat(getComputedStyle(txtEl).fontSize || "14");
      if (fs > 0 && fs < 12) {
        addIssue(
          txtEl,
          "mobile_small_text",
          `Mobile text in ${selectorFor(txtEl)} is ${fs.toFixed(1)}px (<12px readability floor).`,
        );
      }
    }
  }

  // Active element telemetry
  const active = document.activeElement && document.activeElement !== document.body ? document.activeElement : null;
  let activeRect = null;
  let focusOutlineVisible = true;
  if (active) {
    if (!active.getAttribute("data-wf-id")) active.setAttribute("data-wf-id", `wf-${counter++}`);
    const ar = active.getBoundingClientRect();
    if (ar.width > 0 && ar.height > 0) activeRect = toRect(ar);
    const ast = getComputedStyle(active);
    if ((ast.outlineStyle === "none" || parseFloat(ast.outlineWidth) === 0) && ast.boxShadow === "none") {
      focusOutlineVisible = false;
    }
  }

  // Bot/CAPTCHA heuristic (never bypass — only detect to inform user)
  const title = document.title || "";
  const bodyText = (document.body?.innerText || "").replace(/\s+/g, " ").trim();
  const lower = (title + " " + bodyText.slice(0, 800)).toLowerCase();
  let isBot = false;
  let botReason = "";
  if (
    lower.includes("just a moment...") ||
    lower.includes("verify you are human") ||
    lower.includes("attention required! | cloudflare") ||
    document.querySelector("iframe[src*='recaptcha'], iframe[src*='turnstile'], iframe[src*='hcaptcha']")
  ) {
    isBot = true;
    botReason = "Target page presents an anti-bot or CAPTCHA challenge.";
  }

  // Compact DOM snapshot for Auto-Healer (strip script/svg bloat while keeping data-wf-id structure lean)
  const clone = document.documentElement.cloneNode(true);
  clone.querySelectorAll("script, noscript").forEach((s) => s.remove());
  clone.querySelectorAll("[data-wf-id]").forEach((n) => n.removeAttribute("data-wf-id"));
  clone.querySelectorAll("svg").forEach((svg) => {
    svg.querySelectorAll("path").forEach((p) => {
      if ((p.getAttribute("d") || "").length > 60) p.setAttribute("d", "...");
    });
  });
  clone.querySelectorAll("style").forEach((s) => {
    let css = (s.textContent || "").replace(/\/\*[\s\S]*?\*\//g, "").replace(/\s{2,}/g, " ").trim();
    if (css.length > 2600) css = css.slice(0, 2600) + " /* trimmed */";
    s.textContent = css;
  });
  let compactHtml = (clone.outerHTML || "").replace(/<!--[\s\S]*?-->/g, "").replace(/\n\s*\n+/g, "\n");
  if (compactHtml.length > 7200) {
    compactHtml = compactHtml.slice(0, 7200) + "\n<!-- truncated -->";
  }

  return {
    url: location.href,
    title,
    active_tag: active ? active.tagName.toLowerCase() : "body",
    active_wf_id: active ? (active.getAttribute("data-wf-id") || "") : "",
    active_selector: active ? selectorFor(active) : "body",
    active_role: active ? (active.getAttribute("role") || active.tagName.toLowerCase()) : "document",
    active_name: active ? accessibleName(active) : title,
    active_rect: activeRect,
    focus_outline_visible: focusOutlineVisible,
    compact_html: compactHtml,
    visible_text_excerpt: bodyText.slice(0, 1600),
    issues: selectIssues(),
    is_bot_challenge: isBot,
    bot_challenge_reason: botReason,
  };
}
""".replace("/*STABLE_SELECTOR*/", STABLE_SELECTOR_JS).replace("/*CONTROL_RULES*/", CONTROL_RULES_JS).replace("/*FLASH_PROBE*/", FLASH_PROBE_JS)


PATCH_OFF_JS = """() => {
  window.__wfPatchActive = false;
  window.__wfPatchObserver?.disconnect();
  window.__wfPatchObserver = null;
  document.getElementById("wf-live-patch-style")?.remove();
}"""


INJECT_PATCH_JS = """([cssText, jsText]) => {
  const errors = [];
  const countInteractive = () => {
    return Array.from(document.querySelectorAll("a, button, input, select, textarea, [role='button'], [role='switch'], [onclick]"))
      .filter((el) => {
        const st = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        return st.display !== "none" && st.visibility !== "hidden" && parseFloat(st.opacity) > 0 && r.width > 0 && r.height > 0;
      }).length;
  };
  const isBodyHidden = () => {
    if (!document.body) return true;
    const st = getComputedStyle(document.body);
    return st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0;
  };

  const baseline = {
    bodyHidden: isBodyHidden(),
    textLen: (document.body?.innerText || "").trim().length,
    interactiveCount: countInteractive(),
  };

  const prevStyle = document.getElementById("wf-live-patch-style");
  const prevCssText = prevStyle ? prevStyle.textContent : null;

  const rollback = () => {
    window.__wfPatchActive = false;
    if (window.__wfPatchObserver) {
      try { window.__wfPatchObserver.disconnect(); } catch (_) {}
      window.__wfPatchObserver = null;
    }
    const stEl = document.getElementById("wf-live-patch-style");
    if (stEl) {
      if (prevCssText === null) stEl.remove();
      else stEl.textContent = prevCssText;
    }
  };

  try {
    let styleEl = prevStyle;
    if (!styleEl) {
      styleEl = document.createElement("style");
      styleEl.id = "wf-live-patch-style";
      document.head.appendChild(styleEl);
    }
    styleEl.textContent = cssText || "";
    styleEl.disabled = false;
  } catch (e) {
    errors.push("CSS error: " + String(e));
  }

  try {
    if (window.__wfPatchObserver) {
      window.__wfPatchObserver.disconnect();
    }
    window.__wfPatchActive = true;
    window.__wfPatchApplyCount = 0;
    const runner = new Function(jsText || "");
    window.__wfPatchRunner = runner;
    runner();
    window.__wfPatchApplyCount = 1;

    // Throttled MutationObserver (150ms debounce, max 25 re-applies, paused during execution)
    let timer = null;
    const obs = new MutationObserver(() => {
      if (!window.__wfPatchActive || timer !== null) return;
      if ((window.__wfPatchApplyCount || 0) >= 25) {
        obs.disconnect();
        return;
      }
      timer = setTimeout(() => {
        timer = null;
        if (!window.__wfPatchActive) return;
        if ((window.__wfPatchApplyCount || 0) >= 25) {
          obs.disconnect();
          return;
        }
        obs.disconnect();
        try {
          window.__wfPatchRunner();
          window.__wfPatchApplyCount = (window.__wfPatchApplyCount || 0) + 1;
        } catch (_) {}
        if (window.__wfPatchActive && document.body && (window.__wfPatchApplyCount || 0) < 25) {
          obs.observe(document.body, { childList: true, subtree: true });
        }
      }, 150);
    });
    window.__wfPatchObserver = obs;
    if (document.body) {
      obs.observe(document.body, { childList: true, subtree: true });
    }
  } catch (e) {
    errors.push("JS error: " + String(e));
  }

  // Immediate post-injection regression guard
  const after = {
    bodyHidden: isBodyHidden(),
    textLen: (document.body?.innerText || "").trim().length,
    interactiveCount: countInteractive(),
  };
  const regressions = [];
  if (!baseline.bodyHidden && after.bodyHidden) {
    regressions.push("body became hidden");
  }
  if (baseline.textLen >= 40 && after.textLen < Math.floor(baseline.textLen * 0.25)) {
    regressions.push(`visible text collapsed (${baseline.textLen} -> ${after.textLen} chars)`);
  }
  if (baseline.interactiveCount >= 2 && after.interactiveCount === 0) {
    regressions.push(`all ${baseline.interactiveCount} interactive controls disappeared`);
  }

  if (errors.length > 0 || regressions.length > 0) {
    rollback();
    const details = [...errors, ...regressions.map((r) => "regression: " + r)].join("; ");
    return { ok: false, notes: "Patch rolled back: " + details };
  }

  return { ok: true, notes: "Patch injected cleanly with zero JS exceptions and no visibility regressions." };
}"""


class PlaywrightCDPSession:
    """Isolated Playwright BrowserContext + CDP Screencast session."""

    def __init__(
        self,
        context: BrowserContext,
        page: Page,
        *,
        device: DeviceProfile = "desktop",
        viewport_width: int | None = None,
        viewport_height: int | None = None,
        is_mobile: bool = False,
        auth_vault: SecretVault | None = None,
    ) -> None:
        self._context = context
        self._page = page
        self.device: DeviceProfile = device
        self.viewport_width: int = viewport_width or (390 if device == "mobile" else settings.viewport_width)
        self.viewport_height: int = viewport_height or (844 if device == "mobile" else settings.viewport_height)
        self.is_mobile: bool = is_mobile or device == "mobile"
        self._vault: SecretVault | None = auth_vault
        self._cdp: CDPSession | None = None
        self._streaming = False
        self._frame_inflight = False
        self._on_frame: FrameCallback | None = None
        self._last_css_patch: str = ""
        self._last_js_patch: str = ""
        self._patch_enabled: bool = False
        self._current_url: str = ""
        self._voice = VoiceControl(page, lambda text: self.execute_keyboard("type_text", text))

    async def _connect_cdp(self) -> CDPSession:
        if self._cdp is None:
            self._cdp = await self._context.new_cdp_session(self._page)
            self._cdp.on("Page.screencastFrame", self._handle_cdp_frame)
        return self._cdp

    async def _evaluate(self, script: str, arg: Any = None, *, retry: bool = True) -> Any:
        """Run a script in the page. When an endless loop blocks the page, stop the loop, switch the patch off, and try again."""
        cdp = await self._connect_cdp()  # connect first: a blocked page accepts no new connection
        try:
            return await asyncio.wait_for(self._page.evaluate(script, arg), PAGE_SCRIPT_LIMIT_S)
        except TimeoutError:
            logger.warning("The page did not answer in %.0f s, stopping its script", PAGE_SCRIPT_LIMIT_S)
        try:
            await self._stop_page_script(cdp)
            if not retry:
                raise TimeoutError
            return await asyncio.wait_for(self._page.evaluate(script, arg), PAGE_SCRIPT_LIMIT_S)
        except TimeoutError as exc:
            raise RuntimeError("The page is blocked by a script that does not end.") from exc

    async def _stop_page_script(self, cdp: CDPSession) -> None:
        """Stop the script that blocks the page, and switch the patch off, because the patch can be the cause."""
        await asyncio.wait_for(cdp.send("Runtime.terminateExecution"), 3)
        await asyncio.wait_for(self._page.evaluate(PATCH_OFF_JS), 3)
        self._patch_enabled = False

    async def _input(self, action: Awaitable[None], *, extra_s: float = 0) -> None:
        """Send one click or key. Playwright waits without a limit when the page starts a script that never ends."""
        cdp = await self._connect_cdp()
        try:
            await asyncio.wait_for(action, PAGE_SCRIPT_LIMIT_S + extra_s)
        except TimeoutError:
            logger.warning("The page did not answer to an input in %.0f s, stopping its script", PAGE_SCRIPT_LIMIT_S + extra_s)
            try:
                await self._stop_page_script(cdp)
            except TimeoutError as exc:
                raise RuntimeError("The page is blocked by a script that does not end.") from exc

    async def navigate(self, url: str) -> None:
        resolved = validate_and_resolve_url(url)
        self._current_url = resolved
        try:
            try:
                response = await self._page.goto(resolved, wait_until="domcontentloaded", timeout=12000)
            except Exception as first_exc:
                if "interrupted by another navigation" in str(first_exc).lower():
                    await asyncio.sleep(0.15)
                    response = await self._page.goto(resolved, wait_until="domcontentloaded", timeout=12000)
                else:
                    raise
        except Exception as exc:
            # Clear pending error-page commits (e.g. chrome-error:// after redirect loop) so session stays reusable
            try:
                await asyncio.sleep(0.12)
                await self._page.goto("about:blank", wait_until="domcontentloaded", timeout=2000)
            except Exception:
                pass
            msg = str(exc)
            low = msg.lower()
            if "err_too_many_redirects" in low:
                raise ValueError("Target site entered a redirect loop (ERR_TOO_MANY_REDIRECTS).") from exc
            if "timeout" in low:
                raise ValueError("Target site timed out after 12s while loading.") from exc
            if "err_name_not_resolved" in low:
                raise ValueError("Could not resolve target hostname (ERR_NAME_NOT_RESOLVED).") from exc
            if "err_connection_refused" in low:
                raise ValueError("Target host refused the connection (ERR_CONNECTION_REFUSED).") from exc
            if "download is starting" in low:
                raise ValueError("Target URL triggers a file download instead of an HTML web page.") from exc
            raise

        if response is not None:
            ctype = (response.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
            if ctype and ctype not in ("text/html", "application/xhtml+xml"):
                raise ValueError(
                    f"Target URL returned non-HTML content ({ctype}). Wayfinder audits HTML web pages (PDF, JSON, images, and binaries are unsupported)."
                )

        # Fast-path for built-in/static pages; polite bounded hydration settle for sparse SPAs
        try:
            await self._page.wait_for_load_state("load", timeout=2500)
        except Exception:
            pass
        await self._settle_spa_if_sparse()

    async def _settle_spa_if_sparse(self, max_wait_s: float = 2.0) -> None:
        """Wait briefly when an SPA root initially mounts empty/loading text, with ~0ms cost on normal pages."""
        try:
            snap = await self._evaluate(
                "() => ({ len: (document.body?.innerText || '').trim().length, nodes: document.querySelectorAll('body *').length })"
            )
            if snap.get("len", 0) >= 80 and snap.get("nodes", 0) >= 12:
                await asyncio.sleep(0.12)
                return
            deadline = time.monotonic() + max_wait_s
            prev_len = int(snap.get("len", 0))
            stable_ticks = 0
            while time.monotonic() < deadline:
                await asyncio.sleep(0.25)
                cur = await self._evaluate("() => (document.body?.innerText || '').trim().length")
                if cur >= 80 and cur == prev_len:
                    stable_ticks += 1
                    if stable_ticks >= 2:
                        return
                else:
                    stable_ticks = 0
                prev_len = int(cur)
        except Exception:
            await asyncio.sleep(0.15)

    async def start_stream(self, on_frame: FrameCallback) -> None:
        self._on_frame = on_frame
        await self._connect_cdp()
        if not self._streaming:
            self._streaming = True
            await self._cdp.send(
                "Page.startScreencast",
                {
                    "format": "jpeg",
                    "quality": 62,
                    "maxWidth": self.viewport_width,
                    "maxHeight": self.viewport_height,
                    "everyNthFrame": 2,
                },
            )

    def _handle_cdp_frame(self, params: dict[str, Any]) -> None:
        asyncio.create_task(self._process_cdp_frame(params))

    async def _process_cdp_frame(self, params: dict[str, Any]) -> None:
        if not self._cdp or not self._streaming:
            return
        sid = params.get("sessionId")
        try:
            await self._cdp.send("Page.screencastFrameAck", {"sessionId": sid})
        except Exception:
            return

        if self._frame_inflight or self._on_frame is None:
            return
        self._frame_inflight = True
        try:
            data = params.get("data", "")
            meta = params.get("metadata") or {}
            w = int(meta.get("deviceWidth") or self.viewport_width)
            h = int(meta.get("deviceHeight") or self.viewport_height)
            if data:
                await self._on_frame(data, w, h)
        except Exception:
            pass
        finally:
            self._frame_inflight = False

    async def stop_stream(self) -> None:
        self._streaming = False
        if self._cdp:
            try:
                await self._cdp.send("Page.stopScreencast")
            except Exception:
                pass

    async def capture_jpeg(self, quality: int = 72) -> bytes:
        try:
            return await self._page.screenshot(type="jpeg", quality=quality, timeout=PAGE_SCRIPT_LIMIT_S * 1000)
        except PlaywrightTimeoutError:
            await self._stop_page_script(await self._connect_cdp())
            return await self._page.screenshot(type="jpeg", quality=quality)

    async def probe_dom(self) -> DOMProbeFacts:
        raw = await self._evaluate(DOM_PROBE_SCRIPT)
        try:
            aria = await self._page.locator("body").aria_snapshot(timeout=2500)
        except Exception:
            aria = ""
        if len(aria) > 3200:
            aria = aria[:3200] + "\n# ... truncated"

        issues = [DOMProbeIssue(**i) for i in raw.get("issues", [])]
        active_rect = Rect(**raw["active_rect"]) if raw.get("active_rect") else None

        return DOMProbeFacts(
            url=raw.get("url", ""),
            title=raw.get("title", ""),
            active_tag=raw.get("active_tag", ""),
            active_wf_id=raw.get("active_wf_id", ""),
            active_selector=raw.get("active_selector", ""),
            active_role=raw.get("active_role", ""),
            active_name=raw.get("active_name", ""),
            active_rect=active_rect,
            focus_outline_visible=bool(raw.get("focus_outline_visible", True)),
            aria_snapshot=aria,
            compact_html=raw.get("compact_html", ""),
            visible_text_excerpt=raw.get("visible_text_excerpt", ""),
            issues=issues,
            is_bot_challenge=bool(raw.get("is_bot_challenge", False)),
            bot_challenge_reason=raw.get("bot_challenge_reason", ""),
        )

    async def audit_reflow_overflow(self, narrow_width: int = 640) -> list[dict[str, Any]]:
        """Temporarily resize to 200%-zoom equivalent width (640px) and detect horizontal overflow or zoom lock."""
        orig_w = self.viewport_width
        orig_h = self.viewport_height
        await self._page.set_viewport_size({"width": narrow_width, "height": orig_h})
        try:
            await asyncio.sleep(0.06)
            return await self._evaluate(
                """() => {
                  const vw = window.innerWidth || 640;
                  const out = [];
                  const meta = document.querySelector('meta[name="viewport"]');
                  if (meta) {
                    const c = (meta.getAttribute("content") || "").toLowerCase();
                    if (/user-scalable\\s*=\\s*(no|0)/.test(c) || /maximum-scale\\s*=\\s*1(\\.0+)?(\\b|,|$)/.test(c)) {
                      out.push({ selector: "meta[name='viewport']", overflow_px: 0, detail: `Viewport disables pinch-to-zoom ("${c.slice(0,80)}") (WCAG 1.4.4).` });
                    }
                  }
                  const docOverflow = document.documentElement.scrollWidth - vw;
                  if (docOverflow > 4) {
                    out.push({
                      selector: "html",
                      overflow_px: Math.round(docOverflow),
                      detail: `At 200% zoom (${vw}px wide), page overflows horizontally by ${Math.round(docOverflow)}px (WCAG 1.4.10 Reflow).`,
                    });
                    for (const el of Array.from(document.querySelectorAll("body *")).slice(0, 260)) {
                      const st = getComputedStyle(el);
                      if (st.display === "none" || st.visibility === "hidden") continue;
                      const r = el.getBoundingClientRect();
                      if (r.right > vw + 6 && r.width > vw * 0.9) {
                        const sel = el.id ? `#${CSS.escape(el.id)}` : (el.className && typeof el.className === "string" ? `.${el.className.trim().split(/\\s+/)[0]}` : el.tagName.toLowerCase());
                        if (!out.some((o) => o.selector === sel)) {
                          out.push({
                            selector: sel,
                            overflow_px: Math.round(r.right - vw),
                            detail: `Element ${sel} extends ${Math.round(r.right - vw)}px past the ${vw}px 200%-zoom edge (WCAG 1.4.10).`,
                          });
                        }
                        if (out.length >= 8) break;
                      }
                    }
                  }
                  return out;
                }"""
            )
        finally:
            try:
                await self._page.set_viewport_size({"width": orig_w, "height": orig_h})
            except Exception:
                pass

    async def audit_reduced_motion(self) -> list[dict[str, str]]:
        """Temporarily emulate prefers-reduced-motion: reduce and return animations that ignore it."""
        await self._page.emulate_media(reduced_motion="reduce")
        try:
            await asyncio.sleep(0.05)
            offenders = await self._evaluate(
                """() => {
                  const vw = window.innerWidth || 1280;
                  const vh = window.innerHeight || 800;
                  const out = [];
                  for (const m of Array.from(document.querySelectorAll("marquee, blink")).slice(0, 10)) {
                    const r = m.getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) {
                      out.push({ selector: m.id ? `#${CSS.escape(m.id)}` : m.tagName.toLowerCase(), animation: m.tagName.toLowerCase(), detail: `Unstoppable <${m.tagName.toLowerCase()}> ignores prefers-reduced-motion: reduce (WCAG 2.2.2 / 2.3.3).` });
                    }
                  }
                  for (const el of Array.from(document.querySelectorAll("body *")).slice(0, 260)) {
                    const st = getComputedStyle(el);
                    if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) continue;
                    const r = el.getBoundingClientRect();
                    if (r.width <= 0 || r.height <= 0 || r.bottom <= 0 || r.right <= 0 || r.top >= vh || r.left >= vw) continue;
                    if (
                      st.animationName &&
                      st.animationName !== "none" &&
                      st.animationIterationCount === "infinite" &&
                      st.animationPlayState !== "paused" &&
                      parseFloat(st.animationDuration || "0") > 0
                    ) {
                      const sel = el.id ? `#${CSS.escape(el.id)}` : (el.className && typeof el.className === "string" ? `.${el.className.trim().split(/\\s+/)[0]}` : el.tagName.toLowerCase());
                      out.push({
                        selector: sel,
                        animation: st.animationName,
                        detail: `Element ${sel} keeps running infinite animation "${st.animationName}" (${st.animationDuration}) even under prefers-reduced-motion: reduce (WCAG 2.3.3).`,
                      });
                      if (out.length >= 12) break;
                    }
                  }
                  return out;
                }"""
            )
            return offenders
        finally:
            try:
                await self._page.emulate_media(reduced_motion="no-preference")
            except Exception:
                pass

    async def audit_keyboard_navigation(self, max_tabs: int = 12) -> KeyboardAuditSummary:
        """Empirically Tab through visible controls to detect real focus traps, invisible focus rings, and skipped clickables."""
        t0 = time.perf_counter()
        prev_active_info = await self._evaluate(
            """() => {
              const el = document.activeElement;
              if (el && el !== document.body && !el.getAttribute("data-wf-prev-focus")) {
                el.setAttribute("data-wf-prev-focus", "1");
                return true;
              }
              return false;
            }"""
        )

        # Gather visible custom clickable controls that should be keyboard-reachable
        candidates = await self._evaluate(
            "() => {" + STABLE_SELECTOR_JS + """
              const vw = window.innerWidth || 1280;
              const vh = window.innerHeight || 800;
              const out = [];
              const els = Array.from(document.querySelectorAll(
                "button, a[href], input, select, textarea, [onclick], [role='button'], [role='switch'], [role='menuitem']"
              )).concat(Array.from(document.querySelectorAll("body *")).slice(0, 4000).filter((el) =>
                getComputedStyle(el).cursor === "pointer" && getComputedStyle(el.parentElement).cursor !== "pointer" && !el.closest("a, button, label")
              )).filter((el, i, list) => list.indexOf(el) === i).slice(0, 120);
              let idx = 1;
              for (const el of els) {
                const st = getComputedStyle(el);
                if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) continue;
                const r = el.getBoundingClientRect();
                if (r.width <= 0 || r.height <= 0 || r.bottom <= 0 || r.right <= 0 || r.top >= vh || r.left >= vw) continue;
                if (el.disabled) continue;
                if (!el.getAttribute("data-wf-id")) el.setAttribute("data-wf-id", `wf-kb-${idx++}`);
                const sel = selectorFor(el);
                const tag = el.tagName.toLowerCase();
                const isNative = ["a", "button", "input", "select", "textarea"].includes(tag);
                const hasPointer = el.hasAttribute("onclick") || typeof el.onclick === "function" || st.cursor === "pointer";
                out.push({
                  selector: sel,
                  isCustomClickable: !isNative && hasPointer,
                  tag,
                  borderColor: st.borderColor,
                  backgroundColor: st.backgroundColor,
                });
              }
              return out;
            }"""
        )
        baseline_colors: dict[str, tuple[str, str]] = {
            c["selector"]: (str(c.get("borderColor", "")), str(c.get("backgroundColor", "")))
            for c in candidates
        }

        # Start from document body cleanly
        await self._evaluate("() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); window.scrollTo(0, 0); }")

        visited: list[str] = []
        invisible_focus: list[str] = []
        seen_invisible: set[str] = set()
        trap_detected = False
        trap_selectors: list[str] = []
        consecutive_same = 0

        for _ in range(max_tabs):
            await self._input(self._page.keyboard.press("Tab"))
            await asyncio.sleep(0.025)
            info = await self._evaluate(
                "() => {" + STABLE_SELECTOR_JS + """
                  const el = document.activeElement;
                  if (!el || el === document.body || el === document.documentElement) {
                    return { isBody: true, selector: "body", visibleFocus: true, borderColor: "", backgroundColor: "" };
                  }
                  if (!el.getAttribute("data-wf-id")) el.setAttribute("data-wf-id", `wf-kb-a-${Math.random().toString(36).slice(2,7)}`);
                  const sel = selectorFor(el);
                  const st = getComputedStyle(el);
                  const hasOutline = st.outlineStyle !== "none" && parseFloat(st.outlineWidth || "0") > 0;
                  const hasShadow = st.boxShadow && st.boxShadow !== "none";
                  return {
                    isBody: false,
                    selector: sel,
                    visibleFocus: Boolean(hasOutline || hasShadow),
                    borderColor: st.borderColor,
                    backgroundColor: st.backgroundColor,
                  };
                }"""
            )
            sel = str(info.get("selector", "body"))
            if visited and sel == visited[-1] and not info.get("isBody"):
                consecutive_same += 1
            else:
                consecutive_same = 0
            visited.append(sel)

            visible_focus = bool(info.get("visibleFocus"))
            if not visible_focus and sel in baseline_colors:
                orig_border, orig_bg = baseline_colors[sel]
                if str(info.get("borderColor", "")) != orig_border or str(info.get("backgroundColor", "")) != orig_bg:
                    visible_focus = True

            if not info.get("isBody") and not visible_focus and sel not in seen_invisible:
                seen_invisible.add(sel)
                invisible_focus.append(sel)

            # Real focus trap check: stuck on 1 element (2+ repeats) OR tight 2-element loop across last 4 presses
            if consecutive_same >= 2:
                trap_detected = True
                trap_selectors = [sel]
                break
            if len(visited) >= 4:
                tail = visited[-4:]
                uniq = set(tail)
                if "body" not in uniq and len(uniq) <= 2:
                    trap_detected = True
                    trap_selectors = sorted(uniq)
                    break

        visited_set = set(visited)
        skipped_clickables: list[str] = []
        for c in candidates:
            csel = c["selector"]
            if c["isCustomClickable"] and csel not in visited_set and csel not in skipped_clickables:
                skipped_clickables.append(csel)
        skipped_clickables = skipped_clickables[:12]

        # Restore previous focus cleanly without side effects
        if prev_active_info:
            await self._evaluate(
                """() => {
                  const prev = document.querySelector("[data-wf-prev-focus='1']");
                  if (prev) {
                    prev.removeAttribute("data-wf-prev-focus");
                    try { prev.focus(); } catch (_) {}
                  }
                }"""
            )
        else:
            await self._evaluate("() => { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); }")

        return KeyboardAuditSummary(
            tab_stops_visited=len(visited),
            tab_order_selectors=visited,
            focus_trap_detected=trap_detected,
            trap_selectors=trap_selectors,
            invisible_focus_selectors=invisible_focus[:12],
            skipped_clickable_selectors=skipped_clickables,
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )

    def _denorm_x(self, x: float) -> int:
        val = int(round((float(x) / 1000.0) * self.viewport_width))
        return max(1, min(self.viewport_width - 2, val))

    def _denorm_y(self, y: float) -> int:
        val = int(round((float(y) / 1000.0) * self.viewport_height))
        return max(1, min(self.viewport_height - 2, val))

    async def _inspect_point(self, x: int, y: int) -> dict[str, Any]:
        return await self._evaluate(
            """([px, py]) => {
              const el = document.elementFromPoint(px, py);
              if (!el) return { found: false };
              const r = el.getBoundingClientRect();
              return {
                found: true,
                tag: el.tagName.toLowerCase(),
                id: el.id || "",
                wf_id: el.getAttribute("data-wf-id") || "",
                text: (el.innerText || "").replace(/\\s+/g, " ").trim().slice(0, 40),
                rect: { x: Math.round(r.left), y: Math.round(r.top), width: Math.round(r.width), height: Math.round(r.height) },
              };
            }""",
            [x, y],
        )

    async def execute_computer_use(
        self,
        name: str,
        arguments: dict[str, Any],
        persona: PersonaId,
        step_seed: int,
        severity: float = 0.7,
    ) -> tuple[str, Point | None, Point | None, Rect | None, str | None]:
        """Execute a Gemini Computer Use action with persona-authentic motor physics."""
        intended: Point | None = None
        actual: Point | None = None
        undersized: Rect | None = None
        slip_msg: str | None = None

        norm_name = name.lower().strip()
        is_click = norm_name in ("click", "click_at", "left_click", "double_click", "double_click_at")
        is_type = norm_name in ("type", "type_text", "type_text_at", "input_text")
        is_hover = norm_name in ("hover", "hover_at", "mouse_move", "move_cursor")

        if is_click or is_type or is_hover:
            has_coords = "x" in arguments and "y" in arguments
            if has_coords:
                ix = self._denorm_x(arguments.get("x", 500))
                iy = self._denorm_y(arguments.get("y", 400))
                intended = Point(x=ix, y=iy)
                ax, ay = ix, iy

                if persona == PersonaId.MOTOR_TREMOR and (is_click or is_type):
                    before_el = await self._inspect_point(ix, iy)
                    ax, ay = apply_motor_tremor(
                        ix,
                        iy,
                        step_seed,
                        self.viewport_width,
                        self.viewport_height,
                        severity=severity,
                    )
                    after_el = await self._inspect_point(ax, ay)
                    if before_el.get("found"):
                        br = before_el["rect"]
                        if br["width"] < 24 or br["height"] < 24:
                            undersized = Rect(**br)
                            if (
                                not after_el.get("found")
                                or after_el.get("wf_id") != before_el.get("wf_id")
                                or after_el.get("text") != before_el.get("text")
                            ):
                                slip_msg = (
                                    f"Motor tremor slipped off tiny {br['width']}×{br['height']}px target "
                                    f"('{before_el.get('text') or before_el.get('tag')}') and hit "
                                    f"'{after_el.get('text') or after_el.get('tag', 'empty space')}' instead."
                                )

                actual = Point(x=ax, y=ay)
                await self._input(self._page.mouse.move(ax, ay, steps=4))

            if is_click and actual is not None:
                if "double" in norm_name:
                    await self._input(self._page.mouse.dblclick(actual.x, actual.y))
                elif self.is_mobile:
                    try:
                        await self._input(self._page.touchscreen.tap(actual.x, actual.y))
                    except Exception:
                        await self._input(self._page.mouse.click(actual.x, actual.y))
                else:
                    await self._input(self._page.mouse.click(actual.x, actual.y))
                await asyncio.sleep(0.15)
                feedback = slip_msg or f"{'Tapped' if self.is_mobile else 'Clicked'} at ({actual.x}, {actual.y})."
                return feedback, intended, actual, undersized, slip_msg

            if is_hover and actual is not None:
                await asyncio.sleep(0.22)
                return f"Hovered at ({actual.x}, {actual.y}).", intended, actual, undersized, slip_msg

            if is_type:
                if actual is not None:
                    if self.is_mobile:
                        try:
                            await self._input(self._page.touchscreen.tap(actual.x, actual.y))
                        except Exception:
                            await self._input(self._page.mouse.click(actual.x, actual.y))
                    else:
                        await self._input(self._page.mouse.click(actual.x, actual.y))
                    if arguments.get("clear_before_typing", True):
                        await self._input(self._page.keyboard.press("Control+A"))
                        await self._input(self._page.keyboard.press("Backspace"))
                raw_text = str(arguments.get("text", ""))
                if self._vault is not None:
                    resolved_text, _had_secret, display_text = self._vault.resolve_text(raw_text)
                else:
                    resolved_text, display_text = raw_text, raw_text
                if resolved_text:
                    await self._input(self._page.keyboard.type(resolved_text, delay=18), extra_s=len(resolved_text) * 0.04)
                if arguments.get("press_enter", False):
                    await self._input(self._page.keyboard.press("Enter"))
                await asyncio.sleep(0.2)
                loc_str = f" at ({actual.x}, {actual.y})" if actual else ""
                feedback = slip_msg or f"Typed '{display_text}'{loc_str}."
                return feedback, intended, actual, undersized, slip_msg

        if norm_name in ("key_combination", "key_press", "press_key", "press_keys", "key"):
            keys = arguments.get("keys") or arguments.get("key") or []
            if isinstance(keys, str):
                keys = [k.strip() for k in keys.split("+") if k.strip()]
            mapped = [PLAYWRIGHT_KEY_MAP.get(k.lower(), k) for k in keys]
            combo = "+".join(mapped) if mapped else "Enter"
            await self._input(self._page.keyboard.press(combo))
            await asyncio.sleep(0.2)
            return f"Pressed {combo}.", None, None, None, None

        if norm_name in ("scroll", "scroll_document", "scroll_at"):
            direction = str(arguments.get("direction", "down")).lower()
            magnitude = int(arguments.get("magnitude", arguments.get("amount", 360)))
            dx, dy = 0, magnitude
            if direction == "up":
                dy = -magnitude
            elif direction == "left":
                dx, dy = -magnitude, 0
            elif direction == "right":
                dx, dy = magnitude, 0
            await self._input(self._page.mouse.wheel(dx, dy))
            await asyncio.sleep(0.2)
            return f"Scrolled {direction}.", None, None, None, None

        if norm_name in ("wait", "wait_5_seconds"):
            await asyncio.sleep(0.6)
            return "Waited briefly.", None, None, None, None

        if norm_name in ("back", "go_back"):
            await self._page.go_back(wait_until="domcontentloaded", timeout=5000)
            await asyncio.sleep(0.2)
            return "Navigated back.", None, None, None, None

        return f"Executed action '{name}'.", intended, actual, undersized, slip_msg

    async def execute_keyboard(self, action: str, text: str = "") -> str:
        act = action.strip()
        lower = act.lower()
        if lower == "type_text":
            if self._vault is not None:
                resolved_text, _had_secret, display_text = self._vault.resolve_text(text)
            else:
                resolved_text, display_text = text, text
            if resolved_text:
                await self._input(self._page.keyboard.type(resolved_text, delay=15), extra_s=len(resolved_text) * 0.04)
            await asyncio.sleep(0.18)
            return f"Typed '{display_text}' via keyboard."

        if lower in ("shift+tab", "shift_tab"):
            await self._input(self._page.keyboard.press("Shift+Tab"))
            await asyncio.sleep(0.18)
            return "Pressed Shift+Tab."

        key = PLAYWRIGHT_KEY_MAP.get(lower, act)
        await self._input(self._page.keyboard.press(key))
        await asyncio.sleep(0.18)
        return f"Pressed {key}."

    async def execute_voice(self, heard: str) -> tuple[str, Rect | None, bool]:
        try:
            result = await asyncio.wait_for(self._voice.run(heard), VOICE_LIMIT_S)
        except TimeoutError:
            await self._stop_page_script(await self._connect_cdp())
            return "Nothing happened: the page did not react.", None, False
        await asyncio.sleep(0.2)
        return result

    async def forward_user_input(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        """Forward live interactive user keyboard/click events ('Feel It Yourself' & 'Take Control' modes)."""
        kind = payload.get("kind")
        if kind == "click":
            x = max(1, min(self.viewport_width - 2, int(payload.get("x", 0))))
            y = max(1, min(self.viewport_height - 2, int(payload.get("y", 0))))
            intended_x = payload.get("intended_x")
            intended_y = payload.get("intended_y")
            telemetry: dict[str, Any] = {
                "cursor_pos": {"x": x, "y": y},
                "intended_pos": (
                    {"x": int(intended_x), "y": int(intended_y)}
                    if intended_x is not None and intended_y is not None
                    else None
                ),
                "undersized_rect": None,
                "slip_message": None,
            }

            if payload.get("persona") == PersonaId.MOTOR_TREMOR.value and intended_x is not None and intended_y is not None:
                ix = max(1, min(self.viewport_width - 2, int(intended_x)))
                iy = max(1, min(self.viewport_height - 2, int(intended_y)))
                before_el = await self._inspect_point(ix, iy)
                after_el = await self._inspect_point(x, y)
                if before_el.get("found"):
                    br = before_el["rect"]
                    if br["width"] < 24 or br["height"] < 24:
                        telemetry["undersized_rect"] = br
                        if (
                            not after_el.get("found")
                            or after_el.get("wf_id") != before_el.get("wf_id")
                            or after_el.get("text") != before_el.get("text")
                        ):
                            telemetry["slip_message"] = (
                                f"Tremor deflected your click off tiny {br['width']}×{br['height']}px target "
                                f"('{before_el.get('text') or before_el.get('tag')}') onto "
                                f"'{after_el.get('text') or after_el.get('tag', 'empty space')}'!"
                            )

            if self.is_mobile:
                try:
                    await self._input(self._page.touchscreen.tap(x, y))
                except Exception:
                    await self._input(self._page.mouse.click(x, y))
            else:
                await self._input(self._page.mouse.click(x, y))
            await asyncio.sleep(0.08)
            return telemetry
        elif kind == "key":
            key = str(payload.get("key", ""))
            if not key:
                return None
            mods = []
            if payload.get("shift") and key not in ("Shift",):
                mods.append("Shift")
            if payload.get("ctrl") and key not in ("Control",):
                mods.append("Control")
            if payload.get("alt") and key not in ("Alt",):
                mods.append("Alt")
            mapped = PLAYWRIGHT_KEY_MAP.get(key.lower(), key)
            combo = "+".join([*mods, mapped]) if mods else mapped
            try:
                await self._input(self._page.keyboard.press(combo))
            except Exception:
                if len(key) == 1:
                    await self._input(self._page.keyboard.type(key))
            await asyncio.sleep(0.08)
        elif kind == "voice":
            heard = str(payload.get("text", ""))[:200].strip()
            return command_feedback(await self.execute_voice(heard)) if heard else None
        elif kind == "wheel":
            dy = int(payload.get("deltaY", 0))
            await self._input(self._page.mouse.wheel(0, dy))
        return None

    async def inject_patch(
        self, css_patch: str, js_patch: str
    ) -> tuple[bool, str, list[dict[str, Any]]]:
        """Validate, inject CSS + JS patch with throttled MutationObserver, and auto-rollback on regression/errors."""
        is_safe, violations, safe_css, safe_js = validate_patch_safety(css_patch, js_patch)
        if not is_safe:
            return False, "Blocked by patch safety guard: " + "; ".join(violations), []

        self._last_css_patch = safe_css
        self._last_js_patch = safe_js
        self._patch_enabled = True

        try:
            result = await self._evaluate(INJECT_PATCH_JS, [safe_css, safe_js], retry=False)
        except RuntimeError:
            return False, "Patch rolled back: the script did not end (endless loop).", []
        ok = bool(result.get("ok"))
        if not ok:
            self._patch_enabled = False
        await asyncio.sleep(0.08)
        return ok, str(result.get("notes", "")), []

    async def toggle_patch(self, enabled: bool) -> bool:
        """Cleanly toggle the live patch ON or OFF on the current page."""
        self._patch_enabled = enabled
        if not enabled:
            try:
                await self._evaluate(
                    """() => {
                      window.__wfPatchActive = false;
                      if (window.__wfPatchObserver) {
                        window.__wfPatchObserver.disconnect();
                        window.__wfPatchObserver = null;
                      }
                    }"""
                )
            except Exception:
                pass
            # Clean reload without patch so every JS listener and DOM change reverts cleanly
            if self._current_url:
                await self._page.goto(self._current_url, wait_until="domcontentloaded", timeout=10000)
                await asyncio.sleep(0.12)
            return False

        if self._last_css_patch or self._last_js_patch:
            ok, _, _ = await self.inject_patch(self._last_css_patch, self._last_js_patch)
            return ok
        return True

    async def get_rects_for_selectors(self, selectors: list[str]) -> list[dict[str, Any]]:
        if not selectors:
            return []
        return await self._evaluate(
            """(sels) => {
              const out = [];
              for (const sel of sels) {
                try {
                  const el = document.querySelector(sel);
                  if (!el) continue;
                  const r = el.getBoundingClientRect();
                  if (r.width > 0 && r.height > 0) {
                    out.push({
                      selector: sel,
                      rect: { x: Math.round(r.left), y: Math.round(r.top), width: Math.round(r.width), height: Math.round(r.height) },
                    });
                  }
                } catch (_) {}
              }
              return out;
            }""",
            selectors,
        )

    async def close(self) -> None:
        await self.stop_stream()
        try:
            await self._context.close()
        except Exception:
            pass


class PlaywrightCDPDriver:
    """Warm singleton Chromium manager creating lightweight BrowserContexts (~40ms each)."""

    def __init__(self) -> None:
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._lock = asyncio.Lock()
        self._check_slots = asyncio.Semaphore(2)

    @property
    def is_ready(self) -> bool:
        return self._browser is not None and self._browser.is_connected()

    async def start(self) -> None:
        async with self._lock:
            if self.is_ready:
                return
            if self._pw is None:
                self._pw = await async_playwright().start()
            exe = settings.resolved_chromium_path()
            launch_kwargs: dict[str, Any] = {
                "headless": True,
                "args": [
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--disable-background-timer-throttling",
                    "--disable-renderer-backgrounding",
                ],
            }
            if exe:
                launch_kwargs["executable_path"] = exe
            self._browser = await self._pw.chromium.launch(**launch_kwargs)

    async def stop(self) -> None:
        async with self._lock:
            if self._browser:
                try:
                    await self._browser.close()
                except Exception:
                    pass
                self._browser = None
            if self._pw:
                try:
                    await self._pw.stop()
                except Exception:
                    pass
                self._pw = None

    async def check_html(self, html: str) -> list[DOMProbeIssue] | None:
        """Run the checks on one HTML file in a browser without a network. Return None when the file shows no page."""
        if not self.is_ready:
            await self.start()
        assert self._browser is not None
        async with self._check_slots:
            context = await self._browser.new_context(
                viewport={"width": 1280, "height": 800}, offline=True, service_workers="block", reduced_motion="reduce"
            )
            try:
                await context.route("**/*", lambda route: route.abort())
                page = await context.new_page()

                async def run() -> dict[str, Any]:
                    await page.set_content(html, wait_until="domcontentloaded", timeout=6000)
                    await asyncio.sleep(0.3)
                    return await page.evaluate(DOM_PROBE_SCRIPT)

                raw = await asyncio.wait_for(run(), PAGE_SCRIPT_LIMIT_S)
            except (TimeoutError, PlaywrightTimeoutError):
                raise RuntimeError("The file contains a script that does not end.") from None
            finally:
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(context.close(), 5)
        if len(raw.get("visible_text_excerpt", "").strip()) < 20:
            return None
        return [DOMProbeIssue(**i) for i in raw.get("issues", [])]

    async def new_session(
        self,
        *,
        device: DeviceProfile = "desktop",
        auth_vault: SecretVault | None = None,
        target_origin: str = "",
    ) -> PlaywrightCDPSession:
        if not self.is_ready:
            await self.start()
        assert self._browser is not None
        prof = DEVICE_PROFILES.get(device, DEVICE_PROFILES["desktop"])
        ctx_kwargs: dict[str, Any] = {
            "viewport": {"width": prof["width"], "height": prof["height"]},
            "device_scale_factor": 1,
            "is_mobile": bool(prof["is_mobile"]),
            "has_touch": bool(prof["has_touch"]),
            "reduced_motion": "reduce",
        }
        if prof.get("user_agent"):
            ctx_kwargs["user_agent"] = prof["user_agent"]
        context = await self._browser.new_context(**ctx_kwargs)

        canonical_origin = origin_string(target_origin)
        if auth_vault is not None and auth_vault.has_any() and canonical_origin:
            expected_origin = origin_tuple(canonical_origin)

            # 1. Origin-scoped headers (NEVER use global extra_http_headers — prevents leaks to 3rd parties!)
            if auth_vault.headers:
                scoped_headers = dict(auth_vault.headers)

                async def _inject_scoped_headers(route: Any) -> None:
                    req = route.request
                    if origin_tuple(req.url) == expected_origin:
                        merged = {**req.headers, **scoped_headers}
                        await route.continue_(headers=merged)
                    else:
                        await route.continue_()

                await context.route("**/*", _inject_scoped_headers)

            # 2. Origin-scoped cookies
            cookies = auth_vault.parsed_cookies()
            if cookies:
                await context.add_cookies(
                    [{"name": c["name"], "value": c["value"], "url": canonical_origin} for c in cookies]
                )

            # 3. Origin-scoped localStorage / sessionStorage
            if auth_vault.local_storage or auth_vault.session_storage:
                init_js = (
                    "(() => {"
                    f"const targetOrigin = {json.dumps(canonical_origin)};"
                    f"const lsData = {json.dumps(auth_vault.local_storage)};"
                    f"const ssData = {json.dumps(auth_vault.session_storage)};"
                    "if (window.location.origin !== targetOrigin) return;"
                    "try {"
                    "for (const [k, v] of Object.entries(lsData || {})) { window.localStorage.setItem(k, String(v)); }"
                    "for (const [k, v] of Object.entries(ssData || {})) { window.sessionStorage.setItem(k, String(v)); }"
                    "} catch {}"
                    "})();"
                )
                await context.add_init_script(init_js)

        await context.add_init_script(FLASH_GUARD_JS)
        page = await context.new_page()
        page.set_default_timeout(10000)
        return PlaywrightCDPSession(
            context=context,
            page=page,
            device=device,
            viewport_width=prof["width"],
            viewport_height=prof["height"],
            is_mobile=bool(prof["is_mobile"]),
            auth_vault=auth_vault,
        )
