import { Download, Lock, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";

interface ExtensionPageProps {
  onNavigate: (path: RoutePath) => void;
}

export function ExtensionPage({ onNavigate }: ExtensionPageProps) {
  return (
    <div className="promo-page">
      <main id="main-stage" tabIndex={-1}>
        <section className="promo-hero">
          <div className="promo-hero-inner">
            <div className="promo-hero-copy">
              <span className="status-chip success promo-eyebrow">
                MANIFEST V3 COMPANION · v1.1.0
              </span>
              <h1 className="promo-h1">
                Carry Wayfinder onto every tab you visit.
              </h1>
              <p className="promo-lead">
                Need to audit a logged-in dashboard, an internal staging app, or <code>localhost</code>? The
                Wayfinder Side Panel heals your active Chrome tab directly via Gemini 4 Neon — and remembers your
                accessibility patch across future visits.
              </p>

              <div className="promo-cta-row">
                <a
                  href="/downloads/wayfinder-extension.zip"
                  download="wayfinder-extension.zip"
                  className="btn-emerald promo-btn-lg"
                  style={{ textDecoration: "none" }}
                >
                  <Download size={16} aria-hidden="true" />
                  <span>Download MV3 Extension (.zip)</span>
                </a>
                <a
                  href="/studio"
                  className="btn-secondary promo-btn-lg"
                  onClick={(e) => {
                    e.preventDefault();
                    onNavigate("/studio");
                  }}
                >
                  <span>Open Web Studio</span>
                </a>
              </div>
            </div>

            <div className="promo-hero-media">
              <div className="promo-media-frame">
                <img
                  src="/brand/extension-shield.png"
                  alt="Floating smoked-glass Chrome extension side panel projecting emerald focus beams onto a web card"
                />
              </div>
            </div>
          </div>
        </section>

        {/* Guarantees */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <h2 className="visually-hidden">Security and extension guarantees</h2>
            <div className="three-col-grid">
              <article className="promo-card">
                <ShieldCheck size={22} className="emerald-icon" aria-hidden="true" />
                <h3>100% CSP-Safe (Zero eval)</h3>
                <p>
                  Instead of executing arbitrary JS strings, our <code>/api/heal/tab</code> endpoint returns strict
                  CSS + declarative DOM operations applied cleanly in batches via <code>requestAnimationFrame</code>.
                </p>
              </article>
              <article className="promo-card">
                <RefreshCw size={22} className="cobalt-icon" aria-hidden="true" />
                <h3>Live Empathy Lenses + SPA Sync</h3>
                <p>
                  Preview <strong>Deuteranopia</strong>, <strong>Protanopia</strong>, <strong>Tritanopia</strong>,{" "}
                  <strong>Reduced Motion</strong>, <strong>Low Vision</strong>, <strong>Tunnel Vision</strong>, or a{" "}
                  <strong>Focus Ruler</strong> on any live tab, run 6 mirrored WCAG 2.2 checks, and keep fixes synced on dynamic SPA updates via a throttled observer.
                </p>
              </article>
              <article className="promo-card">
                <Lock size={22} className="amber-icon" aria-hidden="true" />
                <h3>Keys Stay Server-Side</h3>
                <p>
                  Your Gemini API key never enters the extension bundle. The Side Panel connects securely to our
                  Cloud Run backend (~7.8s typical live tab heal).
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* 3-Step Install */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Install in under 30 seconds</h2>
              <p>Pre-configured to point straight at our live Wayfinder Cloud Run backend.</p>
            </div>

            <div className="three-col-grid">
              <article className="promo-card">
                <span className="promo-step-num mono">STEP 1</span>
                <h3>Download &amp; Unzip</h3>
                <p>Click <strong>Download MV3 Extension (.zip)</strong> above and extract the folder on your computer.</p>
              </article>
              <article className="promo-card">
                <span className="promo-step-num mono">STEP 2</span>
                <h3>Load Unpacked in Chrome</h3>
                <p>Open <code>chrome://extensions</code>, enable <strong>Developer mode</strong>, click <strong>Load unpacked</strong>, and select the extracted folder.</p>
              </article>
              <article className="promo-card">
                <span className="promo-step-num mono">STEP 3</span>
                <h3>Click Icon &amp; Heal</h3>
                <p>Click the Wayfinder reticle icon in your toolbar to open the Side Panel and tap <strong>Audit &amp; Live-Heal This Tab</strong>.</p>
              </article>
            </div>

            <div className="promo-card" style={{ marginTop: 20, flexDirection: "row", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
              <Sparkles size={20} className="cobalt-icon" aria-hidden="true" />
              <p style={{ margin: 0, flex: 1 }}>
                <strong>Permissions used:</strong> <code>sidePanel</code>, <code>tabs</code>, <code>scripting</code>,
                and <code>storage</code> — zero analytics trackers, zero telemetry sent to third parties.
              </p>
            </div>
          </div>
        </section>
      </main>

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
