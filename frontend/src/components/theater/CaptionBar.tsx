import { useEffect, useState } from "react";
import { RotateCcw, Wrench } from "lucide-react";
import type { CaptionState, PersonaId, PhaseId, ProgressUpdate, StudioMode } from "../../types";
import { GEMINI_LIMITS, PERSONA_SHORT } from "./personaNames";

interface CaptionBarProps {
  studioMode: StudioMode;
  phase: PhaseId;
  phaseMessage: string;
  persona: PersonaId;
  caption: CaptionState | null;
  previewSlipMessage: string | null;
  progress?: ProgressUpdate | null;
  geminiWorks: boolean;
  /** What the lens says about the part of the page with the focus. */
  announcement?: string;
  note?: string;
  isSpeaking: boolean;
  onReplayAudio: (stepId: string) => void;
}

const TYPICAL_RUN_S = 80; // the median of 39 measured audits is 79 s
const STEP_OF_PHASE: Partial<Record<PhaseId, number>> = { experience: 1, heal: 2, verify: 3 };

/** Seconds since the start of the audit. The server sends the time only with its messages. */
function useRunSeconds(progress: ProgressUpdate | null | undefined, running: boolean) {
  const [seconds, setSeconds] = useState(0);
  const elapsed = progress?.elapsed_ms ?? 0;
  useEffect(() => {
    const start = performance.now() - elapsed;
    const show = () => setSeconds(Math.round((performance.now() - start) / 1000));
    show();
    if (!running) return;
    const timer = window.setInterval(show, 1000);
    return () => window.clearInterval(timer);
  }, [elapsed, running]);
  return seconds;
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
  geminiWorks,
  announcement,
  note,
  isSpeaking,
  onReplayAudio,
}: CaptionBarProps) {
  // The last "before" words do not describe the repaired page.
  const stepCaption = phase === "verify" && caption?.phase === "before" ? null : caption;
  const step = STEP_OF_PHASE[phase];
  const seconds = useRunSeconds(progress, step !== undefined);
  const says = studioMode === "feel" ? announcement : undefined;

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
              ? "GEMINI · REPAIR"
              : stepCaption
                ? `${stepCaption.phase.toUpperCase()} · ${stepCaption.actionSummary}`
                : studioMode === "feel"
                  ? says ? `${PERSONA_SHORT[persona].toUpperCase()} SAYS` : `YOUR TURN · ${PERSONA_SHORT[persona].toUpperCase()}`
                  : phase === "verify" ? "AFTER" : phase === "experience" ? "THE LIMITS" : phase.toUpperCase()}
          </span>
          {studioMode === "audit" && progress && (
            <span className="progress-meta">
              {step !== undefined ? (
                <>
                  {geminiWorks && phase !== "heal" && <span className="gemini-works">Gemini looks at the page… </span>}
                  Step {step} of 3 · {seconds} s{seconds <= TYPICAL_RUN_S ? ` of about ${TYPICAL_RUN_S} s` : ""}
                </>
              ) : (
                `${seconds} s`
              )}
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
          ) : studioMode === "audit" && phase === "experience" ? (
            GEMINI_LIMITS[persona]
          ) : (
            says || phaseMessage
          )}
        </p>
        {says && note && <p className="caption-slip">⚠ {note}</p>}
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
