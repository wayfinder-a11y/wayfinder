import { RotateCcw, Wrench } from "lucide-react";
import type { CaptionState, PersonaId, PhaseId, ProgressUpdate, StudioMode } from "../../types";
import { PERSONA_SHORT } from "./personaNames";

interface CaptionBarProps {
  studioMode: StudioMode;
  phase: PhaseId;
  phaseMessage: string;
  persona: PersonaId;
  caption: CaptionState | null;
  previewSlipMessage: string | null;
  progress?: ProgressUpdate | null;
  isSpeaking: boolean;
  onReplayAudio: (stepId: string) => void;
}

/** The words of the persona, the progress of the audit, and the replay button. */
export function CaptionBar({
  studioMode,
  phase,
  phaseMessage,
  persona,
  caption,
  previewSlipMessage,
  progress,
  isSpeaking,
  onReplayAudio,
}: CaptionBarProps) {
  // The last "before" words do not describe the repaired page.
  const stepCaption = phase === "verify" && caption?.phase === "before" ? null : caption;

  return (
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
  );
}
