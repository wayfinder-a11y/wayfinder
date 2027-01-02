import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Film, History } from "lucide-react";
import { A2UIRenderer } from "./components/A2UIRenderer";
import { AuditAgainDialog } from "./components/AuditAgainDialog";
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
import type { AuthConfig, ColorVisionMode, DemoPreset, DeviceProfile, PersonaId, PersonaOption, SavedAuditDTO, VisionField } from "./types";
import { auditDate, getAudit, getAuditMessages, listAudits, NotInHistory, samePage } from "./utils/auditHistory";
import { recordedDate } from "./utils/recordedRun";
import { buildMarkdownReport, downloadHtmlReport, downloadJsonReport } from "./utils/exportReport";
import fallbackPersonas from "./utils/fallbackPersonas.json";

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

// The same texts as in backend/app/personas.py. A test compares them.
const FALLBACK_PERSONAS = fallbackPersonas as PersonaOption[];

const VALID_ROUTES = new Set<RoutePath>(["/", "/studio", "/cabinet", "/impact", "/how-it-works", "/extension", "/brand"]);
const STORY = { preset: "saas-billing", persona: "voice_control" as PersonaId };

const VALID_PERSONAS = new Set<PersonaId>(FALLBACK_PERSONAS.map((p) => p.id));

const ROUTE_TITLES: Record<RoutePath, string> = {
  "/": "Wayfinder: see where people get stuck, repair it live",
  "/studio": "Wayfinder Studio: try a disability lens on a live page",
  "/cabinet": "My sites: saved pages and results | Wayfinder",
  "/impact": "Why accessible sites are good business | Wayfinder",
  "/how-it-works": "How Wayfinder works: four Gemini models and one real browser",
  "/extension": "Wayfinder for Chrome: make a web page work for you",
  "/brand": "Wayfinder brand: logo, colors, and texts",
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

  const { user, loading: authLoading, getIdToken } = useAuth();
  const isStudio = route === "/studio";
  const session = useWayfinderSession(announce, isStudio);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [pendingSiteId, setPendingSiteId] = useState<string | null>(() =>
    typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("siteId") : null,
  );

  // The address of the studio keeps the audit, so a closed tab can open it again
  const [openAuditId, setOpenAuditId] = useState<string | null>(() => new URLSearchParams(window.location.search).get("audit"));
  const [auditNote, setAuditNote] = useState<string | null>(null);
  const [earlierAudit, setEarlierAudit] = useState<SavedAuditDTO | null>(null);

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
  const [device, setDevice] = useState<DeviceProfile>(() => (window.matchMedia("(max-width: 767px)").matches ? "mobile" : "desktop"));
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
      const qAuditId = params.get("audit");
      if (qAuditId) setOpenAuditId(qAuditId);
      else if (qSiteId) {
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
    if (session.serverUid === user.uid && !pendingSiteId) return;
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

  const isGoogleUser = user?.providerData.some((p) => p.providerId === "google.com") ?? false;
  // The server must know the account before it opens a page of the visitor
  const waitsForLogin = session.loginRequired && !targetUrl.startsWith("/demo/") && (authLoading || (isGoogleUser && !session.serverUid));

  // Auto-load live preview ONLY on Studio route when WebSocket connects (0ms AI wait)
  useEffect(() => {
    if (isStudio && session.connected && !waitsForLogin && !pendingSiteId && !openAuditId && !didAutoPreviewRef.current && !storyWaitsRef.current) {
      didAutoPreviewRef.current = true;
      session.previewUrl(targetUrl, persona, severity, colorMode, device);
    }
    // After a lost connection the server has no page for us, so open it again
    if (!isStudio || (!session.connected && session.studioMode === "feel")) {
      didAutoPreviewRef.current = false;
    }
  }, [colorMode, device, isStudio, openAuditId, pendingSiteId, persona, session, severity, targetUrl, waitsForLogin]);

  // The connection ended during an audit: the server continues, and the history has the steps
  useEffect(() => {
    if (session.lostAuditId) setOpenAuditId(session.lostAuditId);
  }, [session.lostAuditId]);

  const showSavedAudit = session.showSavedAudit;
  useEffect(() => {
    if (!isStudio || !openAuditId || authLoading) return;
    if (!user) {
      setAuditNote("Sign in with the same account to open this audit.");
      return;
    }
    let ended = false;
    let timer: number | undefined;
    let shown = 0;
    const load = async () => {
      try {
        const audit = await getAudit(getIdToken, openAuditId);
        if (ended) return;
        if (audit.updated_at !== shown || audit.status !== "running") {
          const saved = await getAuditMessages(getIdToken, audit.id);
          if (ended) return;
          if (!shown) {
            const lens = FALLBACK_PERSONAS.find((p) => p.id === audit.persona) ?? null;
            didAutoPreviewRef.current = true;
            setSelectedPresetId(audit.demo_id);
            setTargetUrl(audit.target_url);
            setGoal(audit.goal);
            setDevice(audit.device);
            if (lens) setPersona(lens.id);
            setScrubStepId(null);
            setRunSetup({ targetUrl: audit.target_url, goal: audit.goal, persona: lens });
          }
          shown = audit.updated_at;
          showSavedAudit(audit, saved);
          setAuditNote(null);
        }
        if (audit.status === "running") timer = window.setTimeout(load, 4000);
        else setOpenAuditId(null);
      } catch (error) {
        if (ended) return;
        if (error instanceof NotInHistory) {
          setAuditNote(error.message);
          setOpenAuditId(null);
        } else timer = window.setTimeout(load, 6000); // no network: try again
      }
    };
    void load();
    return () => {
      ended = true;
      window.clearTimeout(timer);
    };
  }, [authLoading, getIdToken, isStudio, openAuditId, showSavedAudit, user]);

  useEffect(() => {
    if (!isStudio) return;
    const url = new URL(window.location.href);
    const id = openAuditId ?? session.auditId;
    if (url.searchParams.get("audit") === id) return;
    if (id) url.searchParams.set("audit", id);
    else url.searchParams.delete("audit");
    window.history.replaceState({}, "", url.pathname + url.search);
  }, [isStudio, openAuditId, session.auditId]);

  // Another page or a new audit replaces the saved one
  const leaveSavedAudit = () => {
    setOpenAuditId(null);
    setAuditNote(null);
  };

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
      const next = session.goalSuggestion;
      setGoal(next);
      setRunSetup((run) => (run && run.goal === goal ? { ...run, goal: next } : run)); // the server also changed the task of the audit
      suggestedGoalRef.current = next;
    }
  }, [goal, presets, selectedPresetId, session.goalSuggestion]);

  const handleSelectPreset = (preset: DemoPreset) => {
    leaveSavedAudit();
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
    leaveSavedAudit();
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

  const askedAgainRef = useRef(false);
  /** The result of an earlier audit is free. Ask before a new audit of the same page with the same lens. */
  const handleStart = async () => {
    if (!user) return startAudit();
    if (askedAgainRef.current) return;
    askedAgainRef.current = true;
    try {
      const audits = await Promise.race([listAudits(getIdToken), new Promise<SavedAuditDTO[]>((done) => window.setTimeout(() => done([]), 3000))]);
      const same = audits.find((a) => a.persona === persona && ["running", "complete"].includes(a.status) && samePage(a.target_url, targetUrl));
      if (same) setEarlierAudit(same);
      else startAudit();
    } catch {
      startAudit(); // the history did not load, so it must not stop the person
    } finally {
      askedAgainRef.current = false;
    }
  };

  const startAudit = () => {
    leaveSavedAudit();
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
    leaveSavedAudit();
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
    leaveSavedAudit();
    didAutoPreviewRef.current = true;
    selectStory();
    void session.playRecording();
  };

  const openLivePage = () => {
    leaveSavedAudit();
    session.previewUrl(targetUrl, persona, severity, colorMode, device);
  };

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
            isRunning={session.isRunning && !session.savedAudit} // a saved audit has no work to stop here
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
            onPreview={openLivePage}
            onStart={() => void handleStart()}
            onStop={session.recordedOn || session.savedAudit ? openLivePage : session.stopRun}
          />

          {!session.geminiConfigured && (
            <section
              className="alert-banner warn"
              aria-label="Server configuration notice"
              style={{ margin: "10px 16px 0" }}
            >
              <AlertTriangle size={16} aria-hidden="true" />
              <span>
                <strong>This server has no Gemini key.</strong> All lenses and Quick Scan work. An audit with Gemini needs a
                key.
              </span>
            </section>
          )}

          {session.errorMessage && session.errorCode !== "signed_in" && (
            <section aria-label="Session status alert" style={{ margin: "10px 16px 0" }}>
              <div className="alert-banner" role="alert">
                <AlertTriangle size={16} aria-hidden="true" />
                <span>{session.errorMessage}</span>
                {session.errorCode === "login_required" && (
                  <button type="button" className="primary-cta" onClick={() => setAuthModalOpen(true)}>
                    Sign in with Google
                  </button>
                )}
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
          ) : session.savedAudit ? (
            <section className="alert-banner warn studio-notice" aria-label="Saved audit">
              <History size={16} aria-hidden="true" />
              <span role="status">
                <strong>{session.savedAudit.status === "running" ? "This audit is in progress." : `Saved audit, ${auditDate(session.savedAudit.created_at)}.`}</strong>{" "}
                {session.savedAudit.status === "running"
                  ? "You can close this page. The audit continues, and My sites keeps the result."
                  : session.savedAudit.status === "complete"
                    ? "Open the live page to use it yourself."
                    : "It ended before the result. These are its steps."}
                {!session.savedAudit.has_pictures && " The page used login data, so its pictures are not saved."}
              </span>
              <button type="button" className="btn-secondary" onClick={openLivePage}>
                Open the live page
              </button>
            </section>
          ) : auditNote || session.lostAuditId ? (
            <section className="alert-banner warn studio-notice" aria-label="Saved audit">
              <History size={16} aria-hidden="true" />
              <span role="status">{auditNote ?? "The connection ended, but the audit continues. Its steps appear here in a moment."}</span>
              {openAuditId && !user && (
                <button type="button" className="primary-cta" onClick={() => setAuthModalOpen(true)}>
                  Sign in
                </button>
              )}
              {!session.lostAuditId && (
                <button type="button" className="btn-secondary" onClick={openLivePage}>
                  Open the live page
                </button>
              )}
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
              recorded={session.recordedOn !== null || session.savedAudit !== null}
              patchEnabled={session.patchEnabled}
              onTogglePatch={(enabled) => session.sendA2UIAction("toggle_patch", { enabled })}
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
              onStartAudit={() => void handleStart()}
              onWatchStory={startStory}
              onQuickScan={() => session.quickScan(targetUrl, persona, severity, device)}
              isScanning={session.isScanning}
              scanShown={session.scanShown}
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

          <AuditAgainDialog
            audit={earlierAudit}
            onClose={() => setEarlierAudit(null)}
            onOpen={(audit) => {
              setEarlierAudit(null);
              setOpenAuditId(audit.id);
            }}
            onRunAgain={() => {
              setEarlierAudit(null);
              startAudit();
            }}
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
