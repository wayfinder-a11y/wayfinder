import type { PersonaId, StudioMode } from "../../types";
import { PERSONA_SHORT } from "./personaNames";

interface BezelBarProps {
  studioMode: StudioMode;
  finished: boolean;
  recorded: boolean;
  persona: PersonaId;
  severity: number;
  perspective: "user" | "split" | "dev";
  applyLens: boolean;
  takeControl: boolean;
  /** Page size when the page is a mobile page, or null. */
  mobileSize: string | null;
  announcement?: string;
  flashCount: number;
  /** Name of the timeline frame on the screen, or null for the live page. */
  scrubLabel: string | null;
  onExitScrub?: () => void;
}

/** The bar above the page image. It is outside the page, so it covers nothing of the page. */
export function BezelBar({
  studioMode,
  finished,
  recorded,
  persona,
  severity,
  perspective,
  applyLens,
  takeControl,
  mobileSize,
  announcement,
  flashCount,
  scrubLabel,
  onExitScrub,
}: BezelBarProps) {
  const severityPct = Math.round(severity * 100);

  return (
    <div className="bezel-bar">
      <div className="bezel-left">
        {!finished && !recorded && <span className="live-rec-dot" aria-hidden="true" />}
        <span className="mono bezel-status">
          {scrubLabel !== null ? "TIMELINE FRAME" : mobileSize ? `MOBILE ${mobileSize}` : studioMode === "feel" ? "LIVE PAGE" : recorded ? "RECORDED AUDIT" : finished ? "RESULT" : "LIVE AUDIT"}
        </span>
        <span className="bezel-sep" aria-hidden="true">·</span>
        <span className="bezel-lens">
          {scrubLabel !== null ? scrubLabel : `${PERSONA_SHORT[persona]} (${severityPct}%)`}
        </span>
      </div>

      {scrubLabel !== null && onExitScrub ? (
        <button type="button" className="scrub-back-btn" onClick={onExitScrub}>
          Back to Live
        </button>
      ) : announcement && (persona === "screen_reader" || persona === "switch_access" || persona === "voice_control") ? (
        <div className="bezel-sr" aria-hidden="true" title={announcement}>
          <span className="bezel-sr-tag">{persona === "switch_access" ? "SCAN" : persona === "voice_control" ? "VOICE" : "SR"}</span>
          <span>{announcement}</span>
        </div>
      ) : persona === "deaf_hard_of_hearing" && applyLens ? (
        <div className="bezel-sr" aria-hidden="true">
          <span className="bezel-sr-tag">MUTED</span>
          <span>Zero audio — checking captions, transcripts &amp; visual alerts</span>
        </div>
      ) : persona === "photosensitive_epilepsy" && applyLens ? (
        <div className="bezel-sr" aria-hidden="true">
          <span className="bezel-sr-tag">FLASH</span>
          <span>{flashCount ? `${flashCount} dangerous area${flashCount > 1 ? "s" : ""} covered` : "No dangerous flashes found"}</span>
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
  );
}
