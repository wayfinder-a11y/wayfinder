import { Fragment, useId } from "react";
import {
  Brain,
  CircleDot,
  Eye,
  Hand,
  Keyboard,
  Mic,
  Zap,
  Palette,
  SlidersHorizontal,
  ToggleRight,
  VolumeX,
  Wind,
  ZoomIn,
} from "lucide-react";
import type { PersonaCategory, PersonaId, PersonaOption } from "../types";
import { onRovingKeyDown } from "../utils/rovingKeys";

interface EmpathyPickerProps {
  personas: PersonaOption[];
  selected: PersonaId;
  severity: number;
  onSelect: (id: PersonaId) => void;
  onChangeSeverity: (val: number) => void;
}

export function DisabilityIcon({ id }: { id: PersonaId }) {
  switch (id) {
    case "screen_reader":
      return <Keyboard size={13} aria-hidden="true" />;
    case "low_vision":
      return <Eye size={13} aria-hidden="true" />;
    case "color_blind":
      return <Palette size={13} aria-hidden="true" />;
    case "tunnel_vision":
      return <CircleDot size={13} aria-hidden="true" />;
    case "magnifier_reflow":
      return <ZoomIn size={13} aria-hidden="true" />;
    case "deaf_hard_of_hearing":
      return <VolumeX size={13} aria-hidden="true" />;
    case "motor_tremor":
      return <Hand size={13} aria-hidden="true" />;
    case "switch_access":
      return <ToggleRight size={13} aria-hidden="true" />;
    case "voice_control":
      return <Mic size={13} aria-hidden="true" />;
    case "cognitive_dyslexia":
      return <Brain size={13} aria-hidden="true" />;
    case "photosensitive_epilepsy":
      return <Zap size={13} aria-hidden="true" />;
    case "vestibular_motion":
      return <Wind size={13} aria-hidden="true" />;
  }
}

const CATEGORY_ORDER: { key: PersonaCategory; label: string }[] = [
  { key: "vision", label: "Vision" },
  { key: "hearing", label: "Hearing" },
  { key: "motor", label: "Motor" },
  { key: "cognitive", label: "Cog" },
];

export function EmpathyPicker({
  personas,
  selected,
  severity,
  onSelect,
  onChangeSeverity,
}: EmpathyPickerProps) {
  const sliderId = useId();
  const severityLabel = severity < 0.45 ? "Mild" : severity < 0.8 ? "Moderate" : "Severe";

  return (
    <div className="empathy-picker-row">
      <div className="empathy-ribbon" role="radiogroup" aria-label="Disability simulation lens" onKeyDown={onRovingKeyDown}>
        {CATEGORY_ORDER.map((cat, idx) => {
          const items = personas.filter((p) => p.category === cat.key);
          if (!items.length) return null;
          return (
            <Fragment key={cat.key}>
              {idx > 0 && <span className="empathy-divider" aria-hidden="true" />}
              <span className="empathy-cat-label">{cat.label}</span>
              {items.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  role="radio"
                  className="persona-pill"
                  aria-checked={selected === p.id}
                  tabIndex={selected === p.id ? 0 : -1}
                  onClick={() => onSelect(p.id)}
                  title={p.description}
                >
                  <DisabilityIcon id={p.id} />
                  <span>{p.short_label}</span>
                </button>
              ))}
            </Fragment>
          );
        })}
      </div>

      <div className="severity-control">
        <SlidersHorizontal size={13} aria-hidden="true" />
        <label htmlFor={sliderId} className="severity-label">
          <span className="severity-prefix">Intensity: </span>
          <strong className="mono">{severityLabel}</strong>
        </label>
        <input
          id={sliderId}
          type="range"
          min={0.2}
          max={1.0}
          step={0.05}
          value={severity}
          aria-valuetext={`${severityLabel}, ${Math.round(severity * 100)}%`}
          onChange={(e) => onChangeSeverity(Number(e.target.value))}
          className="severity-slider"
        />
      </div>
    </div>
  );
}
