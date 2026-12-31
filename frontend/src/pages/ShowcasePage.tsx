import {
  ArrowRight,
  Brain,
  CheckCircle2,
  CircleDot,
  Eye,
  GitPullRequest,
  Hand,
  Keyboard,
  Palette,
  Play,
  ToggleRight,
  Wrench,
} from "lucide-react";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";
import type { PersonaId } from "../types";

interface ShowcasePageProps {
  onNavigate: (path: RoutePath, query?: string) => void;
}

const DISABILITIES: {
  id: PersonaId;
  category: string;
  title: string;
  reach: string;
  detail: string;
  wcag: string;
  preset: string;
  icon: typeof Eye;
}[] = [
  {
    id: "screen_reader",
    category: "Vision",
    title: "Screen Reader & Keyboard Only",
    reach: "~39M blind users globally",
    detail: "Zero pixels sent to AI — navigates strictly via the Accessibility Tree and Tab / Enter / Space / Escape.",
    wcag: "2.1.1 · 4.1.2",
    preset: "checkout",
    icon: Keyboard,
  },
  {
    id: "low_vision",
    category: "Vision",
    title: "Low Vision (Cataract + Loupe)",
    reach: "~295M moderately/severely impaired",
    detail: "Cataract blur and contrast wash fed into Gemini Computer Use, with a live 200% cursor magnifier loupe.",
    wcag: "1.4.3 · 1.4.4",
    preset: "checkout",
    icon: Eye,
  },
  {
    id: "color_blind",
    category: "Vision",
    title: "Color Blindness (Deuteranopia)",
    reach: "~300M people worldwide",
    detail: "Real Viénot/Machado RGB color matrix collapsing red & green status dots and date cells together.",
    wcag: "1.4.1 · 3.3.1",
    preset: "civic-portal",
    icon: Palette,
  },
  {
    id: "tunnel_vision",
    category: "Vision",
    title: "Tunnel Vision (Glaucoma)",
    reach: "~80M living with glaucoma",
    detail: "Radial keyhole aperture shrinking peripheral view so corner × close icons hide in darkness.",
    wcag: "1.4.10 · 2.4.11",
    preset: "checkout",
    icon: CircleDot,
  },
  {
    id: "motor_tremor",
    category: "Motor",
    title: "Motor Tremor & Precision",
    reach: "Parkinson's, tremor & arthritis",
    detail: "Live oscillating cursor deflection that actually misclicks <24×24px tightly packed buttons.",
    wcag: "2.5.8 · 2.5.5",
    preset: "civic-portal",
    icon: Hand,
  },
  {
    id: "switch_access",
    category: "Motor",
    title: "Switch Access (Single-Switch)",
    reach: "ALS & severe mobility impairments",
    detail: "Forward-only linear Tab scanning + Space activation (no Shift+Tab, Escape, or mouse).",
    wcag: "2.1.2 · 2.4.3",
    preset: "saas-billing",
    icon: ToggleRight,
  },
  {
    id: "cognitive_dyslexia",
    category: "Cognitive",
    title: "Cognitive & Dyslexia Load",
    reach: "~15–20% of global population",
    detail: "Visual crowding ghosting on dense placeholder-only forms with a toggleable Focus Ruler guide.",
    wcag: "3.3.2 · 1.4.12",
    preset: "checkout",
    icon: Brain,
  },
];

const BENCHMARKS = [
  {
    site: "Aurora Goods Checkout",
    persona: "Screen Reader",
    before: "Blocked · 0.4%",
    after: "Completed · 98.5%",
    fixed: "7 WCAG barriers",
    note: "60.8s total · 210ms Decision 2 · 6/6 TTS clips",
  },
  {
    site: "Metro Civic Portal",
    persona: "Color Blind (0.9)",
    before: "Blocked · 1.3%",
    after: "Completed · 99.1%",
    fixed: "6 WCAG barriers",
    note: "Hatching + ✓/✕ badges · 36px targets · visible labels",
  },
  {
    site: "Nimbus SaaS Billing",
    persona: "Screen Reader",
    before: "Blocked · 0.4%",
    after: "Completed · 92.0%",
    fixed: "5 WCAG barriers",
    note: "Cookie trap removed · hover menu & switch healed",
  },
];

export function ShowcasePage({ onNavigate }: ShowcasePageProps) {
  const go = (e: React.MouseEvent<HTMLAnchorElement>, path: RoutePath, query?: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    onNavigate(path, query);
  };

  return (
    <div className="promo-page">
      <main id="main-stage" tabIndex={-1}>
        {/* Hero Section */}
        <section className="promo-hero">
          <div className="promo-hero-inner">
            <div className="promo-hero-copy">
              <span className="status-chip cobalt promo-eyebrow">
                BUILD THE FUTURE WITH THE GEMINI API
              </span>
              <h1 className="promo-h1">
                Experience the web in first person. Mend every barrier live.
              </h1>
              <p className="promo-lead">
                Static accessibility linters print checklists. Wayfinder lets you physically{" "}
                <strong>feel 7 disabilities</strong> inside a live Chromium stream, scores barriers in{" "}
                <strong>~210ms</strong> with Gemini Decision 2, patches the live DOM with Gemini 4 Neon, and proves
                the fix — or opens a real GitHub Pull Request.
              </p>

              <div className="promo-cta-row">
                <a href="/studio" className="primary-cta promo-btn-lg" onClick={(e) => go(e, "/studio")}>
                  <Play size={16} aria-hidden="true" />
                  <span>Launch Live Studio</span>
                </a>
                <a
                  href="/how-it-works"
                  className="btn-secondary promo-btn-lg"
                  onClick={(e) => go(e, "/how-it-works")}
                >
                  <span>Explore Architecture</span>
                  <ArrowRight size={15} aria-hidden="true" />
                </a>
              </div>

              <div className="proof-pill-row" aria-label="Verified live metrics">
                <span className="status-chip amber">210ms Decision 2</span>
                <span className="status-chip success">0.4% → 98.5% verified</span>
                <span className="status-chip cobalt">7 disability lenses</span>
              </div>
            </div>

            <div className="promo-hero-media">
              <div className="promo-media-frame">
                <img
                  src="/brand/hero-empathy.png"
                  alt="Precision optical aperture illuminating an accessible emerald pathway through blurred interface noise"
                />
              </div>
            </div>
          </div>
        </section>

        {/* 3-Act Closed Loop */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>From blind spot to verified Pull Request in one closed loop</h2>
              <p>
                Built around real sensory physics and live Chromium CDP streaming — never prompt-only roleplay.
              </p>
            </div>

            <div className="three-col-grid">
              <article className="promo-card">
                <span className="promo-step-num mono">01</span>
                <Eye size={22} className="promo-card-icon cobalt-icon" aria-hidden="true" />
                <h3>Feel It Yourself (Zero AI Wait)</h3>
                <p>
                  Interact directly with live sites under a 60 FPS Split Peek curtain, Deuteranopia matrix, radial
                  Tunnel Vision cone, 200% Optical Loupe, oscillating Motor Tremor cursor, or Switch Auto-Scan.
                </p>
              </article>

              <article className="promo-card">
                <span className="promo-step-num mono">02</span>
                <Wrench size={22} className="promo-card-icon emerald-icon" aria-hidden="true" />
                <h3>Live Surgery Auto-Heal</h3>
                <p>
                  When Gemini Helium hits a focus trap or unreadable color-only control, Gemini 4 Neon injects a
                  surgical, idempotent CSS + ARIA/JS patch directly into the live DOM with a 50ms zero-error check.
                </p>
              </article>

              <article className="promo-card">
                <span className="promo-step-num mono">03</span>
                <GitPullRequest size={22} className="promo-card-icon amber-icon" aria-hidden="true" />
                <h3>Closed-Loop Proof &amp; GitHub PR</h3>
                <p>
                  Wayfinder reloads a clean browser with the patch injected, re-runs the exact same disabled persona
                  to prove completion, and compiles a line-accurate unified <code>git diff</code> or real GitHub PR.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* 7-Disability Empathy Matrix */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Seven real accessibility lenses — try any one live</h2>
              <p>
                Click any lens below to jump straight into the live Empathy Lab with that disability pre-selected.
              </p>
            </div>

            <div className="disability-matrix">
              {DISABILITIES.map((d) => {
                const Icon = d.icon;
                const href = `/studio?persona=${d.id}&preset=${d.preset}`;
                return (
                  <article key={d.id} className="promo-card disability-card">
                    <div className="card-top-row">
                      <span className="status-chip cobalt">
                        <Icon size={12} aria-hidden="true" />
                        {d.category}
                      </span>
                      <span className="mono promo-wcag">{d.wcag}</span>
                    </div>
                    <h3>{d.title}</h3>
                    <p className="promo-reach">{d.reach}</p>
                    <p>{d.detail}</p>
                    <a
                      href={href}
                      className="card-cta-link"
                      onClick={(e) => go(e, "/studio", `?persona=${d.id}&preset=${d.preset}`)}
                    >
                      <span>Try this lens live</span>
                      <ArrowRight size={14} aria-hidden="true" />
                    </a>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        {/* Verified Cloud Run Benchmarks */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Measured live on real Gemini 2026 models</h2>
              <p>
                All <strong>7/7 disability lenses</strong> verified end-to-end (0 JS patch errors), and Wayfinder
                itself passes <strong>0 axe-core violations</strong> across 40 route×theme×viewport checks.
              </p>
            </div>

            <div className="three-col-grid">
              {BENCHMARKS.map((b) => (
                <article key={b.site} className="promo-card benchmark-card">
                  <div className="card-top-row">
                    <span className="status-chip success">
                      <CheckCircle2 size={12} aria-hidden="true" />
                      {b.fixed}
                    </span>
                    <span className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>
                      {b.persona}
                    </span>
                  </div>
                  <h3>{b.site}</h3>
                  <div className="proof-grid">
                    <div className="proof-metric">
                      <span className="label">Before</span>
                      <span className="val" style={{ color: "var(--accent-danger)" }}>{b.before}</span>
                    </div>
                    <div className="proof-metric">
                      <span className="label">After</span>
                      <span className="val" style={{ color: "var(--accent-emerald)" }}>{b.after}</span>
                    </div>
                  </div>
                  <p className="mono" style={{ fontSize: 11.5, color: "var(--text-muted)" }}>{b.note}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Bottom CTA */}
        <section className="promo-section promo-cta-band">
          <div className="promo-container promo-cta-band-inner">
            <div>
              <h2>Ready to see what your users actually experience?</h2>
              <p>Test one of our three built-in apps or paste any public URL — no sign-up, zero paywall.</p>
            </div>
            <div className="promo-cta-row">
              <a href="/studio" className="primary-cta promo-btn-lg" onClick={(e) => go(e, "/studio")}>
                <Play size={16} aria-hidden="true" />
                <span>Open Live Studio</span>
              </a>
              <a
                href="/extension"
                className="btn-secondary promo-btn-lg"
                onClick={(e) => go(e, "/extension")}
              >
                <span>Get Chrome Extension</span>
              </a>
            </div>
          </div>
        </section>
      </main>

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
