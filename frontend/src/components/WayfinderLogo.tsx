interface WayfinderLogoProps {
  size?: number;
  variant?: "color" | "mono-light" | "mono-dark";
  className?: string;
}

/**
 * Bespoke Wayfinder geometric brand mark:
 * Precision optical reticle ring with cardinal ticks + dual-tone directional
 * wayfinding needle symbolizing an open, unobstructed pathway.
 */
export function WayfinderLogo({
  size = 32,
  variant = "color",
  className,
}: WayfinderLogoProps) {
  const bg =
    variant === "color"
      ? "#0F172A"
      : variant === "mono-light"
        ? "transparent"
        : "transparent";
  const ring =
    variant === "color"
      ? "#60A5FA"
      : variant === "mono-light"
        ? "#F4F6F8"
        : "#14171C";
  const north =
    variant === "color"
      ? "#34D399"
      : variant === "mono-light"
        ? "#F4F6F8"
        : "#14171C";
  const south =
    variant === "color"
      ? "#F4F6F8"
      : variant === "mono-light"
        ? "rgba(244,246,248,0.55)"
        : "rgba(20,23,28,0.48)";
  const borderStroke = variant === "color" ? "#2563EB" : ring;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className={className}
    >
      {variant === "color" && (
        <rect
          x="1"
          y="1"
          width="34"
          height="34"
          rx="9"
          fill={bg}
          stroke={borderStroke}
          strokeWidth="1.5"
        />
      )}
      {/* Precision optical reticle ring */}
      <circle
        cx="18"
        cy="18"
        r="11"
        stroke={ring}
        strokeWidth="1.75"
        strokeDasharray="13 4.3"
        strokeLinecap="round"
      />
      {/* Cardinal optical ticks */}
      <path
        d="M18 4.5V7.5M18 28.5V31.5M4.5 18H7.5M28.5 18H31.5"
        stroke={ring}
        strokeWidth="1.6"
        strokeLinecap="round"
        opacity="0.78"
      />
      {/* Open pathway needle — Emerald North, crisp bone-white South */}
      <path d="M18 9L22.5 19.2L18 17.1L13.5 19.2L18 9Z" fill={north} />
      <path d="M18 27L14.2 19.6L18 18.2L21.8 19.6L18 27Z" fill={south} />
      {/* Center optical focal point */}
      <circle cx="18" cy="18" r="1.4" fill={variant === "color" ? "#0E1116" : variant === "mono-light" ? "#0E1116" : "#FFFFFF"} />
    </svg>
  );
}
