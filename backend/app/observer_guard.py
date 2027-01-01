"""Makes a MutationObserver in a generated repair safe.

Gemini sometimes writes an observer whose callback changes the page that it observes. Each change then calls the
callback again, and the page hangs. The guard replaces the observer inside the repair code only. The live page and the
exported code get the same text.
"""

from __future__ import annotations

import re

GUARD_NAME = "QuietObserver"

# The observer does not see the changes that its own callback makes. More than 50 calls in one second stop it.
_GUARD_JS = """function QuietObserver(callback) {
  let targets = [];
  let calls = [];
  const api = {
    observe(target, options) { targets.push([target, options]); inner.observe(target, options); },
    disconnect() { targets = []; inner.disconnect(); },
    takeRecords() { return inner.takeRecords(); },
  };
  const inner = new MutationObserver((records) => {
    const now = Date.now();
    calls = calls.filter((time) => now - time < 1000);
    calls.push(now);
    inner.disconnect();
    if (calls.length > 50) return;
    try {
      callback.call(api, records, api);
    } finally {
      targets.forEach(([target, options]) => inner.observe(target, options));
    }
  });
  return api;
}"""

_OBSERVER = re.compile(r"\b(?:(?:window|globalThis|self)\s*\.\s*)?(?:WebKit)?MutationObserver\b")


def guard_observers(js: str) -> str:
    if GUARD_NAME in js or not _OBSERVER.search(js):
        return js
    return f"(() => {{\n{_GUARD_JS}\n{_OBSERVER.sub(GUARD_NAME, js)}\n}})();"
