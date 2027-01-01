"""Flash meter and flash guard for WCAG 2.3.1 (Three Flashes or Below Threshold).

The meter reads the style of an element at many times of its animation. It does this in one script turn, so the
browser paints nothing and no person sees a flash. The guard stops a dangerous animation when it starts, in every
lens, because a visitor of the studio can have photosensitive epilepsy.

Limits: the meter reads CSS and Web Animations. It does not measure videos, GIF files, or changes made by a timer.
"""
from __future__ import annotations

# A flash is a pair of opposite changes of 10% or more in relative luminance, where the darker state is below 0.80.
# The limit is three flashes in one second, on an area of 25% of a 341 x 256 px block (21,824 px²).
FLASH_JS = r"""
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
"""

# Runs in each page before its own scripts.
FLASH_GUARD_JS = (
    "(() => {"
    + FLASH_JS
    + r"""
  const seen = new WeakSet();
  const held = (window.__wfHeldFlashes = new Set());
  const check = () => {
    for (const animation of document.getAnimations ? document.getAnimations() : []) {
      if (seen.has(animation)) continue;
      seen.add(animation);
      try {
        if (flashesPerSecond(animation)) {
          animation.pause();
          held.add(animation);
        }
      } catch {}
    }
  };
  document.addEventListener("animationstart", check, true);
  setInterval(check, 250); // element.animate() sends no start event
})();"""
)

# Part of the page probe. It also starts an animation again after a repair made it safe.
FLASH_PROBE_JS = (
    FLASH_JS
    + r"""
  for (const animation of document.getAnimations ? document.getAnimations().slice(0, 200) : []) {
    const rate = flashesPerSecond(animation);
    if (rate) {
      const el = animation.effect.target;
      const name = animation.animationName ? ` "${animation.animationName}"` : "";
      addIssue(el, "flash_hazard", `Element ${selectorFor(el)} has an animation${name} that flashes ${rate} times in one second. The limit is 3, because more can cause a seizure (WCAG 2.3.1).`, { flash_rate: rate });
    } else if (window.__wfHeldFlashes?.delete(animation)) {
      animation.play();
    }
  }
"""
)
