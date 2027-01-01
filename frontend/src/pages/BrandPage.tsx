import { useState } from "react";
import { Check, Copy, Download } from "lucide-react";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";
import { WayfinderLogo } from "../components/WayfinderLogo";

interface BrandPageProps {
  onNavigate: (path: RoutePath) => void;
}

const SWATCHES = [
  { name: "Studio Canvas", hex: "#0E1116", role: "Dark mode canvas", contrast: "16.6:1 w/ bone ink" },
  { name: "Instrument Surface", hex: "#161B22", role: "Panels, header, cards", contrast: "14.5:1 w/ bone ink" },
  { name: "Daylight Paper", hex: "#F8F7F4", role: "Light mode canvas", contrast: "16.4:1 w/ deep ink" },
  { name: "Signal Cobalt", hex: "#2563EB", role: "Primary action & focus beam", contrast: "5.2:1 w/ white" },
  { name: "Precision Emerald", hex: "#10B981", role: "Live surgery & verified pass", contrast: "8.2:1 on dark" },
  { name: "Instrument Amber", hex: "#F59E0B", role: "Decision 2 ms telemetry", contrast: "9.8:1 on dark" },
  { name: "Vermilion Signal", hex: "#EF4444", role: "Barriers & tremor slips", contrast: "5.4:1 on dark" },
  { name: "Bone White Ink", hex: "#F4F6F8", role: "Primary dark-mode text", contrast: "16.6:1 on canvas" },
];

const SHARE_BLURBS = [
  {
    title: "Launch Post (X / LinkedIn)",
    text: "My entry for Build the future with the Gemini API: Wayfinder — a live accessibility simulator and DOM auto-healer. Experience any site through 10 real disability lenses (Screen Reader, Low Vision, Deuteranopia/Protanopia/Tritanopia, Tunnel Vision, 200% Reflow, Deaf/HoH, Motor Tremor, Switch Access, Dyslexia, Motion Sensitivity), run a 0-AI Quick WCAG 2.2 Scan, watch Gemini Decision 2 score barriers and Gemini 4 Neon heal the live DOM, and open a verified GitHub PR. Try it live: https://wayfinder-studio-771938198370.us-central1.run.app/",
  },
  {
    title: "One-Line Pitch (137 chars)",
    text: "Experience any website through 10 disability lenses, score barriers with Gemini, heal the live DOM safely, and open a verified GitHub PR.",
  },
];

export function BrandPage({ onNavigate }: BrandPageProps) {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const copy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1800);
  };

  return (
    <div className="promo-page">
      <main id="main-stage" tabIndex={-1}>
        <section className="promo-subhero">
          <div className="promo-container">
            <span className="status-chip cobalt">BRAND &amp; DESIGN LANGUAGE</span>
            <h1 className="promo-h1">Optical Broadcast Studio</h1>
            <p className="promo-lead">
              Precision optical instrument aesthetics paired with WCAG 2.2 AA/AAA engineering — no purple AI
              gradients, no decorative clutter, and zero color-only indicators.
            </p>
          </div>
        </section>

        {/* Logo Lockups */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>The Wayfinder Mark</h2>
              <p>An optical reticle ring with cardinal ticks guiding a dual-tone pathway needle — emerald north, clear path forward.</p>
            </div>

            <div className="three-col-grid">
              <div className="logo-stage dark-stage">
                <div className="logo-lockup">
                  <WayfinderLogo size={48} variant="color" />
                  <span className="lockup-wordmark light-ink">Wayfinder</span>
                </div>
                <span className="mono stage-caption">Primary Color · Dark Surface</span>
              </div>

              <div className="logo-stage light-stage">
                <div className="logo-lockup">
                  <WayfinderLogo size={48} variant="color" />
                  <span className="lockup-wordmark dark-ink">Wayfinder</span>
                </div>
                <span className="mono stage-caption">Primary Color · Daylight Paper</span>
              </div>

              <div className="logo-stage dark-stage">
                <div className="logo-lockup">
                  <WayfinderLogo size={48} variant="mono-light" />
                  <span className="lockup-wordmark light-ink">Wayfinder</span>
                </div>
                <span className="mono stage-caption">Monochrome · Print / Overlay</span>
              </div>
            </div>

            <div className="promo-cta-row" style={{ marginTop: 16 }}>
              <a href="/brand/wayfinder-logo.svg" download="wayfinder-logo.svg" className="btn-secondary" style={{ textDecoration: "none" }}>
                <Download size={14} aria-hidden="true" />
                <span>Download Logo SVG</span>
              </a>
              <a href="/brand/og-card.png" download="wayfinder-og-card.png" className="btn-secondary" style={{ textDecoration: "none" }}>
                <Download size={14} aria-hidden="true" />
                <span>Download OG Card (PNG)</span>
              </a>
            </div>
          </div>
        </section>

        {/* Color System */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>WCAG-verified color tokens</h2>
              <p>Click any swatch to copy its hex token. Every semantic status is paired with an icon and text label.</p>
            </div>

            <div className="swatch-grid">
              {SWATCHES.map((s) => (
                <button
                  key={s.hex}
                  type="button"
                  className="swatch-card"
                  onClick={() => copy(s.hex, s.hex)}
                  title={`Click to copy ${s.hex}`}
                >
                  <span className="visually-hidden">Copy color </span>
                  <div className="swatch-color" style={{ backgroundColor: s.hex }} />
                  <div className="swatch-info">
                    <strong>{s.name}</strong>
                    <span className="mono swatch-hex">
                      {copiedId === s.hex ? "Copied!" : s.hex}
                    </span>
                    <span className="swatch-role">{s.role}</span>
                    <span className="mono swatch-cr">{s.contrast}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Typography & Accessibility Commitments */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="two-col-grid">
              <article className="promo-card">
                <span className="status-chip cobalt">DISPLAY &amp; UI</span>
                <p className="type-specimen-sans">Plus Jakarta Sans</p>
                <p>Geometric clarity with tight <code>-0.02em</code> headings, generous line-height, and instant legibility inside 1080p demo videos and live captions.</p>
              </article>
              <article className="promo-card">
                <span className="status-chip amber">TELEMETRY &amp; DIFF</span>
                <p className="type-specimen-mono mono">JetBrains Mono · 210ms</p>
                <p>Tabular numerals keep Decision 2 latency badges, WCAG 2.2 success criteria, CSS selectors, and unified git diffs razor-aligned.</p>
              </article>
            </div>
          </div>
        </section>

        {/* Social Preview Card & Copy Kit */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Social preview card &amp; launch copy</h2>
              <p>Automatically served via OpenGraph &amp; Twitter Card meta tags across every Wayfinder route (plain-English disclosure, zero hashtags).</p>
            </div>

            <div className="og-preview-wrap">
              <img
                src="/brand/og-card.png"
                alt="Wayfinder OpenGraph social sharing preview banner"
                className="og-preview-img"
              />
            </div>

            <div className="two-col-grid" style={{ marginTop: 18 }}>
              {SHARE_BLURBS.map((b) => (
                <article key={b.title} className="promo-card">
                  <div className="card-top-row">
                    <strong>{b.title}</strong>
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() => copy(b.title, b.text)}
                    >
                      {copiedId === b.title ? <Check size={14} aria-hidden="true" /> : <Copy size={14} aria-hidden="true" />}
                      <span>{copiedId === b.title ? "Copied!" : "Copy"}</span>
                    </button>
                  </div>
                  <p style={{ margin: 0 }}>{b.text}</p>
                </article>
              ))}
            </div>
          </div>
        </section>
      </main>

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
