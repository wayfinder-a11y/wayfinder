import type { PersonaId, StudioMode } from "../../types";
import { PERSONA_SHORT } from "./personaNames";

interface BezelBarProps {
  studioMode: StudioMode;
  finished: boolean;
  /** After an audit: the version of the live page on the screen. */
  version: string | null;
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
  version,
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
    <div className={`bezel-bar ${mobileSize ? "phone" : ""}`} title={mobileSize ? `Size of the page: ${mobileSize}` : undefined}>
      <div className="bezel-left">
        {!finished && !recorded && <span className="live-rec-dot" aria-hidden="true" />}
        <span className="mono bezel-status">
          {scrubLabel !== null ? "TIMELINE FRAME" : version ? version : mobileSize ? "PHONE PAGE" : studioMode === "feel" ? "LIVE PAGE" : recorded ? "RECORDED AUDIT" : finished ? "RESULT" : "LIVE AUDIT"}
        </span>
        <span className="bezel-sep" aria-hidden="true">·</span>
        <span className="bezel-lens">
          {scrubLabel !== null ? scrubLabel : `${PERSONA_SHORT[persona]} (${severityPct}%)`}
        </span>
      </div>

      {scrubLabel !== null && onExitScrub ? (
        <button type="button" className="scrub-back-btn" onClick={onExitScrub}>
          Back to the live page
        </button>
      ) : announcement && (persona === "screen_reader" || persona === "switch_access" || persona === "voice_control") ? (
        <div className="bezel-sr" aria-hidden="true" title={announcement}>
          <span className="bezel-sr-tag">{persona === "switch_access" ? "SCAN" : persona === "voice_control" ? "VOICE" : "SR"}</span>
          <span>{announcement}</span>
        </div>
      ) : persona === "deaf_hard_of_hearing" && applyLens ? (
        <div className="bezel-sr" aria-hidden="true">
          <span className="bezel-sr-tag">MUTED</span>
          <span>No sound. Look for captions and visible alerts.</span>
        </div>
      ) : persona === "photosensitive_epilepsy" && applyLens ? (
        <div className="bezel-sr" aria-hidden="true">
          <span className="bezel-sr-tag">FLASH</span>
          <span>{flashCount ? `${flashCount} dangerous area${flashCount > 1 ? "s" : ""} covered` : "No dangerous flashes found"}</span>
        </div>
      ) : persona === "vestibular_motion" && applyLens ? (
        <div className="bezel-sr" aria-hidden="true">
          <span className="bezel-sr-tag">MOTION</span>
          <span>The setting for less motion is on. Look for what still moves.</span>
        </div>
      ) : persona === "magnifier_reflow" && applyLens ? (
        <div className="bezel-sr" aria-hidden="true">
          <span className="bezel-sr-tag">200%</span>
          <span>Move your pointer to see the rest of the page.</span>
        </div>
      ) : (
        <div className="bezel-hint">
          {perspective === "split"
            ? "Drag the line to compare"
            : takeControl
              ? "Click the page, or press Tab"
              : "View only"}
        </div>
      )}
    </div>
  );
}
