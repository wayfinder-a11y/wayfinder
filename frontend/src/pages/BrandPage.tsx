import { useState } from "react";
import { Check, Copy, Download } from "lucide-react";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";
import { WayfinderLogo } from "../components/WayfinderLogo";

interface BrandPageProps {
  onNavigate: (path: RoutePath) => void;
}

const CANVAS = "#0E1116";
const BONE = "#F4F6F8";

// "on" is the color of the text or of the background that we use with this color
const SWATCHES = [
  { name: "Studio Canvas", hex: CANVAS, role: "Dark background", on: BONE, pair: "with light text" },
  { name: "Instrument Surface", hex: "#161B22", role: "Panels, header, cards", on: BONE, pair: "with light text" },
  { name: "Daylight Paper", hex: "#F8F7F4", role: "Light background", on: "#14171C", pair: "with dark text" },
  { name: "Signal Cobalt", hex: "#2563EB", role: "Main buttons and keyboard focus", on: "#FFFFFF", pair: "with white text" },
  { name: "Precision Emerald", hex: "#10B981", role: "Repairs and passed checks", on: CANVAS, pair: "on dark" },
  { name: "Instrument Amber", hex: "#F59E0B", role: "Warnings and answer times", on: CANVAS, pair: "on dark" },
  { name: "Vermilion Signal", hex: "#EF4444", role: "Barriers", on: CANVAS, pair: "on dark" },
  { name: "Bone White Ink", hex: BONE, role: "Main text on dark", on: CANVAS, pair: "on dark" },
];

/** The WCAG contrast of two colors, rounded down so that the page never claims too much */
function contrast(a: string, b: string): string {
  const light = (hex: string) =>
    [1, 3, 5]
      .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
      .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0.05);
  const [low, high] = [light(a), light(b)].sort((x, y) => x - y);
  return `${(Math.floor((high / low) * 10) / 10).toFixed(1)}:1`;
}

const SHARE_BLURBS = [
  {
    title: "Launch post (X or LinkedIn)",
    text: "Wayfinder is my entry for Build the future with the Gemini API. It opens a web page and lets you use it the way people with 12 kinds of disability do: with a screen reader, low vision, color blindness, a tremor, one switch, and more. Gemini tries a task on the page, says where it gets stuck, repairs the live page, and tries again. Then you can send the change as a GitHub pull request. Try it: https://wayfinder.cloud.run/",
  },
  {
    title: "One sentence",
    text: "Wayfinder shows where a web page stops people with disabilities, repairs it live with Gemini, and tries the same task again to see if it works.",
  },
];

export function BrandPage({ onNavigate }: BrandPageProps) {
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const copy = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      return; // The browser refused. Do not say that the text was copied
    }
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1800);
  };

  return (
    <div className="promo-page">
      <div role="status" className="visually-hidden">
        {copiedId && "Copied"}
      </div>
      <main id="main-stage" tabIndex={-1}>
        <section className="promo-subhero">
          <div className="promo-container">
            <span className="status-chip cobalt">BRAND</span>
            <h1 className="promo-h1">Optical Broadcast Studio</h1>
            <p className="promo-lead">
              Wayfinder looks like a precise optical instrument. It has no purple gradients and no decoration without a
              purpose. A color never carries a meaning alone.
            </p>
          </div>
        </section>

        {/* Logo Lockups */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>The Wayfinder Mark</h2>
              <p>A compass ring with a needle in two colors. The green half points to the clear path.</p>
            </div>

            <div className="three-col-grid">
              <div className="logo-stage dark-stage">
                <div className="logo-lockup">
                  <WayfinderLogo size={48} variant="color" />
                  <span className="lockup-wordmark light-ink">Wayfinder</span>
                </div>
                <span className="mono stage-caption">Color, on dark</span>
              </div>

              <div className="logo-stage light-stage">
                <div className="logo-lockup">
                  <WayfinderLogo size={48} variant="color" />
                  <span className="lockup-wordmark dark-ink">Wayfinder</span>
                </div>
                <span className="mono stage-caption">Color, on light</span>
              </div>

              <div className="logo-stage dark-stage">
                <div className="logo-lockup">
                  <WayfinderLogo size={48} variant="mono-light" />
                  <span className="lockup-wordmark light-ink">Wayfinder</span>
                </div>
                <span className="mono stage-caption">One color, for print</span>
              </div>
            </div>

            <div className="promo-cta-row" style={{ marginTop: 16 }}>
              <a href="/brand/wayfinder-logo.svg" download="wayfinder-logo.svg" className="btn-secondary" style={{ textDecoration: "none" }}>
                <Download size={14} aria-hidden="true" />
                <span>Download the logo (SVG)</span>
              </a>
              <a href="/brand/og-card.png" download="wayfinder-og-card.png" className="btn-secondary" style={{ textDecoration: "none" }}>
                <Download size={14} aria-hidden="true" />
                <span>Download the preview card (PNG)</span>
              </a>
            </div>
          </div>
        </section>

        {/* Color System */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Colors and their contrast</h2>
              <p>Press a color to copy its code. WCAG AA asks for a contrast of 4.5:1 for normal text.</p>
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
                    <span className="mono swatch-cr">{contrast(s.hex, s.on)} {s.pair}</span>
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
                <span className="status-chip cobalt">TEXT</span>
                <p className="type-specimen-sans">Plus Jakarta Sans</p>
                <p>For headings, text, and buttons. The lines have much space between them, so long text stays easy to read.</p>
              </article>
              <article className="promo-card">
                <span className="status-chip amber">NUMBERS AND CODE</span>
                <p className="type-specimen-mono mono">JetBrains Mono · 4.5:1</p>
                <p>For times, WCAG numbers, and code changes. All digits have the same width, so columns stay aligned.</p>
              </article>
            </div>
          </div>
        </section>

        {/* Social Preview Card & Copy Kit */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Preview card and text to share</h2>
              <p>Social networks show this card when someone shares a link to Wayfinder.</p>
            </div>

            <div className="og-preview-wrap">
              <img
                src="/brand/og-card.png"
                alt="Preview card: the Wayfinder logo, a camera lens, and the text: See where people get stuck. Repair it live. 12 disability lenses for any public web page, with the Gemini API."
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
