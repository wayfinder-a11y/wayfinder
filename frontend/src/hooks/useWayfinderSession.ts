import { useCallback, useEffect, useRef, useState } from "react";
import type {
  PassResult,
  A2UIComponent,
  AuthConfig,
  CaptionState,
  DeviceProfile,
  ModelActivityState,
  OverlayTelemetry,
  PatchProposal,
  PersonaId,
  PhaseId,
  ProgressUpdate,
  RunSummary,
  SavedAuditDTO,
  StudioMode,
} from "../types";
import type { VoiceResult } from "../components/VoiceDock";
import { hasDeviceVoice } from "../utils/deviceVoice";
import { withPictures, type SavedMessages } from "../utils/auditHistory";
import { loadRecordedRun } from "../utils/recordedRun";
import { describeScanShown, type ScanShown } from "../utils/scanShown";

function makeSessionId(): string {
  return `wf-${Math.random().toString(36).slice(2, 10)}`;
}

const INITIAL_MODELS: ModelActivityState = {
  helium: { active: false, latencyMs: null },
  decision_2: { active: false, latencyMs: null },
  neon_4: { active: false, latencyMs: null },
  tts_38: { active: false, latencyMs: null },
};

/** Start of a queue item that the voice of the browser speaks. Other items are audio data. */
const BROWSER_VOICE = "browser-voice:";

/** The server refused an audit because of its budget for AI work. */
export const LIMIT_CODES = ["daily_limit", "visitor_limit", "login_required"];

export type VoiceMode = "off" | "device" | "gemini";

const VOICE_KEY = "wayfinder-voice";

function savedVoice(): VoiceMode {
  try {
    return localStorage.getItem(VOICE_KEY) === "off" ? "off" : "device";
  } catch {
    return "device";
  }
}

const resultInWords = (r: RunSummary) => {
  const pass = (status: string, steps: number) => `${status} after ${steps} step${steps === 1 ? "" : "s"}`;
  const found = typeof r.before_issues_count === "number" ? ` Findings: ${r.before_issues_count} before, ${r.after_issues_count ?? 0} after.` : "";
  return `Audit finished. Before the repair: ${pass(r.before_status, r.before_steps)}. After the repair: ${pass(r.after_status, r.after_steps)}.${found}`;
};

export function useWayfinderSession(onAnnounce: (msg: string, urgent?: boolean) => void, active = true) {
  const sessionIdRef = useRef<string>(makeSessionId());
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const reconnectAttemptRef = useRef<number>(0);

  const [connected, setConnected] = useState(false);
  const [geminiConfigured, setGeminiConfigured] = useState(true);
  const [loginRequired, setLoginRequired] = useState(false);
  // The account that the server knows on this connection
  const [serverUid, setServerUid] = useState<string | null>(null);
  const [studioMode, setStudioMode] = useState<StudioMode>("feel");
  const studioModeRef = useRef<StudioMode>("feel");
  studioModeRef.current = studioMode;

  const [phase, setPhase] = useState<PhaseId>("idle");
  const [phaseMessage, setPhaseMessage] = useState("Opening the page…");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [errorCode, setErrorCode] = useState<string | null>(null);
  const [waitsForBrowser, setWaitsForBrowser] = useState(false);
  // The day of the recorded audit that plays now
  const [recordedOn, setRecordedOn] = useState<string | null>(null);
  const recordingRef = useRef<{ timer?: number } | null>(null);
  const handleRef = useRef<(msg: any) => void>(() => {});
  const quietRef = useRef(false);
  // The audit of this page in the history: it runs now, or it is open as a saved result
  const [auditId, setAuditId] = useState<string | null>(null);
  const [savedAudit, setSavedAudit] = useState<SavedAuditDTO | null>(null);
  // The connection ended during this audit. The server continues it
  const [lostAuditId, setLostAuditId] = useState<string | null>(null);
  const liveAuditRef = useRef<string | null>(null);

  const [frameSrc, setFrameSrc] = useState<string | null>(null);
  const [frameSize, setFrameSize] = useState<{ width: number; height: number }>({ width: 1280, height: 800 });
  const [overlay, setOverlay] = useState<OverlayTelemetry | null>(null);
  const [caption, setCaption] = useState<CaptionState | null>(null);
  const [beforeResult, setBeforeResult] = useState<PassResult | null>(null);
  const [models, setModels] = useState<ModelActivityState>(INITIAL_MODELS);
  const [previewIssuesCount, setPreviewIssuesCount] = useState<number | null>(null);
  const [previewSlipMessage, setPreviewSlipMessage] = useState<string | null>(null);
  const [voiceResult, setVoiceResult] = useState<VoiceResult | null>(null);
  const [goalSuggestion, setGoalSuggestion] = useState<string | null>(null);
  // The address as the person typed it, and as the server opened it
  const askedUrlRef = useRef<string | null>(null);
  const [openedUrls, setOpenedUrls] = useState<string[]>([]);
  const [stepFrames, setStepFrames] = useState<Record<string, string>>({});
  const [stepOverlays, setStepOverlays] = useState<Record<string, OverlayTelemetry>>({});
  const [progress, setProgress] = useState<ProgressUpdate | null>(null);

  const [inspectorComponents, setInspectorComponents] = useState<A2UIComponent[]>([]);
  const [patch, setPatch] = useState<PatchProposal | null>(null);
  const [patchEnabled, setPatchEnabled] = useState(false);
  const [summary, setSummary] = useState<RunSummary | null>(null);
  const [beforeWipeSrc, setBeforeWipeSrc] = useState<string | null>(null);
  const [afterWipeSrc, setAfterWipeSrc] = useState<string | null>(null);
  const [activeDemoId, setActiveDemoId] = useState<string | null>("checkout");
  const [takeControl, setTakeControl] = useState(true);
  const [authConfigured, setAuthConfigured] = useState(false);
  const [authSummary, setAuthSummary] = useState("");
  const [authSecretNames, setAuthSecretNames] = useState<string[]>([]);
  const [loadedSite, setLoadedSite] = useState<{
    id: string;
    name: string;
    url: string;
    default_goal: string;
    default_device: DeviceProfile;
    default_persona: PersonaId;
    vcs_connection_id: string | null;
    repo_full_name: string;
    repo_branch: string;
    repo_file_path: string;
  } | null>(null);

  // The voice of the device is free. A Gemini voice costs money, so it speaks only when the person selects it.
  const [voice, setVoice] = useState<VoiceMode>(savedVoice);
  const voiceRef = useRef(voice);
  voiceRef.current = voice;
  const geminiRunRef = useRef(false); // the server makes a Gemini voice for this run
  const [isSpeaking, setIsSpeaking] = useState(false);
  const audioMapRef = useRef<Map<string, string>>(new Map());
  const audioQueueRef = useRef<string[]>([]);
  const currentAudioRef = useRef<HTMLAudioElement | null>(null);
  const browserVoiceRef = useRef<SpeechSynthesisUtterance | null>(null);
  const lastSpokenSRRef = useRef<string>("");

  const speakInstantSR = useCallback((text: string) => {
    if (!hasDeviceVoice()) return;
    if (!text || text === lastSpokenSRRef.current) return;
    lastSpokenSRRef.current = text;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = "en-US";
      utter.rate = 1.12;
      window.speechSynthesis.speak(utter);
    } catch {
      // ignore speech synthesis restrictions
    }
  }, []);

  const playNextAudio = useCallback(() => {
    if (currentAudioRef.current || browserVoiceRef.current) return;
    const nextSrc = audioQueueRef.current.shift();
    if (!nextSrc) {
      setIsSpeaking(false);
      return;
    }
    setIsSpeaking(true);
    if (nextSrc.startsWith(BROWSER_VOICE)) {
      const text = nextSrc.slice(BROWSER_VOICE.length);
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = "en-US";
      // Some browsers have no voice and never report the end, so a timer also ends the turn.
      const timer = window.setTimeout(() => finish(), 4000 + text.length * 90);
      const finish = () => {
        window.clearTimeout(timer);
        if (browserVoiceRef.current !== utter) return;
        browserVoiceRef.current = null;
        playNextAudio();
      };
      browserVoiceRef.current = utter;
      utter.onend = finish;
      utter.onerror = finish;
      window.speechSynthesis.speak(utter);
      return;
    }
    const audio = new Audio(nextSrc);
    currentAudioRef.current = audio;
    const done = () => {
      currentAudioRef.current = null;
      playNextAudio();
    };
    audio.onended = done;
    audio.onerror = done;
    audio.play().catch(done);
  }, []);

  const stopAudio = useCallback(() => {
    audioQueueRef.current = [];
    browserVoiceRef.current = null;
    if (currentAudioRef.current) {
      currentAudioRef.current.pause();
      currentAudioRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // ignore
      }
    }
    setIsSpeaking(false);
  }, []);

  const replayStepAudio = useCallback(
    (stepId: string) => {
      const src = audioMapRef.current.get(stepId);
      if (!src) return;
      stopAudio();
      audioQueueRef.current.push(src);
      playNextAudio();
    },
    [playNextAudio, stopAudio],
  );

  const queueAudio = useCallback(
    (src: string) => {
      if (audioQueueRef.current.length >= 2) audioQueueRef.current.shift();
      audioQueueRef.current.push(src);
      playNextAudio();
    },
    [playNextAudio],
  );

  const changeVoice = useCallback(
    (next: VoiceMode) => {
      voiceRef.current = next;
      setVoice(next);
      stopAudio();
      try {
        // A paid voice is a choice for this visit only
        if (next !== "gemini") localStorage.setItem(VOICE_KEY, next);
      } catch {
        // Private windows can refuse storage
      }
    },
    [stopAudio],
  );

  const endRecording = useCallback(() => {
    window.clearTimeout(recordingRef.current?.timer);
    recordingRef.current = null;
    liveAuditRef.current = null;
    setRecordedOn(null);
    setSavedAudit(null);
    setAuditId(null);
    setLostAuditId(null);
  }, []);

  const [isScanning, setIsScanning] = useState(false);
  const [scanShown, setScanShown] = useState<ScanShown | null>(null);

  const sendWS = useCallback((obj: Record<string, unknown>) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(obj));
    }
  }, []);

  useEffect(() => {
    if (!active) {
      stopAudio();
      endRecording();
      wsRef.current?.close();
      wsRef.current = null;
      setConnected(false);
      return;
    }
    let disposed = false;

    function connect() {
      if (disposed) return;
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const wsUrl = `${proto}://${window.location.host}/ws/session/${sessionIdRef.current}`;
      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        if (disposed) return;
        reconnectAttemptRef.current = 0;
        setConnected(true);
      };

      ws.onclose = () => {
        if (disposed) return;
        setConnected(false);
        setServerUid(null);
        setIsScanning(false);
        if (liveAuditRef.current) {
          setLostAuditId(liveAuditRef.current);
          liveAuditRef.current = null;
          stopAudio();
        }
        const delay = Math.min(8000, 600 * Math.pow(1.8, reconnectAttemptRef.current));
        reconnectAttemptRef.current += 1;
        reconnectTimerRef.current = window.setTimeout(connect, delay);
      };

      ws.onmessage = (ev) => {
        let msg: any;
        try {
          msg = JSON.parse(ev.data);
        } catch {
          return;
        }
        if (msg.type === "ping") ws.send(JSON.stringify({ type: "pong" }));
        else if (!recordingRef.current || msg.type === "connected" || msg.type === "ws_authenticated") handleRef.current(msg);
      };

      handleRef.current = (msg) => {
        // A saved audit appears complete, so nothing is said for each of its steps
        const quiet = quietRef.current;
        const say = quiet ? () => {} : onAnnounce;
        switch (msg.type) {
          case "connected":
            setGeminiConfigured(Boolean(msg.gemini_configured));
            setLoginRequired(Boolean(msg.login_required));
            break;
          case "ws_authenticated":
            setServerUid(String(msg.uid));
            if (msg.provider === "google.com") setErrorCode((code) => (code === "login_required" ? "signed_in" : code));
            break;
          case "auth_updated":
            setAuthConfigured(Boolean(msg.configured));
            setAuthSummary(String(msg.summary || ""));
            setAuthSecretNames(Array.isArray(msg.secret_names) ? msg.secret_names : []);
            break;
          case "site_loaded":
            askedUrlRef.current = null;
            if (msg.site) setLoadedSite(msg.site);
            break;
          case "preview_ready":
            setOpenedUrls([askedUrlRef.current, msg.target_url].filter((u): u is string => typeof u === "string"));
            setStudioMode("feel");
            setPhase("idle");
            setTakeControl(true);
            setErrorMessage(null);
            setErrorCode(null);
            setWaitsForBrowser(false);
            setPreviewSlipMessage(null);
            setVoiceResult(null);
            setGoalSuggestion(null);
            setProgress(null);
            setPreviewIssuesCount(typeof msg.issues_count === "number" ? msg.issues_count : null);
            setPhaseMessage(`${msg.title || "The page"} is ready. Try to use it.`);
            break;
          case "preview_idle":
            setPhaseMessage(msg.message || "Preview paused to save Chromium capacity — click Reload to resume.");
            say(msg.message || "Preview paused.");
            break;
          case "audit_saved":
            liveAuditRef.current = String(msg.id);
            setAuditId(String(msg.id));
            break;
          case "goal_changed":
            setGoalSuggestion(String(msg.goal || "") || null);
            break;
          case "goal_suggestion":
            if (typeof msg.suggested_goal === "string" && msg.suggested_goal.trim()) {
              setGoalSuggestion(msg.suggested_goal.trim());
            }
            break;
          case "preview_slip":
            setPreviewSlipMessage(msg.message || null);
            if (msg.message) say(msg.message, true);
            break;
          case "voice_result":
            setVoiceResult({ message: String(msg.message || ""), worked: Boolean(msg.worked) });
            break;
          case "progress_update":
            setProgress({
              stage: String(msg.stage || "experience"),
              substep: String(msg.substep || ""),
              percent: Number(msg.percent ?? 0),
              elapsed_ms: Number(msg.elapsed_ms ?? 0),
              before_issues: typeof msg.before_issues === "number" ? msg.before_issues : null,
              after_issues: typeof msg.after_issues === "number" ? msg.after_issues : null,
              repair_attempt: Number(msg.repair_attempt ?? 0),
            });
            break;
          case "run_started":
            setStudioMode("audit");
            setErrorMessage(null);
            setPreviewSlipMessage(null);
            setVoiceResult(null);
            setGoalSuggestion(null);
            setProgress({ stage: "experience", substep: "Starting live audit…", percent: 2, elapsed_ms: 0 });
            setStepFrames({});
            setStepOverlays({});
            setBeforeResult(null);
            setPatch(null);
            setPatchEnabled(false);
            setSummary(null);
            setBeforeWipeSrc(null);
            setAfterWipeSrc(null);
            setTakeControl(false);
            setCaption(null);
            setInspectorComponents([]);
            audioMapRef.current.clear();
            stopAudio();
            setActiveDemoId(msg.demo_id ?? null);
            say("Live accessibility audit started.");
            break;
          case "phase_changed":
            setPhase(msg.phase as PhaseId);
            setWaitsForBrowser(Boolean(msg.waiting));
            if (msg.message) {
              setPhaseMessage(msg.message);
              say(msg.message);
            }
            break;
          case "cdp_frame":
            setFrameSrc(`data:image/jpeg;base64,${msg.data}`);
            if (msg.width && msg.height) {
              setFrameSize({ width: msg.width, height: msg.height });
            }
            break;
          case "overlay": {
            const ov = msg.overlay as OverlayTelemetry;
            setOverlay(ov);
            setScanShown(null); // a new overlay replaces the boxes of the scan
            if (
              studioModeRef.current === "feel" &&
              (ov.persona === "screen_reader" || ov.persona === "switch_access") &&
              ov.a11y_announcement
            ) {
              if (voiceRef.current === "off") say(ov.a11y_announcement);
              else speakInstantSR(ov.a11y_announcement);
            }
            break;
          }
          case "caption":
            setCaption({
              stepId: msg.step_id,
              phase: msg.phase,
              text: msg.text,
              actionSummary: msg.action_summary,
              targetSlip: msg.target_slip,
            });
            if (!msg.text) break;
            if (hasDeviceVoice()) audioMapRef.current.set(msg.step_id, `${BROWSER_VOICE}${msg.text}`);
            if (quiet) break;
            if (voiceRef.current === "off") say(msg.text); // the screen reader of the person says it
            else if (voiceRef.current === "device" || !geminiRunRef.current) {
              if (hasDeviceVoice()) queueAudio(`${BROWSER_VOICE}${msg.text}`);
            }
            break;
          case "step_frame":
            if (msg.step_id && msg.data) {
              setStepFrames((prev) => ({
                ...prev,
                [msg.step_id]: `data:image/jpeg;base64,${msg.data}`,
              }));
              if (msg.overlay) {
                setStepOverlays((prev) => ({
                  ...prev,
                  [msg.step_id]: msg.overlay as OverlayTelemetry,
                }));
              }
            }
            break;
          case "step_speech": // Gemini has no voice for this step (daily limit or an error)
          case "step_audio": {
            if (msg.type === "step_speech" && !hasDeviceVoice()) break;
            const src =
              msg.type === "step_speech" ? `${BROWSER_VOICE}${msg.text}` : `data:audio/wav;base64,${msg.audio_b64}`;
            audioMapRef.current.set(msg.step_id, src);
            if (voiceRef.current === "gemini" && geminiRunRef.current) queueAudio(src);
            break;
          }
          case "model_activity": {
            const key = msg.model as keyof ModelActivityState;
            setModels((prev) => {
              if (!(key in prev)) return prev;
              return {
                ...prev,
                [key]: {
                  active: msg.state === "active",
                  latencyMs: msg.latency_ms ?? prev[key].latencyMs,
                },
              };
            });
            break;
          }
          case "a2ui.surfaceUpdate":
            if (msg.surface_id === "inspector" && Array.isArray(msg.components)) {
              setInspectorComponents(msg.components);
            }
            break;
          case "scan_findings_shown": {
            const shown: ScanShown = { kind: msg.kind ?? null, shown: Number(msg.shown || 0), away: Number(msg.away || 0), hidden: Number(msg.hidden || 0) };
            setScanShown(shown);
            if (shown.kind) say(describeScanShown(shown));
            break;
          }
          case "quick_scan_complete": {
            setIsScanning(false);
            const kinds = Number(msg.kinds_count || 0);
            say(
              kinds === 0
                ? "Scan finished. No findings."
                : `Scan finished. ${msg.issues_count} ${msg.issues_count === 1 ? "finding" : "findings"} of ${kinds} ${kinds === 1 ? "kind" : "kinds"}.`,
            );
            break;
          }
          case "pass_result":
            if (msg.phase === "before") setBeforeResult({ status: msg.status, steps: Number(msg.steps || 0), reason: String(msg.reason || "") });
            break;
          case "patch_applied_live":
            setPatch(msg.patch);
            setPatchEnabled(true);
            if (msg.before_wipe_b64) setBeforeWipeSrc(`data:image/jpeg;base64,${msg.before_wipe_b64}`);
            if (msg.after_wipe_b64) setAfterWipeSrc(`data:image/jpeg;base64,${msg.after_wipe_b64}`);
            say("Live accessibility patch injected into the browser.");
            break;
          case "patch_toggled":
            setPatchEnabled(Boolean(msg.enabled));
            say(msg.enabled ? "Live patch enabled." : "Live patch disabled — original site restored.");
            break;
          case "control_mode":
            setTakeControl(Boolean(msg.enabled));
            say(
              msg.enabled
                ? "Interactive control active. Press Tab or click inside the live browser."
                : "Returned to view mode.",
            );
            break;
          case "run_complete":
            if (!quiet) liveAuditRef.current = null;
            setSummary(msg.summary);
            if (msg.patch) setPatch(msg.patch);
            if (msg.before_wipe_b64) setBeforeWipeSrc(`data:image/jpeg;base64,${msg.before_wipe_b64}`);
            if (msg.after_wipe_b64) setAfterWipeSrc(`data:image/jpeg;base64,${msg.after_wipe_b64}`);
            say(resultInWords(msg.summary));
            break;
          case "error":
            if (!quiet) liveAuditRef.current = null;
            setIsScanning(false);
            setErrorMessage(msg.message || "An error occurred.");
            setErrorCode(String(msg.code || ""));
            if (LIMIT_CODES.includes(msg.code)) setStudioMode("feel"); // no audit started, so the page is still there to try
            setWaitsForBrowser(false);
            say(msg.message || "An error occurred.", true);
            break;
          default:
            break;
        }
      };
    }

    connect();
    return () => {
      disposed = true;
      if (reconnectTimerRef.current) window.clearTimeout(reconnectTimerRef.current);
      stopAudio();
      endRecording();
      wsRef.current?.close();
    };
  }, [active, endRecording, onAnnounce, queueAudio, speakInstantSR, stopAudio]);

  /** Play a recorded audit in the same interface, when a live audit is not possible. */
  const playRecording = useCallback(async () => {
    sendWS({ type: "stop_run" });
    endRecording();
    stopAudio();
    setErrorMessage(null);
    setErrorCode(null);
    setWaitsForBrowser(false);
    geminiRunRef.current = false;
    const player: { timer?: number } = {};
    recordingRef.current = player;
    try {
      const run = await loadRecordedRun();
      if (recordingRef.current !== player) return;
      setRecordedOn(run.recorded_on);
      const start = performance.now();
      let next = 0;
      const play = () => {
        while (next < run.messages.length && run.messages[next][0] <= performance.now() - start) handleRef.current(run.messages[next++][1]);
        if (next < run.messages.length) player.timer = window.setTimeout(play, run.messages[next][0] - (performance.now() - start));
      };
      play();
    } catch {
      if (recordingRef.current !== player) return;
      endRecording();
      setErrorMessage("The recorded audit did not load. Load this page again.");
    }
  }, [endRecording, sendWS, stopAudio]);

  /** Show an audit of the history in the same interface. Call it again when the audit has new steps. */
  const showSavedAudit = useCallback(
    (audit: SavedAuditDTO, saved: SavedMessages) => {
      if (!recordingRef.current) {
        sendWS({ type: "stop_run" });
        stopAudio();
      }
      recordingRef.current ??= {};
      setErrorMessage(null);
      setErrorCode(null);
      setLostAuditId(null);
      setFrameSrc(null);
      setOverlay(null);
      quietRef.current = true;
      try {
        withPictures(saved).forEach((message) => handleRef.current(message));
      } finally {
        quietRef.current = false;
      }
      setModels(INITIAL_MODELS);
      if (audit.status === "stopped" || audit.status === "failed") setPhase("idle");
      setAuditId(audit.id);
      setSavedAudit(audit);
    },
    [sendWS, stopAudio],
  );

  const updateLens = useCallback(
    (persona: PersonaId, severity: number) => {
      sendWS({
        type: "update_lens",
        payload: { persona, severity },
      });
    },
    [sendWS],
  );

  const setAuth = useCallback(
    (auth: AuthConfig | null) => {
      sendWS({ type: "set_auth", payload: { auth } });
    },
    [sendWS],
  );

  const authenticateWS = useCallback(
    (idToken: string) => {
      sendWS({ type: "authenticate", payload: { id_token: idToken } });
    },
    [sendWS],
  );

  const loadSavedSite = useCallback(
    (siteId: string) => {
      sendWS({ type: "load_saved_site", payload: { site_id: siteId } });
    },
    [sendWS],
  );

  const quickScan = useCallback(
    (targetUrl: string, persona: PersonaId, severity: number, device: DeviceProfile = "desktop") => {
      setErrorMessage(null);
      setErrorCode(null);
      if (wsRef.current?.readyState !== WebSocket.OPEN) return;
      setIsScanning(true);
      setScanShown(null);
      sendWS({
        type: "quick_scan",
        payload: {
          target_url: targetUrl,
          persona,
          severity,
          device,
        },
      });
    },
    [sendWS],
  );

  const previewUrl = useCallback(
    (
      targetUrl: string,
      persona: PersonaId,
      severity: number,
      colorMode: "deuteranopia" | "protanopia" | "tritanopia" = "deuteranopia",
      device: DeviceProfile = "desktop",
      auth?: AuthConfig | null,
    ) => {
      endRecording();
      setPhase("idle");
      askedUrlRef.current = targetUrl.trim();
      setOpenedUrls([]);
      setPreviewSlipMessage(null);
      setGoalSuggestion(null);
      setCaption(null);
      setInspectorComponents([]);
      setSummary(null);
      setPatch(null);
      setBeforeWipeSrc(null);
      setAfterWipeSrc(null);
      setStepFrames({});
      setStepOverlays({});
      setStudioMode("feel");
      const payload: Record<string, unknown> = {
        target_url: targetUrl,
        persona,
        severity,
        color_mode: colorMode,
        device,
      };
      if (auth !== undefined) payload.auth = auth;
      sendWS({
        type: "preview_url",
        payload,
      });
    },
    [endRecording, sendWS],
  );

  const startRun = useCallback(
    (opts: {
      targetUrl: string;
      goal: string;
      persona: PersonaId;
      severity: number;
      colorMode?: "deuteranopia" | "protanopia" | "tritanopia";
      visionField?: "tunnel" | "central";
      device?: DeviceProfile;
      auth?: AuthConfig | null;
      maxSteps?: number;
    }) => {
      endRecording();
      setErrorMessage(null);
      setErrorCode(null);
      setPreviewSlipMessage(null);
      setStudioMode("audit");
      geminiRunRef.current = voiceRef.current === "gemini";
      const payload: Record<string, unknown> = {
        target_url: opts.targetUrl,
        goal: opts.goal,
        persona: opts.persona,
        severity: opts.severity,
        color_mode: opts.colorMode ?? "deuteranopia",
        vision_field: opts.visionField ?? "tunnel",
        device: opts.device ?? "desktop",
        enable_tts: geminiRunRef.current,
        max_steps: opts.maxSteps ?? 6,
        auto_heal: true,
      };
      if (opts.auth !== undefined) payload.auth = opts.auth;
      sendWS({
        type: "start_run",
        payload,
      });
    },
    [endRecording, sendWS],
  );

  const stopRun = useCallback(() => {
    stopAudio();
    liveAuditRef.current = null;
    sendWS({ type: "stop_run" });
  }, [sendWS, stopAudio]);

  const sendA2UIAction = useCallback(
    (actionName: string, context: Record<string, unknown> = {}) => {
      if (recordingRef.current) return; // the server has no page for a recorded audit
      sendWS({
        type: "a2ui.userAction",
        action_name: actionName,
        surface_id: "inspector",
        context,
      });
    },
    [sendWS],
  );

  // Change the page at once: until the server answers, a key must not go to the live page.
  const setControlMode = useCallback(
    (enabled: boolean) => {
      if (recordingRef.current) return;
      setTakeControl(enabled);
      sendA2UIAction("set_control_mode", { enabled });
    },
    [sendA2UIAction],
  );

  const sendBrowserInput = useCallback(
    (payload: Record<string, unknown>) => {
      sendWS({ type: "browser_input", payload });
    },
    [sendWS],
  );

  const isRunning = phase === "experience" || phase === "heal" || phase === "verify";

  return {
    connected,
    geminiConfigured,
    loginRequired,
    serverUid,
    studioMode,
    phase,
    phaseMessage,
    isRunning,
    errorMessage,
    errorCode,
    waitsForBrowser,
    recordedOn,
    playRecording,
    auditId,
    savedAudit,
    lostAuditId,
    showSavedAudit,
    frameSrc,
    frameSize,
    overlay,
    caption,
    beforeResult,
    models,
    previewIssuesCount,
    previewSlipMessage,
    voiceResult,
    goalSuggestion,
    openedUrls,
    progress,
    stepFrames,
    stepOverlays,
    inspectorComponents,
    patch,
    patchEnabled,
    summary,
    beforeWipeSrc,
    afterWipeSrc,
    activeDemoId,
    takeControl,
    authConfigured,
    authSummary,
    authSecretNames,
    loadedSite,
    setAuth,
    authenticateWS,
    loadSavedSite,
    voice,
    isSpeaking,
    changeVoice,
    replayStepAudio,
    updateLens,
    quickScan,
    isScanning,
    scanShown,
    previewUrl,
    startRun,
    stopRun,
    sendA2UIAction,
    setControlMode,
    sendBrowserInput,
  };
}
