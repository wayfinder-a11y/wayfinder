// Wayfinder MV3 Service Worker
// Stateless & ephemeral-safe: all settings and saved site patches live in chrome.storage.local.

chrome.runtime.onInstalled.addListener(async () => {
  await chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true });
});

chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});

// Automatically re-apply saved accessibility patches when a user revisits a healed hostname
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.status !== "complete" || !tab.url) return;
  if (!tab.url.startsWith("http://") && !tab.url.startsWith("https://")) return;

  try {
    const hostname = new URL(tab.url).hostname;
    const { savedPatches = {} } = await chrome.storage.local.get("savedPatches");
    const entry = savedPatches[hostname];
    if (!entry || !entry.autoApply) return;

    await chrome.scripting.executeScript({
      target: { tabId },
      files: ["content/patcher.js"],
    });
    await chrome.tabs.sendMessage(tabId, {
      type: "wf_apply_patch",
      css_patch: entry.css_patch || "",
      dom_fixes: entry.dom_fixes || [],
      watch_dom: Boolean(entry.watchDom ?? true),
    });
    await chrome.action.setBadgeText({ tabId, text: "ON" });
    await chrome.action.setBadgeBackgroundColor({ tabId, color: "#047857" });
  } catch {
    // Ignore restricted chrome:// or extension pages
  }
});
