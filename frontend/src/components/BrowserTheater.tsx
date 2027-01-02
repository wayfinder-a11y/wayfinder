import { useEffect, useMemo, useRef, useState } from "react";
import { MoveHorizontal, Play, Sparkles, Square } from "lucide-react";
import type { CaptionState, ColorVisionMode, OverlayTelemetry, PassResult, PersonaId, PhaseId, ProgressUpdate, RunSummary, StudioMode, VisionField } from "../types";
import { VoiceDock, type VoiceResult } from "./VoiceDock";
import { BezelBar } from "./theater/BezelBar";
import { CaptionBar } from "./theater/CaptionBar";
import { LensFilters, lensFilter } from "./theater/LensFilters";
import { PERSONA_SHORT } from "./theater/personaNames";
import { StageBand, StageResult } from "./theater/StageBand";
import { StageOverlay } from "./theater/StageOverlay";
import { TheaterToolbar } from "./theater/TheaterToolbar";

// The lenses that change the picture. At the end, two pictures show the repair best
const PICTURE_LENSES: PersonaId[] = ["color_blind", "low_vision", "cognitive_dyslexia", "tunnel_vision", "motor_tremor", "magnifier_reflow"];
const SPOKEN_LENSES: PersonaId[] = ["screen_reader", "switch_access"];
const FILTER_LENSES: PersonaId[] = ["color_blind", "low_vision", "cognitive_dyslexia"];

interface BrowserTheaterProps {
  /** Place of the split line that crosses the interesting part of the page, in percent. */
  splitStart?: number;
  beforeResult: PassResult | null;
  repairedCount: number | null;
  /** The repair is on in the live page. */
  patchEnabled: boolean;
  onTogglePatch: (enabled: boolean) => void;
  summary: RunSummary | null;
  /** A recorded audit has no live page behind it. */
  recorded: boolean;
  onOpenSource: () => void;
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
  geminiWorks: boolean;
  scrubStep?: { stepId: string; frameSrc: string; overlay: OverlayTelemetry | null; label: string } | null;
  onExitScrub?: () => void;
  onToggleControl: (enabled: boolean) => void;
  onBrowserInput: (payload: Record<string, unknown>) => void;
  onReplayAudio: (stepId: string) => void;
}

export function BrowserTheater({
  splitStart = 50,
  beforeResult,
  repairedCount,
  patchEnabled,
  onTogglePatch,
  summary,
  recorded,
  onOpenSource,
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
  geminiWorks,
  scrubStep,
  onExitScrub,
  onToggleControl,
  onBrowserInput,
  onReplayAudio,
}: BrowserTheaterProps) {
  const [chosenView, setChosenView] = useState<"user" | "split" | "dev" | null>(null);
  const [chosenSplit, setSplitPercent] = useState<number | null>(null);
  const splitPercent = chosenSplit ?? splitStart;
  const [resultOpen, setResultOpen] = useState(true);
  const repairPlace = useRef(50);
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

  // The split view explains the color lens without a click. During the repair, the page is visible without the lens,
  // except with the epilepsy lens: its covers protect the visitor.
  // The red boxes of a Quick Scan need the plain page below them
  const showsScan = studioMode === "feel" && persona !== "photosensitive_epilepsy" && Boolean(overlay?.surgery_pins?.some((p) => p.tone === "finding"));
  const perspective =
    studioMode === "audit" && phase === "heal" && persona !== "photosensitive_epilepsy"
      ? "dev"
      : chosenView ?? (showsScan ? "dev" : persona === "color_blind" && studioMode === "feel" ? "split" : "user");
  const showResult = phase === "complete" && summary !== null && resultOpen && !takeControl && !scrubStep;

  const tryPage = () => {
    setWipeOpen(false);
    onToggleControl(true);
    setTimeout(() => stageRef.current?.focus(), 60);
  };
  const choosesVersion = phase === "complete" && summary !== null && repairedCount !== null && !recorded;

  const hasWipe = Boolean(beforeWipeSrc && afterWipeSrc);
  const displayFrame = scrubStep?.frameSrc || frameSrc;
  const displayOverlay = scrubStep ? scrubStep.overlay : overlay;
  const vw = frameSize.width || 1280;
  const vh = frameSize.height || 800;

  useEffect(() => {
    if (phase === "experience") {
      setWipeOpen(false);
      setResultOpen(true);
      repairPlace.current = 50;
    }
    if (persona !== "switch_access") setAutoScanning(false);
    if (persona !== "cognitive_dyslexia") setFocusRulerOn(false);
  }, [phase, persona]);

  useEffect(() => {
    const pins = overlay?.surgery_pins?.filter((p) => p.tone !== "finding") ?? [];
    if (!pins.length) return;
    const { rect } = pins.reduce((a, b) => (b.rect.width * b.rect.height > a.rect.width * a.rect.height ? b : a));
    repairPlace.current = Math.max(10, Math.min(90, Math.round(((rect.x + rect.width / 2) / vw) * 100)));
  }, [overlay, vw]);

  // The result of a picture lens is a picture: open the comparison, with the line on the largest repair
  useEffect(() => {
    if (phase !== "complete" || !summary || !hasWipe || !PICTURE_LENSES.includes(persona)) return;
    setWipePercent(repairPlace.current);
    setWipeOpen(true);
  }, [hasWipe, persona, phase, summary]);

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

  const lensFilterStyle = useMemo(() => lensFilter(persona, severity, colorMode), [colorMode, persona, severity]);

  const wipeFilter = FILTER_LENSES.includes(persona) ? lensFilterStyle : undefined;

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
      stageRef.current?.blur();
      setTimeout(() => controlButtonRef.current?.focus(), 0);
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
  const flashAreas = displayOverlay?.flash_areas ?? [];
  const showLoupe = perspective === "user" && persona === "low_vision" && Boolean(frameSrc) && mouseLocal !== null;

  const isPortraitMobile = Boolean(frameSize.width && frameSize.height && frameSize.width < frameSize.height);

  return (
    <section className="theater-column" aria-label="Live page">
      <LensFilters severity={severity} />

      <TheaterToolbar
        studioMode={studioMode}
        phase={phase}
        beforeResult={beforeResult}
        persona={persona}
        perspective={perspective}
        onChangePerspective={setChosenView}
        colorMode={colorMode}
        onChangeColorMode={onChangeColorMode}
        visionField={visionField}
        onChangeVisionField={onChangeVisionField}
        focusRulerOn={focusRulerOn}
        onToggleFocusRuler={() => setFocusRulerOn((r) => !r)}
        hasWipe={hasWipe}
        wipeOpen={wipeOpen}
        onToggleWipe={() => {
          if (scrubStep && onExitScrub) onExitScrub();
          setResultOpen(false);
          setWipeOpen((w) => !w);
        }}
        hasFrame={Boolean(frameSrc) && !recorded}
        takeControl={takeControl}
        controlButtonRef={controlButtonRef}
        pageVersion={choosesVersion ? (patchEnabled ? "repaired" : "broken") : null}
        onChangePageVersion={(repaired) => {
          if (scrubStep && onExitScrub) onExitScrub();
          setResultOpen(false);
          setWipeOpen(false);
          if (!takeControl) onToggleControl(true); // the visitor can use this version at once
          if (repaired !== patchEnabled) onTogglePatch(repaired);
        }}
        onToggleControl={() => {
          const next = !takeControl;
          setWipeOpen(false);
          onToggleControl(next);
          if (next) setTimeout(() => stageRef.current?.focus(), 60);
        }}
      />

      {/* Outer theater bay centers the exact 16:10 or 390×844 Mobile Browser Bezel cleanly */}
      <div className="browser-stage-wrap">
        {displayFrame ? (
          <div
            className={`browser-bezel ${isPortraitMobile ? "mobile-bezel" : ""} ${takeControl && !scrubStep ? "take-control" : ""}`}
            style={{ "--stream-ratio": vw / vh } as React.CSSProperties}
          >
            <BezelBar
              studioMode={studioMode}
              finished={phase === "complete"}
              version={choosesVersion && !showResult && !wipeOpen ? (patchEnabled ? "REPAIRED PAGE" : "BROKEN PAGE") : null}
              recorded={recorded}
              persona={persona}
              severity={severity}
              perspective={perspective}
              applyLens={applyLens}
              takeControl={takeControl}
              mobileSize={isPortraitMobile ? `${vw}×${vh}` : null}
              announcement={studioMode === "audit" ? displayOverlay?.a11y_announcement : undefined}
              flashCount={flashAreas.length}
              scrubLabel={scrubStep ? scrubStep.label : null}
              onExitScrub={onExitScrub}
            />

            {/* Tightly hugged 16:10 viewport */}
            <div className="stage-holder">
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
                  <img src={afterWipeSrc} alt="The page after the repair" className="wipe-layer" style={{ filter: wipeFilter }} />
                  <img
                    src={beforeWipeSrc}
                    alt="The page before the repair"
                    className="wipe-layer"
                    style={{ filter: wipeFilter, clipPath: `inset(0 ${100 - wipePercent}% 0 0)` }}
                  />
                  <div className="wipe-divider" style={{ left: `${wipePercent}%` }} aria-hidden="true">
                    <span
                      className="wipe-handle"
                      aria-hidden="true"
                      onPointerDown={(e) => {
                        e.stopPropagation();
                        setDraggingDivider("wipe");
                      }}
                    >
                      <MoveHorizontal size={14} aria-hidden="true" />
                    </span>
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
                        <span
                          className="wipe-handle"
                          aria-hidden="true"
                          onPointerDown={(e) => {
                            e.stopPropagation();
                            setDraggingDivider("split");
                          }}
                        >
                          <MoveHorizontal size={14} aria-hidden="true" />
                        </span>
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

                  <StageOverlay
                    persona={persona}
                    perspective={perspective}
                    severity={severity}
                    visionField={visionField}
                    vw={vw}
                    vh={vh}
                    hasFrame={Boolean(frameSrc)}
                    splitPercent={isSplit ? splitPercent : null}
                    overlay={overlay}
                    displayOverlay={displayOverlay}
                    pointer={mouseLocal ? { x: mouseLocal.bx, y: mouseLocal.by } : null}
                    tremorOffset={tremorOffset}
                    takeControl={takeControl}
                  />
                </>
              )}
            </div>
            {!scrubStep && studioMode === "audit" && (
              <StageBand
                phase={phase}
                persona={persona}
                before={beforeResult}
                repaired={repairedCount}
                secondTryStarted={caption?.phase === "after"}
              />
            )}
            {showResult && summary && (
              <StageResult
                persona={persona}
                summary={summary}
                onClose={() => setResultOpen(false)}
                onOpenSource={onOpenSource}
                onTryPage={
                  recorded
                    ? undefined
                    : tryPage
                }
              />
            )}
            </div>
          </div>
        ) : (
          <div className="empty-stage">
            <Sparkles size={32} aria-hidden="true" />
            <h2>Starting a live browser…</h2>
            <p>This takes a few seconds.</p>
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

      <CaptionBar
        studioMode={studioMode}
        phase={phase}
        phaseMessage={phaseMessage}
        persona={persona}
        caption={caption}
        previewSlipMessage={previewSlipMessage}
        progress={progress}
        geminiWorks={geminiWorks}
        announcement={SPOKEN_LENSES.includes(persona) ? overlay?.a11y_announcement : undefined}
        note={persona === "voice_control" ? undefined : overlay?.a11y_note}
        isSpeaking={isSpeaking}
        onReplayAudio={onReplayAudio}
      />
    </section>
  );
}
