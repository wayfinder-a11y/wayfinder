// Wayfinder MV3 Service Worker (v2.0.0)
// Stateless & ephemeral-safe: all settings, assistive profiles, and saved site patches live in chrome.storage.local.

async function setupContextMenus() {
  try {
    await chrome.contextMenus.removeAll();
    chrome.contextMenus.create({
      id: "wf_ctx_describe",
      title: "Wayfinder: Describe this image / control",
      contexts: ["image", "link", "page"],
    });
    chrome.contextMenus.create({
      id: "wf_ctx_simplify",
      title: "Wayfinder: Simplify & explain this text",
      contexts: ["selection", "page"],
    });
  } catch {
    // Ignore duplicate or unavailable menu API errors in constrained environments
  }
}

chrome.runtime.onInstalled.addListener(async () => {
  await chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
  await setupContextMenus();
});

chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (!tab || !tab.id || !tab.url || (!tab.url.startsWith("http://") && !tab.url.startsWith("https://"))) {
    return;
  }
  const action = info.menuItemId === "wf_ctx_describe" ? "describe" : info.menuItemId === "wf_ctx_simplify" ? "simplify" : null;
  if (!action) return;

  try {
    await chrome.sidePanel.open({ windowId: tab.windowId });
  } catch {
    // Panel may already be open or blocked by gesture rules
  }

  const pending = {
    action,
    tabId: tab.id,
    selectionText: info.selectionText || "",
    srcUrl: info.srcUrl || "",
    ts: Date.now(),
  };
  await chrome.storage.local.set({ pendingAssistAction: pending });

  try {
    await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ["content/patcher.js"],
    });
    await chrome.tabs.sendMessage(tab.id, {
      type: "wf_show_toast",
      message: action === "describe" ? "Wayfinder: Describing unlabeled items in Side Panel…" : "Wayfinder: Simplifying selection in Side Panel…",
    });
  } catch {
    // Ignore restricted pages
  }

  try {
    await chrome.runtime.sendMessage({ type: "wf_run_pending_assist" });
  } catch {
    // Side panel may still be initializing and will read pendingAssistAction on init()
  }
});

// Automatically re-apply saved Personal Assistive Aids and/or per-site Gemini patches on page load
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.status !== "complete" || !tab.url) return;
  if (!tab.url.startsWith("http://") && !tab.url.startsWith("https://")) return;

  try {
    const hostname = new URL(tab.url).hostname;
    const { savedPatches = {}, assistConfig = null } = await chrome.storage.local.get([
      "savedPatches",
      "assistConfig",
    ]);

    const hasGlobalAids = Boolean(
      assistConfig && assistConfig.autoApplyGlobal && Array.isArray(assistConfig.profiles) && assistConfig.profiles.length > 0
    );
    const entry = savedPatches[hostname];
    const hasSitePatch = Boolean(entry && entry.autoApply);
    if (!hasGlobalAids && !hasSitePatch) return;

    await chrome.scripting.executeScript({
      target: { tabId },
      files: ["content/patcher.js"],
    });

    if (hasGlobalAids) {
      await chrome.tabs.sendMessage(tabId, {
        type: "wf_apply_aids",
        config: assistConfig,
      });
    }

    if (hasSitePatch) {
      await chrome.tabs.sendMessage(tabId, {
        type: "wf_apply_patch",
        css_patch: entry.css_patch || "",
        dom_fixes: entry.dom_fixes || [],
        watch_dom: Boolean(entry.watchDom ?? true),
      });
    }

    await chrome.action.setBadgeText({ tabId, text: hasSitePatch ? "ON" : "AID" });
    await chrome.action.setBadgeBackgroundColor({ tabId, color: "#047857" });
  } catch {
    // Ignore restricted chrome:// or extension pages
  }
});
