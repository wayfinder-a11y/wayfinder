import { useEffect, useId, useRef, useState } from "react";
import { Menu, Moon, Sun, Wifi, WifiOff, X } from "lucide-react";
import type { VoiceMode } from "../hooks/useWayfinderSession";
import type { ModelActivityState } from "../types";
import { WayfinderLogo } from "./WayfinderLogo";

export type RoutePath = "/" | "/studio" | "/cabinet" | "/impact" | "/how-it-works" | "/extension" | "/brand";

interface StudioHeaderProps {
  route: RoutePath;
  onNavigate: (path: RoutePath) => void;
  connected?: boolean;
  models?: ModelActivityState;
  voice?: VoiceMode;
  onVoiceChange?: (voice: VoiceMode) => void;
  resolvedTheme: "light" | "dark";
  onToggleTheme: () => void;
}

const NAV_ITEMS: { path: RoutePath; label: string }[] = [
  { path: "/studio", label: "Studio" },
  { path: "/how-it-works", label: "How it works" },
  { path: "/impact", label: "Impact" },
  { path: "/extension", label: "Extension" },
  { path: "/cabinet", label: "My sites" },
];

export function StudioHeader({
  route,
  onNavigate,
  connected = false,
  models,
  voice = "device",
  onVoiceChange,
  resolvedTheme,
  onToggleTheme,
}: StudioHeaderProps) {
  const isStudio = route === "/studio";
  const [menuOpen, setMenuOpen] = useState(false);
  const menuDialogRef = useRef<HTMLDialogElement | null>(null);
  const menuTitleId = useId();

  useEffect(() => {
    const dlg = menuDialogRef.current;
    if (!dlg) return;
    if (menuOpen && !dlg.open) dlg.showModal();
    else if (!menuOpen && dlg.open) dlg.close();
  }, [menuOpen]);

  useEffect(() => {
    const dlg = menuDialogRef.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;
    const outside = (e: PointerEvent) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let pressedOutside = false;
    const onDown = (e: PointerEvent) => {
      pressedOutside = outside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && outside(e)) dlg.close();
    };
    dlg.addEventListener("pointerdown", onDown);
    dlg.addEventListener("pointerup", onUp);
    return () => {
      dlg.removeEventListener("pointerdown", onDown);
      dlg.removeEventListener("pointerup", onUp);
    };
  }, []);

  const handleNavClick = (e: React.MouseEvent<HTMLAnchorElement>, path: RoutePath) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    setMenuOpen(false);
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
        {isStudio && onVoiceChange && (
          <select
            className="icon-btn voice-select"
            aria-label="Voice"
            title="Who speaks the words of the simulated user. Select “Voice off” when you use a screen reader: it then reads the words."
            value={voice}
            onChange={(e) => onVoiceChange(e.target.value as VoiceMode)}
          >
            <option value="device">Device voice</option>
            <option value="gemini">Gemini voice</option>
            <option value="off">Voice off</option>
          </select>
        )}

        {!isStudio && (
          <a
            href="/studio"
            className="primary-cta header-studio-cta"
            onClick={(e) => handleNavClick(e, "/studio")}
          >
            Open the studio
          </a>
        )}

        <button
          type="button"
          className="icon-btn header-theme-btn"
          aria-label={`Switch to ${resolvedTheme === "dark" ? "light" : "dark"} theme`}
          onClick={onToggleTheme}
        >
          {resolvedTheme === "dark" ? <Sun size={15} aria-hidden="true" /> : <Moon size={15} aria-hidden="true" />}
          <span className="btn-text">{resolvedTheme === "dark" ? "Light" : "Dark"}</span>
        </button>

        <button
          type="button"
          className="icon-btn mobile-menu-btn"
          aria-haspopup="dialog"
          aria-label="Open navigation menu"
          onClick={() => setMenuOpen(true)}
        >
          <Menu size={17} aria-hidden="true" />
        </button>
      </div>

      <dialog
        ref={menuDialogRef}
        className="pr-dialog mobile-sheet-dialog"
        aria-labelledby={menuTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        onClose={(e) => {
          e.currentTarget.returnValue = "";
          setMenuOpen(false);
        }}
      >
        <div className="dialog-head">
          <h2 id={menuTitleId}>Menu</h2>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close navigation menu"
            onClick={() => menuDialogRef.current?.close()}
          >
            <X size={16} aria-hidden="true" />
          </button>
        </div>
        <div className="dialog-body">
          <nav className="mobile-sheet-nav" aria-label="Mobile navigation">
            {NAV_ITEMS.map((item) => (
              <a
                key={item.path}
                href={item.path}
                className={`mobile-sheet-link ${route === item.path ? "active" : ""}`}
                aria-current={route === item.path ? "page" : undefined}
                onClick={(e) => handleNavClick(e, item.path)}
              >
                {item.label}
              </a>
            ))}
          </nav>
          {isStudio && onVoiceChange && (
            <label className="form-field">
              Voice of the simulated user
              <select className="studio-input" value={voice} onChange={(e) => onVoiceChange(e.target.value as VoiceMode)}>
                <option value="device">Device voice</option>
                <option value="gemini">Gemini voice</option>
                <option value="off">Voice off (for a screen reader)</option>
              </select>
            </label>
          )}
          <button
            type="button"
            className="btn-secondary mobile-sheet-action"
            onClick={onToggleTheme}
          >
            {resolvedTheme === "dark" ? <Sun size={15} aria-hidden="true" /> : <Moon size={15} aria-hidden="true" />}
            <span>Switch to {resolvedTheme === "dark" ? "Light" : "Dark"} Theme</span>
          </button>
        </div>
      </dialog>
    </header>
  );
}
