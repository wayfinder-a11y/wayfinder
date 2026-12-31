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

  function removePatch() {
    const styleEl = document.getElementById("wf-ext-patch-style");
    if (styleEl) styleEl.remove();
  }

  // --- CSP-Safe Live Empathy Lenses (Zero eval / inline handlers) ---
  let lensMoveHandler = null;

  function clearEmpathyLens() {
    const ids = ["wf-ext-lens-style", "wf-ext-lens-svg", "wf-ext-lens-overlay", "wf-ext-ruler"];
    for (const id of ids) {
      const el = document.getElementById(id);
      if (el) el.remove();
    }
    document.documentElement.classList.remove("wf-lens-deut", "wf-lens-low-vision");
    if (lensMoveHandler) {
      window.removeEventListener("mousemove", lensMoveHandler);
      lensMoveHandler = null;
    }
  }

  function applyEmpathyLens(lens) {
    clearEmpathyLens();
    if (!lens || lens === "off") return;

    const styleEl = document.createElement("style");
    styleEl.id = "wf-ext-lens-style";
    if (lens === "color_blind") {
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.id = "wf-ext-lens-svg";
      svg.setAttribute("width", "0");
      svg.setAttribute("height", "0");
      svg.style.position = "absolute";
      const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
      const filter = document.createElementNS("http://www.w3.org/2000/svg", "filter");
      filter.id = "wf-ext-deut-filter";
      const mat = document.createElementNS("http://www.w3.org/2000/svg", "feColorMatrix");
      mat.setAttribute("type", "matrix");
      mat.setAttribute("values", "0.625 0.375 0 0 0  0.7 0.3 0 0 0  0 0.3 0.7 0 0  0 0 0 1 0");
      filter.appendChild(mat);
      defs.appendChild(filter);
      svg.appendChild(defs);
      document.documentElement.appendChild(svg);
      styleEl.textContent = "html.wf-lens-deut { filter: url(#wf-ext-deut-filter) !important; }";
      (document.head || document.documentElement).appendChild(styleEl);
      document.documentElement.classList.add("wf-lens-deut");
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
        applyCssPatch(message.css_patch || "");
        await applyDeclarativeFixBatch(message.dom_fixes || []);
        sendResponse({ ok: true });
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
