import { useEffect, useRef, useState } from "react";
import { GitPullRequest, Hand, Square, Volume2, X } from "lucide-react";
import type { PassResult, PersonaId, PhaseId, RunSummary } from "../../types";
import { hasDeviceVoice } from "../../utils/deviceVoice";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const LIST_LENSES: PersonaId[] = ["screen_reader", "switch_access", "voice_control"];

interface StageBandProps {
  phase: PhaseId;
  persona: PersonaId;
  before: PassResult | null;
  /** How many barriers the patch repairs, or null before the patch. */
  repaired: number | null;
  secondTryStarted: boolean;
}

/** The two moments of an audit that nobody may miss: the user is blocked, and the page is repaired. */
export function StageBand({ phase, persona, before, repaired, secondTryStarted }: StageBandProps) {
  if (!before || secondTryStarted || (phase !== "heal" && phase !== "verify")) return null;
  if (repaired !== null) {
    return (
      <div className="stage-band good">
        <strong>{plural(repaired, "barrier")} repaired</strong>
        <span>Now the same user tries again, with the same limits.</span>
      </div>
    );
  }
  if (before.status !== "blocked") {
    return (
      <div className="stage-band info">
        <strong>Completed after {plural(before.steps, "step")}</strong>
        <span>The page still has barriers, so Gemini repairs them.</span>
      </div>
    );
  }
  return (
    <div className="stage-band bad">
      <strong>{persona === "photosensitive_epilepsy" ? "Stopped before the task" : `Blocked after ${plural(before.steps, "step")}`}</strong>
      {before.reason && <span>{before.reason}</span>}
    </div>
  );
}

interface StageResultProps {
  persona: PersonaId;
  summary: RunSummary;
  onClose: () => void;
  onTryPage?: () => void;
  onOpenSource: () => void;
}

/** The result of the audit, on the page itself. */
export function StageResult({ persona, summary, onClose, onTryPage, onOpenSource }: StageResultProps) {
  const word = (status: string) => (status === "completed" ? "Completed" : "Blocked");
  const good = summary.after_status === "completed";
  const lists = LIST_LENSES.includes(persona) && Boolean(summary.before_stops?.length || summary.after_stops?.length);
  const same = summary.before_status === summary.after_status;
  return (
    <section className={`stage-result ${good ? "good" : "open"} ${lists ? "with-lists" : ""}`} aria-label="Result of the audit">
      <button type="button" className="stage-result-close" aria-label="Close the result" onClick={onClose}>
        <X size={16} aria-hidden="true" />
      </button>
      <h2>{same ? `${word(summary.after_status)} before and after the repair` : `${word(summary.before_status)} → ${word(summary.after_status)}`}</h2>
      <p>
        Same page, same user, same task.
        {typeof summary.before_issues_count === "number" &&
          ` ${plural(summary.before_issues_count, "finding")} before the repair, ${summary.after_issues_count ?? 0} after it.`}
        {typeof summary.before_axe_count === "number" &&
          typeof summary.after_axe_count === "number" &&
          ` axe-core, a separate checker: ${summary.before_axe_count} before, ${summary.after_axe_count} after.`}
      </p>
      {lists && (
        <div className="stop-lists">
          <StopList title="Before: the names on the way of the Tab key" stops={summary.before_stops ?? []} />
          <StopList title="After the repair" stops={summary.after_stops ?? []} />
        </div>
      )}
      <div className="stage-result-actions">
        {onTryPage && (
          <button type="button" className="stage-result-main" onClick={onTryPage}>
            <Hand size={14} aria-hidden="true" />
            <span>Try the repaired page</span>
          </button>
        )}
        <button type="button" onClick={onOpenSource}>
          <GitPullRequest size={14} aria-hidden="true" />
          <span>See the source change</span>
        </button>
      </div>
    </section>
  );
}

function StopList({ title, stops }: { title: string; stops: string[] }) {
  const [speaking, setSpeaking] = useState(false);
  const mine = useRef(false);

  const stop = () => {
    if (mine.current) window.speechSynthesis.cancel();
    mine.current = false;
    setSpeaking(false);
  };
  useEffect(() => stop, []);

  const listen = () => {
    if (speaking) return stop();
    window.speechSynthesis.cancel();
    const words = new SpeechSynthesisUtterance(`${stops.join(". ")}. End of the page.`);
    words.onend = words.onerror = () => {
      mine.current = false;
      setSpeaking(false);
    };
    mine.current = true;
    setSpeaking(true);
    window.speechSynthesis.speak(words);
  };

  return (
    <div className="stop-list">
      <div className="stop-list-head">
        <h3>{title}</h3>
        {hasDeviceVoice() && stops.length > 0 && (
          <button type="button" aria-label={speaking ? "Stop the voice" : `Listen: ${title}`} onClick={listen}>
            {speaking ? <Square size={13} aria-hidden="true" /> : <Volume2 size={13} aria-hidden="true" />}
            <span>{speaking ? "Stop" : "Listen"}</span>
          </button>
        )}
      </div>
      {stops.length ? (
        <ol>
          {stops.map((s, i) => (
            <li key={i}>{s}</li>
          ))}
        </ol>
      ) : (
        <p>Nothing. The Tab key reaches no control.</p>
      )}
    </div>
  );
}
