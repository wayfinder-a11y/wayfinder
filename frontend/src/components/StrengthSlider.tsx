import { useId } from "react";

/** How strong the limits of the lens are. */
export function StrengthSlider({ value, onChange }: { value: number; onChange: (value: number) => void }) {
  const id = useId();
  const word = value < 0.45 ? "Mild" : value < 0.8 ? "Moderate" : "Severe";
  const percent = Math.round(value * 100);
  return (
    <div className="severity-control">
      <label htmlFor={id} className="severity-label">
        Strength: <strong>{word} ({percent}%)</strong>
      </label>
      <input
        id={id}
        type="range"
        min={0.2}
        max={1.0}
        step={0.05}
        value={value}
        aria-valuetext={`${word}, ${percent}%`}
        onChange={(e) => onChange(Number(e.target.value))}
        className="severity-slider"
      />
    </div>
  );
}
