"""Rules for controls that the DOM probe and the browser extension share (a test compares the two copies).

They keep correct patterns out of the findings: labels, disclosure summaries, cards with a real link, composite
widgets with one Tab stop, icons with a name, and small targets with enough free space around them.
"""
from __future__ import annotations

CONTROL_RULES_JS = r"""
  const NATIVE_CONTROL = /^(a|button|input|select|textarea|summary)$/i;
  const FOCUSABLE = 'a[href], button, input, select, textarea, [tabindex="0"]';

  // True when the mouse can use the element, but the keyboard uses a different element for the same action.
  function keyboardUsesAnotherElement(el) {
    if (/^(label|option)$/i.test(el.tagName)) return true;
    const role = el.getAttribute("role") || "";
    // A disabled control with a role needs no focus, the same as a native disabled button
    if (role && el.getAttribute("aria-disabled") === "true") return true;
    // An item of a widget that has one Tab stop: the arrow keys move between the items
    if (/^(option|menuitem|menuitemcheckbox|menuitemradio|tab|radio|treeitem|gridcell)$/.test(role)) {
      const box = el.parentElement && el.parentElement.closest('[role="listbox"], [role="menu"], [role="menubar"], [role="tablist"], [role="radiogroup"], [role="tree"], [role="grid"]');
      if (box && (box.tabIndex >= 0 || box.querySelector(FOCUSABLE))) return true;
      if (box && box.id && document.querySelector(`[aria-controls~="${CSS.escape(box.id)}"]`)) return true;
    }
    // A card with a pointer cursor and a real link or button in it. A click handler on the card itself is not enough.
    return !el.hasAttribute("onclick") && !el.onclick && el.querySelector(FOCUSABLE) !== null;
  }

  // Name from an icon, a button value, or the title, for a control that shows no text
  function nameWithoutText(el) {
    const icon = el.querySelector("img[alt], [aria-label], svg > title");
    const button = /^(submit|reset|button|image)$/.test(el.type || "") && el.tagName === "INPUT";
    return (
      (icon && (icon.getAttribute("alt") || icon.getAttribute("aria-label") || icon.textContent)) ||
      (button && (el.value || el.getAttribute("alt") || (/^(submit|reset)$/.test(el.type) ? el.type : ""))) ||
      el.getAttribute("title") ||
      ""
    ).trim();
  }

  function inputHasName(el) {
    const ids = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
    return Boolean(
      (el.getAttribute("aria-label") || "").trim() ||
      ids.some((id) => (document.getElementById(id)?.textContent || "").trim()) ||
      el.closest("label") ||
      (el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`)) ||
      nameWithoutText(el)
    );
  }

  // True when the page shows the element, also below the first screen. Content that a scroll effect still hides does not count.
  function isShown(el) {
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0 || r.right + window.scrollX <= 0 || r.bottom + window.scrollY <= 0) return false;
    return el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  }

  // True when nobody can use the element: it is in an inert part. While a dialog is open, the page behind it still counts.
  function isInert(el) {
    return el.closest("[inert]") !== null && !document.querySelector('dialog[open], [aria-modal="true"]');
  }

  // A small loading sign in a status region: its motion tells the user that the page works (WCAG 2.2.2 permits it)
  function isLoadingSign(el) {
    const r = el.getBoundingClientRect();
    return r.width <= 64 && r.height <= 64 && el.closest('[role="status"], [role="progressbar"], [aria-busy="true"]') !== null;
  }

  // Undersized target (WCAG 2.5.8): "" when it passes, "crowded" when it fails, and "small" when it passes only
  // because of the free space around it. A small target is still hard to hit with a tremor.
  function targetSizeProblem(el, targets) {
    const r = el.getBoundingClientRect();
    // A box of 1 or 2 px is for screen readers only, for example a skip link that gets its full size on focus
    if (r.width <= 2 || r.height <= 2 || (r.width >= 24 && r.height >= 24) || /^(label|option)$/i.test(el.tagName)) return "";
    if (el.tagName === "A" && getComputedStyle(el).display === "inline" && el.closest("p, li, dd, td, blockquote")) return "";
    const x = r.left + r.width / 2;
    const y = r.top + r.height / 2;
    for (const other of targets) {
      if (other === el || other.contains(el) || el.contains(other) || other.tagName === "LABEL") continue;
      const o = other.getBoundingClientRect();
      if (!o.width || !o.height) continue;
      const dx = x - Math.max(o.left, Math.min(x, o.right));
      const dy = y - Math.max(o.top, Math.min(y, o.bottom));
      const isSmall = o.width < 24 || o.height < 24;
      const between = Math.hypot(x - (o.left + o.width / 2), y - (o.top + o.height / 2));
      if (Math.hypot(dx, dy) < 12 || (isSmall && between < 24)) return "crowded";
    }
    const hasLabel = el.labels && el.labels.length > 0;
    return Math.max(r.width, r.height) >= 24 || hasLabel ? "" : "small";
  }
"""
