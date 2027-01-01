import { useId, useState } from "react";
import { colorVisionFilter } from "../utils/colorVision";

const LENSES = [
  {
    id: "color",
    label: "Color blind",
    before: "Open and full dates look almost the same.",
    after: "Each date now has a check mark or a cross, so color is not needed.",
  },
  {
    id: "blur",
    label: "Low vision",
    before: "The dates are too small and the hint is too pale to read.",
    after: "The dates are large and the hint has enough contrast.",
  },
  {
    id: "tunnel",
    label: "Tunnel vision",
    before: "Only a small part of the page is visible at one time.",
    after: "Large dates with clear marks are easier to find in a small field of view.",
  },
] as const;

/** Real screenshots of the Metro Civic demo: the original page, and the page with a patch from a live Gemini run. */
export function HeroLens() {
  const [lens, setLens] = useState<(typeof LENSES)[number]>(LENSES[0]);
  const [repaired, setRepaired] = useState(false);
  const [split, setSplit] = useState(22);
  const id = useId();
  const filterId = `hero-${id.replace(/[^a-z0-9]/gi, "")}`;
  const src = repaired ? "/brand/civic-healed.webp" : "/brand/civic-before.webp";
  const filter = lens.id === "color" ? `url(#${filterId})` : lens.id === "blur" ? "blur(2.2px) contrast(0.62) brightness(1.08)" : undefined;

  return (
    <figure className="hero-lens">
      <svg width="0" height="0" aria-hidden="true" className="hero-lens-defs">
        <filter id={filterId} colorInterpolationFilters="linearRGB">
          <feColorMatrix type="matrix" values={colorVisionFilter("deuteranopia", 1)} />
        </filter>
      </svg>

      <div className="hero-lens-bar">
        <div className="hero-lens-group" role="group" aria-label="Lens">
          {LENSES.map((item) => (
            <button key={item.id} type="button" aria-pressed={item.id === lens.id} onClick={() => setLens(item)}>
              {item.label}
            </button>
          ))}
        </div>
        <div className="hero-lens-group" role="group" aria-label="Page version">
          <button type="button" aria-pressed={!repaired} onClick={() => setRepaired(false)}>
            Original
          </button>
          <button type="button" aria-pressed={repaired} onClick={() => setRepaired(true)}>
            Repaired
          </button>
        </div>
      </div>

      <div className="hero-lens-stage">
        <img
          src={src}
          width={1100}
          height={950}
          fetchPriority="high"
          alt={
            repaired
              ? "Permit booking page after the repair: large date buttons, a check mark on each open date, and a cross on each full date"
              : "Permit booking page before the repair: tiny date buttons where only green or red shows which dates are open"
          }
        />
        <div className="hero-lens-view" style={{ clipPath: `inset(0 0 0 ${split}%)` }} aria-hidden="true">
          <img src={src} width={1100} height={950} alt="" style={{ filter }} />
          {lens.id === "tunnel" && <div className="hero-lens-tunnel" />}
        </div>
        <input
          type="range"
          min={0}
          max={100}
          value={split}
          aria-label={`Divider between typical vision and ${lens.label.toLowerCase()}`}
          aria-valuetext={`${100 - split}% of the page through the ${lens.label.toLowerCase()} lens`}
          onChange={(e) => setSplit(Number(e.target.value))}
        />
        <div className="hero-lens-divider" style={{ left: `${split}%` }} aria-hidden="true" />
      </div>

      <div className="hero-lens-sides" aria-hidden="true">
        <span>← Typical vision</span>
        <span>{lens.label} →</span>
      </div>
      <figcaption aria-live="polite">{repaired ? lens.after : lens.before}</figcaption>
      <link rel="prefetch" as="image" href="/brand/civic-healed.webp" />
    </figure>
  );
}
