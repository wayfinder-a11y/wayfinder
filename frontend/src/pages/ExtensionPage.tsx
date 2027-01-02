import { Download, Eye, HeartHandshake, Lock, RefreshCw, ShieldCheck, Sparkles, Volume2 } from "lucide-react";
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
                MANIFEST V3 · v2.0.0 · ASSIST ME + DEV MODE
              </span>
              <h1 className="promo-h1">
                Immediate relief for disabled users. Live QA for builders.
              </h1>
              <p className="promo-lead">
                Because <strong>95.9% of home pages still fail WCAG 2</strong>, Wayfinder Shield v2.0 is a{" "}
                <strong>user-owned, opt-in assistive aid</strong> for everyday browsing — with instant offline
                accommodations, profile-aware Gemini 4 Neon healing, image descriptions, plain-language form help,
                and read aloud with the voice of your own computer.
              </p>

              <div className="promo-cta-row">
                <a
                  href="/downloads/wayfinder-extension.zip"
                  download="wayfinder-extension.zip"
                  className="btn-emerald promo-btn-lg"
                  style={{ textDecoration: "none" }}
                >
                  <Download size={16} aria-hidden="true" />
                  <span>Download Extension v2.0 (.zip)</span>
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

        {/* Two Modes: Assist Me (End Users) vs Dev Simulator */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Two modes in one side panel</h2>
              <p>Built for real people today — without the legal trap of third-party site-owner overlays.</p>
            </div>
            <div className="two-col-grid">
              <article className="promo-card">
                <div className="card-top-row">
                  <span className="status-chip success">
                    <HeartHandshake size={12} aria-hidden="true" />
                    Default Tab · End Users
                  </span>
                </div>
                <h3>Assist Me Mode (Personal Profile Aids)</h3>
                <p>
                  Choose your profile once and auto-apply the settings on every website you visit.
                  They work on your computer, without AI:
                </p>
                <ul className="promo-list">
                  <li><strong>Color Blindness:</strong> Inverse <strong>Daltonization</strong> SVG filters (Deut / Prot / Trit).</li>
                  <li><strong>Low Vision:</strong> Text of 16px or more, bold focus rings &amp; the text under the pointer in large letters.</li>
                  <li><strong>Motor Tremor:</strong> ≥36px target expansion + 350ms <strong>Tremor Click Guard</strong> debounce.</li>
                  <li><strong>Cognitive &amp; Dyslexia:</strong> WCAG 1.4.12 text spacing + keyboard-aware <strong>Reading Focus Ruler</strong>.</li>
                  <li><strong>Vestibular &amp; Deaf/HoH:</strong> Auto-freeze animations/autoplay + reveal media controls &amp; visual audio alert banner.</li>
                  <li><strong>Switch / Keyboard:</strong> <code>Alt+1</code> Skip-to-Main, <code>Alt+Shift+E</code> <strong>Escape Focus Trap</strong> &amp; optional Single-Switch Auto-Scanner.</li>
                </ul>
              </article>

              <article className="promo-card">
                <div className="card-top-row">
                  <span className="status-chip cobalt">
                    <Eye size={12} aria-hidden="true" />
                    On-Demand AI + Dev Mode
                  </span>
                </div>
                <h3>Profile-Aware Gemini Tools &amp; Empathy Simulators</h3>
                <p>
                  When a website is genuinely broken, trigger Gemini directly from the
                  Side Panel or right-click menu:
                </p>
                <ul className="promo-list">
                  <li><strong>Heal This Page with Gemini:</strong> Sends your active profile(s) so patches fix what blocks <em>you</em>, synced across SPA updates.</li>
                  <li><strong>Describe Images &amp; Icons:</strong> Right-click or tap once to label missing <code>alt</code> text and cryptic icon buttons live.</li>
                  <li><strong>Simplify Selection / Form:</strong> Turns dense legal/civic copy and confusing forms into calm plain English.</li>
                  <li><strong>Read Aloud:</strong> The voice of your own computer reads any simple summary or description. It is free and works without our server.</li>
                  <li><strong>Dev Simulator Tab:</strong> Preview Deuteranopia, Protanopia, Tritanopia, Low Vision, Tunnel Vision, Reduced Motion &amp; Focus Ruler on any tab.</li>
                </ul>
              </article>
            </div>
          </div>
        </section>

        {/* Guarantees */}
        <section className="promo-section">
          <div className="promo-container">
            <h2 className="visually-hidden">Security and extension guarantees</h2>
            <div className="three-col-grid">
              <article className="promo-card">
                <ShieldCheck size={22} className="emerald-icon" aria-hidden="true" />
                <h3>100% CSP-Safe (Zero eval)</h3>
                <p>
                  Returns strict CSS + declarative DOM operations batched cleanly via <code>requestAnimationFrame</code>{" "}
                  — never executes arbitrary JS strings.
                </p>
              </article>
              <article className="promo-card">
                <RefreshCw size={22} className="cobalt-icon" aria-hidden="true" />
                <h3>Remembers Your Sites</h3>
                <p>
                  Save personal profile aids globally across all tabs and keep verified per-site Gemini patches
                  synced through dynamic SPA updates.
                </p>
              </article>
              <article className="promo-card">
                <Lock size={22} className="amber-icon" aria-hidden="true" />
                <h3>Keys Stay Server-Side</h3>
                <p>
                  Your Gemini API key never enters the extension bundle. Server URL settings stay neatly tucked
                  inside Advanced Settings.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* 3-Step Install */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Install it in Chrome</h2>
              <p>Pre-configured to point straight at our live Wayfinder Cloud Run backend.</p>
            </div>

            <div className="three-col-grid">
              <article className="promo-card">
                <span className="promo-step-num mono">STEP 1</span>
                <h3>Download &amp; Unzip</h3>
                <p>Click <strong>Download Extension v2.0 (.zip)</strong> above and extract the folder on your computer.</p>
              </article>
              <article className="promo-card">
                <span className="promo-step-num mono">STEP 2</span>
                <h3>Load Unpacked in Chrome</h3>
                <p>Open <code>chrome://extensions</code>, enable <strong>Developer mode</strong>, click <strong>Load unpacked</strong>, and select the extracted folder.</p>
              </article>
              <article className="promo-card">
                <span className="promo-step-num mono">STEP 3</span>
                <h3>Pick Your Profile &amp; Browse</h3>
                <p>Click the Wayfinder icon to open <strong>Assist Me</strong> mode, select your accommodations, and enable auto-apply on every site.</p>
              </article>
            </div>

            <div className="promo-card" style={{ marginTop: 20, flexDirection: "row", alignItems: "center", gap: 14, flexWrap: "wrap" }}>
              <Volume2 size={20} className="emerald-icon" aria-hidden="true" />
              <Sparkles size={20} className="cobalt-icon" aria-hidden="true" />
              <p style={{ margin: 0, flex: 1 }}>
                <strong>Permissions used:</strong> <code>sidePanel</code>, <code>tabs</code>, <code>scripting</code>,{" "}
                <code>storage</code>, and <code>contextMenus</code>, and access to the pages that you open. No analytics.{" "}
                <strong>What leaves your computer:</strong> the settings send nothing. When you press a Gemini button, the
                extension sends parts of the page and your selected profile to the Wayfinder server and to Gemini. Do not use
                these buttons on a page with private data.
              </p>
            </div>
          </div>
        </section>
      </main>

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
