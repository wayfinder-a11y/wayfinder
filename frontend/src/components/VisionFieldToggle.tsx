import type { VisionField } from "../types";

const FIELDS: { id: VisionField; label: string; title: string }[] = [
  { id: "tunnel", label: "Tunnel", title: "Glaucoma: you see only the center" },
  { id: "central", label: "Center loss", title: "Macular degeneration: a gray patch covers the center" },
];

interface VisionFieldToggleProps {
  value: VisionField;
  onChange: (field: VisionField) => void;
  fill?: boolean;
  className?: string;
}

/** Selects which part of the visual field is lost in the Tunnel Vision lens. */
export function VisionFieldToggle({ value, onChange, fill = false, className = "" }: VisionFieldToggleProps) {
  return (
    <div
      className={`segmented-toggle ${className}`}
      role="group"
      aria-label="Visual field loss type"
      style={fill ? { width: "100%" } : undefined}
    >
      {FIELDS.map((f) => (
        <button
          key={f.id}
          type="button"
          aria-pressed={value === f.id}
          title={f.title}
          style={fill ? { flex: 1, justifyContent: "center" } : undefined}
          onClick={() => onChange(f.id)}
        >
          <span>{f.label}</span>
        </button>
      ))}
    </div>
  );
}
