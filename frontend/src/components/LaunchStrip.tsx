import { useEffect, useId, useState } from "react";
import { ChevronDown, ChevronUp, Play, RefreshCw, Square } from "lucide-react";
import type { DemoPreset, PersonaId, PersonaOption } from "../types";
import { EmpathyPicker } from "./EmpathyPicker";

interface LaunchStripProps {
  presets: DemoPreset[];
  personas: PersonaOption[];
  selectedPresetId: string | null;
  targetUrl: string;
  goal: string;
  persona: PersonaId;
  severity: number;
  isRunning: boolean;
  connected: boolean;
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
};

export function LaunchStrip({
  presets,
  personas,
  selectedPresetId,
  targetUrl,
  goal,
  persona,
  severity,
  isRunning,
  connected,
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
  const urlId = useId();
  const goalId = useId();
  const [isMobile, setIsMobile] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth < 768 : false,
  );
  const [inputsOpen, setInputsOpen] = useState(() =>
    typeof window !== "undefined" ? window.innerWidth >= 768 : true,
  );

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 767px)");
    const sync = () => {
      const mobile = mq.matches;
      setIsMobile(mobile);
      setInputsOpen(!mobile);
    };
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  return (
    <section className="launch-strip" aria-label="Audit and Empathy Lab configuration">
      {/* Row 1: Unified single-line Command Bar on desktop/laptop; preset scroller + toggle + Run on mobile */}
      <div className="command-bar">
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

        {!isMobile && (
          <div className="command-inputs">
            <div className="url-input-wrap">
              <label htmlFor={urlId} className="visually-hidden">
                Target website URL
              </label>
              <input
                id={urlId}
                type="text"
                className="studio-input url-input"
                value={targetUrl}
                onChange={(e) => onChangeUrl(e.target.value)}
                placeholder="https://example.com or /demo/checkout"
                autoComplete="url"
              />
              <button
                type="button"
                className="url-refresh-btn"
                disabled={!connected || !targetUrl.trim() || isRunning}
                onClick={onPreview}
                aria-label="Reload live preview"
                title="Reload live preview (zero AI wait)"
              >
                <RefreshCw size={14} aria-hidden="true" />
              </button>
            </div>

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
        )}

        {isMobile && (
          <button
            type="button"
            className="mobile-config-btn"
            aria-expanded={inputsOpen}
            aria-label={inputsOpen ? "Hide URL and goal inputs" : "Edit URL and goal"}
            onClick={() => setInputsOpen((o) => !o)}
          >
            {inputsOpen ? <ChevronUp size={14} aria-hidden="true" /> : <ChevronDown size={14} aria-hidden="true" />}
            <span>URL &amp; Goal</span>
          </button>
        )}

        {isRunning ? (
          <button type="button" className="primary-cta danger" onClick={onStop}>
            <Square size={14} aria-hidden="true" />
            <span>{isMobile ? "Stop" : "Stop Audit"}</span>
          </button>
        ) : (
          <button
            type="button"
            className="primary-cta"
            disabled={!connected || !targetUrl.trim() || !goal.trim()}
            onClick={onStart}
          >
            <Play size={14} aria-hidden="true" />
            <span>{isMobile ? "Run AI" : "Run AI Audit & Heal"}</span>
          </button>
        )}
      </div>

      {/* Expandable URL/Goal drawer on mobile only */}
      {isMobile && inputsOpen && (
        <div className="mobile-inputs-drawer">
          <div className="url-input-wrap" style={{ width: "100%" }}>
            <label htmlFor={urlId} className="visually-hidden">
              Target website URL
            </label>
            <input
              id={urlId}
              type="text"
              className="studio-input url-input"
              value={targetUrl}
              onChange={(e) => onChangeUrl(e.target.value)}
              placeholder="https://example.com or /demo/checkout"
              autoComplete="url"
            />
            <button
              type="button"
              className="url-refresh-btn"
              disabled={!connected || !targetUrl.trim() || isRunning}
              onClick={onPreview}
              aria-label="Reload live preview"
            >
              <RefreshCw size={14} aria-hidden="true" />
            </button>
          </div>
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
        </div>
      )}

      {/* Row 2: Single-line Empathy Lens Ribbon + Intensity Slider */}
      <EmpathyPicker
        personas={personas}
        selected={persona}
        severity={severity}
        onSelect={onChangePersona}
        onChangeSeverity={onChangeSeverity}
      />
    </section>
  );
}
