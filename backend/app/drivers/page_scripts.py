"""JavaScript that the driver runs in the audited page: the DOM probe, and the code that adds or removes a repair."""
from __future__ import annotations

from app.color_rules import COLOR_RULES_JS
from app.control_rules import CONTROL_RULES_JS
from app.flash_guard import FLASH_PROBE_JS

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
/*COLOR_RULES*/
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
    if (!isVisible(el) || isInert(el)) continue;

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
  for (const dot of colorOnlyMarks()) {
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
    if (!isVisible(el) || isLoadingSign(el)) continue;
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
""".replace("/*STABLE_SELECTOR*/", STABLE_SELECTOR_JS).replace("/*CONTROL_RULES*/", CONTROL_RULES_JS).replace("/*COLOR_RULES*/", COLOR_RULES_JS).replace("/*FLASH_PROBE*/", FLASH_PROBE_JS)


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
