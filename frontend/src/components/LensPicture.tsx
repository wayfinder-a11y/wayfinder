import { useId } from "react";
import { MousePointer2, VolumeX, Zap } from "lucide-react";
import type { PersonaId } from "../types";
import { colorVisionFilter } from "../utils/colorVision";

const PAGE = "/brand/civic-before.webp";

/** A small still picture of one demo page through a lens. It repeats the text of the card, so a screen reader skips it. */
export function LensPicture({ lens }: { lens: PersonaId }) {
  const filterId = `card-${useId().replace(/[^a-z0-9]/gi, "")}`;
  const page = (className = "", style?: React.CSSProperties) => (
    <img src={PAGE} width={1100} height={950} alt="" loading="lazy" decoding="async" className={className} style={style} />
  );
  return (
    <div className={`lens-picture lens-picture-${lens}`} aria-hidden="true">
      {lens === "screen_reader" ? (
        <p>
          <span>
            January 2027, heading
            <br />
          </span>
          <strong>12, button</strong>
        </p>
      ) : lens === "color_blind" ? (
        <>
          <svg width="0" height="0">
            <filter id={filterId} colorInterpolationFilters="linearRGB">
              <feColorMatrix type="matrix" values={colorVisionFilter("deuteranopia", 1)} />
            </filter>
          </svg>
          {page()}
          {page("lens-picture-half", { filter: `url(#${filterId})` })}
          <span className="lens-picture-line" />
        </>
      ) : (
        <>
          {page()}
          {lens === "cognitive_dyslexia" && page("lens-picture-ghost")}
          {lens === "switch_access" && <span className="lens-picture-ring" />}
          {lens === "voice_control" && <p>“Click 12”</p>}
          {lens === "motor_tremor" &&
            [0, 1, 2].map((n) => <MousePointer2 key={n} size={24} className={`lens-picture-pointer pointer-${n}`} />)}
          {lens === "deaf_hard_of_hearing" && <VolumeX size={40} className="lens-picture-sign" />}
          {lens === "photosensitive_epilepsy" && (
            <p>
              <Zap size={14} /> Flash covered
            </p>
          )}
          {lens === "vestibular_motion" && <span className="lens-picture-pause" />}
        </>
      )}
    </div>
  );
}
