import type { OverlayTelemetry, PersonaId, Point, VisionField } from "../../types";

interface StageOverlayProps {
  persona: PersonaId;
  perspective: "user" | "split" | "dev";
  severity: number;
  visionField: VisionField;
  vw: number;
  vh: number;
  hasFrame: boolean;
  /** Position of the split line in percent, or null when the whole page shows the lens. */
  splitPercent: number | null;
  /** Live telemetry. */
  overlay: OverlayTelemetry | null;
  /** Telemetry of the frame on the screen: live, or a frame of the timeline. */
  displayOverlay: OverlayTelemetry | null;
  /** Mouse position in page pixels. */
  pointer: Point | null;
  tremorOffset: { dx: number; dy: number };
  takeControl: boolean;
}

/** Draws the lens masks, the focus, the pointer, and the findings on top of the page image. */
export function StageOverlay({
  persona,
  perspective,
  severity,
  visionField,
  vw,
  vh,
  hasFrame,
  splitPercent,
  overlay,
  displayOverlay,
  pointer,
  tremorOffset,
  takeControl,
}: StageOverlayProps) {
  const applyLens = perspective !== "dev" && hasFrame;
  const lensLeft = splitPercent === null ? 0 : (vw * splitPercent) / 100;
  const lensWidth = splitPercent === null ? vw : vw * (1 - splitPercent / 100);
  const showBlindfold = applyLens && (persona === "screen_reader" || persona === "switch_access");
  const showTunnel = applyLens && persona === "tunnel_vision" && visionField === "tunnel";
  const showCenterLoss = applyLens && persona === "tunnel_vision" && visionField === "central";
  const showMotorOverlay = persona === "motor_tremor" && hasFrame;
  const flashAreas = displayOverlay?.flash_areas ?? [];

  // Radial glaucoma mask radius in SVG browser coordinates (310px mild -> 145px severe)
  const tunnelRadius = Math.round(310 - severity * 165);
  const centerLossRadius = Math.round((75 + severity * 115) * 1.18); // the soft edge of degrade_for_central_loss
  const tunnelCx = pointer ? pointer.x : overlay?.cursor_pos?.x ?? vw / 2;
  const tunnelCy = pointer ? pointer.y : overlay?.cursor_pos?.y ?? vh / 2;

  return (
    <>
    <svg
      className="stage-svg-overlay"
      viewBox={`0 0 ${vw} ${vh}`}
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
    >
      <defs>
        {showBlindfold && (
          <mask id="wf-blindfold-mask">
            <rect x="0" y="0" width={vw} height={vh} fill="white" />
            {overlay?.focused_rect && (
              <rect
                x={Math.max(0, overlay.focused_rect.x - 10)}
                y={Math.max(0, overlay.focused_rect.y - 10)}
                width={overlay.focused_rect.width + 20}
                height={overlay.focused_rect.height + 20}
                rx="10"
                fill="black"
              />
            )}
          </mask>
        )}
        {showTunnel && (
          /* FIXED: userSpaceOnUse so radius & cursor coordinates match the 1280x800 SVG viewport accurately! */
          <radialGradient
            id="wf-tunnel-grad"
            gradientUnits="userSpaceOnUse"
            cx={tunnelCx}
            cy={tunnelCy}
            r={tunnelRadius}
          >
            <stop offset="0%" stopColor="black" />
            <stop offset="62%" stopColor="black" />
            <stop offset="100%" stopColor="white" />
          </radialGradient>
        )}
        {showCenterLoss && (
          <radialGradient id="wf-center-loss-grad">
            <stop offset="0%" stopColor="#8b8f96" />
            <stop offset="68%" stopColor="#8b8f96" />
            <stop offset="100%" stopColor="#8b8f96" stopOpacity="0" />
          </radialGradient>
        )}
        {showCenterLoss && splitPercent !== null && (
          <clipPath id="wf-lens-side">
            <rect x={lensLeft} y="0" width={lensWidth} height={vh} />
          </clipPath>
        )}
        {showTunnel && (
          <mask id="wf-tunnel-mask">
            <rect x="0" y="0" width={vw} height={vh} fill="white" />
            <circle cx={tunnelCx} cy={tunnelCy} r={tunnelRadius} fill="url(#wf-tunnel-grad)" />
          </mask>
        )}
      </defs>

      {showBlindfold && (
        <rect
          x={lensLeft}
          y="0"
          width={lensWidth}
          height={vh}
          fill="rgba(8, 11, 16, 0.88)"
          mask="url(#wf-blindfold-mask)"
        />
      )}

      {showTunnel && (
        <rect
          x={lensLeft}
          y="0"
          width={lensWidth}
          height={vh}
          fill="rgba(5, 7, 11, 0.94)"
          mask="url(#wf-tunnel-mask)"
        />
      )}

      {showCenterLoss && (
        <g clipPath={splitPercent !== null ? "url(#wf-lens-side)" : undefined}>
          <circle cx={tunnelCx} cy={tunnelCy} r={centerLossRadius} fill="url(#wf-center-loss-grad)" />
        </g>
      )}

      {overlay?.focus_trail && overlay.focus_trail.length > 1 && (
        <polyline
          points={overlay.focus_trail.map((p) => `${p.x},${p.y}`).join(" ")}
          fill="none"
          stroke="#60a5fa"
          strokeWidth="2.5"
          strokeDasharray="7 5"
          opacity="0.85"
        />
      )}

      {overlay?.focused_rect && (
        <rect
          x={overlay.focused_rect.x - 4}
          y={overlay.focused_rect.y - 4}
          width={overlay.focused_rect.width + 8}
          height={overlay.focused_rect.height + 8}
          rx="8"
          fill="none"
          stroke={persona === "switch_access" ? "#fbbf24" : "#60a5fa"}
          strokeWidth="4"
        />
      )}

      {showMotorOverlay && perspective !== "dev" && pointer && takeControl && (
        <g>
          <circle
            cx={pointer.x}
            cy={pointer.y}
            r="10"
            fill="none"
            stroke="#fbbf24"
            strokeWidth="2"
            strokeDasharray="3 3"
          />
          <line
            x1={pointer.x}
            y1={pointer.y}
            x2={pointer.x + tremorOffset.dx}
            y2={pointer.y + tremorOffset.dy}
            stroke="#f87171"
            strokeWidth="2"
          />
          <circle
            cx={pointer.x + tremorOffset.dx}
            cy={pointer.y + tremorOffset.dy}
            r="7"
            fill="rgba(239, 68, 68, 0.4)"
            stroke="#f87171"
            strokeWidth="2.5"
          />
        </g>
      )}

      {showMotorOverlay && overlay?.intended_pos && (
        <g>
          <circle
            cx={overlay.intended_pos.x}
            cy={overlay.intended_pos.y}
            r="12"
            fill="none"
            stroke="#fbbf24"
            strokeWidth="2"
            strokeDasharray="4 3"
          />
          {overlay.cursor_pos && (
            <>
              <line
                x1={overlay.intended_pos.x}
                y1={overlay.intended_pos.y}
                x2={overlay.cursor_pos.x}
                y2={overlay.cursor_pos.y}
                stroke="#f87171"
                strokeWidth="2.5"
              />
              <circle
                cx={overlay.cursor_pos.x}
                cy={overlay.cursor_pos.y}
                r="8"
                fill="rgba(239, 68, 68, 0.35)"
                stroke="#f87171"
                strokeWidth="2.5"
              />
            </>
          )}
        </g>
      )}

      {overlay?.undersized_rect && (
        <rect
          x={overlay.undersized_rect.x - 5}
          y={overlay.undersized_rect.y - 5}
          width={Math.max(24, overlay.undersized_rect.width + 10)}
          height={Math.max(24, overlay.undersized_rect.height + 10)}
          rx="4"
          fill="rgba(239, 68, 68, 0.22)"
          stroke="#f87171"
          strokeWidth="2.5"
        />
      )}

      {applyLens &&
        persona === "photosensitive_epilepsy" &&
        flashAreas.map(({ rect, rate }, i) => (
          <g key={i}>
            <rect x={rect.x} y={rect.y} width={rect.width} height={rect.height} fill="#111827" stroke="#fbbf24" strokeWidth="3" />
            <text
              x={rect.x + rect.width / 2}
              y={rect.y + rect.height / 2}
              fill="#fde68a"
              fontSize={vw < 600 ? 14 : 22}
              fontWeight="700"
              textAnchor="middle"
              dominantBaseline="central"
            >
              Covered: {rate} flashes in one second
            </text>
          </g>
        ))}

    </svg>
      {/* HTML and not SVG: the letters keep their size on a small screen */}
      <div className="stage-pins" aria-hidden="true">
        {displayOverlay?.surgery_pins?.filter((pin, i) => (pin.tone === "note" ? applyLens : pin.tone === "finding" || i < 4)).map((pin, i, pins) => {
          // Boxes of one card that are close together share one number
          const sharesNumber =
            pin.id.startsWith("scan-") &&
            pins.slice(0, i).some((p) => p.label === pin.label && Math.hypot(p.rect.x - pin.rect.x, p.rect.y - pin.rect.y) < vw * 0.09);
          // A moving line leaves its place at once, so its note has the width of the page
          const leavesView = pin.tone === "note" && (pin.rect.x < 0 || pin.rect.x + pin.rect.width > vw);
          const x = leavesView ? 7 : pin.rect.x;
          const width = leavesView ? vw - 14 : pin.rect.width;
          const top = ((pin.rect.y - 5) / vh) * 100;
          const right = leavesView || x > vw * 0.6;
          return (
            <div
              key={pin.id}
              className={`stage-pin ${pin.tone ?? ""} ${pin.id.startsWith("scan-") ? "numbered" : ""} ${pin.rect.x < 20 || pin.rect.y < 20 ? "at-edge" : ""} ${top < 9 ? "label-below" : ""} ${right ? "label-right" : ""}`}
              style={{
                left: `${((x - 5) / vw) * 100}%`,
                top: `${top}%`,
                width: `${((width + 10) / vw) * 100}%`,
                height: `${((pin.rect.height + 10) / vh) * 100}%`,
              }}
            >
              {!sharesNumber && <span>{pin.label}</span>}
            </div>
          );
        })}
      </div>
    </>
  );
}
