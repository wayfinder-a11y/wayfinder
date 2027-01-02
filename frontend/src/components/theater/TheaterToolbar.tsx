import type { Ref } from "react";
import { CheckCircle2, Columns2, Eye, Hand, Monitor, Ruler, SplitSquareHorizontal } from "lucide-react";
import type { ColorVisionMode, PersonaId, PhaseId, StudioMode, VisionField } from "../../types";
import { VisionFieldToggle } from "../VisionFieldToggle";

interface TheaterToolbarProps {
  studioMode: StudioMode;
  phase: PhaseId;
  persona: PersonaId;
  perspective: "user" | "split" | "dev";
  onChangePerspective: (perspective: "user" | "split" | "dev") => void;
  colorMode: ColorVisionMode;
  onChangeColorMode?: (mode: ColorVisionMode) => void;
  visionField: VisionField;
  onChangeVisionField?: (field: VisionField) => void;
  focusRulerOn: boolean;
  onToggleFocusRuler: () => void;
  hasWipe: boolean;
  wipeOpen: boolean;
  onToggleWipe: () => void;
  hasFrame: boolean;
  takeControl: boolean;
  controlButtonRef: Ref<HTMLButtonElement>;
  onToggleControl: () => void;
}

const PHASE_ORDER: { id: PhaseId; num: string; label: string }[] = [
  { id: "experience", num: "1", label: "Experience" },
  { id: "heal", num: "2", label: "Repair" },
  { id: "verify", num: "3", label: "Verify Fix" },
];

function phaseRank(p: PhaseId): number {
  if (p === "experience") return 1;
  if (p === "heal") return 2;
  if (p === "verify") return 3;
  if (p === "complete") return 4;
  return 0;
}

/** The progress of the audit, and the buttons for the view of the page. */
export function TheaterToolbar({
  studioMode,
  phase,
  persona,
  perspective,
  onChangePerspective,
  colorMode,
  onChangeColorMode,
  visionField,
  onChangeVisionField,
  focusRulerOn,
  onToggleFocusRuler,
  hasWipe,
  wipeOpen,
  onToggleWipe,
  hasFrame,
  takeControl,
  controlButtonRef,
  onToggleControl,
}: TheaterToolbarProps) {
  const currentRank = phaseRank(phase);

  return (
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
            onClick={() => onChangePerspective("user")}
          >
            <Eye size={13} aria-hidden="true" />
            <span>User&apos;s Eyes</span>
          </button>
          <button
            type="button"
            aria-pressed={perspective === "split"}
            onClick={() => onChangePerspective("split")}
          >
            <SplitSquareHorizontal size={13} aria-hidden="true" />
            <span>Split Peek</span>
          </button>
          <button
            type="button"
            aria-pressed={perspective === "dev"}
            onClick={() => onChangePerspective("dev")}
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
            onClick={onToggleFocusRuler}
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
            onClick={onToggleWipe}
          >
            <Columns2 size={13} aria-hidden="true" />
            <span>{wipeOpen ? "Back to Live" : "Compare Before / After"}</span>
          </button>
        )}

        {hasFrame && (phase === "complete" || studioMode === "feel") && (
          <button
            ref={controlButtonRef}
            type="button"
            className="icon-btn compact-btn mobile-hide"
            aria-pressed={takeControl}
            onClick={onToggleControl}
          >
            <Hand size={13} aria-hidden="true" />
            <span>{takeControl ? "Control: ON" : "Take Control"}</span>
          </button>
        )}
      </div>
    </div>
  );
}
