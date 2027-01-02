import type { ColorVisionMode, PersonaId } from "../../types";
import { colorVisionFilter } from "../../utils/colorVision";

/** The CSS filter of a lens. The url(#…) filters are in LensFilters. */
export function lensFilter(persona: PersonaId, severity: number, colorMode: ColorVisionMode): string {
  if (persona === "low_vision") {
    const blurPx = (1.1 + severity * 2.6).toFixed(2);
    const contrast = (0.82 - severity * 0.36).toFixed(2);
    const bright = (1.02 + severity * 0.1).toFixed(2);
    return `blur(${blurPx}px) contrast(${contrast}) brightness(${bright})`;
  }
  if (persona === "color_blind") {
    if (colorMode === "protanopia") return "url(#wf-protanopia)";
    if (colorMode === "tritanopia") return "url(#wf-tritanopia)";
    return "url(#wf-deuteranopia)";
  }
  if (persona === "cognitive_dyslexia") {
    return "url(#wf-cognitive-crowd)";
  }
  return "none";
}

/** Hidden SVG filters. The GPU applies them in the browser, so the server does no work. */
export function LensFilters({ severity }: { severity: number }) {
  return (
    <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true">
      <defs>
        <filter id="wf-deuteranopia" colorInterpolationFilters="linearRGB">
          <feColorMatrix type="matrix" values={colorVisionFilter("deuteranopia", severity)} />
        </filter>
        <filter id="wf-protanopia" colorInterpolationFilters="linearRGB">
          <feColorMatrix type="matrix" values={colorVisionFilter("protanopia", severity)} />
        </filter>
        <filter id="wf-tritanopia" colorInterpolationFilters="linearRGB">
          <feColorMatrix type="matrix" values={colorVisionFilter("tritanopia", severity)} />
        </filter>
        <filter id="wf-cognitive-crowd">
          <feOffset in="SourceGraphic" dx={Math.round(1 + severity * 3.5)} dy="0" result="ghost" />
          <feComponentTransfer in="ghost" result="ghostSoft">
            <feFuncA type="linear" slope={(0.18 + severity * 0.22).toFixed(2)} />
          </feComponentTransfer>
          <feMerge>
            <feMergeNode in="SourceGraphic" />
            <feMergeNode in="ghostSoft" />
          </feMerge>
        </filter>
      </defs>
    </svg>
  );
}
