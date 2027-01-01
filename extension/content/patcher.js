// Wayfinder CSP-Safe Declarative Content Script (Zero eval() / new Function())
// Probes accessibility barriers and applies declarative fixes batched via requestAnimationFrame.

(function () {
  if (window.__wfContentScriptLoaded) return;
  window.__wfContentScriptLoaded = true;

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

  function effectiveBg(el) {
    let cur = el;
    while (cur && cur.nodeType === 1) {
      const c = parseRGB(getComputedStyle(cur).backgroundColor);
      if (c && c.a > 0.15) return c;
      cur = cur.parentElement;
    }
    return { r: 255, g: 255, b: 255, a: 1 };
  }

  function selectorFor(el) {
    if (el.id) return `#${CSS.escape(el.id)}`;
    if (el.getAttribute("data-wf-ext-id")) return `[data-wf-ext-id="${el.getAttribute("data-wf-ext-id")}"]`;
    return el.tagName.toLowerCase();
  }

  function probePage() {
    const issues = [];
    let counter = 1;
    const candidates = Array.from(
      document.querySelectorAll("a, button, input, select, textarea, [role], [onclick], [tabindex], .x-btn, .pay-btn, .toggle, .menu-trigger, .menu-item, .day-cell, .subtle-hint, .promo-fineprint, .panel-sub")
    ).slice(0, 220);

    for (const el of candidates) {
      const st = getComputedStyle(el);
      if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) continue;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;

      if (!el.id && !el.getAttribute("data-wf-ext-id")) {
        el.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
      }
      const sel = selectorFor(el);
      const tag = el.tagName.toLowerCase();
      const isNative = ["a", "button", "input", "select", "textarea"].includes(tag);
      const hasClick = el.hasAttribute("onclick") || st.cursor === "pointer";
      const name = (
        el.getAttribute("aria-label") ||
        el.innerText ||
        el.textContent ||
        ""
      ).replace(/\s+/g, " ").trim();

      if (!isNative && hasClick && !el.hasAttribute("tabindex") && issues.length < 25) {
        issues.push({ selector: sel, kind: "non_semantic_clickable", detail: `<${tag}> missing tabindex/keyboard support` });
      }
      if ((r.width < 24 || r.height < 24) && (isNative || hasClick) && issues.length < 25) {
        issues.push({ selector: sel, kind: "tiny_target", detail: `${Math.round(r.width)}x${Math.round(r.height)}px < 24x24px` });
      }
      if (tag === "input" && !el.getAttribute("aria-label") && !el.closest("label") && !(el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`)) && issues.length < 25) {
        issues.push({ selector: sel, kind: "unlabeled_control", detail: `Input placeholder-only: "${el.getAttribute("placeholder") || ""}"` });
      }
      if ((tag === "button" || hasClick) && (!name || /^[×xX›‹<>+−\-•·]+$/.test(name)) && issues.length < 25) {
        issues.push({ selector: sel, kind: "unlabeled_control", detail: `Missing or symbol-only label "${name}"` });
      }
      if (parseInt(el.getAttribute("tabindex") || "0", 10) > 0 && issues.length < 25) {
        issues.push({ selector: sel, kind: "focus_trap", detail: `Positive tabindex="${el.getAttribute("tabindex")}"` });
      }
      if (name && name.length <= 180 && issues.length < 25) {
        const fg = parseRGB(st.color);
        const bg = effectiveBg(el);
        if (fg && bg) {
          const ratio = contrastRatio(fg, bg);
          if (ratio < 4.3) {
            issues.push({ selector: sel, kind: "low_contrast", detail: `Contrast ${ratio.toFixed(2)}:1 (<4.5:1)` });
          }
        }
      }
    }

    // --- Extended WCAG 2.2 Parity Checks ---
    const MAX_ISSUES = 40;
    if (!(document.documentElement.getAttribute("lang") || "").trim() && issues.length < MAX_ISSUES) {
      issues.push({ selector: "html", kind: "missing_lang", detail: "Document <html> is missing a valid lang attribute (WCAG 3.1.1)" });
    }

    const headingLevel = (el) => {
      const ariaLvl = parseInt(el.getAttribute("aria-level") || "", 10);
      if (!isNaN(ariaLvl) && ariaLvl >= 1 && ariaLvl <= 6) return ariaLvl;
      const tagLvl = parseInt(el.tagName[1], 10);
      return isNaN(tagLvl) ? null : tagLvl;
    };
    const headings = Array.from(document.querySelectorAll("h1, h2, h3, h4, h5, h6, [role='heading'][aria-level]")).filter((h) => {
      const r = h.getBoundingClientRect();
      return r.width > 0 && r.height > 0 && headingLevel(h) !== null;
    });
    if (headings.length > 0 && issues.length < MAX_ISSUES) {
      if (!headings.some((h) => headingLevel(h) === 1)) {
        issues.push({ selector: selectorFor(headings[0]), kind: "heading_hierarchy", detail: "Page has headings but no visible <h1> (WCAG 1.3.1 / 2.4.6)" });
      }
      let prevLvl = 0;
      for (const h of headings) {
        const lvl = headingLevel(h);
        if (prevLvl > 0 && lvl > prevLvl + 1 && issues.length < MAX_ISSUES) {
          issues.push({ selector: selectorFor(h), kind: "heading_hierarchy", detail: `Heading skips from level ${prevLvl} to level ${lvl} (WCAG 1.3.1 / 2.4.6)` });
        }
        prevLvl = lvl;
      }
    }

    const idCounts = new Map();
    for (const node of Array.from(document.querySelectorAll("[id]")).slice(0, 500)) {
      const idVal = (node.id || "").trim();
      if (idVal) idCounts.set(idVal, (idCounts.get(idVal) || 0) + 1);
    }
    for (const [idVal, count] of idCounts.entries()) {
      if (count > 1 && issues.length < MAX_ISSUES) {
        issues.push({ selector: `#${CSS.escape(idVal)}`, kind: "duplicate_ids", detail: `Duplicate id="${idVal}" appears ${count} times (WCAG 4.1.2)` });
      }
    }

    for (const img of Array.from(document.querySelectorAll("img")).slice(0, 120)) {
      const r = img.getBoundingClientRect();
      if (r.width <= 2 || r.height <= 2) continue;
      if (!img.hasAttribute("alt") && issues.length < MAX_ISSUES) {
        if (!img.id && !img.getAttribute("data-wf-ext-id")) img.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
        issues.push({ selector: selectorFor(img), kind: "missing_alt", detail: "Visible <img> is missing an alt attribute (WCAG 1.1.1)" });
      }
    }

    for (const media of Array.from(document.querySelectorAll("video, audio")).slice(0, 30)) {
      const r = media.getBoundingClientRect();
      if (media.tagName.toLowerCase() === "video" && (r.width <= 2 || r.height <= 2)) continue;
      const hasTrack = Boolean(media.querySelector("track[kind='captions'], track[kind='subtitles']"));
      const hasControls = media.hasAttribute("controls");
      if ((!hasTrack || !hasControls) && issues.length < MAX_ISSUES) {
        if (!media.id && !media.getAttribute("data-wf-ext-id")) media.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
        issues.push({ selector: selectorFor(media), kind: "uncaptioned_media", detail: `<${media.tagName.toLowerCase()}> missing captions track or controls (WCAG 1.2.2)` });
      }
    }

    for (const el of Array.from(document.querySelectorAll("body *")).slice(0, 300)) {
      if (issues.length >= MAX_ISSUES) break;
      const st = getComputedStyle(el);
      if (st.animationName && st.animationName !== "none" && st.animationIterationCount === "infinite") {
        const r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) continue;
        if (!el.id && !el.getAttribute("data-wf-ext-id")) el.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
        issues.push({ selector: selectorFor(el), kind: "uncontrolled_motion", detail: `Infinite CSS animation "${st.animationName}" (WCAG 2.2.2 / 2.3.3)` });
      }
    }

    const htmlExcerpt = (document.body?.outerHTML || "").replace(/<!--[\s\S]*?-->/g, "").slice(0, 6500);
    return {
      url: location.href,
      title: document.title || "",
      issues,
      html_excerpt: htmlExcerpt,
    };
  }

  function bindKeyboardActivation(el) {
    if (el.dataset.wfExtKeyBound === "1") return;
    el.dataset.wfExtKeyBound = "1";
    el.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        el.click();
      } else if (e.key === " ") {
        e.preventDefault();
      }
    });
    el.addEventListener("keyup", (e) => {
      if (e.key === " ") {
        el.click();
      }
    });
  }

  async function applyDeclarativeFixBatch(fixes) {
    const BATCH = 15;
    for (let i = 0; i < fixes.length; i += BATCH) {
      const slice = fixes.slice(i, i + BATCH);
      await new Promise((resolve) =>
        requestAnimationFrame(() => {
          for (const fix of slice) {
            if (!fix || !fix.selector) continue;
            let els = [];
            try {
              els = Array.from(document.querySelectorAll(fix.selector));
            } catch {
              continue;
            }
            for (const el of els) {
              switch (fix.action) {
                case "set_attr":
                  if (fix.attr && !fix.attr.toLowerCase().startsWith("on")) {
                    el.setAttribute(fix.attr, fix.value || "");
                  }
                  break;
                case "add_aria_label":
                  if (fix.label) el.setAttribute("aria-label", fix.label);
                  break;
                case "remove_positive_tabindex":
                  if (parseInt(el.getAttribute("tabindex") || "0", 10) > 0) {
                    el.setAttribute("tabindex", "0");
                  }
                  break;
                case "make_button_keyboard":
                  if (!el.hasAttribute("role")) el.setAttribute("role", "button");
                  if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "0");
                  if (fix.label) el.setAttribute("aria-label", fix.label);
                  bindKeyboardActivation(el);
                  break;
                case "make_toggle_switch":
                  el.setAttribute("role", "switch");
                  if (!el.hasAttribute("tabindex")) el.setAttribute("tabindex", "0");
                  if (fix.label) el.setAttribute("aria-label", fix.label);
                  el.setAttribute("aria-checked", String(el.classList.contains("on") || el.classList.contains("active")));
                  if (el.dataset.wfExtToggleBound !== "1") {
                    el.dataset.wfExtToggleBound = "1";
                    el.addEventListener("click", () => {
                      requestAnimationFrame(() => {
                        el.setAttribute("aria-checked", String(el.classList.contains("on") || el.classList.contains("active")));
                      });
                    });
                  }
                  bindKeyboardActivation(el);
                  break;
                case "add_escape_close":
                  el.setAttribute("role", "dialog");
                  el.setAttribute("aria-modal", "true");
                  if (fix.value && el.dataset.wfExtEscBound !== "1") {
                    el.dataset.wfExtEscBound = "1";
                    document.addEventListener("keydown", (e) => {
                      if (e.key === "Escape") {
                        const closeBtn = document.querySelector(fix.value);
                        if (closeBtn) closeBtn.click();
                      }
                    });
                  }
                  break;
                case "enhance_hover_menu":
                  el.setAttribute("role", "button");
                  el.setAttribute("tabindex", "0");
                  el.setAttribute("aria-haspopup", "menu");
                  if (el.dataset.wfExtMenuBound !== "1") {
                    el.dataset.wfExtMenuBound = "1";
                    el.addEventListener("click", () => {
                      const menu = fix.value ? document.querySelector(fix.value) : null;
                      if (menu) menu.classList.toggle("wf-ext-open");
                    });
                  }
                  bindKeyboardActivation(el);
                  break;
                default:
                  break;
              }
            }
          }
          resolve();
        })
      );
    }
  }

  function applyCssPatch(cssText) {
    let styleEl = document.getElementById("wf-ext-patch-style");
    if (!styleEl) {
      styleEl = document.createElement("style");
      styleEl.id = "wf-ext-patch-style";
      (document.head || document.documentElement).appendChild(styleEl);
    }
    styleEl.textContent = cssText || "";
    styleEl.disabled = false;
  }

  // --- Throttled MutationObserver Re-Apply (150ms debounce, max 25 runs, loop-safe) ---
  let patchObserver = null;
  let patchObserverTimer = null;
  let patchObserverRuns = 0;
  let patchApplying = false;
  let lastDomFixes = [];

  function stopPatchObserver() {
    if (patchObserver) {
      patchObserver.disconnect();
      patchObserver = null;
    }
    if (patchObserverTimer) {
      clearTimeout(patchObserverTimer);
      patchObserverTimer = null;
    }
  }

  function startPatchObserver(fixes) {
    stopPatchObserver();
    lastDomFixes = Array.isArray(fixes) ? fixes : [];
    if (!lastDomFixes.length || !document.body) return;
    patchObserverRuns = 0;
    patchObserver = new MutationObserver(() => {
      if (patchApplying || patchObserverRuns >= 25) return;
      if (patchObserverTimer) clearTimeout(patchObserverTimer);
      patchObserverTimer = setTimeout(async () => {
        if (patchApplying || patchObserverRuns >= 25) return;
        patchObserverRuns += 1;
        patchApplying = true;
        try {
          await applyDeclarativeFixBatch(lastDomFixes);
        } finally {
          patchApplying = false;
        }
      }, 150);
    });
    patchObserver.observe(document.body, { childList: true, subtree: true });
  }

  function removePatch() {
    stopPatchObserver();
    const styleEl = document.getElementById("wf-ext-patch-style");
    if (styleEl) styleEl.remove();
  }

  // --- CSP-Safe Live Empathy Lenses (Zero inline handlers / zero dynamic code execution) ---
  let lensMoveHandler = null;

  function clearEmpathyLens() {
    const ids = ["wf-ext-lens-style", "wf-ext-lens-svg", "wf-ext-lens-overlay", "wf-ext-ruler"];
    for (const id of ids) {
      const el = document.getElementById(id);
      if (el) el.remove();
    }
    document.documentElement.classList.remove("wf-lens-deut", "wf-lens-prot", "wf-lens-trit", "wf-lens-low-vision", "wf-lens-reduced-motion");
    if (lensMoveHandler) {
      window.removeEventListener("mousemove", lensMoveHandler);
      lensMoveHandler = null;
    }
  }

  function mountColorMatrixLens(filterId, className, matrixValues, styleEl) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.id = "wf-ext-lens-svg";
    svg.setAttribute("width", "0");
    svg.setAttribute("height", "0");
    svg.style.position = "absolute";
    const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
    const filter = document.createElementNS("http://www.w3.org/2000/svg", "filter");
    filter.id = filterId;
    const mat = document.createElementNS("http://www.w3.org/2000/svg", "feColorMatrix");
    mat.setAttribute("type", "matrix");
    mat.setAttribute("values", matrixValues);
    filter.appendChild(mat);
    defs.appendChild(filter);
    svg.appendChild(defs);
    document.documentElement.appendChild(svg);
    styleEl.textContent = `html.${className} { filter: url(#${filterId}) !important; }`;
    (document.head || document.documentElement).appendChild(styleEl);
    document.documentElement.classList.add(className);
  }

  function applyEmpathyLens(lens) {
    clearEmpathyLens();
    if (!lens || lens === "off") return;

    const styleEl = document.createElement("style");
    styleEl.id = "wf-ext-lens-style";
    if (lens === "color_blind" || lens === "deuteranopia") {
      mountColorMatrixLens(
        "wf-ext-deut-filter",
        "wf-lens-deut",
        "0.625 0.375 0 0 0  0.7 0.3 0 0 0  0 0.3 0.7 0 0  0 0 0 1 0",
        styleEl
      );
    } else if (lens === "protanopia") {
      mountColorMatrixLens(
        "wf-ext-prot-filter",
        "wf-lens-prot",
        "0.567 0.433 0 0 0  0.558 0.442 0 0 0  0 0.242 0.758 0 0  0 0 0 1 0",
        styleEl
      );
    } else if (lens === "tritanopia") {
      mountColorMatrixLens(
        "wf-ext-trit-filter",
        "wf-lens-trit",
        "0.95 0.05 0 0 0  0 0.433 0.567 0 0  0 0.475 0.525 0 0  0 0 0 1 0",
        styleEl
      );
    } else if (lens === "reduced_motion") {
      styleEl.textContent =
        "html.wf-lens-reduced-motion *, html.wf-lens-reduced-motion *::before, html.wf-lens-reduced-motion *::after { animation: none !important; animation-play-state: paused !important; transition: none !important; scroll-behavior: auto !important; }";
      (document.head || document.documentElement).appendChild(styleEl);
      document.documentElement.classList.add("wf-lens-reduced-motion");
    } else if (lens === "low_vision") {
      styleEl.textContent = "html.wf-lens-low-vision body { filter: blur(2.4px) contrast(0.58) brightness(1.06) !important; }";
      (document.head || document.documentElement).appendChild(styleEl);
      document.documentElement.classList.add("wf-lens-low-vision");
    } else if (lens === "tunnel_vision") {
      const overlay = document.createElement("div");
      overlay.id = "wf-ext-lens-overlay";
      overlay.style.cssText =
        "position:fixed;inset:0;pointer-events:none;z-index:2147483646;background:radial-gradient(circle 165px at 50% 50%, transparent 0%, transparent 55%, rgba(5,7,11,0.95) 100%);";
      document.documentElement.appendChild(overlay);
      lensMoveHandler = (e) => {
        overlay.style.background = `radial-gradient(circle 165px at ${e.clientX}px ${e.clientY}px, transparent 0%, transparent 55%, rgba(5,7,11,0.95) 100%)`;
      };
      window.addEventListener("mousemove", lensMoveHandler, { passive: true });
    } else if (lens === "focus_ruler") {
      const ruler = document.createElement("div");
      ruler.id = "wf-ext-ruler";
      ruler.style.cssText =
        "position:fixed;left:0;right:0;top:40%;height:56px;pointer-events:none;z-index:2147483646;border-top:2px solid #2563eb;border-bottom:2px solid #2563eb;box-shadow:0 0 0 200vmax rgba(8,11,16,0.52);";
      document.documentElement.appendChild(ruler);
      lensMoveHandler = (e) => {
        ruler.style.top = `${Math.max(0, e.clientY - 28)}px`;
      };
      window.addEventListener("mousemove", lensMoveHandler, { passive: true });
    }
  }

  chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
    (async () => {
      if (message.type === "wf_probe") {
        sendResponse(probePage());
      } else if (message.type === "wf_apply_patch") {
        patchApplying = true;
        try {
          applyCssPatch(message.css_patch || "");
          await applyDeclarativeFixBatch(message.dom_fixes || []);
        } finally {
          patchApplying = false;
        }
        if (message.watch_dom !== false) {
          startPatchObserver(message.dom_fixes || []);
        } else {
          stopPatchObserver();
        }
        sendResponse({ ok: true, watching: Boolean(patchObserver) });
      } else if (message.type === "wf_set_watch_dom") {
        if (message.watch_dom) {
          startPatchObserver(lastDomFixes);
        } else {
          stopPatchObserver();
        }
        sendResponse({ ok: true, watching: Boolean(patchObserver) });
      } else if (message.type === "wf_remove_patch") {
        removePatch();
        sendResponse({ ok: true });
      } else if (message.type === "wf_set_lens") {
        applyEmpathyLens(message.lens || "off");
        sendResponse({ ok: true });
      }
    })();
    return true;
  });
})();
