import { useEffect, useId, useRef, useState } from "react";
import {
  ArrowRight,
  Brain,
  CheckCircle2,
  CircleDot,
  ExternalLink,
  Eye,
  GitPullRequest,
  Hand,
  Info,
  Keyboard,
  Palette,
  Play,
  ToggleRight,
  VolumeX,
  Wind,
  Wrench,
  X,
  ZoomIn,
} from "lucide-react";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";
import type { PersonaId } from "../types";

interface ShowcasePageProps {
  onNavigate: (path: RoutePath, query?: string) => void;
}

interface WcagCriterion {
  code: string;
  name: string;
  level: "A" | "AA" | "AAA";
  summary: string;
}

interface DisabilityItem {
  id: PersonaId;
  category: string;
  title: string;
  reach: string;
  detail: string;
  wcag: string;
  wcagDetails: WcagCriterion[];
  preset: string;
  icon: typeof Eye;
}

const DISABILITIES: DisabilityItem[] = [
  {
    id: "screen_reader",
    category: "Vision",
    title: "Screen Reader & Keyboard Only",
    reach: "~39M blind users globally",
    detail: "Zero pixels sent to AI — navigates strictly via the Accessibility Tree and Tab / Enter / Space / Escape.",
    wcag: "2.1.1 · 4.1.2",
    wcagDetails: [
      {
        code: "2.1.1",
        name: "Keyboard",
        level: "A",
        summary:
          "Every interactive control must be operable via keyboard (Tab, Enter, Space, Escape) without requiring a mouse. Wayfinder navigates strictly through the Accessibility Tree and repairs clickable non-button elements into focusable controls.",
      },
      {
        code: "4.1.2",
        name: "Name, Role, Value",
        level: "A",
        summary:
          "Buttons, inputs, and custom widgets must expose an accessible name, semantic role, and live state to assistive tech. Wayfinder injects missing labels, roles, and ARIA states.",
      },
    ],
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
    wcagDetails: [
      {
        code: "1.4.3",
        name: "Contrast (Minimum)",
        level: "AA",
        summary:
          "Normal text needs at least a 4.5:1 foreground-to-background contrast ratio (3:1 for large text). Wayfinder detects washed-out copy under cataract blur and raises contrast cleanly.",
      },
      {
        code: "1.4.4",
        name: "Resize Text",
        level: "AA",
        summary:
          "Text must scale up to 200% without clipping, overlap, or loss of functionality. Wayfinder identifies rigid containers and restores legible scaling.",
      },
    ],
    preset: "checkout",
    icon: Eye,
  },
  {
    id: "color_blind",
    category: "Vision",
    title: "Color Blindness (Deut / Prot / Trit)",
    reach: "~300M people worldwide",
    detail: "Selectable Viénot/Machado RGB matrices for Deuteranopia, Protanopia, and Tritanopia collapsing color-only cues.",
    wcag: "1.4.1 · 3.3.1",
    wcagDetails: [
      {
        code: "1.4.1",
        name: "Use of Color",
        level: "A",
        summary:
          "Color must never be the only visual means of conveying status, required fields, or actions. Wayfinder tests Deuteranopia, Protanopia, and Tritanopia, then adds text labels, icons (✓/✕), and hatching cues.",
      },
      {
        code: "3.3.1",
        name: "Error Identification",
        level: "A",
        summary:
          "Form validation errors must be described clearly in text rather than relying on red borders alone. Wayfinder injects explicit inline error messages and aria-invalid / aria-describedby bindings.",
      },
    ],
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
    wcagDetails: [
      {
        code: "1.4.10",
        name: "Reflow",
        level: "AA",
        summary:
          "Content should reflow cleanly without forcing users with narrow peripheral vision to hunt across two dimensions. Wayfinder surfaces off-axis controls into a predictable focal flow.",
      },
      {
        code: "2.4.11",
        name: "Focus Not Obscured (Minimum)",
        level: "AA",
        summary:
          "When an element receives keyboard focus, sticky headers, banners, or corner overlays must not hide it. Wayfinder ensures focused targets stay visible with clear focus rings.",
      },
    ],
    preset: "checkout",
    icon: CircleDot,
  },
  {
    id: "magnifier_reflow",
    category: "Vision",
    title: "200% Magnifier & Reflow",
    reach: "Low-vision & split-screen users",
    detail: "Real 640px reflow overflow audit + 1.35×–2.2× zoomed viewport with coordinate-mapped interaction.",
    wcag: "1.4.10 · 1.4.4",
    wcagDetails: [
      {
        code: "1.4.10",
        name: "Reflow",
        level: "AA",
        summary:
          "Pages must remain usable at narrow reflow widths without horizontal scrolling. Wayfinder runs a live 640px reflow audit and fixes rigid widths causing off-screen clipping.",
      },
      {
        code: "1.4.4",
        name: "Resize Text",
        level: "AA",
        summary:
          "Zoomed layouts must keep text legible and buttons reachable without overlapping columns. Wayfinder verifies coordinate-mapped interaction under 1.35×–2.2× zoom.",
      },
    ],
    preset: "media-hub",
    icon: ZoomIn,
  },
  {
    id: "deaf_hard_of_hearing",
    category: "Hearing",
    title: "Deaf / Hard of Hearing",
    reach: "~430M with disabling hearing loss",
    detail: "Zero audio perceived — flags uncaptioned autoplay video, missing controls, and sound-only alert chimes.",
    wcag: "1.2.2 · 1.4.2",
    wcagDetails: [
      {
        code: "1.2.2",
        name: "Captions (Prerecorded)",
        level: "A",
        summary:
          "Video and audio must provide synchronized captions or transcripts for spoken content. Wayfinder flags uncaptioned media and sound-only alerts, then restores the media controls and adds visual alerts. Real captions always need a person, and Wayfinder says so.",
      },
      {
        code: "1.4.2",
        name: "Audio Control",
        level: "A",
        summary:
          "Auto-playing audio lasting over 3 seconds needs an accessible pause, stop, or mute control. Wayfinder detects unmuted autoplay media and exposes playback controls.",
      },
    ],
    preset: "media-hub",
    icon: VolumeX,
  },
  {
    id: "motor_tremor",
    category: "Motor",
    title: "Motor Tremor & Precision",
    reach: "Parkinson's, tremor & arthritis",
    detail: "Live oscillating cursor deflection that actually misclicks <24×24px tightly packed buttons.",
    wcag: "2.5.8 · 2.5.5",
    wcagDetails: [
      {
        code: "2.5.8",
        name: "Target Size (Minimum)",
        level: "AA",
        summary:
          "Pointer targets must be at least 24×24 CSS pixels (or adequately spaced) so hand tremor does not trigger adjacent actions. Wayfinder expands undersized, tightly packed controls.",
      },
      {
        code: "2.5.5",
        name: "Target Size (Enhanced)",
        level: "AAA",
        summary:
          "Recommended 44×44 CSS pixel tap and click targets for comfortable, error-free activation under severe tremor or arthritis. Wayfinder upgrades key buttons toward generous hit areas.",
      },
    ],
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
    wcagDetails: [
      {
        code: "2.1.2",
        name: "No Keyboard Trap",
        level: "A",
        summary:
          "Keyboard and single-switch users must never get locked inside a modal, cookie banner, or custom widget without an escape path. Wayfinder runs an active forward-Tab audit and heals focus traps.",
      },
      {
        code: "2.4.3",
        name: "Focus Order",
        level: "A",
        summary:
          "Sequential navigation must follow a logical, predictable order matching the visual flow. Wayfinder repairs broken tabindex jumps and unreachable hover-only menus.",
      },
    ],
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
    wcagDetails: [
      {
        code: "3.3.2",
        name: "Labels or Instructions",
        level: "A",
        summary:
          "Inputs need persistent visible labels and format guidance rather than disappearing placeholder text. Wayfinder converts placeholder-only forms into clearly labeled controls.",
      },
      {
        code: "1.4.12",
        name: "Text Spacing",
        level: "AA",
        summary:
          "Content must stay readable with increased line height, letter spacing, and word spacing to prevent visual crowding. Wayfinder relaxes dense typography and improves grouping.",
      },
    ],
    preset: "checkout",
    icon: Brain,
  },
  {
    id: "vestibular_motion",
    category: "Cognitive",
    title: "Vestibular & Motion Sensitivity",
    reach: "Vertigo, migraine & seizure risk",
    detail: "Tests prefers-reduced-motion: reduce live to catch infinite tickers and animations that ignore OS settings.",
    wcag: "2.3.3 · 2.2.2",
    wcagDetails: [
      {
        code: "2.3.3",
        name: "Animation from Interactions",
        level: "AAA",
        summary:
          "Non-essential motion animations triggered by scrolling or interaction must respect prefers-reduced-motion: reduce. Wayfinder emulates reduced motion live and quiets non-compliant animations.",
      },
      {
        code: "2.2.2",
        name: "Pause, Stop, Hide",
        level: "A",
        summary:
          "Moving, blinking, or auto-scrolling content (like tickers or carousels) lasting over 5 seconds must be pauseable or stoppable. Wayfinder halts runaway motion and adds pause controls.",
      },
    ],
    preset: "media-hub",
    icon: Wind,
  },
];

const BENCHMARKS = [
  {
    site: "Aurora Goods Checkout",
    persona: "Screen Reader",
    before: "Blocked · 0.4%",
    after: "Completed · 98.1%",
    fixed: "DOM 11 → 2 (−9)",
    note: "71.1s total · 267ms Decision 2 · self-check passed",
  },
  {
    site: "Metro Civic Portal",
    persona: "Color Blind (0.9)",
    before: "Blocked · 1.3%",
    after: "Completed · 99.1%",
    fixed: "6 WCAG barriers",
    note: "Hatching + ✓/✕ badges · 36px targets · Deut/Prot/Trit",
  },
  {
    site: "Nimbus SaaS Billing",
    persona: "Switch Access",
    before: "Blocked · 0.5%",
    after: "Completed · 92.0%",
    fixed: "6 WCAG barriers",
    note: "Active Tab audit caught cookie trap · hover menu healed",
  },
  {
    site: "Pulse Media Hub",
    persona: "Deaf / Motion / Reflow",
    before: "Blocked · 0.4%",
    after: "Completed · 98.7%",
    fixed: "DOM 9 → 1 (−8)",
    note: "3/3 new personas verified · 0 Repair Pass 2 retries",
  },
];

export function ShowcasePage({ onNavigate }: ShowcasePageProps) {
  const [activeWcagLens, setActiveWcagLens] = useState<DisabilityItem | null>(null);
  const wcagDialogRef = useRef<HTMLDialogElement | null>(null);
  const wcagTitleId = useId();

  useEffect(() => {
    const dlg = wcagDialogRef.current;
    if (!dlg) return;
    if (activeWcagLens && !dlg.open) {
      dlg.showModal();
    } else if (!activeWcagLens && dlg.open) {
      dlg.close();
    }
  }, [activeWcagLens]);

  useEffect(() => {
    const dlg = wcagDialogRef.current;
    if (!dlg || "closedBy" in HTMLDialogElement.prototype) return;
    // Test pointer coordinates rather than event.target so clicks on dialog padding do not dismiss.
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

  const go = (e: React.MouseEvent<HTMLAnchorElement>, path: RoutePath, query?: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    onNavigate(path, query);
  };

  const levelChipClass = (level: WcagCriterion["level"]) =>
    level === "AAA" ? "status-chip success" : level === "AA" ? "status-chip amber" : "status-chip cobalt";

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
                <strong>feel 10 disabilities</strong> inside a live Chromium stream, run an instant{" "}
                <strong>0-AI Quick WCAG 2.2 Scan</strong>, score barriers with Gemini Decision 2, patch the live DOM
                with Gemini 4 Neon, and prove the fix — or open a real GitHub Pull Request.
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
                <span className="status-chip amber">10 disability lenses</span>
                <span className="status-chip success">DOM 9 → 1 verified</span>
                <span className="status-chip cobalt">4 built-in demos</span>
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

        {/* 10-Disability Empathy Matrix */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Ten real accessibility lenses — try any one live</h2>
              <p>
                Click any Vision, Hearing, Motor, or Cognitive lens below to jump straight into the live Empathy Lab,
                or select its <strong>WCAG 2.2</strong> badge in the footer to learn the exact standards tested.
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
                    </div>
                    <h3>{d.title}</h3>
                    <p className="promo-reach">{d.reach}</p>
                    <p>{d.detail}</p>
                    <div className="disability-card-footer">
                      <button
                        type="button"
                        className="wcag-info-btn"
                        aria-haspopup="dialog"
                        onClick={() => setActiveWcagLens(d)}
                      >
                        <Info size={13} aria-hidden="true" />
                        <span className="wcag-info-label">WCAG 2.2</span>
                        <span className="mono wcag-info-codes">{d.wcag}</span>
                        <span className="visually-hidden"> — explain criteria for {d.title}</span>
                      </button>
                      <a
                        href={href}
                        className="card-cta-link"
                        onClick={(e) => go(e, "/studio", `?persona=${d.id}&preset=${d.preset}`)}
                      >
                        <span>Try this lens live</span>
                        <ArrowRight size={14} aria-hidden="true" />
                      </a>
                    </div>
                  </article>
                );
              })}
            </div>
          </div>
        </section>

        {/* Compact Business & Legal Case Band */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Why accessibility is good business — not just good ethics</h2>
              <p>
                Inaccessible apps quietly turn away a $13T+ market while creating urgent legal exposure in both the
                U.S. and EU.
              </p>
            </div>

            <div className="impact-kpi-grid">
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">$13T–$18.3T</span>
                <h3>Global Spending Power</h3>
                <p>1.3B disabled consumers (1 in 6, WHO) &amp; households — ~75% abandon broken sites.</p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">95.9%</span>
                <h3>Top 1M Sites Still Fail</h3>
                <p>WebAIM Million 2026: 56.1 avg WCAG errors/page — mostly 6 fixable patterns.</p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">5,114</span>
                <h3>US ADA Lawsuits (2025)</h3>
                <p>$25K–$75K+ SMB cost; 22–28% already had overlay widgets (UsableNet · FTC $1M order).</p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">Now / Apr 2027</span>
                <h3>Mandatory Deadlines</h3>
                <p>EU Accessibility Act enforced June 2025; US DOJ Title II hits April 26, 2027.</p>
              </article>
            </div>

            <div style={{ marginTop: 18 }}>
              <a
                href="/impact"
                className="btn-secondary promo-btn-lg"
                style={{ textDecoration: "none", display: "inline-flex", alignItems: "center", gap: 8 }}
                onClick={(e) => go(e, "/impact")}
              >
                <span>Read the full Business Case, Sources &amp; Fix Guide</span>
                <ArrowRight size={15} aria-hidden="true" />
              </a>
            </div>
          </div>
        </section>

        {/* Verified Cloud Run Benchmarks */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Measured live on real Gemini 2026 models</h2>
              <p>
                All <strong>10/10 disability lenses</strong> verified end-to-end (0 JS patch errors), and Wayfinder
                itself passes <strong>0 axe-core violations</strong> across 40 matrix cells + 7 interactive E2E checks.
              </p>
            </div>

            <div className="two-col-grid">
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
              <p>Test one of our four built-in apps or paste any public URL — no sign-up, zero paywall.</p>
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

      <dialog
        ref={wcagDialogRef}
        className="pr-dialog wcag-dialog"
        aria-labelledby={wcagTitleId}
        {...({ closedby: "any" } as Record<string, string>)}
        onClose={(e) => {
          e.currentTarget.returnValue = "";
          setActiveWcagLens(null);
        }}
      >
        <div className="dialog-head">
          <div className="wcag-dialog-heading">
            {activeWcagLens && (
              <span className="status-chip cobalt" style={{ alignSelf: "flex-start" }}>
                <activeWcagLens.icon size={12} aria-hidden="true" />
                {activeWcagLens.category} lens
              </span>
            )}
            <h2 id={wcagTitleId}>
              {activeWcagLens ? `${activeWcagLens.title} — WCAG 2.2` : "WCAG 2.2 Criteria"}
            </h2>
          </div>
          <button
            type="button"
            className="icon-btn"
            aria-label="Close WCAG criteria explanation"
            onClick={() => wcagDialogRef.current?.close()}
          >
            <X size={16} aria-hidden="true" />
          </button>
        </div>

        {activeWcagLens && (
          <div className="dialog-body">
            <div className="wcag-intro-box">
              <strong>WCAG 2.2</strong> (<em>Web Content Accessibility Guidelines 2.2</em>, W3C) is the global
              standard for accessible web apps. Criteria are grouped by conformance tier:{" "}
              <strong>Level A</strong> (essential baseline), <strong>Level AA</strong> (standard legal &amp;
              product compliance), and <strong>Level AAA</strong> (enhanced accessibility).
            </div>

            <ul className="wcag-rule-list">
              {activeWcagLens.wcagDetails.map((c) => (
                <li key={c.code} className="wcag-rule-item">
                  <div className="wcag-rule-head">
                    <div className="wcag-rule-title-group">
                      <span className="mono wcag-rule-code">WCAG {c.code}</span>
                      <h3 className="wcag-rule-name">{c.name}</h3>
                    </div>
                    <span className={levelChipClass(c.level)}>Level {c.level}</span>
                  </div>
                  <p className="wcag-rule-summary">{c.summary}</p>
                </li>
              ))}
            </ul>

            <div className="wcag-dialog-footer">
              <a
                href="https://www.w3.org/TR/WCAG22/"
                target="_blank"
                rel="noreferrer"
                className="wcag-spec-link"
              >
                <span>W3C WCAG 2.2 spec</span>
                <ExternalLink size={12} aria-hidden="true" />
              </a>
              <div className="wcag-dialog-actions">
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => wcagDialogRef.current?.close()}
                >
                  Close
                </button>
                <a
                  href={`/studio?persona=${activeWcagLens.id}&preset=${activeWcagLens.preset}`}
                  className="primary-cta"
                  onClick={(e) => {
                    const lens = activeWcagLens;
                    wcagDialogRef.current?.close();
                    go(e, "/studio", `?persona=${lens.id}&preset=${lens.preset}`);
                  }}
                >
                  <span>Try this lens live</span>
                  <ArrowRight size={14} aria-hidden="true" />
                </a>
              </div>
            </div>
          </div>
        )}
      </dialog>
    </div>
  );
}
