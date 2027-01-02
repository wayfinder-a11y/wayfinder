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
    for (let cur = el; cur; cur = cur.parentElement) {
      const cs = getComputedStyle(cur);
      // A fading animation changes the value on each frame, so measure animated elements at full opacity
      if (cs.animationName === "none") fg.a *= parseFloat(cs.opacity);
    }
    const px = parseFloat(st.fontSize);
    const isLarge = px >= 24 || (px >= 18.66 && parseInt(st.fontWeight, 10) >= 700);
    const required = isLarge ? 3 : 4.5;
    const ratio = contrastRatio(blend(fg, bg), bg);
    return ratio < required ? { ratio, required } : null;
  }

  function selectorFor(el) {
    if (el.id) return `#${CSS.escape(el.id)}`;
    if (el.getAttribute("data-wf-ext-id")) return `[data-wf-ext-id="${el.getAttribute("data-wf-ext-id")}"]`;
    return el.tagName.toLowerCase();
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

  // Same flash meter as backend/app/flash_guard.py (a test compares them)
  const FLASH_MIN_AREA = 21824;
  function flashesPerSecond(animation) {
    const effect = animation.effect;
    const el = effect && effect.target;
    if (!el || !effect.getKeyframes || animation.playState === "finished") return 0;
    const r = el.getBoundingClientRect();
    if (r.width * r.height <= FLASH_MIN_AREA) return 0;
    if (!effect.getKeyframes().some((k) => "opacity" in k || "backgroundColor" in k || "visibility" in k || "filter" in k)) return 0;

    const ctx = (flashesPerSecond.ctx ||= document.createElement("canvas").getContext("2d", { willReadFrequently: true }));
    const rgba = (color) => {
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = color;
      ctx.fillRect(0, 0, 1, 1);
      const d = ctx.getImageData(0, 0, 1, 1).data;
      return [d[0] / 255, d[1] / 255, d[2] / 255, d[3] / 255];
    };
    const over = (top, under, alpha) => [0, 1, 2].map((i) => top[i] * alpha + under[i] * (1 - alpha));
    const lin = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
    const light = (c) => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);

    let under = [1, 1, 1];
    for (let p = el.parentElement; p; p = p.parentElement) {
      const c = rgba(getComputedStyle(p).backgroundColor);
      if (c[3] > 0.9) {
        under = c;
        break;
      }
    }
    // The color that the element paints: its background, a large child, or (picture) the opposite of the page
    const style = getComputedStyle(el, effect.pseudoElement || null);
    let paint = null;
    if (style.backgroundImage !== "none" || el.matches("img, video, canvas, svg")) {
      paint = light(under) > 0.5 ? [0, 0, 0] : [1, 1, 1];
    } else if (!effect.pseudoElement) {
      for (const child of Array.from(el.querySelectorAll("*")).slice(0, 40)) {
        const q = child.getBoundingClientRect();
        const c = rgba(getComputedStyle(child).backgroundColor);
        if (c[3] > 0.9 && q.width * q.height > FLASH_MIN_AREA) {
          paint = c;
          break;
        }
      }
    }

    const level = () => {
      let c = under;
      const own = rgba(style.backgroundColor);
      c = over(own, c, own[3]);
      if (paint) c = over(paint, c, 1);
      const bright = /brightness\(([\d.]+)\)/.exec(style.filter);
      if (bright) c = c.map((v) => Math.min(1, v * parseFloat(bright[1])));
      return light(over(c, under, style.visibility === "hidden" ? 0 : parseFloat(style.opacity)));
    };

    const timing = effect.getComputedTiming();
    const rate = Math.abs(animation.playbackRate) || 1;
    const cycle = (Number(timing.duration) * (timing.direction.startsWith("alternate") ? 2 : 1)) / rate;
    const total = Math.min(Number(timing.activeDuration) / rate, Math.min(5000, Math.max(1000, cycle)));
    if (!(total > 0)) return 0;

    const saved = animation.currentTime;
    const changes = [];
    let peak = null;
    let trend = 0;
    try {
      for (let ms = 0; ms <= total; ms += 1000 / 60) {
        animation.currentTime = timing.delay + ms * rate;
        const now = level();
        if (peak === null) peak = now;
        const step = now - peak;
        if (Math.sign(step) === trend) {
          peak = now; // the same change continues
        } else if (Math.abs(step) >= 0.1 && Math.min(now, peak) < 0.8) {
          trend = Math.sign(step);
          peak = now;
          changes.push(ms);
        }
      }
    } finally {
      animation.currentTime = saved;
    }
    let most = 0;
    for (let a = 0, b = 0; b < changes.length; b++) {
      while (changes[b] - changes[a] >= 1000) a++;
      most = Math.max(most, b - a + 1);
    }
    return most > 6 ? Math.round(most / 2) : 0;
  }

  // Same rules as backend/app/control_rules.py (a test compares them)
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

  function controlName(el) {
    const ids = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
    return (
      ids.map((id) => document.getElementById(id)?.textContent || "").join(" ").trim() ||
      el.getAttribute("aria-label") ||
      el.innerText ||
      nameWithoutText(el) ||
      el.textContent ||
      ""
    ).replace(/\s+/g, " ").trim();
  }

  // Same rules as backend/app/color_rules.py (a test compares them)
  // Small marks in strong colors, with no text and no symbol in them
  function smallColorMarks() {
    const marks = [];
    for (const el of Array.from(document.querySelectorAll("span, i, b, em, div, td")).slice(0, 3000)) {
      if (el.childElementCount || !el.parentElement) continue;
      const r = el.getBoundingClientRect();
      if (r.width < 5 || r.width > 24 || Math.abs(r.width - r.height) > 2) continue;
      const st = getComputedStyle(el);
      if (st.visibility === "hidden" || parseFloat(st.opacity) === 0) continue;
      const hue = strongHue([st.backgroundColor], 60);
      if (hue === null) continue;
      const isRound = /%$/.test(st.borderTopLeftRadius) || parseFloat(st.borderTopLeftRadius) >= r.width / 3;
      const hasSymbol = (el.textContent || "").trim() !== "" || pseudoText(el) !== "";
      marks.push({ el, hue, isRound, hasSymbol, color: st.backgroundColor });
    }
    return marks;
  }

  function pseudoText(el) {
    return ["::before", "::after"].map((part) => getComputedStyle(el, part).content.replace(/^(none|normal)$/, "").replace(/[\s"']/g, "")).join("");
  }

  // Hue (0-360) of the strongest color in the list, or null when all are close to gray
  function strongHue(colors, min) {
    let best = null;
    for (const c of colors.map(parseRGB)) {
      if (!c || c.a < 0.5) continue;
      const max = Math.max(c.r, c.g, c.b);
      const chroma = max - Math.min(c.r, c.g, c.b);
      if (chroma < min || (best && chroma <= best.chroma)) continue;
      const h = max === c.r ? ((c.g - c.b) / chroma) % 6 : max === c.g ? (c.b - c.r) / chroma + 2 : (c.r - c.g) / chroma + 4;
      best = { chroma, hue: (h * 60 + 360) % 360 };
    }
    return best && best.hue;
  }

  // Color keys: two or more marks in different colors, each with its own words, for example "green Open, red Full"
  function colorKeys(marks) {
    const boxes = new Map();
    for (const mark of marks) {
      const parent = mark.el.parentElement;
      const isAlone = marks.filter((m) => m.el.parentElement === parent).length === 1;
      const text = isAlone ? parent.innerText : mark.el.nextSibling && mark.el.nextSibling.textContent;
      const words = (text || "").replace(mark.el.textContent || "", "").trim().toLowerCase();
      const box = isAlone ? parent.parentElement : parent;
      if (!box || !words || words.length > 40) continue;
      if (!boxes.has(box)) boxes.set(box, []);
      boxes.get(box).push({ ...mark, words });
    }
    return [...boxes].filter(([, key]) => new Set(key.map((m) => m.color)).size >= 2);
  }

  // What a person can see on an item without its color: symbols, lines, the border style, and pictures
  function visibleSigns(item, st) {
    const symbols = (item.innerText || "").replace(/[\p{L}\p{N}\s]/gu, "");
    const lines = [st, ...Array.from(item.children, (child) => getComputedStyle(child))].map((s) => s.textDecorationLine).filter((line) => line !== "none");
    return [symbols, pseudoText(item), lines.join(" "), st.borderTopStyle, item.querySelectorAll("svg, img").length].join("|");
  }

  // "R1" and "R2" are items of one kind. "Save" and "Delete" are not: their words tell them apart.
  function sameKindOfText(items) {
    return new Set(items.map((item) => (item.innerText || "").replace(/[^\p{L}]/gu, "").toLowerCase())).size === 1;
  }

  // Sets of red and green items that a person can select, where only the color shows the state. Gives the first red item.
  function redGreenSets() {
    const found = [];
    for (const group of Array.from(document.querySelectorAll("body *")).slice(0, 4000)) {
      if (group.childElementCount < 4 || group.childElementCount > 400) continue;
      const items = Array.from(group.children).filter((item) => getComputedStyle(item).cursor === "pointer" || /^(a|button)$/i.test(item.tagName));
      if (items.length < 4 || !sameKindOfText(items)) continue;
      const red = [];
      const green = [];
      for (const item of items) {
        const st = getComputedStyle(item);
        const hue = strongHue([st.backgroundColor, st.borderTopColor, st.color], 60);
        if (hue === null) continue;
        if (hue <= 25 || hue >= 335) red.push({ item, signs: visibleSigns(item, st) });
        else if (hue >= 90 && hue <= 165) green.push({ item, signs: visibleSigns(item, st) });
      }
      const same = red.find((r) => green.some((g) => g.signs === r.signs));
      if (same) found.push(same.item);
    }
    return found;
  }

  // True when items beside each other use the colors of the key, and nothing visible but the color tells them apart
  function keyExplainsColorOnlyItems(box, key) {
    const near = (a, b) => Math.min(Math.abs(a - b), 360 - Math.abs(a - b)) < 25;
    const groups = Array.from(document.querySelectorAll("body *"))
      .slice(0, 4000)
      .filter((el) => el.childElementCount >= 4 && el.childElementCount <= 400 && !el.contains(box) && !box.contains(el));
    // A key explains items of one kind ("R1", "R2"), or items with other words when they are in the same part of the page
    const part = /^(body|main)$/i.test(box.parentElement.tagName) ? box : box.parentElement;
    return groups.slice(0, 200).some((group) => {
      if (!part.contains(group) && !sameKindOfText([...group.children])) return false;
      const looks = new Map(); // words of the key -> visible signs of its items
      for (const item of group.children) {
        const st = getComputedStyle(item);
        const hue = strongHue([st.backgroundColor, st.borderTopColor, st.color], 24);
        const entry = hue === null ? null : key.find((m) => near(m.hue, hue));
        if (!entry) continue;
        const signs = `${(item.innerText || "").toLowerCase().includes(entry.words)}|${visibleSigns(item, st)}`;
        if (!looks.has(entry.words)) looks.set(entry.words, new Set());
        looks.get(entry.words).add(signs);
      }
      const all = [...looks.values()];
      return all.length >= 2 && all.some((a, i) => all.slice(i + 1).some((b) => [...a].some((signs) => b.has(signs))));
    });
  }

  // Links in a sentence that only a small color difference marks. Links in a menu or a list of links have no text around them.
  function linksMarkedByColorOnly() {
    return Array.from(document.querySelectorAll("p a[href], li a[href], td a[href], dd a[href]")).slice(0, 300).filter((a) => {
      // The line of text that holds the link. A title link in a card has a line of its own.
      let block = a;
      while (block.parentElement && /^(inline|contents)$/.test(getComputedStyle(block).display)) block = block.parentElement;
      if (block === a) return false;
      const linkText = Array.from(block.querySelectorAll("a, ul, ol, button")).map((el) => el.textContent).join("");
      const letters = (text) => (text || "").replace(/[^\p{L}]/gu, "").length;
      if (!letters(a.innerText) || letters(block.textContent) - letters(linkText) < 8) return false;
      const own = getComputedStyle(a);
      const around = getComputedStyle(a.parentElement);
      const isMarked =
        own.textDecorationLine.includes("underline") ||
        parseFloat(own.borderBottomWidth) >= 1 ||
        own.backgroundColor !== "rgba(0, 0, 0, 0)" ||
        own.backgroundImage !== "none" ||
        own.fontStyle !== around.fontStyle ||
        Math.abs(own.fontWeight - around.fontWeight) >= 200 ||
        a.querySelector("svg, img") !== null;
      const color = parseRGB(own.color);
      const textColor = parseRGB(around.color);
      return !isMarked && color && textColor && contrastRatio(color, textColor) < 3;
    });
  }

  // Marks whose color is the only information: alone in a box, or in the key of items that differ only in color
  function colorOnlyMarks() {
    const marks = smallColorMarks();
    // Two or more marks in one box are decoration, for example a picture of window buttons
    const lone = marks.filter((m) => m.isRound && !m.hasSymbol && m.el.parentElement.childElementCount === 1 && !(m.el.parentElement.innerText || "").trim());
    const found = new Set(new Set(lone.map((m) => m.color)).size >= 2 ? lone.slice(0, 40).map((m) => m.el) : []);
    for (const [box, key] of colorKeys(marks)) {
      if (keyExplainsColorOnlyItems(box, key)) key.forEach((m) => found.add(m.el));
    }
    // The marks of a key stand for its items, so look for sets without a key only when no key was reported
    if (!found.size) redGreenSets().forEach((item) => found.add(item));
    return [...found];
  }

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

  // Keep the list short, but never let repeated items (30 calendar cells) hide a different one (the submit button).
  function selectIssues(found) {
    const MAX_ISSUES = 45;
    const MAX_PER_KIND = 8;
    const looks = new Map();
    const ranked = found.map((issue) => {
      const el = document.querySelector(issue.selector);
      const look = `${issue.kind}|${el?.tagName}|${el?.getAttribute("class") || el?.id || ""}`;
      looks.set(look, (looks.get(look) || 0) + 1);
      return { issue, look, nth: looks.get(look) };
    });
    const kinds = new Map();
    const kept = new Set();
    for (const entry of [...ranked].sort((a, b) => a.nth - b.nth)) {
      const count = kinds.get(entry.issue.kind) || 0;
      if (kept.size >= MAX_ISSUES) break;
      if (count >= MAX_PER_KIND) continue;
      kinds.set(entry.issue.kind, count + 1);
      kept.add(entry);
    }
    return ranked
      .filter((entry) => kept.has(entry))
      .map(({ issue, look, nth }) =>
        nth === 1 && looks.get(look) > 1
          ? { ...issue, detail: `${issue.detail}. The page has ${looks.get(look)} elements like this.` }
          : issue,
      );
  }

  function probePage() {
    const issues = [];
    let counter = 1;
    const CONTROLS = "a, button, input, select, textarea, [role], [onclick], [tabindex]";
    // A pointer cursor marks a custom control on any site. Children inherit the cursor, so keep the outermost element.
    const looksClickable = (el) =>
      getComputedStyle(el).cursor === "pointer" && (!el.parentElement || getComputedStyle(el.parentElement).cursor !== "pointer");
    const candidates = Array.from(document.querySelectorAll("body *"))
      .slice(0, 4000)
      .filter((el) => el.matches(CONTROLS) || looksClickable(el))
      .slice(0, 1000);

    const targets = candidates.filter((el) => {
      const st = getComputedStyle(el);
      const shown = st.display !== "none" && st.visibility !== "hidden" && parseFloat(st.opacity) !== 0;
      return shown && (NATIVE_CONTROL.test(el.tagName) || el.hasAttribute("onclick") || st.cursor === "pointer");
    });

    for (const el of candidates) {
      const st = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      if (!isShown(el) || isInert(el)) continue;

      if (!el.id && !el.getAttribute("data-wf-ext-id")) {
        el.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
      }
      const sel = selectorFor(el);
      const tag = el.tagName.toLowerCase();
      const isNative = NATIVE_CONTROL.test(tag);
      const hasClick = el.hasAttribute("onclick") || st.cursor === "pointer";
      const name = controlName(el);

      if (!isNative && hasClick && !keyboardUsesAnotherElement(el) && !el.hasAttribute("tabindex")) {
        issues.push({ selector: sel, kind: "non_semantic_clickable", detail: `<${tag}> missing tabindex/keyboard support` });
      }
      const sizeProblem = isNative || hasClick ? targetSizeProblem(el, targets) : "";
      if (sizeProblem) {
        const why = sizeProblem === "crowded" ? "< 24x24px" : "is hard to hit with a tremor";
        issues.push({ selector: sel, kind: "tiny_target", detail: `${Math.round(r.width)}x${Math.round(r.height)}px ${why}` });
      }
      const isField = /^(input|select|textarea)$/.test(tag);
      if (isField && !inputHasName(el)) {
        const placeholder = el.getAttribute("placeholder");
        issues.push({ selector: sel, kind: "unlabeled_control", detail: placeholder ? `Input placeholder-only: "${placeholder}"` : `<${tag}> has no label` });
      }
      if (!isField && (tag === "button" || hasClick) && (!name || /^[×xX›‹<>+−\-•·]+$/.test(name))) {
        issues.push({ selector: sel, kind: "unlabeled_control", detail: `Missing or symbol-only label "${name}"` });
      }
      const words = (text) => (text || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
      const shown = ["input", "select", "textarea"].includes(tag) ? "" : words(el.innerText);
      const isControl = isNative || /^(button|link|checkbox|radio|switch|menuitem|tab|option)$/.test(el.getAttribute("role") || "");
      if (isControl && el.hasAttribute("aria-label") && !el.hasAttribute("aria-labelledby") && shown.length > 1 && shown.length <= 60 && !words(name).includes(shown)) {
        issues.push({ selector: sel, kind: "label_in_name", detail: `Shows "${shown}", but its accessible name is "${name}"` });
      }
      if (parseInt(el.getAttribute("tabindex") || "0", 10) > 0) {
        issues.push({ selector: sel, kind: "focus_trap", detail: `Positive tabindex="${el.getAttribute("tabindex")}"` });
      }
    }

    // Low text contrast on every visible element that owns text (WCAG 1.4.3)
    const textOwners = new Set();
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(), i = 0; n && i < 12000 && textOwners.size < 3000; n = walker.nextNode(), i++) {
      if (n.data.trim()) textOwners.add(n.parentElement);
    }
    let contrastCount = 0;
    for (const el of textOwners) {
      if (contrastCount >= 8) break;
      if (/^(script|style|noscript|template|option)$/i.test(el.tagName)) continue;
      if (!isShown(el)) continue;
      const fail = contrastFailure(el);
      if (!fail) continue;
      if (!el.id && !el.getAttribute("data-wf-ext-id")) el.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
      issues.push({ selector: selectorFor(el), kind: "low_contrast", detail: `Contrast ${fail.ratio.toFixed(2)}:1 (needs ${fail.required}:1)` });
      contrastCount++;
    }

    // --- Extended WCAG 2.2 Parity Checks ---
    if (!(document.documentElement.getAttribute("lang") || "").trim()) {
      issues.push({ selector: "html", kind: "missing_lang", detail: "Document <html> is missing a valid lang attribute (WCAG 3.1.1)" });
    }

    if (!document.querySelector("main, [role='main']")) {
      issues.push({ selector: "body", kind: "missing_landmark", detail: "Page has no <main> landmark (WCAG 1.3.1 / 2.4.1)" });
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
    if (headings.length > 0) {
      if (!headings.some((h) => headingLevel(h) === 1)) {
        issues.push({ selector: selectorFor(headings[0]), kind: "heading_hierarchy", detail: "Page has headings but no visible <h1> (WCAG 1.3.1 / 2.4.6)" });
      }
      let prevLvl = 0;
      for (const h of headings) {
        const lvl = headingLevel(h);
        if (prevLvl > 0 && lvl > prevLvl + 1) {
          issues.push({ selector: selectorFor(h), kind: "heading_hierarchy", detail: `Heading skips from level ${prevLvl} to level ${lvl} (WCAG 1.3.1 / 2.4.6)` });
        }
        prevLvl = lvl;
      }
    }

    for (const [id, count] of harmfulDuplicateIds()) {
      issues.push({ selector: `#${CSS.escape(id)}`, kind: "duplicate_ids", detail: `${count} elements have id="${id}", and a label or an ARIA attribute uses it (WCAG 4.1.2)` });
    }

    for (const img of Array.from(document.querySelectorAll("img")).slice(0, 600)) {
      const r = img.getBoundingClientRect();
      if (r.width <= 2 || r.height <= 2) continue;
      if (img.getAttribute("role") === "presentation" || img.getAttribute("aria-hidden") === "true") continue;
      if (!img.hasAttribute("alt")) {
        if (!img.id && !img.getAttribute("data-wf-ext-id")) img.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
        issues.push({ selector: selectorFor(img), kind: "missing_alt", detail: "Visible <img> is missing an alt attribute (WCAG 1.1.1)" });
      }
    }

    for (const media of Array.from(document.querySelectorAll("video, audio")).slice(0, 30)) {
      const r = media.getBoundingClientRect();
      if (media.tagName.toLowerCase() === "video" && (r.width <= 2 || r.height <= 2)) continue;
      const hasTrack = hasCaptions(media);
      const hasControls = media.hasAttribute("controls");
      if ((!hasTrack || !hasControls)) {
        if (!media.id && !media.getAttribute("data-wf-ext-id")) media.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
        issues.push({ selector: selectorFor(media), kind: "uncaptioned_media", detail: `<${media.tagName.toLowerCase()}> missing captions track or controls (WCAG 1.2.2)` });
      }
    }

    const flashing = new Set(); // an element that flashes gets one finding, not a second one for its motion
    for (const animation of document.getAnimations().slice(0, 200)) {
      const rate = flashesPerSecond(animation);
      if (!rate) continue;
      const el = animation.effect.target;
      flashing.add(el);
      if (!el.id && !el.getAttribute("data-wf-ext-id")) el.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
      issues.push({ selector: selectorFor(el), kind: "flash_hazard", detail: `${rate} flashes in one second; the limit is 3 (WCAG 2.3.1)` });
    }

    for (const el of Array.from(document.querySelectorAll("body *")).slice(0, 4000)) {
      const st = getComputedStyle(el);
      if (!flashing.has(el) && st.animationName && st.animationName !== "none" && st.animationIterationCount === "infinite") {
        const r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0 || isLoadingSign(el)) continue;
        if (!el.id && !el.getAttribute("data-wf-ext-id")) el.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
        issues.push({ selector: selectorFor(el), kind: "uncontrolled_motion", detail: `Infinite CSS animation "${st.animationName}" (WCAG 2.2.2)` });
      }
    }

    if (zoomLock()) {
      issues.push({ selector: "meta[name='viewport']", kind: "reflow_or_zoom_lock", detail: `The page stops zoom: "${zoomLock()}" (WCAG 1.4.4)` });
    }

    for (const [el, rule] of hoverOnlyContent()) {
      if (!el.id && !el.getAttribute("data-wf-ext-id")) el.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
      issues.push({ selector: selectorFor(el), kind: "hover_only_content", detail: `"${rule.slice(0, 70)}" opens content with the mouse only (WCAG 2.1.1)` });
    }

    for (const a of linksMarkedByColorOnly()) {
      const r = a.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) continue;
      if (!a.id && !a.getAttribute("data-wf-ext-id")) a.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
      issues.push({ selector: selectorFor(a), kind: "color_only_indicator", detail: `Only a small color difference marks the link "${a.innerText.trim().slice(0, 32)}" (WCAG 1.4.1)` });
    }

    for (const el of colorOnlyMarks()) {
      if (!el.id && !el.getAttribute("data-wf-ext-id")) el.setAttribute("data-wf-ext-id", `wfe-${counter++}`);
      issues.push({ selector: selectorFor(el), kind: "color_only_indicator", detail: "Color is the only sign of the status: no text and no symbol (WCAG 1.4.1)" });
    }

    const htmlExcerpt = (document.body?.outerHTML || "").replace(/<!--[\s\S]*?-->/g, "").slice(0, 6500);
    return {
      url: location.href,
      title: document.title || "",
      issues: selectIssues(issues),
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

  // Only attributes that describe an element: a repair must never change a link, a form, or a script
  const SAFE_ATTRIBUTES = new Set(["alt", "controls", "dir", "for", "lang", "role", "scope", "tabindex", "title"]);
  function isSafeAttribute(el, fix) {
    const attr = String(fix.attr || "").trim().toLowerCase();
    return SAFE_ATTRIBUTES.has(attr) || attr.startsWith("aria-") || (attr === "content" && el.matches('meta[name="viewport"]'));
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
                  if (isSafeAttribute(el, fix)) {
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
                        const closeBtn = el.querySelector(fix.value); // only a button of this dialog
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

  // The same rule as loads_a_file() on the server: a style with an address can send the content of the page away
  function cssLoadsAFile(css) {
    const plain = (text) =>
      text.replace(/\\(?:([0-9a-f]{1,6})\s?|([\s\S]))/gi, (_, hex, char) => {
        const code = hex ? parseInt(hex, 16) : 0;
        return char || (code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : "?");
      });
    return [css, css.replace(/\/\*[\s\S]*?\*\//g, "")].map(plain).some(
      (text) =>
        /@import\b|\bsrc\s*\(|image-set\s*\(/i.test(text) ||
        [...text.matchAll(/url\s*\(\s*['"]?\s*([^\s'")]{0,20})/gi)].some((m) => !/^(data:|#)/i.test(m[1])),
    );
  }

  function applyCssPatch(cssText) {
    if (cssLoadsAFile(cssText || "")) cssText = "";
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
    // Color lenses: Machado, Oliveira & Fernandes (2009), in linear RGB (the SVG default). Same values as the studio.
    if (lens === "color_blind" || lens === "deuteranopia") {
      mountColorMatrixLens(
        "wf-ext-deut-filter",
        "wf-lens-deut",
        "0.367322 0.860646 -0.227968 0 0  0.280085 0.672501 0.047413 0 0  -0.01182 0.04294 0.968881 0 0  0 0 0 1 0",
        styleEl
      );
    } else if (lens === "protanopia") {
      mountColorMatrixLens(
        "wf-ext-prot-filter",
        "wf-lens-prot",
        "0.152286 1.05258 -0.204868 0 0  0.114503 0.786281 0.099216 0 0  -0.003882 -0.048116 1.052 0 0  0 0 0 1 0",
        styleEl
      );
    } else if (lens === "tritanopia") {
      mountColorMatrixLens(
        "wf-ext-trit-filter",
        "wf-lens-trit",
        "1.25553 -0.076749 -0.178779 0 0  -0.078411 0.930809 0.147602 0 0  0.004733 0.691367 0.3039 0 0  0 0 0 1 0",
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

  // --- v2.0 Personal Assistive Aids (0ms local, zero eval, user-owned & opt-in) ---
  let aidCleanupFns = [];
  let toastTimer = null;
  let switchScanTimer = null;
  let switchScanPaused = false;
  let lastClickByEl = new WeakMap();

  function showToast(message) {
    let toast = document.getElementById("wf-ext-toast");
    if (!toast) {
      toast = document.createElement("div");
      toast.id = "wf-ext-toast";
      toast.setAttribute("role", "status");
      toast.setAttribute("aria-live", "polite");
      toast.style.cssText =
        "position:fixed;left:50%;bottom:20px;transform:translateX(-50%);z-index:2147483647;" +
        "max-width:min(92vw,420px);padding:10px 16px;border-radius:10px;" +
        "background:#0f172a;color:#f8fafc;border:1.5px solid #34d399;" +
        "font:600 13px/1.4 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;" +
        "box-shadow:0 12px 30px rgba(0,0,0,0.45);pointer-events:none;";
      (document.body || document.documentElement).appendChild(toast);
    }
    toast.textContent = String(message || "");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      if (toast) toast.remove();
    }, 3200);
  }

  function clearAssistiveAids() {
    for (const id of [
      "wf-ext-aid-style",
      "wf-ext-aid-svg",
      "wf-ext-aid-ruler",
      "wf-ext-aid-loupe",
      "wf-ext-aid-audio-banner",
      "wf-ext-aid-switch-bar",
    ]) {
      const el = document.getElementById(id);
      if (el) el.remove();
    }
    if (switchScanTimer) {
      clearInterval(switchScanTimer);
      switchScanTimer = null;
    }
    for (const fn of aidCleanupFns) {
      try {
        fn();
      } catch {
        // Ignore cleanup errors
      }
    }
    aidCleanupFns = [];
    document.documentElement.classList.remove(
      "wf-aid-daltonize",
      "wf-aid-low-vision",
      "wf-aid-motor",
      "wf-aid-vestibular",
      "wf-aid-dyslexia",
      "wf-aid-keyboard",
      "wf-aid-deaf"
    );
  }

  function escapeFocusTrap() {
    let released = 0;
    const active = document.activeElement;
    if (active && active !== document.body && typeof active.blur === "function") {
      active.blur();
    }
    const candidates = Array.from(
      document.querySelectorAll(
        "[role='dialog'], [aria-modal='true'], .modal, .cookie-banner, .cookie-modal, .consent-banner, .overlay, [data-focus-trap]"
      )
    );
    for (const el of candidates) {
      el.removeAttribute("aria-modal");
      const st = getComputedStyle(el);
      if (st.position === "fixed" || st.position === "absolute") {
        el.style.setProperty("pointer-events", "none", "important");
        el.style.setProperty("opacity", "0.18", "important");
        released += 1;
      }
    }
    for (const node of Array.from(document.querySelectorAll("[tabindex]")).slice(0, 400)) {
      const ti = parseInt(node.getAttribute("tabindex") || "0", 10);
      if (ti > 0) {
        node.setAttribute("tabindex", "0");
        released += 1;
      }
    }
    document.body?.style?.removeProperty("overflow");
    document.documentElement?.style?.removeProperty("overflow");
    const main = document.querySelector("main, [role='main'], h1, a, button");
    if (main) {
      if (!main.hasAttribute("tabindex") && !["A", "BUTTON", "INPUT"].includes(main.tagName)) {
        main.setAttribute("tabindex", "-1");
      }
      if (typeof main.focus === "function") main.focus();
    }
    const msg = "The focus is in the main part of the page. Press Tab to continue.";
    showToast(msg);
    return { ok: true, released, message: msg };
  }

  function mountDaltonizeSvg(mode) {
    // Daltonization: find the color difference that the Machado 2009 model loses, and move it to channels that stay visible.
    // Matrix = I + E(I - S), E = [[0,0,0],[0.7,1,0],[0.7,0,1]], S = the lens matrix of the same mode.
    const matrices = {
      deuteranopia: "1 0 0 0 0  0.1628 0.725 0.1122 0 0  0.4547 -0.6454 1.1907 0 0  0 0 0 1 0",
      protanopia: "1 0 0 0 0  0.4789 0.4769 0.0442 0 0  0.5973 -0.6887 1.0914 0 0  0 0 0 1 0",
      tritanopia: "1 0 0 0 0  -0.1005 1.1229 -0.0225 0 0  -0.1836 -0.6376 1.8212 0 0  0 0 0 1 0",
    };
    const vals = matrices[mode] || matrices.deuteranopia;
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.id = "wf-ext-aid-svg";
    svg.setAttribute("width", "0");
    svg.setAttribute("height", "0");
    svg.style.position = "absolute";
    const defs = document.createElementNS("http://www.w3.org/2000/svg", "defs");
    const filter = document.createElementNS("http://www.w3.org/2000/svg", "filter");
    filter.id = "wf-ext-daltonize-filter";
    const mat = document.createElementNS("http://www.w3.org/2000/svg", "feColorMatrix");
    mat.setAttribute("type", "matrix");
    mat.setAttribute("values", vals);
    filter.appendChild(mat);
    defs.appendChild(filter);
    svg.appendChild(defs);
    document.documentElement.appendChild(svg);
    return "wf-ext-daltonize-filter";
  }

  function mountAidRuler() {
    const ruler = document.createElement("div");
    ruler.id = "wf-ext-aid-ruler";
    ruler.setAttribute("aria-hidden", "true");
    ruler.style.cssText =
      "position:fixed;left:0;right:0;top:38%;height:60px;pointer-events:none;z-index:2147483645;" +
      "border-top:2px solid #2563eb;border-bottom:2px solid #2563eb;" +
      "box-shadow:0 0 0 200vmax rgba(8,11,16,0.34);transition:top 80ms linear;";
    document.documentElement.appendChild(ruler);
    const onMove = (e) => {
      ruler.style.top = `${Math.max(0, e.clientY - 30)}px`;
    };
    const onFocus = (e) => {
      if (e.target && typeof e.target.getBoundingClientRect === "function") {
        const r = e.target.getBoundingClientRect();
        if (r.height > 0) ruler.style.top = `${Math.max(0, r.top + r.height / 2 - 30)}px`;
      }
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    document.addEventListener("focusin", onFocus, { passive: true });
    aidCleanupFns.push(() => {
      window.removeEventListener("mousemove", onMove);
      document.removeEventListener("focusin", onFocus);
    });
  }

  function mountCleanMagnifier() {
    const loupe = document.createElement("div");
    loupe.id = "wf-ext-aid-loupe";
    loupe.setAttribute("aria-hidden", "true");
    loupe.style.cssText =
      "position:fixed;left:16px;bottom:16px;max-width:min(86vw,520px);padding:10px 14px;" +
      "border-radius:10px;background:#0f172a;color:#f8fafc;border:2px solid #60a5fa;" +
      "font:700 22px/1.35 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;" +
      "z-index:2147483646;pointer-events:none;box-shadow:0 12px 32px rgba(0,0,0,0.45);display:none;";
    document.documentElement.appendChild(loupe);
    const onOver = (e) => {
      const el = e.target;
      if (!el || el === loupe || el === document.body || el === document.documentElement) return;
      const txt = (el.getAttribute?.("aria-label") || el.innerText || el.value || el.placeholder || "")
        .replace(/\s+/g, " ")
        .trim()
        .slice(0, 140);
      if (!txt) {
        loupe.style.display = "none";
        return;
      }
      loupe.textContent = txt;
      loupe.style.display = "block";
    };
    document.addEventListener("mouseover", onOver, { passive: true });
    document.addEventListener("focusin", onOver, { passive: true });
    aidCleanupFns.push(() => {
      document.removeEventListener("mouseover", onOver);
      document.removeEventListener("focusin", onOver);
    });
  }

  function mountTremorClickGuard() {
    const onClickCapture = (e) => {
      const el = e.target?.closest?.("a, button, input, select, textarea, [role='button']");
      if (!el) return;
      const now = Date.now();
      const prev = lastClickByEl.get(el) || 0;
      if (now - prev < 350) {
        e.preventDefault();
        e.stopPropagation();
        return;
      }
      lastClickByEl.set(el, now);
    };
    document.addEventListener("click", onClickCapture, true);
    aidCleanupFns.push(() => document.removeEventListener("click", onClickCapture, true));
  }

  function mountDeafMediaAids() {
    const ensureBanner = (media) => {
      if (media.muted) return;
      let banner = document.getElementById("wf-ext-aid-audio-banner");
      if (!banner) {
        banner = document.createElement("div");
        banner.id = "wf-ext-aid-audio-banner";
        banner.setAttribute("role", "status");
        banner.style.cssText =
          "position:fixed;top:14px;right:14px;z-index:2147483646;display:flex;align-items:center;gap:10px;" +
          "padding:8px 12px;border-radius:10px;background:#0f172a;color:#f8fafc;border:2px solid #fbbf24;" +
          "font:700 12.5px/1.3 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;" +
          "box-shadow:0 10px 26px rgba(0,0,0,0.45);";
        const span = document.createElement("span");
        span.textContent = "🔊 Audio playing on this page";
        const muteBtn = document.createElement("button");
        muteBtn.type = "button";
        muteBtn.textContent = "Mute";
        muteBtn.style.cssText =
          "padding:4px 10px;border-radius:6px;border:1px solid #fbbf24;background:#1e293b;color:#f8fafc;font-weight:700;cursor:pointer;";
        muteBtn.addEventListener("click", () => {
          document.querySelectorAll("video, audio").forEach((m) => {
            m.muted = true;
            m.pause?.();
          });
          banner.remove();
        });
        banner.appendChild(span);
        banner.appendChild(muteBtn);
        (document.body || document.documentElement).appendChild(banner);
      }
    };
    const mediaEls = Array.from(document.querySelectorAll("video, audio"));
    for (const m of mediaEls) {
      if (!m.hasAttribute("controls")) m.setAttribute("controls", "");
      if (m.textTracks && m.textTracks.length > 0) {
        for (const t of Array.from(m.textTracks)) {
          if (t.kind === "captions" || t.kind === "subtitles") t.mode = "showing";
        }
      }
      const onPlay = () => ensureBanner(m);
      m.addEventListener("play", onPlay);
      aidCleanupFns.push(() => m.removeEventListener("play", onPlay));
      if (!m.paused && !m.muted) ensureBanner(m);
    }
  }

  function mountSwitchAutoScanner() {
    switchScanPaused = false;
    const bar = document.createElement("div");
    bar.id = "wf-ext-aid-switch-bar";
    bar.setAttribute("role", "region");
    bar.setAttribute("aria-label", "Single-switch auto scanner");
    bar.style.cssText =
      "position:fixed;bottom:14px;right:14px;z-index:2147483646;display:flex;align-items:center;gap:8px;" +
      "padding:8px 12px;border-radius:10px;background:#0f172a;color:#f8fafc;border:2px solid #34d399;" +
      "font:700 12px/1.3 -apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;box-shadow:0 10px 26px rgba(0,0,0,0.45);";
    const status = document.createElement("span");
    status.textContent = "Switch Scan: ON";
    const pauseBtn = document.createElement("button");
    pauseBtn.type = "button";
    pauseBtn.textContent = "Pause";
    pauseBtn.style.cssText =
      "padding:4px 10px;border-radius:6px;border:1px solid #60a5fa;background:#1e293b;color:#f8fafc;font-weight:700;cursor:pointer;";
    pauseBtn.addEventListener("click", () => {
      switchScanPaused = !switchScanPaused;
      pauseBtn.textContent = switchScanPaused ? "Resume" : "Pause";
      status.textContent = switchScanPaused ? "Switch Scan: PAUSED" : "Switch Scan: ON";
    });
    const activateBtn = document.createElement("button");
    activateBtn.type = "button";
    activateBtn.textContent = "Activate (Space)";
    activateBtn.style.cssText =
      "padding:4px 10px;border-radius:6px;border:none;background:#047857;color:#ffffff;font-weight:700;cursor:pointer;";
    activateBtn.addEventListener("click", () => {
      if (document.activeElement && !bar.contains(document.activeElement)) {
        document.activeElement.click?.();
      }
    });
    bar.appendChild(status);
    bar.appendChild(pauseBtn);
    bar.appendChild(activateBtn);
    (document.body || document.documentElement).appendChild(bar);

    let idx = 0;
    const getStops = () =>
      Array.from(
        document.querySelectorAll("a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex='0']")
      ).filter((el) => {
        if (bar.contains(el)) return false;
        const r = el.getBoundingClientRect();
        return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden";
      });

    switchScanTimer = setInterval(() => {
      if (switchScanPaused) return;
      const stops = getStops();
      if (!stops.length) return;
      const target = stops[idx % stops.length];
      idx += 1;
      target.focus?.();
    }, 1600);

    const onKey = (e) => {
      if (e.code === "Space" && document.activeElement && !["INPUT", "TEXTAREA"].includes(document.activeElement.tagName) && !bar.contains(document.activeElement)) {
        e.preventDefault();
        document.activeElement.click?.();
      }
    };
    document.addEventListener("keydown", onKey);
    aidCleanupFns.push(() => document.removeEventListener("keydown", onKey));
  }

  // Each text smaller than 16 px gets 16 px. A rule for body is not enough, because most sites set the size on the text.
  function enlargeSmallText() {
    const small = [];
    for (const el of document.querySelectorAll("body *")) {
      if (el.closest("[id^='wf-ext-']") || ["SCRIPT", "STYLE", "NOSCRIPT"].includes(el.tagName)) continue;
      const hasText = Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
      if (!hasText && !["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName)) continue;
      if (parseFloat(getComputedStyle(el).fontSize) < 16) small.push(el);
    }
    for (const el of small) {
      const before = [el.style.getPropertyValue("font-size"), el.style.getPropertyPriority("font-size")];
      el.style.setProperty("font-size", "16px", "important");
      aidCleanupFns.push(() => (before[0] ? el.style.setProperty("font-size", ...before) : el.style.removeProperty("font-size")));
    }
  }

  function applyAssistiveAids(config) {
    clearAssistiveAids();
    if (!config || !Array.isArray(config.profiles) || !config.profiles.length) {
      return { ok: true, activeProfiles: [] };
    }
    const profiles = new Set(config.profiles);
    const rules = [];

    if (profiles.has("color_blind")) {
      const fid = mountDaltonizeSvg(config.colorVisionMode || "deuteranopia");
      document.documentElement.classList.add("wf-aid-daltonize");
      rules.push(`html.wf-aid-daltonize { filter: url(#${fid}) !important; }`);
      rules.push(
        "html.wf-aid-daltonize .error, html.wf-aid-daltonize [aria-invalid='true'] { outline: 2px dashed #1d4ed8 !important; outline-offset: 2px !important; }"
      );
      rules.push(
        "html.wf-aid-daltonize .status-error::before, html.wf-aid-daltonize .is-error::before { content: '✕ '; font-weight: 800; }"
      );
      rules.push(
        "html.wf-aid-daltonize .status-ok::before, html.wf-aid-daltonize .is-ok::before { content: '✓ '; font-weight: 800; }"
      );
    }

    if (profiles.has("low_vision")) {
      document.documentElement.classList.add("wf-aid-low-vision");
      rules.push("html.wf-aid-low-vision body { line-height: 1.6 !important; }");
      enlargeSmallText();
      rules.push(
        "html.wf-aid-low-vision :focus-visible { outline: 3px solid #2563eb !important; outline-offset: 3px !important; }"
      );
      rules.push(
        "html.wf-aid-low-vision p, html.wf-aid-low-vision li, html.wf-aid-low-vision span, html.wf-aid-low-vision label { text-shadow: none !important; }"
      );
    }

    if (profiles.has("motor_tremor")) {
      document.documentElement.classList.add("wf-aid-motor");
      rules.push(
        "html.wf-aid-motor button, html.wf-aid-motor a[role='button'], html.wf-aid-motor input[type='checkbox'], html.wf-aid-motor input[type='radio'], html.wf-aid-motor [role='button'] { min-width: 36px !important; min-height: 36px !important; margin: 2px !important; }"
      );
    }

    if (profiles.has("vestibular_motion")) {
      document.documentElement.classList.add("wf-aid-vestibular");
      rules.push(
        "html.wf-aid-vestibular *, html.wf-aid-vestibular *::before, html.wf-aid-vestibular *::after { animation: none !important; animation-play-state: paused !important; transition-duration: 0.01ms !important; scroll-behavior: auto !important; }"
      );
      for (const v of Array.from(document.querySelectorAll("video[autoplay]"))) {
        v.pause?.();
        v.setAttribute("controls", "");
      }
    }

    if (profiles.has("cognitive_dyslexia")) {
      document.documentElement.classList.add("wf-aid-dyslexia");
      // The distances of WCAG 1.4.12. All text inherits them.
      rules.push("html.wf-aid-dyslexia body { letter-spacing: 0.12em !important; word-spacing: 0.16em !important; }");
      rules.push(
        "html.wf-aid-dyslexia p, html.wf-aid-dyslexia li, html.wf-aid-dyslexia label, html.wf-aid-dyslexia td { line-height: 1.75 !important; max-width: 72ch; }"
      );
    }

    if (profiles.has("switch_access") || profiles.has("screen_reader")) {
      document.documentElement.classList.add("wf-aid-keyboard");
      rules.push(
        "html.wf-aid-keyboard :focus-visible, html.wf-aid-keyboard :focus { outline: 3px solid #2563eb !important; outline-offset: 3px !important; }"
      );
      for (const node of Array.from(document.querySelectorAll("[tabindex]")).slice(0, 400)) {
        if (parseInt(node.getAttribute("tabindex") || "0", 10) > 0) {
          node.setAttribute("tabindex", "0");
        }
      }
      const onHotkey = (e) => {
        if (e.altKey && e.key === "1") {
          e.preventDefault();
          const main = document.querySelector("main, [role='main'], h1");
          if (main) {
            if (!main.hasAttribute("tabindex")) main.setAttribute("tabindex", "-1");
            main.focus();
            showToast("The focus is in the main part of the page.");
          }
        } else if (e.altKey && e.shiftKey && e.key.toLowerCase() === "e") {
          e.preventDefault();
          escapeFocusTrap();
        }
      };
      document.addEventListener("keydown", onHotkey);
      aidCleanupFns.push(() => document.removeEventListener("keydown", onHotkey));
    }

    if (profiles.has("deaf_hard_of_hearing")) {
      document.documentElement.classList.add("wf-aid-deaf");
      mountDeafMediaAids();
    }

    if (rules.length) {
      const styleEl = document.createElement("style");
      styleEl.id = "wf-ext-aid-style";
      styleEl.textContent = rules.join("\n");
      (document.head || document.documentElement).appendChild(styleEl);
    }

    if (config.focusRuler) mountAidRuler();
    if (config.cleanMagnifier) mountCleanMagnifier();
    if (config.tremorGuard) mountTremorClickGuard();
    if (config.switchAutoScan) mountSwitchAutoScanner();

    return { ok: true, activeProfiles: Array.from(profiles) };
  }

  function collectDescribeTargets() {
    let counter = 1;
    const items = [];
    for (const img of Array.from(document.querySelectorAll("img")).slice(0, 60)) {
      const r = img.getBoundingClientRect();
      if (r.width < 12 || r.height < 12) continue;
      const alt = (img.getAttribute("alt") || "").trim();
      if (alt) continue;
      if (!img.id && !img.getAttribute("data-wf-ext-id")) img.setAttribute("data-wf-ext-id", `wfd-${counter++}`);
      const near = (img.closest("figure, article, a, div")?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 140);
      items.push({
        selector: selectorFor(img),
        tag: "img",
        src: (img.currentSrc || img.getAttribute("src") || "").slice(0, 180),
        nearby_text: near,
        role: img.getAttribute("role") || "img",
        current_label: "",
      });
      if (items.length >= 15) break;
    }
    if (items.length < 15) {
      for (const el of Array.from(document.querySelectorAll("button, a[href], [role='button']")).slice(0, 120)) {
        const r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) continue;
        const label = (el.getAttribute("aria-label") || el.innerText || el.textContent || "").replace(/\s+/g, " ").trim();
        if (label && !/^[×xX›‹<>+−\-•·]+$/.test(label)) continue;
        if (!el.id && !el.getAttribute("data-wf-ext-id")) el.setAttribute("data-wf-ext-id", `wfd-${counter++}`);
        const near = (el.closest("header, nav, form, dialog, section, div")?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 140);
        items.push({
          selector: selectorFor(el),
          tag: el.tagName.toLowerCase(),
          src: "",
          nearby_text: near,
          role: el.getAttribute("role") || el.tagName.toLowerCase(),
          current_label: label,
        });
        if (items.length >= 15) break;
      }
    }
    return { url: location.href, title: document.title || "", items };
  }

  function applyDescriptions(descriptions) {
    let applied = 0;
    for (const d of descriptions || []) {
      if (!d || !d.selector || !d.label) continue;
      try {
        const el = document.querySelector(d.selector);
        if (!el) continue;
        if (d.kind === "alt" && el.tagName.toLowerCase() === "img") {
          el.setAttribute("alt", d.label);
        } else {
          el.setAttribute("aria-label", d.label);
        }
        el.setAttribute("data-wf-described", "1");
        applied += 1;
      } catch {
        // Ignore invalid selectors
      }
    }
    if (applied > 0) showToast(`${applied} ${applied === 1 ? "item has" : "items have"} a name now.`);
    return { ok: true, applied };
  }

  function collectSimplifyContext(fallbackSelection) {
    const liveSel = (window.getSelection?.()?.toString?.() || "").trim();
    const sel = String(liveSel || fallbackSelection || "").trim().slice(0, 4000);
    const formFields = [];
    for (const f of Array.from(document.querySelectorAll("input, select, textarea")).slice(0, 20)) {
      const r = f.getBoundingClientRect();
      if (r.width <= 0 || r.height <= 0) continue;
      const type = (f.getAttribute("type") || f.tagName).toLowerCase();
      if (type === "hidden" || type === "password") continue;
      const lbl =
        (f.id && document.querySelector(`label[for="${CSS.escape(f.id)}"]`)?.innerText) ||
        f.getAttribute("aria-label") ||
        f.getAttribute("placeholder") ||
        f.getAttribute("name") ||
        "";
      formFields.push({
        type,
        label: String(lbl).replace(/\s+/g, " ").trim().slice(0, 80),
        required: f.hasAttribute("required") || f.getAttribute("aria-required") === "true",
      });
    }
    const pageExcerpt = (document.body?.innerText || "").replace(/\s+/g, " ").trim().slice(0, 3500);
    return {
      url: location.href,
      title: document.title || "",
      selected_text: sel,
      form_fields: formFields,
      page_excerpt: pageExcerpt,
    };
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
      } else if (message.type === "wf_apply_aids") {
        sendResponse(applyAssistiveAids(message.config || null));
      } else if (message.type === "wf_clear_aids") {
        clearAssistiveAids();
        sendResponse({ ok: true });
      } else if (message.type === "wf_escape_focus_trap") {
        sendResponse(escapeFocusTrap());
      } else if (message.type === "wf_collect_describe_targets") {
        sendResponse(collectDescribeTargets());
      } else if (message.type === "wf_apply_descriptions") {
        sendResponse(applyDescriptions(message.descriptions || []));
      } else if (message.type === "wf_collect_simplify_context") {
        sendResponse(collectSimplifyContext(message.selectionText || ""));
      } else if (message.type === "wf_show_toast") {
        showToast(message.message || "");
        sendResponse({ ok: true });
      }
    })();
    return true;
  });
})();
