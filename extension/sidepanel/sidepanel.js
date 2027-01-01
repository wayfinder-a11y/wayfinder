// Wayfinder Shield v2.0.0 Side Panel (async/await only, CSP-safe, zero eval / inline handlers)

const DEFAULT_SERVER = "https://wayfinder-studio-771938198370.us-central1.run.app";

const tabAssist = document.getElementById("tab-assist");
const tabDev = document.getElementById("tab-dev");
const panelAssist = document.getElementById("panel-assist");
const panelDev = document.getElementById("panel-dev");

const backendInput = document.getElementById("backend-url");
const lensSelect = document.getElementById("lens-select");
const statusPill = document.getElementById("status-pill");
const alertBox = document.getElementById("alert-box");

const profileGrid = document.getElementById("profile-grid");
const colorModeRow = document.getElementById("color-mode-row");
const colorModeSelect = document.getElementById("color-mode-select");
const chkFocusRuler = document.getElementById("chk-focus-ruler");
const chkMagnifier = document.getElementById("chk-magnifier");
const chkTremorGuard = document.getElementById("chk-tremor-guard");
const chkSwitchScan = document.getElementById("chk-switch-scan");
const chkGlobalAids = document.getElementById("chk-global-aids");
const btnClearAids = document.getElementById("btn-clear-aids");

const btnHeal = document.getElementById("btn-heal");
const btnDescribe = document.getElementById("btn-describe");
const btnSimplify = document.getElementById("btn-simplify");
const btnEscape = document.getElementById("btn-escape");
const btnToggle = document.getElementById("btn-toggle");
const btnDownloadPatch = document.getElementById("btn-download-patch");
const autoRow = document.getElementById("auto-row");
const chkAuto = document.getElementById("chk-auto");
const watchRow = document.getElementById("watch-row");
const chkWatchDom = document.getElementById("chk-watch-dom");

const assistOutput = document.getElementById("assist-output");
const assistOutputTitle = document.getElementById("assist-output-title");
const assistOutputBody = document.getElementById("assist-output-body");
const btnReadAloud = document.getElementById("btn-read-aloud");

const results = document.getElementById("results");
const summaryHeading = document.getElementById("summary-heading");
const barrierList = document.getElementById("barrier-list");
const btnOpenStudio = document.getElementById("btn-open-studio");

let currentTabId = null;
let currentHostname = null;
let currentPatch = null;
let patchActive = false;
let lastReadAloudText = "";
let activeAudio = null;

function showAlert(msg) {
  alertBox.textContent = msg;
  alertBox.hidden = false;
}

function clearAlert() {
  alertBox.hidden = true;
  alertBox.textContent = "";
}

function setStatus(label, isOk = false) {
  statusPill.textContent = label;
  statusPill.classList.toggle("ok", isOk);
}

function getServerUrl() {
  return (backendInput.value.trim() || DEFAULT_SERVER).replace(/\/+$/, "");
}

function switchTab(mode) {
  const isAssist = mode === "assist";
  tabAssist.setAttribute("aria-selected", String(isAssist));
  tabDev.setAttribute("aria-selected", String(!isAssist));
  tabAssist.classList.toggle("active", isAssist);
  tabDev.classList.toggle("active", !isAssist);
  panelAssist.hidden = !isAssist;
  panelDev.hidden = isAssist;
}

async function getHttpTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.id || !tab.url || (!tab.url.startsWith("http://") && !tab.url.startsWith("https://"))) {
    throw new Error("Open an http:// or https:// web page first.");
  }
  currentTabId = tab.id;
  currentHostname = new URL(tab.url).hostname;
  return tab;
}

async function ensureContentScript(tabId) {
  await chrome.scripting.executeScript({
    target: { tabId },
    files: ["content/patcher.js"],
  });
}

function readAssistConfigFromUI() {
  const profiles = Array.from(profileGrid.querySelectorAll("input[type='checkbox']:checked")).map((c) => c.value);
  return {
    profiles,
    colorVisionMode: colorModeSelect.value || "deuteranopia",
    focusRuler: chkFocusRuler.checked,
    cleanMagnifier: chkMagnifier.checked,
    tremorGuard: chkTremorGuard.checked,
    switchAutoScan: chkSwitchScan.checked,
    autoApplyGlobal: chkGlobalAids.checked,
  };
}

function applyConfigToUI(cfg) {
  if (!cfg) return;
  const set = new Set(cfg.profiles || []);
  for (const input of profileGrid.querySelectorAll("input[type='checkbox']")) {
    input.checked = set.has(input.value);
  }
  colorModeSelect.value = cfg.colorVisionMode || "deuteranopia";
  colorModeRow.hidden = !set.has("color_blind");
  chkFocusRuler.checked = Boolean(cfg.focusRuler);
  chkMagnifier.checked = Boolean(cfg.cleanMagnifier);
  chkTremorGuard.checked = Boolean(cfg.tremorGuard);
  chkSwitchScan.checked = Boolean(cfg.switchAutoScan);
  chkGlobalAids.checked = Boolean(cfg.autoApplyGlobal);
}

async function saveAndPushAids() {
  const cfg = readAssistConfigFromUI();
  colorModeRow.hidden = !cfg.profiles.includes("color_blind");
  await chrome.storage.local.set({ assistConfig: cfg });
  try {
    const tab = await getHttpTab();
    await ensureContentScript(tab.id);
    if (cfg.profiles.length > 0 || cfg.focusRuler || cfg.cleanMagnifier || cfg.tremorGuard || cfg.switchAutoScan) {
      await chrome.tabs.sendMessage(tab.id, { type: "wf_apply_aids", config: cfg });
      setStatus("AIDS ON", true);
      await chrome.action.setBadgeText({ tabId: tab.id, text: patchActive ? "ON" : "AID" });
      await chrome.action.setBadgeBackgroundColor({ tabId: tab.id, color: "#047857" });
    } else {
      await chrome.tabs.sendMessage(tab.id, { type: "wf_clear_aids" });
      if (!patchActive) {
        setStatus("Ready", false);
        await chrome.action.setBadgeText({ tabId: tab.id, text: "" });
      }
    }
  } catch {
    // Allow configuring profiles even when viewing chrome://newtab
  }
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

function showAssistOutput(title, textForSpeech, buildBodyFn) {
  assistOutputTitle.textContent = title;
  lastReadAloudText = textForSpeech || "";
  assistOutputBody.textContent = "";
  buildBodyFn(assistOutputBody);
  assistOutput.hidden = false;
  btnReadAloud.hidden = !lastReadAloudText;
}

async function runDescribe(showErrors = true) {
  clearAlert();
  btnDescribe.disabled = true;
  setStatus("Describing…");
  try {
    const tab = await getHttpTab();
    await ensureContentScript(tab.id);
    const collected = await chrome.tabs.sendMessage(tab.id, { type: "wf_collect_describe_targets" });
    if (!collected.items || !collected.items.length) {
      showAssistOutput("All Visible Items Labeled", "Every visible image and button on this page already has a label.", (body) => {
        const p = document.createElement("p");
        p.textContent = "No unlabeled images or icon buttons found on this page.";
        body.appendChild(p);
      });
      setStatus("Ready", true);
      return;
    }

    let screenshotB64 = null;
    try {
      screenshotB64 = await chrome.tabs.captureVisibleTab(tab.windowId, { format: "jpeg", quality: 62 });
    } catch {
      screenshotB64 = null;
    }

    const cfg = readAssistConfigFromUI();
    const resp = await fetch(`${getServerUrl()}/api/assist/describe`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url: collected.url,
        title: collected.title,
        items: collected.items,
        screenshot_b64: screenshotB64,
        profiles: cfg.profiles,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || `Server returned HTTP ${resp.status}`);

    await chrome.tabs.sendMessage(tab.id, {
      type: "wf_apply_descriptions",
      descriptions: data.descriptions || [],
    });

    const speech = (data.descriptions || []).map((d) => d.label).join(". ");
    showAssistOutput(`${data.descriptions?.length || 0} Items Described (${data.latency_ms}ms)`, `${data.summary}. ${speech}`, (body) => {
      const sum = document.createElement("p");
      sum.textContent = data.summary;
      body.appendChild(sum);
      for (const item of data.descriptions || []) {
        const box = document.createElement("div");
        box.className = "assist-item";
        const strong = document.createElement("strong");
        strong.textContent = `${item.kind === "alt" ? "IMG alt" : "ARIA"}: ${item.label}`;
        box.appendChild(strong);
        if (item.detail) {
          const d = document.createElement("div");
          d.textContent = item.detail;
          box.appendChild(d);
        }
        body.appendChild(box);
      }
    });
    setStatus("LABELED", true);
  } catch (err) {
    if (showErrors) showAlert(err.message || "Could not describe elements.");
    setStatus("Error");
  } finally {
    btnDescribe.disabled = false;
  }
}

async function runSimplify(fallbackSelection = "") {
  clearAlert();
  btnSimplify.disabled = true;
  setStatus("Simplifying…");
  try {
    const tab = await getHttpTab();
    await ensureContentScript(tab.id);
    const ctx = await chrome.tabs.sendMessage(tab.id, {
      type: "wf_collect_simplify_context",
      selectionText: fallbackSelection,
    });
    const resp = await fetch(`${getServerUrl()}/api/assist/simplify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...ctx, reading_level: "simple" }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || `Server returned HTTP ${resp.status}`);

    const speechParts = [data.headline, data.plain_summary, ...(data.bullet_points || [])].filter(Boolean);
    showAssistOutput(data.headline || "Plain-Language Summary", speechParts.join(". "), (body) => {
      const p = document.createElement("p");
      p.textContent = data.plain_summary || "";
      body.appendChild(p);
      if (Array.isArray(data.bullet_points) && data.bullet_points.length) {
        const ul = document.createElement("ul");
        for (const bp of data.bullet_points) {
          const li = document.createElement("li");
          li.textContent = bp;
          ul.appendChild(li);
        }
        body.appendChild(ul);
      }
      if (Array.isArray(data.form_guide) && data.form_guide.length) {
        for (const fg of data.form_guide) {
          const box = document.createElement("div");
          box.className = "assist-item";
          const st = document.createElement("strong");
          st.textContent = fg.field;
          const ex = document.createElement("div");
          ex.textContent = fg.example ? `${fg.explanation} (e.g., ${fg.example})` : fg.explanation;
          box.appendChild(st);
          box.appendChild(ex);
          body.appendChild(box);
        }
      }
    });
    setStatus("READY", true);
  } catch (err) {
    showAlert(err.message || "Could not simplify content.");
    setStatus("Error");
  } finally {
    btnSimplify.disabled = false;
  }
}

async function consumePendingAssistAction() {
  const { pendingAssistAction } = await chrome.storage.local.get("pendingAssistAction");
  if (!pendingAssistAction || Date.now() - (pendingAssistAction.ts || 0) > 20000) return;
  await chrome.storage.local.remove("pendingAssistAction");
  switchTab("assist");
  if (pendingAssistAction.action === "describe") {
    await runDescribe(true);
  } else if (pendingAssistAction.action === "simplify") {
    await runSimplify(pendingAssistAction.selectionText || "");
  }
}

async function init() {
  const { serverUrl = DEFAULT_SERVER, savedPatches = {}, assistConfig = null } = await chrome.storage.local.get([
    "serverUrl",
    "savedPatches",
    "assistConfig",
  ]);
  backendInput.value = serverUrl;
  applyConfigToUI(assistConfig);

  try {
    const tab = await getHttpTab();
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
    if (assistConfig && assistConfig.autoApplyGlobal && (assistConfig.profiles || []).length) {
      await ensureContentScript(tab.id);
      await chrome.tabs.sendMessage(tab.id, { type: "wf_apply_aids", config: assistConfig });
      setStatus("AIDS ON", true);
    }
  } catch {
    // Non-http tab
  }

  await consumePendingAssistAction();
}

tabAssist.addEventListener("click", () => switchTab("assist"));
tabDev.addEventListener("click", () => switchTab("dev"));

profileGrid.addEventListener("change", saveAndPushAids);
colorModeSelect.addEventListener("change", saveAndPushAids);
chkFocusRuler.addEventListener("change", saveAndPushAids);
chkMagnifier.addEventListener("change", saveAndPushAids);
chkTremorGuard.addEventListener("change", saveAndPushAids);
chkSwitchScan.addEventListener("change", saveAndPushAids);
chkGlobalAids.addEventListener("change", saveAndPushAids);

btnClearAids.addEventListener("click", async () => {
  applyConfigToUI({ profiles: [], colorVisionMode: "deuteranopia", focusRuler: false, cleanMagnifier: false, tremorGuard: false, switchAutoScan: false, autoApplyGlobal: false });
  await saveAndPushAids();
});

backendInput.addEventListener("change", async () => {
  await chrome.storage.local.set({ serverUrl: backendInput.value.trim().replace(/\/+$/, "") });
});

btnHeal.addEventListener("click", async () => {
  clearAlert();
  btnHeal.disabled = true;
  setStatus("Auditing…");
  try {
    const tab = await getHttpTab();
    await ensureContentScript(tab.id);
    const probe = await chrome.tabs.sendMessage(tab.id, { type: "wf_probe" });
    setStatus("Healing…");

    const cfg = readAssistConfigFromUI();
    const resp = await fetch(`${getServerUrl()}/api/heal/tab`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...probe,
        profiles: cfg.profiles,
        color_vision_mode: cfg.colorVisionMode,
      }),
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
    btnToggle.textContent = "Disable Gemini Patch";
    btnDownloadPatch.hidden = false;
    autoRow.hidden = false;
    watchRow.hidden = false;
    setStatus("HEALED", true);
    await chrome.action.setBadgeText({ tabId: tab.id, text: "ON" });
    await chrome.action.setBadgeBackgroundColor({ tabId: tab.id, color: "#047857" });

    const { savedPatches = {} } = await chrome.storage.local.get("savedPatches");
    savedPatches[currentHostname] = currentPatch;
    await chrome.storage.local.set({ savedPatches });

    renderBarriers(data);
  } catch (err) {
    showAlert(err.message || "Failed to heal current tab.");
    setStatus("Error");
  } finally {
    btnHeal.disabled = false;
  }
});

btnDescribe.addEventListener("click", () => runDescribe(true));
btnSimplify.addEventListener("click", () => runSimplify(""));

btnEscape.addEventListener("click", async () => {
  clearAlert();
  try {
    const tab = await getHttpTab();
    await ensureContentScript(tab.id);
    const res = await chrome.tabs.sendMessage(tab.id, { type: "wf_escape_focus_trap" });
    setStatus("UNLOCKED", true);
    showAssistOutput("Focus Trap Escaped", res.message || "Page unlocked.", (body) => {
      const p = document.createElement("p");
      p.textContent = res.message || "Page unlocked and focus moved to main content.";
      body.appendChild(p);
    });
  } catch (err) {
    showAlert(err.message || "Could not unlock page.");
  }
});

btnReadAloud.addEventListener("click", async () => {
  if (!lastReadAloudText) return;
  if (activeAudio) {
    activeAudio.pause();
    activeAudio = null;
  }
  btnReadAloud.disabled = true;
  btnReadAloud.textContent = "Speaking…";
  try {
    const resp = await fetch(`${getServerUrl()}/api/assist/tts`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: lastReadAloudText.slice(0, 800), persona: "cognitive_dyslexia" }),
    });
    const data = await resp.json();
    if (resp.ok && data.audio_b64) {
      activeAudio = new Audio(`data:${data.mime_type || "audio/wav"};base64,${data.audio_b64}`);
      await activeAudio.play();
      activeAudio.onended = () => {
        btnReadAloud.textContent = "Read Aloud";
        btnReadAloud.disabled = false;
      };
      return;
    }
    throw new Error("TTS fallback");
  } catch {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(lastReadAloudText.slice(0, 800));
      utter.onend = () => {
        btnReadAloud.textContent = "Read Aloud";
        btnReadAloud.disabled = false;
      };
      window.speechSynthesis.speak(utter);
    } else {
      btnReadAloud.textContent = "Read Aloud";
      btnReadAloud.disabled = false;
    }
  }
});

btnToggle.addEventListener("click", async () => {
  if (!currentTabId || !currentPatch) return;
  try {
    if (patchActive) {
      await chrome.tabs.sendMessage(currentTabId, { type: "wf_remove_patch" });
      patchActive = false;
      btnToggle.textContent = "Re-Apply Gemini Patch";
      setStatus("OFF", false);
      await chrome.action.setBadgeText({ tabId: currentTabId, text: "" });
    } else {
      await chrome.tabs.sendMessage(currentTabId, {
        type: "wf_apply_patch",
        css_patch: currentPatch.css_patch,
        dom_fixes: currentPatch.dom_fixes,
        watch_dom: chkWatchDom.checked,
      });
      patchActive = true;
      btnToggle.textContent = "Disable Gemini Patch";
      setStatus("HEALED", true);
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
    const tab = await getHttpTab();
    await ensureContentScript(tab.id);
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
  await chrome.tabs.create({ url: `${getServerUrl()}/studio` });
});

chrome.runtime.onMessage.addListener((message) => {
  if (message && message.type === "wf_run_pending_assist") {
    consumePendingAssistAction();
  }
});

init();
