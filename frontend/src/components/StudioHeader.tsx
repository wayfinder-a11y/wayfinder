import { Moon, Sun, Volume2, VolumeX, Wifi, WifiOff } from "lucide-react";
import type { ModelActivityState } from "../types";
import { WayfinderLogo } from "./WayfinderLogo";

export type RoutePath = "/" | "/studio" | "/how-it-works" | "/extension" | "/brand";

interface StudioHeaderProps {
  route: RoutePath;
  onNavigate: (path: RoutePath) => void;
  connected?: boolean;
  models?: ModelActivityState;
  muted?: boolean;
  onToggleMute?: () => void;
  resolvedTheme: "light" | "dark";
  onToggleTheme: () => void;
}

const NAV_ITEMS: { path: RoutePath; label: string }[] = [
  { path: "/", label: "Showcase" },
  { path: "/studio", label: "Studio" },
  { path: "/how-it-works", label: "How It Works" },
  { path: "/extension", label: "Extension" },
  { path: "/brand", label: "Brand" },
];

export function StudioHeader({
  route,
  onNavigate,
  connected = false,
  models,
  muted = false,
  onToggleMute,
  resolvedTheme,
  onToggleTheme,
}: StudioHeaderProps) {
  const isStudio = route === "/studio";

  const handleNavClick = (e: React.MouseEvent<HTMLAnchorElement>, path: RoutePath) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    onNavigate(path);
  };

  return (
    <header className="studio-header">
      <div className="brand-group">
        <div className="brand-title-row">
          <a
            href="/"
            className="brand-link"
            onClick={(e) => handleNavClick(e, "/")}
          >
            <WayfinderLogo size={32} />
            <div className="brand-copy">
              {isStudio ? (
                <h1 className="brand-title">Wayfinder</h1>
              ) : (
                <span className="brand-title">Wayfinder</span>
              )}
            </div>
          </a>
        </div>

        <nav className="primary-nav" aria-label="Primary">
          {NAV_ITEMS.map((item) => (
            <a
              key={item.path}
              href={item.path}
              className={`nav-link ${route === item.path ? "active" : ""}`}
              aria-current={route === item.path ? "page" : undefined}
              onClick={(e) => handleNavClick(e, item.path)}
            >
              {item.label}
            </a>
          ))}
        </nav>
      </div>

      {isStudio && models && (
        <div className="model-pills" aria-label="Live Gemini API model activity">
          <span className={`model-pill ${models.helium.active ? "active" : ""}`}>
            <span className="dot" aria-hidden="true" />
            Helium{models.helium.latencyMs ? ` ${models.helium.latencyMs}ms` : ""}
          </span>
          <span className={`model-pill decision ${models.decision_2.active ? "active" : ""}`}>
            <span className="dot" aria-hidden="true" />
            Decision 2{models.decision_2.latencyMs ? ` ${models.decision_2.latencyMs}ms` : ""}
          </span>
          <span className={`model-pill neon ${models.neon_4.active ? "active" : ""}`}>
            <span className="dot" aria-hidden="true" />
            4 Neon{models.neon_4.latencyMs ? ` ${models.neon_4.latencyMs}ms` : ""}
          </span>
          <span className={`model-pill ${models.tts_38.active ? "active" : ""}`}>
            <span className="dot" aria-hidden="true" />
            3.8 TTS
          </span>
        </div>
      )}

      <div className="header-actions">
        {isStudio && (
          <span
            role="status"
            className={`status-chip studio-live-chip ${connected ? "success" : "danger"}`}
          >
            {connected ? <Wifi size={11} aria-hidden="true" /> : <WifiOff size={11} aria-hidden="true" />}
            <span className="live-label">{connected ? "LIVE" : "OFFLINE"}</span>
            <span className="visually-hidden">
              {connected ? " WebSocket connected" : " WebSocket disconnected"}
            </span>
          </span>
        )}
        {isStudio && onToggleMute && (
          <button
            type="button"
            className="icon-btn"
            aria-pressed={!muted}
            aria-label={muted ? "Unmute voice narration" : "Mute voice narration"}
            onClick={onToggleMute}
          >
            {muted ? <VolumeX size={15} aria-hidden="true" /> : <Volume2 size={15} aria-hidden="true" />}
            <span className="btn-text">{muted ? "Muted" : "Voice"}</span>
          </button>
        )}

        {!isStudio && (
          <a
            href="/studio"
            className="primary-cta header-studio-cta"
            onClick={(e) => handleNavClick(e, "/studio")}
          >
            Launch Studio
          </a>
        )}

        <button
          type="button"
          className="icon-btn"
          aria-label={`Switch to ${resolvedTheme === "dark" ? "light" : "dark"} theme`}
          onClick={onToggleTheme}
        >
          {resolvedTheme === "dark" ? <Sun size={15} aria-hidden="true" /> : <Moon size={15} aria-hidden="true" />}
          <span className="btn-text">{resolvedTheme === "dark" ? "Light" : "Dark"}</span>
        </button>
      </div>
    </header>
  );
}
