import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown, Globe, Hand, KeyRound, Monitor, Play, SlidersHorizontal, Smartphone, Square, X } from "lucide-react";
import { VisionFieldToggle } from "./VisionFieldToggle";
import type { ColorVisionMode, DemoPreset, DeviceProfile, PersonaCategory, PersonaId, PersonaOption, VisionField } from "../types";
import { DisabilityIcon, EmpathyPicker } from "./EmpathyPicker";
import { onRovingKeyDown } from "../utils/rovingKeys";

interface LaunchStripProps {
  presets: DemoPreset[];
  personas: PersonaOption[];
  selectedPresetId: string | null;
  targetUrl: string;
  goal: string;
  persona: PersonaId;
  severity: number;
  device?: DeviceProfile;
  onChangeDevice?: (device: DeviceProfile) => void;
  authConfigured?: boolean;
  authSummary?: string;
  onOpenAuth?: () => void;
  colorMode?: ColorVisionMode;
  onChangeColorMode?: (mode: ColorVisionMode) => void;
  visionField?: VisionField;
  onChangeVisionField?: (field: VisionField) => void;
  takeControl?: boolean;
  onToggleControl?: (enabled: boolean) => void;
  isRunning: boolean;
  connected: boolean;
  pageIsOpen: boolean; // false while the address is new: the task still belongs to the page before
  onSelectPreset: (preset: DemoPreset) => void;
  onChangeUrl: (url: string) => void;
  onChangeGoal: (goal: string) => void;
  goalSuggestion?: string | null;
  onApplyGoalSuggestion?: (goal: string) => void;
  onChangePersona: (persona: PersonaId) => void;
  onChangeSeverity: (val: number) => void;
  onPreview: () => void;
  onStart: () => void;
  onStop: () => void;
}

const SHORT_PRESET_LABELS: Record<string, string> = {
  checkout: "Aurora",
  "civic-portal": "Metro Civic",
  "saas-billing": "Nimbus",
  "media-hub": "Pulse Media",
};

const SHEET_CATEGORIES: { key: PersonaCategory; label: string }[] = [
  { key: "vision", label: "Vision" },
  { key: "hearing", label: "Hearing" },
  { key: "motor", label: "Motor" },
  { key: "cognitive", label: "Cognitive" },
];

function useDialogLightDismiss(ref: React.RefObject<HTMLDialogElement | null>, open: boolean) {
  useEffect(() => {
    const dlg = ref.current;
    if (!dlg) return;
    if (open && !dlg.open) dlg.showModal();
    else if (!open && dlg.open) dlg.close();
  }, [ref, open]);

  useEffect(() => {
    const dlg = ref.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;
    const outside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let pressedOutside = false;
    const onDown = (e: PointerEvent) => {
      pressedOutside = outside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && outside(e)) dlg.close();
    };
    dlg.addEventListener("pointerdown", onDown);
    dlg.addEventListener("pointerup", onUp);
    return () => {
      dlg.removeEventListener("pointerdown", onDown);
      dlg.removeEventListener("pointerup", onUp);
    };
  }, [ref]);
}

export function LaunchStrip({
  presets,
  personas,
  selectedPresetId,
  targetUrl,
  goal,
  persona,
  severity,
  device = "desktop",
  onChangeDevice,
  authConfigured = false,
  authSummary = "",
  onOpenAuth,
  colorMode = "deuteranopia",
  onChangeColorMode,
  visionField = "tunnel",
  onChangeVisionField,
  takeControl = true,
  onToggleControl,
  isRunning,
  connected,
  pageIsOpen,
  onSelectPreset,
  onChangeUrl,
  onChangeGoal,
  goalSuggestion,
  onApplyGoalSuggestion,
  onChangePersona,
  onChangeSeverity,
  onPreview,
  onStart,
  onStop,
}: LaunchStripProps) {
  const canOpen = connected && !isRunning && Boolean(targetUrl.trim());
  const urlId = useId();
  const goalId = useId();
  const mobileUrlId = useId();
  const mobileGoalId = useId();
  const mobileSliderId = useId();
  const siteTitleId = useId();
  const lensTitleId = useId();

  const [isMobile, setIsMobile] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth < 768 : false,
  );
  const [siteSheetOpen, setSiteSheetOpen] = useState(false);
  const [lensSheetOpen, setLensSheetOpen] = useState(false);
  const siteDialogRef = useRef<HTMLDialogElement | null>(null);
  const lensDialogRef = useRef<HTMLDialogElement | null>(null);

  useDialogLightDismiss(siteDialogRef, siteSheetOpen);
  useDialogLightDismiss(lensDialogRef, lensSheetOpen);

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 767px)");
    const sync = () => {
      const mobile = mq.matches;
      setIsMobile(mobile);
      if (!mobile) {
        setSiteSheetOpen(false);
        setLensSheetOpen(false);
      }
    };
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  const activePersonaObj = personas.find((p) => p.id === persona);
  const activeSiteLabel =
    (selectedPresetId && SHORT_PRESET_LABELS[selectedPresetId]) ||
    (() => {
      try {
        return new URL(targetUrl.startsWith("http") ? targetUrl : `https://${targetUrl}`).hostname.replace(/^www\./, "");
      } catch {
        return "Custom URL";
      }
    })();
  const severityPct = Math.round(severity * 100);
  const severityLabel = severity < 0.45 ? "Mild" : severity < 0.8 ? "Moderate" : "Severe";

  if (isMobile) {
    return (
      <section className="launch-strip mobile-launch-strip" aria-label="Audit and Empathy Lab configuration">
        <div className="mobile-studio-bar">
          <button
            type="button"
            className="mobile-sheet-trigger"
            disabled={isRunning}
            aria-haspopup="dialog"
            onClick={() => setSiteSheetOpen(true)}
          >
            <Globe size={14} aria-hidden="true" />
            <span className="mobile-trigger-text">{activeSiteLabel}</span>
            <ChevronDown size={13} aria-hidden="true" />
          </button>

          <button
            type="button"
            className="mobile-sheet-trigger mobile-lens-trigger"
            disabled={isRunning}
            aria-haspopup="dialog"
            onClick={() => setLensSheetOpen(true)}
          >
            <DisabilityIcon id={persona} />
            <span className="mobile-trigger-text">
              {activePersonaObj?.short_label || "Lens"} · {severityPct}%
            </span>
            <ChevronDown size={13} aria-hidden="true" />
          </button>

          {isRunning ? (
            <button type="button" className="primary-cta danger mobile-run-btn" onClick={onStop}>
              <Square size={13} aria-hidden="true" />
              <span>Stop</span>
            </button>
          ) : (
            <button
              type="button"
              className="primary-cta mobile-run-btn"
              disabled={!connected || !targetUrl.trim() || !goal.trim()}
              onClick={onStart}
            >
              <Play size={13} aria-hidden="true" />
              <span>Run</span>
            </button>
          )}
        </div>

        {/* Site & Goal Bottom Sheet */}
        <dialog
          ref={siteDialogRef}
          className="pr-dialog mobile-sheet-dialog"
          aria-labelledby={siteTitleId}
          {...({ closedby: "any" } as Record<string, string>)}
          onClose={(e) => {
            e.currentTarget.returnValue = "";
            setSiteSheetOpen(false);
          }}
        >
          <div className="dialog-head">
            <h2 id={siteTitleId}>Target Site &amp; Goal</h2>
            <button
              type="button"
              className="icon-btn"
              aria-label="Close site picker"
              onClick={() => siteDialogRef.current?.close()}
            >
              <X size={16} aria-hidden="true" />
            </button>
          </div>
          <div className="dialog-body">
            <div className="mobile-sheet-section">
              <span className="mobile-sheet-label">Instant Demo Sites</span>
              <div className="mobile-preset-grid" role="group" aria-label="Instant demo websites">
                {presets.map((preset) => (
                  <button
                    key={preset.id}
                    type="button"
                    className="preset-chip mobile-preset-card"
                    aria-pressed={selectedPresetId === preset.id}
                    onClick={() => {
                      onSelectPreset(preset);
                      siteDialogRef.current?.close();
                    }}
                  >
                    <strong>{SHORT_PRESET_LABELS[preset.id] || preset.title}</strong>
                    <span>{preset.url}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="form-field">
              <label htmlFor={mobileUrlId}>Custom Website URL</label>
              <form
                className="url-input-wrap"
                style={{ width: "100%" }}
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!canOpen) return;
                  onPreview();
                  siteDialogRef.current?.close();
                }}
              >
                <input
                  id={mobileUrlId}
                  type="text"
                  className="studio-input url-input"
                  value={targetUrl}
                  onChange={(e) => onChangeUrl(e.target.value)}
                  placeholder="Your page, for example example.com"
                  autoComplete="url"
                />
                <button type="submit" className="url-open-btn" disabled={!canOpen}>
                  Open
                </button>
              </form>
            </div>

            <div className="form-field">
              <label htmlFor={mobileGoalId}>User Journey Goal</label>
              <input
                id={mobileGoalId}
                type="text"
                className="studio-input goal-input"
                value={goal}
                onChange={(e) => onChangeGoal(e.target.value)}
                placeholder="Describe what the user should accomplish…"
              />
              {goalSuggestion && onApplyGoalSuggestion && (
                <button
                  type="button"
                  className="preset-chip"
                  onClick={() => onApplyGoalSuggestion(goalSuggestion)}
                >
                  Use Suggested Goal
                </button>
              )}
            </div>

            {onChangeDevice && (
              <div className="mobile-sheet-section">
                <span className="mobile-sheet-label">Target Device Viewport</span>
                <div className="segmented-toggle" role="group" aria-label="Target device viewport" style={{ width: "100%" }}>
                  <button
                    type="button"
                    style={{ flex: 1, justifyContent: "center" }}
                    aria-pressed={device === "desktop"}
                    onClick={() => onChangeDevice("desktop")}
                  >
                    <Monitor size={14} aria-hidden="true" />
                    <span>Desktop</span>
                  </button>
                  <button
                    type="button"
                    style={{ flex: 1, justifyContent: "center" }}
                    aria-pressed={device === "mobile"}
                    onClick={() => onChangeDevice("mobile")}
                  >
                    <Smartphone size={14} aria-hidden="true" />
                    <span>Mobile 390px</span>
                  </button>
                </div>
              </div>
            )}

            {onOpenAuth && (
              <button
                type="button"
                className={`icon-btn mobile-sheet-action ${authConfigured ? "auth-btn-active" : ""}`}
                aria-haspopup="dialog"
                onClick={() => {
                  siteDialogRef.current?.close();
                  onOpenAuth();
                }}
              >
                <KeyRound size={15} aria-hidden="true" />
                <span>{authConfigured ? `Auth Active (${authSummary || "set"})` : "Auth & Secrets (Optional)"}</span>
              </button>
            )}

            <button
              type="button"
              className="primary-cta"
              style={{ justifyContent: "center" }}
              onClick={() => {
                onPreview();
                siteDialogRef.current?.close();
              }}
            >
              Load Preview &amp; Done
            </button>
          </div>
        </dialog>

        {/* Disability Lens & Intensity Bottom Sheet */}
        <dialog
          ref={lensDialogRef}
          className="pr-dialog mobile-sheet-dialog"
          aria-labelledby={lensTitleId}
          {...({ closedby: "any" } as Record<string, string>)}
          onClose={(e) => {
            e.currentTarget.returnValue = "";
            setLensSheetOpen(false);
          }}
        >
          <div className="dialog-head">
            <h2 id={lensTitleId}>Disability Lens &amp; Controls</h2>
            <button
              type="button"
              className="icon-btn"
              aria-label="Close lens picker"
              onClick={() => lensDialogRef.current?.close()}
            >
              <X size={16} aria-hidden="true" />
            </button>
          </div>
          <div className="dialog-body">
            <div className="mobile-sheet-section">
              <div className="severity-control" style={{ width: "100%" }}>
                <SlidersHorizontal size={14} aria-hidden="true" />
                <label htmlFor={mobileSliderId} className="severity-label">
                  Intensity: <strong className="mono">{severityLabel} ({severityPct}%)</strong>
                </label>
                <input
                  id={mobileSliderId}
                  type="range"
                  min={0.2}
                  max={1.0}
                  step={0.05}
                  value={severity}
                  aria-valuetext={`${severityLabel}, ${severityPct}%`}
                  onChange={(e) => onChangeSeverity(Number(e.target.value))}
                  className="severity-slider"
                />
              </div>
            </div>

            {persona === "color_blind" && onChangeColorMode && (
              <div className="mobile-sheet-section">
                <span className="mobile-sheet-label">Color Deficiency Type</span>
                <div className="segmented-toggle" role="group" aria-label="Color vision deficiency mode" style={{ width: "100%" }}>
                  {(
                    [
                      ["deuteranopia", "Deut"],
                      ["protanopia", "Prot"],
                      ["tritanopia", "Trit"],
                    ] as const
                  ).map(([mode, lbl]) => (
                    <button
                      key={mode}
                      type="button"
                      style={{ flex: 1, justifyContent: "center" }}
                      aria-pressed={colorMode === mode}
                      onClick={() => onChangeColorMode(mode)}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {persona === "tunnel_vision" && onChangeVisionField && (
              <div className="mobile-sheet-section">
                <span className="mobile-sheet-label">Visual Field Loss Type</span>
                <VisionFieldToggle value={visionField} onChange={onChangeVisionField} fill />
              </div>
            )}

            <div className="mobile-sheet-section" role="radiogroup" aria-label="Disability simulation lens" onKeyDown={onRovingKeyDown}>
              {SHEET_CATEGORIES.map((cat) => {
                const items = personas.filter((p) => p.category === cat.key);
                if (!items.length) return null;
                return (
                  <div key={cat.key} className="mobile-lens-group">
                    <span className="mobile-sheet-label">{cat.label}</span>
                    <div className="mobile-lens-grid">
                      {items.map((p) => (
                        <button
                          key={p.id}
                          type="button"
                          role="radio"
                          className="persona-pill mobile-lens-card"
                          aria-checked={persona === p.id}
                          tabIndex={persona === p.id ? 0 : -1}
                          onClick={() => onChangePersona(p.id)}
                        >
                          <DisabilityIcon id={p.id} />
                          <span>{p.short_label}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>

            {onToggleControl && (
              <button
                type="button"
                className="icon-btn mobile-sheet-action"
                aria-pressed={takeControl}
                onClick={() => onToggleControl(!takeControl)}
              >
                <Hand size={15} aria-hidden="true" />
                <span>{takeControl ? "Direct Page Control: ON" : "Direct Page Control: OFF"}</span>
              </button>
            )}

            <button
              type="button"
              className="primary-cta"
              style={{ justifyContent: "center" }}
              onClick={() => lensDialogRef.current?.close()}
            >
              Done
            </button>
          </div>
        </dialog>
      </section>
    );
  }

  return (
    <section className="launch-strip" aria-label="Audit and Empathy Lab configuration">
      {/* Row 1: Unified single-line Command Bar on desktop/laptop */}
      <div className="command-bar">
        {/* The audit uses one site and one lens from start to end */}
        <fieldset className="run-lock" role="presentation" disabled={isRunning}>
        <div className="preset-scroller" role="group" aria-label="Instant demo websites">
          {presets.map((preset) => (
            <button
              key={preset.id}
              type="button"
              className="preset-chip"
              aria-pressed={selectedPresetId === preset.id}
              aria-label={preset.title}
              title={preset.title}
              onClick={() => onSelectPreset(preset)}
            >
              {SHORT_PRESET_LABELS[preset.id] || preset.title}
            </button>
          ))}
        </div>

        <div className="command-inputs">
          <form
            className="url-input-wrap"
            onSubmit={(e) => {
              e.preventDefault();
              if (canOpen) onPreview();
            }}
          >
            <label htmlFor={urlId} className="visually-hidden">
              Target website URL
            </label>
            <input
              id={urlId}
              type="text"
              className="studio-input url-input"
              value={targetUrl}
              onChange={(e) => onChangeUrl(e.target.value)}
              placeholder="Your page, for example example.com"
              autoComplete="url"
            />
            <button type="submit" className="url-open-btn" disabled={!canOpen} title="Open this page">
              Open
            </button>
          </form>

          <label htmlFor={goalId} className="visually-hidden">
            User journey goal
          </label>
          <input
            id={goalId}
            type="text"
            className="studio-input goal-input"
            value={goal}
            onChange={(e) => onChangeGoal(e.target.value)}
            placeholder="Describe what the user should accomplish…"
          />
          {goalSuggestion && onApplyGoalSuggestion && (
            <button
              type="button"
              className="preset-chip"
              title={`Use suggested goal: ${goalSuggestion}`}
              onClick={() => onApplyGoalSuggestion(goalSuggestion)}
              style={{ flexShrink: 0 }}
            >
              Use Auto-Goal
            </button>
          )}
        </div>

        {onChangeDevice && (
          <div className="segmented-toggle device-toggle" role="group" aria-label="Target device viewport">
            <button
              type="button"
              aria-pressed={device === "desktop"}
              aria-label="Desktop 1280×800"
              title="Desktop 1280×800"
              onClick={() => onChangeDevice("desktop")}
            >
              <Monitor size={13} aria-hidden="true" />
            </button>
            <button
              type="button"
              aria-pressed={device === "mobile"}
              aria-label="Mobile 390×844 Touch"
              title="Mobile 390×844 Touch"
              onClick={() => onChangeDevice("mobile")}
            >
              <Smartphone size={13} aria-hidden="true" />
            </button>
          </div>
        )}

        {onOpenAuth && (
          <button
            type="button"
            className={`icon-btn auth-trigger-btn ${authConfigured ? "auth-btn-active" : ""}`}
            aria-haspopup="dialog"
            title={authConfigured ? `Auth active: ${authSummary}` : "Configure session-only headers, cookies, storage, or {{SECRET}} values"}
            onClick={onOpenAuth}
          >
            <KeyRound size={14} aria-hidden="true" />
            <span>{authConfigured ? "Auth ON" : "Auth"}</span>
          </button>
        )}

        </fieldset>

        {isRunning ? (
          <button type="button" className="primary-cta danger" onClick={onStop}>
            <Square size={14} aria-hidden="true" />
            <span>Stop Audit</span>
          </button>
        ) : (
          <button
            type="button"
            className="primary-cta"
            disabled={!connected || !targetUrl.trim() || (pageIsOpen && !goal.trim())}
            onClick={pageIsOpen ? onStart : onPreview}
          >
            <Play size={14} aria-hidden="true" />
            <span>{pageIsOpen ? "Run AI Audit & Heal" : "Open this page first"}</span>
          </button>
        )}
      </div>

      {/* Row 2: Single-line Empathy Lens Ribbon + Intensity Slider */}
      <fieldset className="run-lock" role="presentation" disabled={isRunning}>
        <EmpathyPicker
          personas={personas}
          selected={persona}
          severity={severity}
          onSelect={onChangePersona}
          onChangeSeverity={onChangeSeverity}
        />
      </fieldset>
    </section>
  );
}
