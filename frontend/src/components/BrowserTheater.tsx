import { useEffect, useMemo, useRef, useState } from "react";
import {
  CheckCircle2,
  Columns2,
  Eye,
  Hand,
  Monitor,
  MoveHorizontal,
  Play,
  RotateCcw,
  Ruler,
  Sparkles,
  Square,
  SplitSquareHorizontal,
  Wrench,
} from "lucide-react";
import type { CaptionState, ColorVisionMode, OverlayTelemetry, PersonaId, PhaseId, ProgressUpdate, StudioMode, VisionField } from "../types";
import { VisionFieldToggle } from "./VisionFieldToggle";
import { VoiceDock, type VoiceResult } from "./VoiceDock";
import { colorVisionFilter } from "../utils/colorVision";

interface BrowserTheaterProps {
  studioMode: StudioMode;
  phase: PhaseId;
  phaseMessage: string;
  persona: PersonaId;
  severity: number;
  colorMode?: ColorVisionMode;
  onChangeColorMode?: (mode: ColorVisionMode) => void;
  visionField?: VisionField;
  onChangeVisionField?: (field: VisionField) => void;
  frameSrc: string | null;
  frameSize: { width: number; height: number };
  overlay: OverlayTelemetry | null;
  caption: CaptionState | null;
  previewSlipMessage: string | null;
  voiceResult: VoiceResult | null;
  isSpeaking: boolean;
  takeControl: boolean;
  beforeWipeSrc: string | null;
  afterWipeSrc: string | null;
  progress?: ProgressUpdate | null;
  scrubStep?: { stepId: string; frameSrc: string; overlay: OverlayTelemetry | null; label: string } | null;
  onExitScrub?: () => void;
  onToggleControl: (enabled: boolean) => void;
  onBrowserInput: (payload: Record<string, unknown>) => void;
  onReplayAudio: (stepId: string) => void;
}

const PHASE_ORDER: { id: PhaseId; num: string; label: string }[] = [
  { id: "experience", num: "1", label: "Experience" },
  { id: "heal", num: "2", label: "Repair" },
  { id: "verify", num: "3", label: "Verify Fix" },
];

const PERSONA_SHORT: Record<PersonaId, string> = {
  screen_reader: "Screen Reader",
  low_vision: "Low Vision",
  color_blind: "Color Blind",
  tunnel_vision: "Tunnel Vision",
  deaf_hard_of_hearing: "Deaf / HoH",
  motor_tremor: "Motor Tremor",
  switch_access: "Switch Access",
  voice_control: "Voice Control",
  cognitive_dyslexia: "Dyslexia",
  photosensitive_epilepsy: "Epilepsy",
  vestibular_motion: "Motion",
  magnifier_reflow: "Reflow 200%",
};

export function BrowserTheater({
  studioMode,
  phase,
  phaseMessage,
  persona,
  severity,
  colorMode = "deuteranopia",
  onChangeColorMode,
  visionField = "tunnel",
  onChangeVisionField,
  frameSrc,
  frameSize,
  overlay,
  caption,
  previewSlipMessage,
  voiceResult,
  isSpeaking,
  takeControl,
  beforeWipeSrc,
  afterWipeSrc,
  progress,
  scrubStep,
  onExitScrub,
  onToggleControl,
  onBrowserInput,
  onReplayAudio,
}: BrowserTheaterProps) {
  const [perspective, setPerspective] = useState<"user" | "split" | "dev">("user");
  const [splitPercent, setSplitPercent] = useState(42);
  const [wipeOpen, setWipeOpen] = useState(false);
  const [wipePercent, setWipePercent] = useState(50);
  const [focusRulerOn, setFocusRulerOn] = useState(false);
  const [autoScanning, setAutoScanning] = useState(false);
  const [draggingDivider, setDraggingDivider] = useState<"split" | "wipe" | null>(null);

  const stageRef = useRef<HTMLDivElement | null>(null);
  const frameBoxRef = useRef<HTMLDivElement | null>(null);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const controlButtonRef = useRef<HTMLButtonElement | null>(null);

  const [mouseLocal, setMouseLocal] = useState<{ x: number; y: number; bx: number; by: number; w: number; h: number } | null>(null);
  const [tremorOffset, setTremorOffset] = useState<{ dx: number; dy: number }>({ dx: 0, dy: 0 });

  // The last "before" words do not describe the repaired page.
  const stepCaption = phase === "verify" && caption?.phase === "before" ? null : caption;
  const hasWipe = Boolean(beforeWipeSrc && afterWipeSrc);
  const displayFrame = scrubStep?.frameSrc || frameSrc;
  const displayOverlay = scrubStep ? scrubStep.overlay : overlay;
  const vw = frameSize.width || 1280;
  const vh = frameSize.height || 800;

  useEffect(() => {
    if (phase === "experience") setWipeOpen(false);
    if (persona !== "switch_access") setAutoScanning(false);
    if (persona !== "cognitive_dyslexia") setFocusRulerOn(false);
  }, [phase, persona]);

  // Direct pointer drag on Split Peek / Before-After divider handle
  useEffect(() => {
    if (!draggingDivider) return;
    const onMove = (e: PointerEvent) => {
      if (!frameBoxRef.current) return;
      const r = frameBoxRef.current.getBoundingClientRect();
      const pct = Math.max(5, Math.min(95, ((e.clientX - r.left) / r.width) * 100));
      if (draggingDivider === "split") setSplitPercent(Math.round(pct));
      else setWipePercent(Math.round(pct));
    };
    const onUp = () => setDraggingDivider(null);
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
    };
  }, [draggingDivider]);

  // Real-time oscillating Motor Tremor cursor physics (60 FPS requestAnimationFrame)
  useEffect(() => {
    if (persona !== "motor_tremor" || perspective === "dev" || !takeControl) {
      setTremorOffset({ dx: 0, dy: 0 });
      return;
    }
    const reduced = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      setTremorOffset({ dx: 5, dy: 4 });
      return;
    }
    let raf = 0;
    const rad = 5 + severity * 10;
    const tick = (t: number) => {
      const s = t / 1000;
      const dx = (Math.sin(s * 11.3) * 0.65 + Math.cos(s * 23.7) * 0.35) * rad;
      const dy = (Math.cos(s * 9.7) * 0.65 + Math.sin(s * 19.1) * 0.35) * rad;
      setTremorOffset({ dx, dy });
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [persona, perspective, severity, takeControl]);

  // Switch Access linear Auto-Scan timer (Tab every 1.6s mild -> 0.85s severe)
  useEffect(() => {
    if (!autoScanning || persona !== "switch_access") return;
    const intervalMs = Math.round(1600 - severity * 750);
    const id = window.setInterval(() => {
      onBrowserInput({ kind: "key", key: "Tab", persona: "switch_access" });
    }, Math.max(750, intervalMs));
    return () => window.clearInterval(id);
  }, [autoScanning, onBrowserInput, persona, severity]);

  const lensFilterStyle = useMemo((): string => {
    if (persona === "low_vision") {
      const blurPx = (1.1 + severity * 2.6).toFixed(2);
      const contrast = (0.82 - severity * 0.36).toFixed(2);
      const bright = (1.02 + severity * 0.1).toFixed(2);
      return `blur(${blurPx}px) contrast(${contrast}) brightness(${bright})`;
    }
    if (persona === "color_blind") {
      if (colorMode === "protanopia") return "url(#wf-protanopia)";
      if (colorMode === "tritanopia") return "url(#wf-tritanopia)";
      return "url(#wf-deuteranopia)";
    }
    if (persona === "cognitive_dyslexia") {
      return "url(#wf-cognitive-crowd)";
    }
    return "none";
  }, [colorMode, persona, severity]);

  const phaseRank = (p: PhaseId) => {
    if (p === "experience") return 1;
    if (p === "heal") return 2;
    if (p === "verify") return 3;
    if (p === "complete") return 4;
    return 0;
  };
  const currentRank = phaseRank(phase);

  const updateMousePos = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!imgRef.current || !frameBoxRef.current) return;
    const imgRect = imgRef.current.getBoundingClientRect();
    const boxRect = frameBoxRef.current.getBoundingClientRect();
    const relX = (e.clientX - imgRect.left) / imgRect.width;
    const relY = (e.clientY - imgRect.top) / imgRect.height;
    setMouseLocal({
      x: e.clientX - boxRect.left,
      y: e.clientY - boxRect.top,
      bx: Math.max(0, Math.min(vw, relX * vw)),
      by: Math.max(0, Math.min(vh, relY * vh)),
      w: boxRect.width,
      h: boxRect.height,
    });
  };

  const handleStageClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!takeControl || !imgRef.current || wipeOpen || draggingDivider) return;
    if ((e.target as HTMLElement).closest("input, button, .wipe-handle")) return;
    const rect = imgRef.current.getBoundingClientRect();
    const relX = (e.clientX - rect.left) / rect.width;
    const relY = (e.clientY - rect.top) / rect.height;
    if (relX < 0 || relX > 1 || relY < 0 || relY > 1) return;

    const ix = Math.round(relX * vw);
    const iy = Math.round(relY * vh);
    const applyTremor = persona === "motor_tremor" && perspective !== "dev";
    const ax = applyTremor ? Math.round(ix + tremorOffset.dx) : ix;
    const ay = applyTremor ? Math.round(iy + tremorOffset.dy) : iy;

    onBrowserInput({
      kind: "click",
      x: Math.max(1, Math.min(vw - 2, ax)),
      y: Math.max(1, Math.min(vh - 2, ay)),
      intended_x: ix,
      intended_y: iy,
      persona,
    });
    stageRef.current?.focus();
  };

  const handleStageKeyDown = (e: React.KeyboardEvent<HTMLDivElement>) => {
    if (!takeControl) return;
    if ((e.target as HTMLElement).tagName === "INPUT" || (e.target as HTMLElement).tagName === "BUTTON") return;
    if (e.key === "Escape" && e.shiftKey) {
      e.preventDefault();
      onToggleControl(false);
      // Leave at once. The server answers later, and the next key must not go to the page.
      if (controlButtonRef.current?.offsetParent) controlButtonRef.current.focus();
      else stageRef.current?.blur();
      return;
    }
    if (persona === "switch_access" && e.key === " ") {
      e.preventDefault();
      onBrowserInput({ kind: "key", key: "Enter", persona });
      return;
    }
    e.preventDefault();
    onBrowserInput({
      kind: "key",
      key: e.key,
      shift: e.shiftKey,
      ctrl: e.ctrlKey,
      alt: e.altKey,
      persona,
    });
  };

  const applyLens = perspective !== "dev" && Boolean(frameSrc);
  const isSplit = perspective === "split" && Boolean(frameSrc);
  const showBlindfold = applyLens && (persona === "screen_reader" || persona === "switch_access");
  const flashAreas = displayOverlay?.flash_areas ?? [];
  const showTunnel = applyLens && persona === "tunnel_vision" && visionField === "tunnel";
  const showCenterLoss = applyLens && persona === "tunnel_vision" && visionField === "central";
  const showMotorOverlay = persona === "motor_tremor" && Boolean(frameSrc);
  const showLoupe = perspective === "user" && persona === "low_vision" && Boolean(frameSrc) && mouseLocal !== null;

  // Radial glaucoma mask radius in SVG browser coordinates (310px mild -> 145px severe)
  const tunnelRadius = Math.round(310 - severity * 165);
  const centerLossRadius = Math.round((75 + severity * 115) * 1.18); // the soft edge of degrade_for_central_loss
  const tunnelCx = mouseLocal ? mouseLocal.bx : overlay?.cursor_pos?.x ?? vw / 2;
  const tunnelCy = mouseLocal ? mouseLocal.by : overlay?.cursor_pos?.y ?? vh / 2;
  const severityPct = Math.round(severity * 100);

  const isPortraitMobile = Boolean(frameSize.width && frameSize.height && frameSize.width < frameSize.height);

  return (
    <section className="theater-column" aria-label="Live browser theater and Empathy Lab">
      {/* Hidden GPU SVG optical filters (0ms server overhead, 60 FPS) */}
      <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true">
        <defs>
          <filter id="wf-deuteranopia" colorInterpolationFilters="linearRGB">
            <feColorMatrix type="matrix" values={colorVisionFilter("deuteranopia", severity)} />
          </filter>
          <filter id="wf-protanopia" colorInterpolationFilters="linearRGB">
            <feColorMatrix type="matrix" values={colorVisionFilter("protanopia", severity)} />
          </filter>
          <filter id="wf-tritanopia" colorInterpolationFilters="linearRGB">
            <feColorMatrix type="matrix" values={colorVisionFilter("tritanopia", severity)} />
          </filter>
          <filter id="wf-cognitive-crowd">
            <feOffset in="SourceGraphic" dx={Math.round(1 + severity * 3.5)} dy="0" result="ghost" />
            <feComponentTransfer in="ghost" result="ghostSoft">
              <feFuncA type="linear" slope={(0.18 + severity * 0.22).toFixed(2)} />
            </feComponentTransfer>
            <feMerge>
              <feMergeNode in="SourceGraphic" />
              <feMergeNode in="ghostSoft" />
            </feMerge>
          </filter>
        </defs>
      </svg>

      {/* Single-line crisp Theater Toolbar */}
      <div className="theater-toolbar">
        {studioMode === "feel" ? (
          <span className="status-chip cobalt mobile-hide">
            <Eye size={12} aria-hidden="true" />
            TRY THE LENS
          </span>
        ) : phase === "complete" ? (
          <span className="status-chip success">
            <CheckCircle2 size={12} aria-hidden="true" />
            AUDIT FINISHED
          </span>
        ) : (
          <ol className="phase-stepper" aria-label="Audit progress">
            {PHASE_ORDER.map((item) => {
              const rank = phaseRank(item.id);
              const isDone = currentRank > rank;
              const isActive = currentRank === rank;
              return (
                <li
                  key={item.id}
                  className={`phase-step ${isDone ? "done" : isActive ? "active" : ""}`}
                  aria-current={isActive ? "step" : undefined}
                >
                  {isDone ? (
                    <CheckCircle2 size={12} aria-hidden="true" />
                  ) : (
                    <span className="mono">{item.num}.</span>
                  )}
                  <span>{item.label}</span>
                </li>
              );
            })}
          </ol>
        )}

        <div className="theater-controls">
          <div className="segmented-toggle mobile-perspective-toggle" role="group" aria-label="Visual perspective">
            <button
              type="button"
              aria-pressed={perspective === "user"}
              onClick={() => setPerspective("user")}
            >
              <Eye size={13} aria-hidden="true" />
              <span>User&apos;s Eyes</span>
            </button>
            <button
              type="button"
              aria-pressed={perspective === "split"}
              onClick={() => setPerspective("split")}
            >
              <SplitSquareHorizontal size={13} aria-hidden="true" />
              <span>Split Peek</span>
            </button>
            <button
              type="button"
              aria-pressed={perspective === "dev"}
              onClick={() => setPerspective("dev")}
            >
              <Monitor size={13} aria-hidden="true" />
              <span>Dev View</span>
            </button>
          </div>

          {persona === "color_blind" && onChangeColorMode && (
            <div className="segmented-toggle mobile-hide" role="group" aria-label="Color vision deficiency mode">
              <button
                type="button"
                aria-pressed={colorMode === "deuteranopia"}
                title="Deuteranopia (red-green, green cone)"
                onClick={() => onChangeColorMode("deuteranopia")}
              >
                <span>Deut</span>
              </button>
              <button
                type="button"
                aria-pressed={colorMode === "protanopia"}
                title="Protanopia (red-green, red cone)"
                onClick={() => onChangeColorMode("protanopia")}
              >
                <span>Prot</span>
              </button>
              <button
                type="button"
                aria-pressed={colorMode === "tritanopia"}
                title="Tritanopia (blue-yellow)"
                onClick={() => onChangeColorMode("tritanopia")}
              >
                <span>Trit</span>
              </button>
            </div>
          )}

          {persona === "tunnel_vision" && onChangeVisionField && (
            <VisionFieldToggle value={visionField} onChange={onChangeVisionField} className="mobile-hide" />
          )}

          {persona === "cognitive_dyslexia" && (
            <button
              type="button"
              className="icon-btn compact-btn"
              aria-pressed={focusRulerOn}
              onClick={() => setFocusRulerOn((r) => !r)}
            >
              <Ruler size={13} aria-hidden="true" />
              <span>Focus Ruler</span>
            </button>
          )}

          {hasWipe && (
            <button
              type="button"
              className={`icon-btn compact-btn ${!wipeOpen && phase === "complete" ? "wipe-ready-btn" : ""}`}
              aria-pressed={wipeOpen}
              onClick={() => {
                if (scrubStep && onExitScrub) onExitScrub();
                setWipeOpen((w) => !w);
              }}
            >
              <Columns2 size={13} aria-hidden="true" />
              <span>{wipeOpen ? "Back to Live" : "Compare Before / After"}</span>
            </button>
          )}

          {frameSrc && (phase === "complete" || studioMode === "feel") && (
            <button
              ref={controlButtonRef}
              type="button"
              className="icon-btn compact-btn mobile-hide"
              aria-pressed={takeControl}
              onClick={() => {
                const next = !takeControl;
                setWipeOpen(false);
                onToggleControl(next);
                if (next) setTimeout(() => stageRef.current?.focus(), 60);
              }}
            >
              <Hand size={13} aria-hidden="true" />
              <span>{takeControl ? "Control: ON" : "Take Control"}</span>
            </button>
          )}
        </div>
      </div>

      {/* Outer theater bay centers the exact 16:10 or 390×844 Mobile Browser Bezel cleanly */}
      <div className="browser-stage-wrap">
        {displayFrame ? (
          <div
            className={`browser-bezel ${isPortraitMobile ? "mobile-bezel" : ""} ${takeControl && !scrubStep ? "take-control" : ""}`}
            style={{ "--stream-ratio": vw / vh } as React.CSSProperties}
          >
            {/* Dedicated 32px Bezel Bar OUTSIDE target website pixels — ZERO navbar overlap! */}
            <div className="bezel-bar">
              <div className="bezel-left">
                <span className="live-rec-dot" aria-hidden="true" />
                <span className="mono bezel-status">
                  {scrubStep ? "TIMELINE FRAME" : isPortraitMobile ? `MOBILE ${vw}×${vh}` : studioMode === "feel" ? "LIVE PAGE" : "LIVE AUDIT"}
                </span>
                <span className="bezel-sep" aria-hidden="true">·</span>
                <span className="bezel-lens">
                  {scrubStep ? scrubStep.label : `${PERSONA_SHORT[persona]} (${severityPct}%)`}
                </span>
              </div>

              {scrubStep && onExitScrub ? (
                <button type="button" className="scrub-back-btn" onClick={onExitScrub}>
                  Back to Live
                </button>
              ) : displayOverlay?.a11y_announcement && (persona === "screen_reader" || persona === "switch_access" || persona === "voice_control") ? (
                <div className="bezel-sr" aria-hidden="true" title={displayOverlay.a11y_announcement}>
                  <span className="bezel-sr-tag">{persona === "switch_access" ? "SCAN" : persona === "voice_control" ? "VOICE" : "SR"}</span>
                  <span>{displayOverlay.a11y_announcement}</span>
                </div>
              ) : persona === "deaf_hard_of_hearing" && applyLens ? (
                <div className="bezel-sr" aria-hidden="true">
                  <span className="bezel-sr-tag">MUTED</span>
                  <span>Zero audio — checking captions, transcripts &amp; visual alerts</span>
                </div>
              ) : persona === "photosensitive_epilepsy" && applyLens ? (
                <div className="bezel-sr" aria-hidden="true">
                  <span className="bezel-sr-tag">FLASH</span>
                  <span>{flashAreas.length ? `${flashAreas.length} dangerous area${flashAreas.length > 1 ? "s" : ""} covered` : "No dangerous flashes found"}</span>
                </div>
              ) : persona === "vestibular_motion" && applyLens ? (
                <div className="bezel-sr" aria-hidden="true">
                  <span className="bezel-sr-tag">MOTION</span>
                  <span>Testing prefers-reduced-motion: reduce &amp; infinite animations</span>
                </div>
              ) : persona === "magnifier_reflow" && applyLens ? (
                <div className="bezel-sr" aria-hidden="true">
                  <span className="bezel-sr-tag">200%</span>
                  <span>Pan cursor to inspect zoomed viewport &amp; right-edge overflow</span>
                </div>
              ) : (
                <div className="bezel-hint">
                  {perspective === "split"
                    ? "Drag handle to compare"
                    : takeControl
                      ? "Click or Tab inside viewport"
                      : "View only"}
                </div>
              )}
            </div>

            {/* Tightly hugged 16:10 viewport */}
            <div
              ref={(el) => {
                stageRef.current = el;
                frameBoxRef.current = el;
              }}
              className="stage-frame-box"
              tabIndex={takeControl ? 0 : -1}
              role={takeControl ? "application" : "region"}
              aria-label={
                takeControl
                  ? "Interactive live browser control. Press Tab, Enter, Space, Escape, or click. Press Shift+Escape to exit."
                  : "Live Chromium browser stream"
              }
              onClick={handleStageClick}
              onMouseMove={updateMousePos}
              onMouseLeave={() => setMouseLocal(null)}
              onKeyDown={handleStageKeyDown}
            >
              {/* The label of the stage says the same to a screen reader */}
              {takeControl && (
                <span className="key-exit-hint" aria-hidden="true">
                  Keys go to the page. Press <kbd>Shift</kbd> + <kbd>Esc</kbd> to leave.
                </span>
              )}
              {wipeOpen && beforeWipeSrc && afterWipeSrc ? (
                <div className="wipe-container">
                  <img src={afterWipeSrc} alt="Healed page after Wayfinder live patch" className="wipe-layer" />
                  <img
                    src={beforeWipeSrc}
                    alt="Original broken page before patch"
                    className="wipe-layer"
                    style={{ clipPath: `inset(0 ${100 - wipePercent}% 0 0)` }}
                  />
                  <div className="wipe-divider" style={{ left: `${wipePercent}%` }} aria-hidden="true">
                    <button
                      type="button"
                      className="wipe-handle"
                      aria-label="Drag to compare before and after live patch"
                      onPointerDown={(e) => {
                        e.stopPropagation();
                        setDraggingDivider("wipe");
                      }}
                    >
                      <MoveHorizontal size={14} aria-hidden="true" />
                    </button>
                  </div>
                  <span className="wipe-label left">BEFORE</span>
                  <span className="wipe-label right">AFTER THE REPAIR</span>
                  <label htmlFor="wipe-slider" className="visually-hidden">
                    Compare Before and After patch slider
                  </label>
                  <input
                    id="wipe-slider"
                    type="range"
                    min={5}
                    max={95}
                    value={wipePercent}
                    onChange={(e) => setWipePercent(Number(e.target.value))}
                    className="wipe-range"
                  />
                </div>
              ) : (
                <>
                  <img
                    ref={imgRef}
                    src={displayFrame}
                    alt={scrubStep ? `Captured snapshot for ${scrubStep.label}` : "Live headless browser viewport"}
                    className="stage-img"
                    style={
                      !isSplit && applyLens
                        ? persona === "magnifier_reflow"
                          ? {
                              transform: `scale(${(1.35 + severity * 0.65).toFixed(2)})`,
                              transformOrigin: mouseLocal
                                ? `${Math.round((mouseLocal.bx / vw) * 100)}% ${Math.round((mouseLocal.by / vh) * 100)}%`
                                : "50% 45%",
                            }
                          : { filter: lensFilterStyle }
                        : undefined
                    }
                    draggable={false}
                  />

                  {/* Live Split Peek Curtain */}
                  {isSplit && (
                    <>
                      <img
                        src={displayFrame}
                        alt=""
                        aria-hidden="true"
                        className="stage-img split-lens-layer"
                        style={{
                          filter: lensFilterStyle,
                          clipPath: `inset(0 0 0 ${splitPercent}%)`,
                        }}
                        draggable={false}
                      />
                      <div className="wipe-divider split-line" style={{ left: `${splitPercent}%` }}>
                        <button
                          type="button"
                          className="wipe-handle"
                          aria-label="Drag to compare original site against disability lens"
                          onPointerDown={(e) => {
                            e.stopPropagation();
                            setDraggingDivider("split");
                          }}
                        >
                          <MoveHorizontal size={14} aria-hidden="true" />
                        </button>
                      </div>
                      <span className="wipe-label left">ORIGINAL</span>
                      <span className="wipe-label right">{PERSONA_SHORT[persona].toUpperCase()}</span>
                      <label htmlFor="split-peek-slider" className="visually-hidden">
                        Drag to compare Original site against Disability Lens
                      </label>
                      <input
                        id="split-peek-slider"
                        type="range"
                        min={5}
                        max={95}
                        value={splitPercent}
                        onChange={(e) => setSplitPercent(Number(e.target.value))}
                        className="wipe-range"
                      />
                    </>
                  )}

                  {/* Interactive 200% Optical Magnifier Loupe for Low Vision */}
                  {showLoupe && mouseLocal && (
                    <div
                      className="optical-loupe"
                      aria-hidden="true"
                      style={{
                        left: mouseLocal.x - 86,
                        top: mouseLocal.y - 86,
                        backgroundImage: `url("${frameSrc}")`,
                        backgroundSize: `${mouseLocal.w * 2}px ${mouseLocal.h * 2}px`,
                        backgroundPosition: `${-(mouseLocal.x * 2 - 86)}px ${-(mouseLocal.y * 2 - 86)}px`,
                      }}
                    />
                  )}

                  {/* Cognitive Focus Ruler Reading Guide */}
                  {focusRulerOn && mouseLocal && (
                    <div
                      className="focus-ruler-overlay"
                      aria-hidden="true"
                      style={{ top: Math.max(0, mouseLocal.y - 28) }}
                    />
                  )}

                  {/* Pure Client-Side Vector Telemetry Overlay */}
                  <svg
                    className="stage-svg-overlay"
                    viewBox={`0 0 ${vw} ${vh}`}
                    preserveAspectRatio="xMidYMid meet"
                    aria-hidden="true"
                  >
                    <defs>
                      {showBlindfold && (
                        <mask id="wf-blindfold-mask">
                          <rect x="0" y="0" width={vw} height={vh} fill="white" />
                          {overlay?.focused_rect && (
                            <rect
                              x={Math.max(0, overlay.focused_rect.x - 10)}
                              y={Math.max(0, overlay.focused_rect.y - 10)}
                              width={overlay.focused_rect.width + 20}
                              height={overlay.focused_rect.height + 20}
                              rx="10"
                              fill="black"
                            />
                          )}
                        </mask>
                      )}
                      {showTunnel && (
                        /* FIXED: userSpaceOnUse so radius & cursor coordinates match the 1280x800 SVG viewport accurately! */
                        <radialGradient
                          id="wf-tunnel-grad"
                          gradientUnits="userSpaceOnUse"
                          cx={tunnelCx}
                          cy={tunnelCy}
                          r={tunnelRadius}
                        >
                          <stop offset="0%" stopColor="black" />
                          <stop offset="62%" stopColor="black" />
                          <stop offset="100%" stopColor="white" />
                        </radialGradient>
                      )}
                      {showCenterLoss && (
                        <radialGradient id="wf-center-loss-grad">
                          <stop offset="0%" stopColor="#8b8f96" />
                          <stop offset="68%" stopColor="#8b8f96" />
                          <stop offset="100%" stopColor="#8b8f96" stopOpacity="0" />
                        </radialGradient>
                      )}
                      {showCenterLoss && isSplit && (
                        <clipPath id="wf-lens-side">
                          <rect x={(vw * splitPercent) / 100} y="0" width={vw * (1 - splitPercent / 100)} height={vh} />
                        </clipPath>
                      )}
                      {showTunnel && (
                        <mask id="wf-tunnel-mask">
                          <rect x="0" y="0" width={vw} height={vh} fill="white" />
                          <circle cx={tunnelCx} cy={tunnelCy} r={tunnelRadius} fill="url(#wf-tunnel-grad)" />
                        </mask>
                      )}
                    </defs>

                    {showBlindfold && (
                      <rect
                        x={isSplit ? (vw * splitPercent) / 100 : 0}
                        y="0"
                        width={isSplit ? vw * (1 - splitPercent / 100) : vw}
                        height={vh}
                        fill="rgba(8, 11, 16, 0.88)"
                        mask="url(#wf-blindfold-mask)"
                      />
                    )}

                    {showTunnel && (
                      <rect
                        x={isSplit ? (vw * splitPercent) / 100 : 0}
                        y="0"
                        width={isSplit ? vw * (1 - splitPercent / 100) : vw}
                        height={vh}
                        fill="rgba(5, 7, 11, 0.94)"
                        mask="url(#wf-tunnel-mask)"
                      />
                    )}

                    {showCenterLoss && (
                      <g clipPath={isSplit ? "url(#wf-lens-side)" : undefined}>
                        <circle cx={tunnelCx} cy={tunnelCy} r={centerLossRadius} fill="url(#wf-center-loss-grad)" />
                      </g>
                    )}

                    {overlay?.focus_trail && overlay.focus_trail.length > 1 && (
                      <polyline
                        points={overlay.focus_trail.map((p) => `${p.x},${p.y}`).join(" ")}
                        fill="none"
                        stroke="#60a5fa"
                        strokeWidth="2.5"
                        strokeDasharray="7 5"
                        opacity="0.85"
                      />
                    )}

                    {overlay?.focused_rect && (
                      <rect
                        x={overlay.focused_rect.x - 4}
                        y={overlay.focused_rect.y - 4}
                        width={overlay.focused_rect.width + 8}
                        height={overlay.focused_rect.height + 8}
                        rx="8"
                        fill="none"
                        stroke={persona === "switch_access" ? "#fbbf24" : "#60a5fa"}
                        strokeWidth="4"
                      />
                    )}

                    {showMotorOverlay && perspective !== "dev" && mouseLocal && takeControl && (
                      <g>
                        <circle
                          cx={mouseLocal.bx}
                          cy={mouseLocal.by}
                          r="10"
                          fill="none"
                          stroke="#fbbf24"
                          strokeWidth="2"
                          strokeDasharray="3 3"
                        />
                        <line
                          x1={mouseLocal.bx}
                          y1={mouseLocal.by}
                          x2={mouseLocal.bx + tremorOffset.dx}
                          y2={mouseLocal.by + tremorOffset.dy}
                          stroke="#f87171"
                          strokeWidth="2"
                        />
                        <circle
                          cx={mouseLocal.bx + tremorOffset.dx}
                          cy={mouseLocal.by + tremorOffset.dy}
                          r="7"
                          fill="rgba(239, 68, 68, 0.4)"
                          stroke="#f87171"
                          strokeWidth="2.5"
                        />
                      </g>
                    )}

                    {showMotorOverlay && overlay?.intended_pos && (
                      <g>
                        <circle
                          cx={overlay.intended_pos.x}
                          cy={overlay.intended_pos.y}
                          r="12"
                          fill="none"
                          stroke="#fbbf24"
                          strokeWidth="2"
                          strokeDasharray="4 3"
                        />
                        {overlay.cursor_pos && (
                          <>
                            <line
                              x1={overlay.intended_pos.x}
                              y1={overlay.intended_pos.y}
                              x2={overlay.cursor_pos.x}
                              y2={overlay.cursor_pos.y}
                              stroke="#f87171"
                              strokeWidth="2.5"
                            />
                            <circle
                              cx={overlay.cursor_pos.x}
                              cy={overlay.cursor_pos.y}
                              r="8"
                              fill="rgba(239, 68, 68, 0.35)"
                              stroke="#f87171"
                              strokeWidth="2.5"
                            />
                          </>
                        )}
                      </g>
                    )}

                    {overlay?.undersized_rect && (
                      <rect
                        x={overlay.undersized_rect.x - 5}
                        y={overlay.undersized_rect.y - 5}
                        width={Math.max(24, overlay.undersized_rect.width + 10)}
                        height={Math.max(24, overlay.undersized_rect.height + 10)}
                        rx="4"
                        fill="rgba(239, 68, 68, 0.22)"
                        stroke="#f87171"
                        strokeWidth="2.5"
                      />
                    )}

                    {applyLens &&
                      persona === "photosensitive_epilepsy" &&
                      flashAreas.map(({ rect, rate }, i) => (
                        <g key={i}>
                          <rect x={rect.x} y={rect.y} width={rect.width} height={rect.height} fill="#111827" stroke="#fbbf24" strokeWidth="3" />
                          <text
                            x={rect.x + rect.width / 2}
                            y={rect.y + rect.height / 2}
                            fill="#fde68a"
                            fontSize={vw < 600 ? 14 : 22}
                            fontWeight="700"
                            textAnchor="middle"
                            dominantBaseline="central"
                          >
                            Covered: {rate} flashes in one second
                          </text>
                        </g>
                      ))}

                    {displayOverlay?.surgery_pins?.map((pin) => (
                      <g key={pin.id} className="surgery-pin-pulse">
                        <rect
                          x={pin.rect.x - 5}
                          y={pin.rect.y - 5}
                          width={pin.rect.width + 10}
                          height={pin.rect.height + 10}
                          rx="8"
                          fill={pin.tone === "finding" ? "rgba(239, 68, 68, 0.16)" : "rgba(16, 185, 129, 0.18)"}
                          stroke={pin.tone === "finding" ? "#f87171" : "#34d399"}
                          strokeWidth="3.5"
                        />
                        <rect
                          x={Math.max(8, Math.min(vw - 230, pin.rect.x - 4))}
                          y={Math.max(8, pin.rect.y - 34)}
                          width="224"
                          height="24"
                          rx="6"
                          fill={pin.tone === "finding" ? "#b91c1c" : "#047857"}
                        />
                        <text
                          x={Math.max(16, Math.min(vw - 222, pin.rect.x + 4))}
                          y={Math.max(24, pin.rect.y - 18)}
                          fill="#ffffff"
                          fontSize="12"
                          fontWeight="700"
                          fontFamily="JetBrains Mono, monospace"
                        >
                          {pin.label.slice(0, 29)}
                        </text>
                      </g>
                    ))}
                  </svg>
                </>
              )}
            </div>
          </div>
        ) : (
          <div className="empty-stage">
            <Sparkles size={32} aria-hidden="true" />
            <h2>Connecting to Live Chromium Empathy Lab…</h2>
            <p>Preparing your instant interactive browser stream.</p>
          </div>
        )}
      </div>

      {/* Switch Access controls docked cleanly BELOW viewport (never covers target website cookie banners!) */}
      {persona === "switch_access" && takeControl && frameSrc && (
        <div className="switch-dock" role="group" aria-label="Single-switch scanning controls">
          <button
            type="button"
            className={autoScanning ? "btn-secondary" : "btn-emerald"}
            onClick={() => setAutoScanning((s) => !s)}
          >
            {autoScanning ? <Square size={14} aria-hidden="true" /> : <Play size={14} aria-hidden="true" />}
            <span>{autoScanning ? "Pause Auto-Scan" : "Start Auto-Scan"}</span>
          </button>
          <button
            type="button"
            className="btn-secondary switch-activate-btn"
            onClick={() => onBrowserInput({ kind: "key", key: "Enter", persona: "switch_access" })}
          >
            <span>⎵ Activate Switch (Space)</span>
          </button>
        </div>
      )}

      {persona === "voice_control" && takeControl && frameSrc && (
        <VoiceDock result={voiceResult} onSay={(text) => onBrowserInput({ kind: "voice", text, persona })} />
      )}

      {/* Bottom Synced Caption & Voice Bar */}
      <div className="caption-bar" aria-label="Live narration and slip feedback">
        {studioMode === "audit" && progress && (
          <div
            className="audit-progress-track"
            role="progressbar"
            aria-valuenow={progress.percent}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-label="Accessibility audit progress"
          >
            <div className="audit-progress-fill" style={{ width: `${progress.percent}%` }} />
          </div>
        )}
        <div className="caption-main">
          <div className="caption-meta">
            <span>
              {phase === "heal"
                ? "GEMINI 4 NEON · REPAIR"
                : stepCaption
                  ? `${stepCaption.phase.toUpperCase()} · ${stepCaption.actionSummary}`
                  : studioMode === "feel"
                    ? `YOUR TURN · ${PERSONA_SHORT[persona].toUpperCase()}`
                    : phase === "verify" ? "AFTER" : phase.toUpperCase()}
            </span>
            {studioMode === "audit" && progress && (
              <span className="progress-meta mono">
                {progress.percent}% · {(progress.elapsed_ms / 1000).toFixed(1)}s
                {progress.repair_attempt ? " · Pass 2" : ""}
                {typeof progress.before_issues === "number"
                  ? ` · ${progress.before_issues}${typeof progress.after_issues === "number" ? `→${progress.after_issues}` : ""} findings`
                  : ""}
              </span>
            )}
          </div>
          <p className="caption-text">
            {phase === "heal" ? (
              <>
                <Wrench size={14} style={{ verticalAlign: "-2px", marginRight: 6 }} aria-hidden="true" />
                {progress?.substep || phaseMessage}
              </>
            ) : stepCaption ? (
              `“${stepCaption.text}”`
            ) : (
              phaseMessage
            )}
          </p>
          {(stepCaption?.targetSlip || previewSlipMessage) && (
            <p className="caption-slip">⚠ {stepCaption?.targetSlip || previewSlipMessage}</p>
          )}
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <div className={`voice-eq ${isSpeaking ? "speaking" : ""}`} aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
          </div>
          {caption && (
            <button
              type="button"
              className="icon-btn compact-btn"
              aria-label="Replay spoken monologue"
              onClick={() => onReplayAudio(caption.stepId)}
            >
              <RotateCcw size={14} aria-hidden="true" />
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
