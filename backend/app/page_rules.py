"""Rules for the page as a whole: content that only a mouse can open, and a lock on zoom.

The DOM probe and the browser extension share them (a test compares the two copies).
"""
from __future__ import annotations

PAGE_RULES_JS = r"""
  // The viewport setting that stops zoom, or "". WCAG 1.4.4 needs a zoom of 200%.
  function zoomLock() {
    const meta = document.querySelector('meta[name="viewport"]');
    const content = ((meta && meta.getAttribute("content")) || "").toLowerCase();
    const max = parseFloat((content.match(/maximum-scale\s*=\s*([\d.]+)/) || [])[1]);
    return /user-scalable\s*=\s*(no|0)/.test(content) || max < 2 ? content.slice(0, 80) : "";
  }

  // Ids that two or more elements have and that a label or an ARIA attribute uses. Other copies do no harm to users.
  function harmfulDuplicateIds() {
    const used = new Set();
    for (const attr of ["for", "aria-labelledby", "aria-describedby", "aria-controls", "aria-owns", "aria-activedescendant", "aria-errormessage", "headers", "list"]) {
      for (const el of Array.from(document.querySelectorAll(`[${attr}]`)).slice(0, 1000)) {
        el.getAttribute(attr).split(/\s+/).filter(Boolean).forEach((id) => used.add(id));
      }
    }
    return [...used].map((id) => [id, document.querySelectorAll(`[id="${CSS.escape(id)}"]`).length]).filter(([, count]) => count > 1);
  }

  // Selectors of the CSS rules that show and that hide something. It reads nested rules too.
  function visibilitySelectors() {
    const shows = [];
    const hides = [];
    let count = 0;
    const visit = (rules, parent, depth) => {
      for (const rule of Array.from(rules || [])) {
        if (++count > 6000 || depth > 5) return;
        const own = rule.selectorText || "";
        const selector = !own ? parent : !parent ? own : own.includes("&") ? own.replace(/&/g, `:is(${parent})`) : `:is(${parent}) :is(${own})`;
        const st = rule.style;
        if (st && selector) {
          if ((st.display && st.display !== "none") || st.visibility === "visible" || parseFloat(st.opacity) > 0) shows.push(...splitSelector(selector));
          if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) === 0) hides.push(...splitSelector(selector));
        }
        if (rule.cssRules) visit(rule.cssRules, selector, depth + 1);
      }
    };
    for (const sheet of Array.from(document.styleSheets).slice(0, 60)) {
      try {
        visit(sheet.cssRules, "", 0);
      } catch {
        // A style sheet of another site cannot be read
      }
    }
    return { shows, hides };
  }

  // "a:hover, b:is(c, d)" gives two selectors, not three
  function splitSelector(selector) {
    const parts = [""];
    let depth = 0;
    for (const char of selector) {
      if (char === "(") depth++;
      if (char === ")") depth--;
      if (char === "," && depth === 0) parts.push("");
      else parts[parts.length - 1] += char;
    }
    return parts.map((part) => part.trim());
  }

  // Hidden content that opens when the mouse is on its trigger, and that the keyboard cannot open
  function hoverOnlyContent() {
    const found = new Map(); // trigger -> selector of the rule
    const query = (selector) => {
      try {
        return Array.from(document.querySelectorAll(selector)).slice(0, 50);
      } catch {
        return [];
      }
    };
    const ANY = ":not(wf-none)"; // matches each element, so "a:is(:hover)" stays a correct selector
    const { shows, hides } = visibilitySelectors();
    const isHidden = (el, selector) => {
      const st = getComputedStyle(el);
      if (st.display === "none" || st.visibility === "hidden" || parseFloat(st.opacity) < 0.1) return true;
      // The mouse can be on the trigger now. Then look for the rule that hides the content at other times.
      return query(selector).includes(el) && hides.some((s) => query(s).includes(el));
    };
    const hasContent = (el) => (el.textContent || "").trim() !== "" || el.matches(FOCUSABLE) || el.querySelector(`${FOCUSABLE}, img[alt]:not([alt=""]), [aria-label]`) !== null;
    const withFocus = shows.filter((s) => s.includes(":focus")).map((s) => s.replace(/(?<!\\):focus(-within|-visible)?(?![\w-])/g, ANY));
    for (const selector of shows) {
      if (found.size >= 8) break;
      // A pseudo-element holds decoration. A rule with :focus serves the keyboard too.
      if (!/(?<!\\):hover(?![\w-])/.test(selector) || /::|:(before|after)\b|:focus/.test(selector)) continue;
      const target = query(selector.replace(/(?<!\\):hover(?![\w-])/g, ANY)).find((el) => !el.closest('[aria-hidden="true"]') && hasContent(el) && isHidden(el, selector));
      if (!target) continue;
      if (withFocus.some((s) => query(s).includes(target))) continue;
      const triggers = query(selector.split(/(?<!\\):hover/)[0]);
      const trigger = triggers.find((t) => t.contains(target)) || triggers[0] || target.parentElement;
      const toggle = trigger.matches("[aria-expanded]") ? trigger : trigger.querySelector("[aria-expanded]");
      // A button with aria-expanded opens the same content with the keyboard
      if (toggle && toggle.matches(FOCUSABLE)) continue;
      if (!found.has(trigger)) found.set(trigger, selector);
    }
    return [...found];
  }
"""
