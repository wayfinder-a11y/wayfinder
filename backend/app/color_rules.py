"""Rule for information that only a color gives (WCAG 1.4.1). The DOM probe and the extension share it (a test compares the copies)."""
from __future__ import annotations

COLOR_RULES_JS = r"""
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
"""
