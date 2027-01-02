import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Film } from "lucide-react";
import { A2UIRenderer } from "./components/A2UIRenderer";
import { AuthModal } from "./components/AuthModal";
import { AuthSecretsDialog } from "./components/AuthSecretsDialog";
import { BrowserTheater } from "./components/BrowserTheater";
import { LaunchStrip } from "./components/LaunchStrip";
import { PullRequestDialog } from "./components/PullRequestDialog";
import { StudioHeader, type RoutePath } from "./components/StudioHeader";
import { useAuth } from "./hooks/useAuth";
import { useTheme } from "./hooks/useTheme";
import { LIMIT_CODES, useWayfinderSession } from "./hooks/useWayfinderSession";
import { BrandPage } from "./pages/BrandPage";
import { CabinetPage } from "./pages/CabinetPage";
import { ExtensionPage } from "./pages/ExtensionPage";
import { HowItWorksPage } from "./pages/HowItWorksPage";
import { ImpactPage } from "./pages/ImpactPage";
import { ShowcasePage } from "./pages/ShowcasePage";
import type { AuthConfig, ColorVisionMode, DemoPreset, DeviceProfile, PersonaId, PersonaOption, VisionField } from "./types";
import { recordedDate } from "./utils/recordedRun";
import { buildMarkdownReport, downloadHtmlReport, downloadJsonReport } from "./utils/exportReport";

const FALLBACK_PRESETS: DemoPreset[] = [
  {
    id: "checkout",
    title: "Aurora Checkout",
    url: "/demo/checkout",
    default_goal: "Dismiss the promo popup, enter alex@example.com as the receipt email, and place the order.",
    recommended_persona: "screen_reader",
    tagline: "Unlabeled modal close icon, div-only Place Order button, low-contrast hints",
    known_barriers_hint: [],
  },
  {
    id: "civic-portal",
    title: "Metro Civic Portal",
    url: "/demo/civic-portal",
    default_goal: "Pick an open January date, enter Alex Rivera and alex@example.com, and confirm booking.",
    recommended_persona: "motor_tremor",
    tagline: "14×14px tiny date cells, red/green color-only availability, hidden focus rings",
    known_barriers_hint: [],
  },
  {
    id: "saas-billing",
    title: "Nimbus Billing",
    url: "/demo/saas-billing",
    default_goal: "Dismiss cookies, open Workspace -> Billing & Plans, enable Auto-Renew, and save changes.",
    recommended_persona: "screen_reader",
    tagline: "Cookie banner focus trap, hover-only dropdown menu, non-ARIA div toggle",
    known_barriers_hint: [],
  },
  {
    id: "media-hub",
    title: "Pulse Media Hub",
    url: "/demo/media-hub",
    default_goal: "Enter Jordan Lee and jordan@example.com, select a webinar track, and register for the webinar.",
    recommended_persona: "deaf_hard_of_hearing",
    tagline: "Uncaptioned autoplay video, infinite marquee ignoring reduced-motion, 980px overflow table",
    known_barriers_hint: [],
  },
];

const FALLBACK_PERSONAS: PersonaOption[] = [
  {
    id: "screen_reader",
    category: "vision",
    label: "Screen Reader & Keyboard Only",
    short_label: "Screen Reader",
    description: "Zero pixels sent to AI. Navigates strictly via Accessibility Tree + keyboard.",
    who_it_helps: "Blind & non-visual users relying on VoiceOver, NVDA, or JAWS.",
    try_it_prompt: "Press Tab to step through the blindfolded spotlight and hear what a screen reader announces.",
    wcag_focus: ["2.1.1 Keyboard", "4.1.2 Name, Role, Value"],
    simulation_badge: "Blindfolded · A11y Tree + Keyboard",
  },
  {
    id: "low_vision",
    category: "vision",
    label: "Low Vision (Cataract Blur + Loupe)",
    short_label: "Low Vision",
    description: "Cataract blur + contrast wash with a live 200% magnifier loupe.",
    who_it_helps: "People with cataracts, macular degeneration, or aging vision.",
    try_it_prompt: "Move your cursor to use the 200% loupe, then select Split to compare contrast.",
    wcag_focus: ["1.4.3 Contrast", "1.4.4 Resize Text"],
    simulation_badge: "Optical Blur · 200% Loupe",
  },
  {
    id: "color_blind",
    category: "vision",
    label: "Color Blindness (Deuteranopia)",
    short_label: "Color Blind",
    description: "Published Machado 2009 red-green color deficiency model.",
    who_it_helps: "Users with red-green color vision deficiency (~300M globally).",
    try_it_prompt: "Find an open date on the right side of the line. Then drag the line, and look again.",
    wcag_focus: ["1.4.1 Use of Color", "3.3.1 Error Identification"],
    simulation_badge: "Deuteranopia Matrix",
  },
  {
    id: "tunnel_vision",
    category: "vision",
    label: "Tunnel Vision & Center Loss",
    short_label: "Tunnel Vision",
    description: "Tunnel: you see only a circle around your pointer. Center loss: a gray patch covers the point that you look at.",
    who_it_helps: "People with glaucoma or retinitis pigmentosa (tunnel), and people with macular degeneration (center loss).",
    try_it_prompt: "Move your pointer to find the close button. Then change Tunnel to Center loss, and try to read a label.",
    wcag_focus: ["1.4.10 Reflow", "2.4.11 Focus Not Obscured"],
    simulation_badge: "Tunnel or Center Loss",
  },
  {
    id: "magnifier_reflow",
    category: "vision",
    label: "200% Magnifier & Reflow",
    short_label: "Reflow 200%",
    description: "Simulates 200% browser zoom where fixed-width layouts clip off-edge and force horizontal scrolling.",
    who_it_helps: "Low-vision users relying on OS/browser zoom (150–400%) and small-screen users.",
    try_it_prompt: "Pan your cursor across the 200%-zoomed viewport to spot right-edge overflow or clipped buttons.",
    wcag_focus: ["1.4.10 Reflow", "1.4.4 Resize Text"],
    simulation_badge: "200% Zoom · Reflow Audit",
  },
  {
    id: "deaf_hard_of_hearing",
    category: "hearing",
    label: "Deaf / Hard of Hearing (Captions & Alerts)",
    short_label: "Deaf / HoH",
    description: "Zero audio perception. Flags uncaptioned media, unmuted autoplay, and sound-only cues.",
    who_it_helps: "Deaf and hard-of-hearing users (~430M globally) and anyone in silent environments.",
    try_it_prompt: "Imagine all audio is muted — inspect videos and alerts for captions, transcripts, and visible cues.",
    wcag_focus: ["1.2.2 Captions", "1.4.2 Audio Control"],
    simulation_badge: "Audio Muted · Caption Audit",
  },
  {
    id: "motor_tremor",
    category: "motor",
    label: "Motor Tremor & Precision",
    short_label: "Motor Tremor",
    description: "Oscillating pointer tremor scaled by intensity with <24px slip detection.",
    who_it_helps: "Users with Parkinson's disease, essential tremor, or arthritis.",
    try_it_prompt: "Try clicking date 14 on Metro Civic Portal while your cursor shakes!",
    wcag_focus: ["2.5.8 Target Size", "2.5.5 Target Size (Enhanced)"],
    simulation_badge: "Oscillating Tremor · 24px Check",
  },
  {
    id: "switch_access",
    category: "motor",
    label: "Switch Access (Single-Switch Scan)",
    short_label: "Switch Access",
    description: "Forward-only Tab linear scan + Space/Enter activation (no Escape/mouse).",
    who_it_helps: "Users with ALS, quadriplegia, or severe mobility impairments.",
    try_it_prompt: "Start Auto-Scan and tap Activate Switch (Space) when focus hits your target.",
    wcag_focus: ["2.1.2 No Keyboard Trap", "2.4.3 Focus Order"],
    simulation_badge: "1-Button Linear Scan",
  },
  {
    id: "voice_control",
    category: "motor",
    label: "Voice Control",
    short_label: "Voice Control",
    description: "You say the words that you see, for example “Click Save changes”. A control with a different hidden name does not react.",
    who_it_helps: "People who cannot use their hands well, for example with a spinal cord injury, repetitive strain injury, or arthritis.",
    try_it_prompt: "On Nimbus Billing, say or type “Click Accept”: it works. Then say “Click Workspace”: nothing happens, because the page does not tell your software that it is a button.",
    wcag_focus: ["2.5.3 Label in Name", "4.1.2 Name, Role, Value"],
    simulation_badge: "Spoken Commands · Visible Words Only",
  },
  {
    id: "cognitive_dyslexia",
    category: "cognitive",
    label: "Cognitive & Dyslexia Load",
    short_label: "Dyslexia",
    description: "Visual crowding ghosting and contrast fatigue on dense placeholder-only forms.",
    who_it_helps: "Neurodivergent users with dyslexia, ADHD, or reading fatigue.",
    try_it_prompt: "Read the fine print and toggle the Focus Ruler reading guide to compare.",
    wcag_focus: ["3.3.2 Labels", "1.4.12 Text Spacing"],
    simulation_badge: "Visual Crowding · Focus Ruler",
  },
  {
    id: "photosensitive_epilepsy",
    category: "cognitive",
    label: "Photosensitive Epilepsy",
    short_label: "Epilepsy",
    description: "Finds content that flashes more than three times in one second. Wayfinder holds these animations, in every lens. It does not check videos or GIF files.",
    who_it_helps: "People with photosensitive epilepsy. Fast flashes can cause a seizure.",
    try_it_prompt: "Open Pulse Media. A cover shows where the page flashes, and how many times in one second.",
    wcag_focus: ["2.3.1 Three Flashes", "2.2.2 Pause, Stop, Hide"],
    simulation_badge: "Flash Meter · Animations Held",
  },
  {
    id: "vestibular_motion",
    category: "cognitive",
    label: "Vestibular & Motion Sensitivity",
    short_label: "Motion",
    description: "Tests prefers-reduced-motion: reduce and flags unstoppable animations or tickers.",
    who_it_helps: "People who get dizzy from motion on the screen.",
    try_it_prompt: "Scan for spinning icons, marquees, or tickers that ignore reduced-motion settings.",
    wcag_focus: ["2.3.3 Animation", "2.2.2 Pause, Stop, Hide"],
    simulation_badge: "Reduced-Motion Audit",
  },
];

const VALID_ROUTES = new Set<RoutePath>(["/", "/studio", "/cabinet", "/impact", "/how-it-works", "/extension", "/brand"]);
const STORY = { preset: "saas-billing", persona: "voice_control" as PersonaId };

const VALID_PERSONAS = new Set<PersonaId>(FALLBACK_PERSONAS.map((p) => p.id));

const ROUTE_TITLES: Record<RoutePath, string> = {
  "/": "Wayfinder — Experience the Web in First Person",
  "/studio": "Wayfinder Studio — Live Accessibility Simulator & Auto-Heal",
  "/cabinet": "Private Cabinet | Wayfinder — Saved Sites & Source Code Connections",
  "/impact": "Why It Matters | Wayfinder — Business Case, Legal Deadlines & Fix Guide",
  "/how-it-works": "How It Works | Wayfinder: four Gemini models and one real browser",
  "/extension": "Chrome Extension | Wayfinder Accessibility Shield v2.0",
  "/brand": "Brand & Design Language | Wayfinder",
};

function readRoute(): RoutePath {
  if (typeof window === "undefined") return "/";
  const p = window.location.pathname.replace(/\/+$/, "") || "/";
  if (p === "/showcase") return "/";
  return VALID_ROUTES.has(p as RoutePath) ? (p as RoutePath) : "/";
}

export default function App() {
  const { resolvedTheme, toggleTheme } = useTheme();
  const [route, setRoute] = useState<RoutePath>(readRoute);
  const [politeAnnouncement, setPoliteAnnouncement] = useState("");
  const [assertiveAnnouncement, setAssertiveAnnouncement] = useState("");

  const announce = useCallback((msg: string, urgent = false) => {
    if (urgent) {
      setAssertiveAnnouncement("");
      requestAnimationFrame(() => setAssertiveAnnouncement(msg));
    } else {
      setPoliteAnnouncement("");
      requestAnimationFrame(() => setPoliteAnnouncement(msg));
    }
  }, []);

  const { user, getIdToken } = useAuth();
  const isStudio = route === "/studio";
  const session = useWayfinderSession(announce, isStudio);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [pendingSiteId, setPendingSiteId] = useState<string | null>(() =>
    typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("siteId") : null,
  );

  const [presets, setPresets] = useState<DemoPreset[]>(FALLBACK_PRESETS);
  const [personas, setPersonas] = useState<PersonaOption[]>(FALLBACK_PERSONAS);

  const initialParams = typeof window !== "undefined" ? new URLSearchParams(window.location.search) : null;
  const qPreset = initialParams?.get("preset");
  const qPersona = initialParams?.get("persona") as PersonaId | null;
  const startPreset = FALLBACK_PRESETS.find((p) => p.id === qPreset) || FALLBACK_PRESETS[1];
  const startPersona: PersonaId = qPersona && VALID_PERSONAS.has(qPersona) ? qPersona : "color_blind";

  const [selectedPresetId, setSelectedPresetId] = useState<string | null>(startPreset.id);
  const [targetUrl, setTargetUrl] = useState(startPreset.url);
  const [goal, setGoal] = useState(startPreset.default_goal);
  const [persona, setPersona] = useState<PersonaId>(startPersona);
  const [chosenSeverity, setSeverity] = useState<number | null>(null);
  // Deuteranopia, protanopia, and tritanopia are full deficiencies, so this lens starts at 100%
  const severity = chosenSeverity ?? (persona === "color_blind" ? 1 : 0.8);
  const [colorMode, setColorMode] = useState<ColorVisionMode>("deuteranopia");
  const [visionField, setVisionField] = useState<VisionField>("tunnel");
  const [device, setDevice] = useState<DeviceProfile>("desktop");
  const [authDialogOpen, setAuthDialogOpen] = useState(false);
  const [authConfig, setAuthConfig] = useState<AuthConfig>({
    headers: {},
    basic_username: "",
    basic_password: "",
    cookie_header: "",
    local_storage: {},
    session_storage: {},
    secrets: {},
  });
  const [prDialogOpen, setPrDialogOpen] = useState(false);
  // The site and the lens of the audit. The visitor can select others later, but the report is about these
  const [runSetup, setRunSetup] = useState<{ targetUrl: string; goal: string; persona: PersonaOption | null } | null>(null);
  const [scrubStepId, setScrubStepId] = useState<string | null>(null);

  const didAutoPreviewRef = useRef(false);
  const storyRunsRef = useRef(false); // the last audit came from the story button
  const [offline, setOffline] = useState(false);
  const storyWaitsRef = useRef(false); // the audit of the home page button starts when the studio is connected
  const suggestedGoalRef = useRef<string | null>(null); // replace this task when another page opens, but never the words of the person

  useEffect(() => {
    document.title = ROUTE_TITLES[route];
  }, [route]);

  useEffect(() => {
    if (window.location.pathname.replace(/\/+$/, "") === "/showcase") {
      window.history.replaceState({}, "", `/${window.location.search}`);
    }
    const onPop = () => {
      const next = readRoute();
      setRoute(next);
      if (next !== "/studio") window.scrollTo(0, 0);
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = useCallback((path: RoutePath, query?: string) => {
    const full = query ? `${path}${query}` : path;
    if (window.location.pathname + window.location.search !== full) {
      window.history.pushState({}, "", full);
    }
    if (path === "/studio" && query) {
      const params = new URLSearchParams(query);
      const qSiteId = params.get("siteId");
      if (qSiteId) {
        setPendingSiteId(qSiteId);
        didAutoPreviewRef.current = true;
      } else {
        const pid = params.get("persona") as PersonaId | null;
        const prId = params.get("preset");
        const matched = presets.find((p) => p.id === prId);
        if (matched) {
          setSelectedPresetId(matched.id);
          setTargetUrl(matched.url);
          setGoal(matched.default_goal);
        }
        if (pid && VALID_PERSONAS.has(pid)) {
          setPersona(pid);
        }
        didAutoPreviewRef.current = false;
      }
    }
    setRoute(path);
    if (path !== "/studio") {
      window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
    }
  }, [presets]);

  useEffect(() => {
    fetch("/api/presets")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data?.presets?.length) setPresets(data.presets);
        if (data?.personas?.length) setPersonas(data.personas);
      })
      .catch(() => {});
  }, []);

  // Authenticate WS and load saved Cabinet site (with KMS-decrypted auth in server RAM only)
  useEffect(() => {
    if (!isStudio || !session.connected || !user) return;
    getIdToken().then((tok) => {
      if (!tok) return;
      session.authenticateWS(tok);
      if (pendingSiteId) {
        session.loadSavedSite(pendingSiteId);
        setPendingSiteId(null);
      }
    });
  }, [isStudio, session.connected, user, getIdToken, pendingSiteId, session]);

  useEffect(() => {
    if (!session.loadedSite) return;
    const s = session.loadedSite;
    setSelectedPresetId(null);
    setTargetUrl(s.url);
    if (s.default_goal) setGoal(s.default_goal);
    setDevice(s.default_device);
    setPersona(s.default_persona);
  }, [session.loadedSite]);

  // Auto-load live preview ONLY on Studio route when WebSocket connects (0ms AI wait)
  useEffect(() => {
    if (isStudio && session.connected && !pendingSiteId && !didAutoPreviewRef.current && !storyWaitsRef.current) {
      didAutoPreviewRef.current = true;
      session.previewUrl(targetUrl, persona, severity, colorMode, device);
    }
    // After a lost connection the server has no page for us, so open it again
    if (!isStudio || (!session.connected && session.studioMode === "feel")) {
      didAutoPreviewRef.current = false;
    }
  }, [colorMode, device, isStudio, pendingSiteId, persona, session, severity, targetUrl]);

  // Keep Feel Mode lens synced to server telemetry immediately without page reload
  useEffect(() => {
    if (isStudio && session.connected && session.studioMode === "feel" && !session.isRunning) {
      session.updateLens(persona, severity);
    }
  }, [isStudio, persona, severity, session.connected, session.isRunning, session.studioMode, session.updateLens]);

  // Auto-apply suggested goal when switching to a custom URL if goal still matches a demo default
  useEffect(() => {
    if (!session.goalSuggestion || selectedPresetId) return;
    const isDemoDefault = presets.some((p) => p.default_goal === goal);
    if (isDemoDefault || !goal.trim() || goal === suggestedGoalRef.current) {
      setGoal(session.goalSuggestion);
      suggestedGoalRef.current = session.goalSuggestion;
    }
  }, [goal, presets, selectedPresetId, session.goalSuggestion]);

  const handleSelectPreset = (preset: DemoPreset) => {
    setSelectedPresetId(preset.id);
    setTargetUrl(preset.url);
    setGoal(preset.default_goal);
    const nextPersona = preset.id === "civic-portal" ? persona : preset.recommended_persona;
    setPersona(nextPersona);
    if (session.connected) {
      session.previewUrl(preset.url, nextPersona, severity, colorMode, device);
    }
  };

  const handleChangeDevice = (nextDevice: DeviceProfile) => {
    setDevice(nextDevice);
    if (session.connected && !session.isRunning) {
      session.previewUrl(targetUrl, persona, severity, colorMode, nextDevice);
    }
  };

  const handleSaveAuth = (next: AuthConfig | null) => {
    const empty: AuthConfig = {
      headers: {},
      basic_username: "",
      basic_password: "",
      cookie_header: "",
      local_storage: {},
      session_storage: {},
      secrets: {},
    };
    setAuthConfig(next || empty);
    session.setAuth(next);
    if (session.connected && !session.isRunning) {
      session.previewUrl(targetUrl, persona, severity, colorMode, device, next);
    }
  };

  const handleStart = () => {
    setScrubStepId(null);
    storyRunsRef.current = false;
    setRunSetup({ targetUrl, goal, persona: personas.find((p) => p.id === persona) ?? null });
    session.startRun({
      targetUrl,
      goal,
      persona,
      severity,
      colorMode,
      visionField,
      device,
    });
  };

  // One press to the clearest example: the user is blocked before the repair, and the page stays visible
  const selectStory = () => {
    const site = presets.find((p) => p.id === STORY.preset) ?? FALLBACK_PRESETS[0];
    const lens = personas.find((p) => p.id === STORY.persona) ?? null;
    setSelectedPresetId(site.id);
    setTargetUrl(site.url);
    setGoal(site.default_goal);
    setPersona(STORY.persona);
    setSeverity(null);
    setDevice("desktop");
    setScrubStepId(null);
    setRunSetup({ targetUrl: site.url, goal: site.default_goal, persona: lens });
    return site;
  };

  const startStory = () => {
    const site = selectStory();
    storyRunsRef.current = true;
    session.startRun({ targetUrl: site.url, goal: site.default_goal, persona: STORY.persona, severity: 0.8, device: "desktop" });
  };

  useEffect(() => {
    if (!isStudio || !session.connected || !storyWaitsRef.current) return;
    storyWaitsRef.current = false;
    didAutoPreviewRef.current = true; // the audit opens the page itself
    startStory();
  });

  const watchRecording = () => {
    storyWaitsRef.current = false;
    storyRunsRef.current = false;
    didAutoPreviewRef.current = true;
    selectStory();
    void session.playRecording();
  };

  const openLivePage = () => session.previewUrl(targetUrl, persona, severity, colorMode, device);

  // The story always plays: without a live audit, the visitor sees the recorded one
  useEffect(() => {
    if (storyRunsRef.current && LIMIT_CODES.includes(session.errorCode ?? "")) watchRecording();
  });

  useEffect(() => {
    setOffline(false);
    if (!isStudio || session.connected) return;
    const timer = window.setTimeout(() => setOffline(true), 5000);
    return () => window.clearTimeout(timer);
  }, [isStudio, session.connected]);

  const selectedPersonaObj = personas.find((p) => p.id === persona) || personas[0] || null;
  const scrubComponent = scrubStepId
    ? session.inspectorComponents.find((c) => c.component === "PersonaMonologueCard" && c.props.stepId === scrubStepId)
    : null;
  const scrubStep =
    scrubStepId && session.stepFrames[scrubStepId]
      ? {
          stepId: scrubStepId,
          frameSrc: session.stepFrames[scrubStepId],
          overlay: session.stepOverlays[scrubStepId] || null,
          label: scrubComponent
            ? `${String(scrubComponent.props.phase).toUpperCase()} · Step ${scrubComponent.props.stepNumber}`
            : "Captured Step",
        }
      : null;

  const reportPayload = {
    ...(runSetup ?? { targetUrl, goal, persona: selectedPersonaObj }),
    summary: session.summary,
    patch: session.patch,
    components: session.inspectorComponents,
    beforeWipeSrc: session.beforeWipeSrc,
    afterWipeSrc: session.afterWipeSrc,
  };

  const recordingButton = (
    <button type="button" className="btn-secondary" onClick={watchRecording}>
      Watch a recorded audit
    </button>
  );

  return (
    <div className={isStudio ? "app-shell" : "site-shell"}>
      <a href="#main-stage" className="skip-link visually-hidden">
        {isStudio ? "Skip to live browser theater" : "Skip to main content"}
      </a>

      <div className="visually-hidden" aria-live="polite" aria-atomic="true">
        {politeAnnouncement}
      </div>
      <div className="visually-hidden" role="alert" aria-live="assertive" aria-atomic="true">
        {assertiveAnnouncement}
      </div>

      <StudioHeader
        route={route}
        onNavigate={navigate}
        connected={session.connected}
        models={session.models}
        voice={session.voice}
        onVoiceChange={session.changeVoice}
        resolvedTheme={resolvedTheme}
        onToggleTheme={toggleTheme}
      />

      {route === "/" && (
        <ShowcasePage
          onNavigate={navigate}
          onWatchStory={() => {
            storyWaitsRef.current = true;
            navigate("/studio");
          }}
        />
      )}
      {route === "/cabinet" && (
        <CabinetPage onNavigate={navigate} onOpenAuthModal={() => setAuthModalOpen(true)} />
      )}
      {route === "/impact" && <ImpactPage onNavigate={navigate} />}
      {route === "/how-it-works" && <HowItWorksPage onNavigate={navigate} />}
      {route === "/extension" && <ExtensionPage onNavigate={navigate} />}
      {route === "/brand" && <BrandPage onNavigate={navigate} />}

      {isStudio && (
        <>
          <LaunchStrip
            presets={presets}
            personas={personas}
            selectedPresetId={selectedPresetId}
            targetUrl={targetUrl}
            goal={goal}
            persona={persona}
            severity={severity}
            device={device}
            onChangeDevice={handleChangeDevice}
            authConfigured={session.authConfigured}
            authSummary={session.authSummary}
            onOpenAuth={() => setAuthDialogOpen(true)}
            colorMode={colorMode}
            onChangeColorMode={setColorMode}
            visionField={visionField}
            onChangeVisionField={setVisionField}
            takeControl={session.takeControl}
            onToggleControl={session.setControlMode}
            isRunning={session.isRunning}
            finished={session.phase === "complete" && session.summary !== null}
            connected={session.connected}
            pageIsOpen={selectedPresetId !== null || session.openedUrls.includes(targetUrl.trim())}
            onSelectPreset={handleSelectPreset}
            onChangeUrl={(u) => {
              setTargetUrl(u);
              const match = presets.find((p) => p.url === u.trim());
              setSelectedPresetId(match ? match.id : null);
              if (match) setGoal(match.default_goal);
            }}
            onChangeGoal={setGoal}
            goalSuggestion={session.goalSuggestion && session.goalSuggestion !== goal ? session.goalSuggestion : null}
            onApplyGoalSuggestion={(g) => setGoal(g)}
            onChangePersona={setPersona}
            onChangeSeverity={setSeverity}
            onPreview={() => session.previewUrl(targetUrl, persona, severity, colorMode, device)}
            onStart={handleStart}
            onStop={session.recordedOn ? openLivePage : session.stopRun}
          />

          {!session.geminiConfigured && (
            <section
              className="alert-banner warn"
              aria-label="Server configuration notice"
              style={{ margin: "10px 16px 0" }}
            >
              <AlertTriangle size={16} aria-hidden="true" />
              <span>
                <strong>GEMINI_API_KEY not configured on server.</strong> Interactive Empathy Lab works live — add your
                key to run AI audits.
              </span>
            </section>
          )}

          {session.errorMessage && (
            <section aria-label="Session status alert" style={{ margin: "10px 16px 0" }}>
              <div className="alert-banner" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{session.errorMessage}</span>
                {[...LIMIT_CODES, "run_failed", "missing_api_key"].includes(session.errorCode ?? "") && recordingButton}
              </div>
            </section>
          )}

          {session.recordedOn ? (
            <section className="alert-banner warn studio-notice" aria-label="Recorded audit">
              <Film size={16} aria-hidden="true" />
              <span>
                <strong>Recorded audit, {recordedDate(session.recordedOn)}.</strong> Gemini did this audit on the live page. Open the
                live page to use it yourself.
              </span>
              <button type="button" className="btn-secondary" onClick={openLivePage}>
                Open the live page
              </button>
            </section>
          ) : offline || session.waitsForBrowser ? (
            <section className="alert-banner warn studio-notice" aria-label="Wait for a live browser">
              <AlertTriangle size={16} aria-hidden="true" />
              <span>
                {offline
                  ? "The studio cannot reach the live browser. It tries again every few seconds."
                  : "All live browsers are in use. Yours starts when one is free."}
              </span>
              {recordingButton}
            </section>
          ) : null}

          <main id="main-stage" tabIndex={-1} className="workspace-grid">
            <BrowserTheater
              studioMode={session.studioMode}
              phase={session.phase}
              phaseMessage={session.phaseMessage}
              splitStart={selectedPresetId === "civic-portal" ? 28 : 50}
              beforeResult={session.beforeResult}
              repairedCount={session.patch ? session.patch.barriers.length : null}
              summary={session.summary}
              recorded={session.recordedOn !== null}
              onOpenSource={() => setPrDialogOpen(true)}
              persona={persona}
              severity={severity}
              colorMode={colorMode}
              onChangeColorMode={session.isRunning ? undefined : setColorMode}
              visionField={visionField}
              onChangeVisionField={session.isRunning ? undefined : setVisionField}
              frameSrc={session.frameSrc}
              frameSize={session.frameSize}
              overlay={session.overlay}
              caption={session.caption}
              previewSlipMessage={session.previewSlipMessage}
              voiceResult={session.voiceResult}
              isSpeaking={session.isSpeaking}
              takeControl={session.takeControl}
              beforeWipeSrc={session.beforeWipeSrc}
              afterWipeSrc={session.afterWipeSrc}
              progress={session.progress}
              geminiWorks={Object.values(session.models).some((m) => m.active)}
              scrubStep={scrubStep}
              onExitScrub={() => setScrubStepId(null)}
              onToggleControl={session.setControlMode}
              onBrowserInput={session.sendBrowserInput}
              onReplayAudio={session.replayStepAudio}
            />

            <A2UIRenderer
              components={session.inspectorComponents}
              selectedPersona={selectedPersonaObj}
              previewIssuesCount={session.previewIssuesCount}
              severity={severity}
              onChangeSeverity={setSeverity}
              isRunning={session.isRunning}
              scrubStepId={scrubStepId}
              stepFrames={session.stepFrames}
              onSelectStep={setScrubStepId}
              onExportHtml={() => downloadHtmlReport(reportPayload)}
              onExportJson={() => downloadJsonReport(reportPayload)}
              onCopyMarkdown={async () => {
                await navigator.clipboard.writeText(buildMarkdownReport(reportPayload));
              }}
              onStartAudit={handleStart}
              onWatchStory={startStory}
              onQuickScan={() => session.quickScan(targetUrl, persona, severity, device)}
              onAction={session.sendA2UIAction}
              onOpenPRDialog={() => setPrDialogOpen(true)}
              onReplayAudio={session.replayStepAudio}
            />
          </main>

          <PullRequestDialog
            open={prDialogOpen}
            onClose={() => setPrDialogOpen(false)}
            demoId={session.activeDemoId || selectedPresetId}
            patch={session.patch}
            summary={session.summary}
            linkedVcsId={session.loadedSite?.vcs_connection_id || null}
            linkedRepo={session.loadedSite?.repo_full_name || ""}
            linkedBranch={session.loadedSite?.repo_branch || "main"}
            linkedFilePath={session.loadedSite?.repo_file_path || ""}
            onPRCreated={(prUrl) => session.sendA2UIAction("pr_created", { pr_url: prUrl })}
          />

          <AuthSecretsDialog
            open={authDialogOpen}
            onClose={() => setAuthDialogOpen(false)}
            value={authConfig}
            onSave={handleSaveAuth}
            onInsertPlaceholder={(token) => {
              setGoal((prev) => (prev.includes(token) ? prev : `${prev.trim()} ${token}`.trim()));
            }}
          />
        </>
      )}

      <AuthModal open={authModalOpen} onClose={() => setAuthModalOpen(false)} />
    </div>
  );
}
