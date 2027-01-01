// Wayfinder Companion Side Panel (async/await only, CSP-safe, zero inline handlers)

const DEFAULT_SERVER = "https://wayfinder-studio-771938198370.us-central1.run.app";

const backendInput = document.getElementById("backend-url");
const lensSelect = document.getElementById("lens-select");
const statusPill = document.getElementById("status-pill");
const btnHeal = document.getElementById("btn-heal");
const btnToggle = document.getElementById("btn-toggle");
const btnDownloadPatch = document.getElementById("btn-download-patch");
const autoRow = document.getElementById("auto-row");
const chkAuto = document.getElementById("chk-auto");
const watchRow = document.getElementById("watch-row");
const chkWatchDom = document.getElementById("chk-watch-dom");
const alertBox = document.getElementById("alert-box");
const results = document.getElementById("results");
const summaryHeading = document.getElementById("summary-heading");
const barrierList = document.getElementById("barrier-list");
const btnOpenStudio = document.getElementById("btn-open-studio");

let currentTabId = null;
let currentHostname = null;
let currentPatch = null;
let patchActive = false;

function showAlert(msg) {
  alertBox.textContent = msg;
  alertBox.hidden = false;
}

function clearAlert() {
  alertBox.hidden = true;
  alertBox.textContent = "";
}

function renderBarriers(data) {
  summaryHeading.textContent = `${data.summary} (${data.latency_ms}ms)`;
  barrierList.textContent = "";
  for (const b of data.barriers || []) {
    const card = document.createElement("article");
    card.className = "barrier-card";
    const meta = document.createElement("div");
    meta.className = "barrier-meta";
    meta.textContent = `${b.wcag_criterion} · ${b.selector}`;
    const title = document.createElement("strong");
    title.textContent = b.title;
    const desc = document.createElement("div");
    desc.textContent = b.explanation;
    card.appendChild(meta);
    card.appendChild(title);
    card.appendChild(desc);
    barrierList.appendChild(card);
  }
  results.hidden = false;
}

async function init() {
  const { serverUrl = DEFAULT_SERVER, savedPatches = {} } = await chrome.storage.local.get([
    "serverUrl",
    "savedPatches",
  ]);
  backendInput.value = serverUrl;

  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (tab && tab.url && (tab.url.startsWith("http://") || tab.url.startsWith("https://"))) {
    currentTabId = tab.id;
    currentHostname = new URL(tab.url).hostname;
    const saved = savedPatches[currentHostname];
    if (saved) {
      currentPatch = saved;
      chkAuto.checked = Boolean(saved.autoApply);
      chkWatchDom.checked = saved.watchDom !== false;
      autoRow.hidden = false;
      watchRow.hidden = false;
      btnToggle.hidden = false;
      btnDownloadPatch.hidden = false;
      renderBarriers(saved);
    }
  }
}

backendInput.addEventListener("change", async () => {
  const val = backendInput.value.trim().replace(/\/+$/, "");
  await chrome.storage.local.set({ serverUrl: val });
});

btnHeal.addEventListener("click", async () => {
  clearAlert();
  btnHeal.disabled = true;
  statusPill.textContent = "Auditing…";

  try {
    const serverUrl = (backendInput.value.trim() || DEFAULT_SERVER).replace(/\/+$/, "");
    await chrome.storage.local.set({ serverUrl });

    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id || !tab.url || (!tab.url.startsWith("http://") && !tab.url.startsWith("https://"))) {
      throw new Error("Open an http:// or https:// web page first to audit it.");
    }
    currentTabId = tab.id;
    currentHostname = new URL(tab.url).hostname;

    // Ensure CSP-safe content script is injected
    await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ["content/patcher.js"],
    });

    const probe = await chrome.tabs.sendMessage(tab.id, { type: "wf_probe" });
    statusPill.textContent = "Healing…";

    const resp = await fetch(`${serverUrl}/api/heal/tab`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(probe),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || `Server returned HTTP ${resp.status}`);

    await chrome.tabs.sendMessage(tab.id, {
      type: "wf_apply_patch",
      css_patch: data.css_patch,
      dom_fixes: data.dom_fixes,
      watch_dom: chkWatchDom.checked,
    });

    currentPatch = { ...data, autoApply: chkAuto.checked, watchDom: chkWatchDom.checked };
    patchActive = true;
    btnToggle.hidden = false;
    btnToggle.textContent = "Disable Patch";
    btnDownloadPatch.hidden = false;
    autoRow.hidden = false;
    watchRow.hidden = false;
    statusPill.textContent = "HEALED";
    statusPill.classList.add("ok");
    await chrome.action.setBadgeText({ tabId: tab.id, text: "ON" });
    await chrome.action.setBadgeBackgroundColor({ tabId: tab.id, color: "#047857" });

    const { savedPatches = {} } = await chrome.storage.local.get("savedPatches");
    savedPatches[currentHostname] = currentPatch;
    await chrome.storage.local.set({ savedPatches });

    renderBarriers(data);
  } catch (err) {
    showAlert(err.message || "Failed to heal current tab.");
    statusPill.textContent = "Error";
  } finally {
    btnHeal.disabled = false;
  }
});

btnToggle.addEventListener("click", async () => {
  if (!currentTabId || !currentPatch) return;
  try {
    if (patchActive) {
      await chrome.tabs.sendMessage(currentTabId, { type: "wf_remove_patch" });
      patchActive = false;
      btnToggle.textContent = "Re-Apply Patch";
      statusPill.textContent = "OFF";
      statusPill.classList.remove("ok");
      await chrome.action.setBadgeText({ tabId: currentTabId, text: "" });
    } else {
      await chrome.tabs.sendMessage(currentTabId, {
        type: "wf_apply_patch",
        css_patch: currentPatch.css_patch,
        dom_fixes: currentPatch.dom_fixes,
        watch_dom: chkWatchDom.checked,
      });
      patchActive = true;
      btnToggle.textContent = "Disable Patch";
      statusPill.textContent = "HEALED";
      statusPill.classList.add("ok");
      await chrome.action.setBadgeText({ tabId: currentTabId, text: "ON" });
    }
  } catch (err) {
    showAlert(err.message || "Could not toggle patch.");
  }
});

chkAuto.addEventListener("change", async () => {
  if (!currentHostname) return;
  const { savedPatches = {} } = await chrome.storage.local.get("savedPatches");
  if (savedPatches[currentHostname]) {
    savedPatches[currentHostname].autoApply = chkAuto.checked;
    await chrome.storage.local.set({ savedPatches });
  }
});

chkWatchDom.addEventListener("change", async () => {
  if (currentHostname) {
    const { savedPatches = {} } = await chrome.storage.local.get("savedPatches");
    if (savedPatches[currentHostname]) {
      savedPatches[currentHostname].watchDom = chkWatchDom.checked;
      await chrome.storage.local.set({ savedPatches });
    }
  }
  if (currentTabId && patchActive) {
    try {
      await chrome.tabs.sendMessage(currentTabId, {
        type: "wf_set_watch_dom",
        watch_dom: chkWatchDom.checked,
      });
    } catch {
      // Ignore detached tab errors
    }
  }
});

lensSelect.addEventListener("change", async () => {
  clearAlert();
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.id || !tab.url || (!tab.url.startsWith("http://") && !tab.url.startsWith("https://"))) {
      throw new Error("Open an http:// or https:// web page first to preview a lens.");
    }
    await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      files: ["content/patcher.js"],
    });
    await chrome.tabs.sendMessage(tab.id, { type: "wf_set_lens", lens: lensSelect.value });
  } catch (err) {
    showAlert(err.message || "Could not apply empathy lens to this tab.");
  }
});

btnDownloadPatch.addEventListener("click", () => {
  if (!currentPatch) return;
  const content = `/* Wayfinder Accessibility Shield Patch for ${currentHostname || "tab"} */\n${currentPatch.css_patch || ""}\n`;
  const blob = new Blob([content], { type: "text/css;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `wayfinder-${currentHostname || "tab"}.css`;
  a.click();
  URL.revokeObjectURL(url);
});

btnOpenStudio.addEventListener("click", async () => {
  const serverUrl = (backendInput.value.trim() || DEFAULT_SERVER).replace(/\/+$/, "");
  await chrome.tabs.create({ url: `${serverUrl}/studio` });
});

init();
