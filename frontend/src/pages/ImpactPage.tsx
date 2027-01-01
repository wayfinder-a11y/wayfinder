import {
  AlertTriangle,
  ArrowRight,
  Download,
  ExternalLink,
  Gavel,
  Play,
  ShieldAlert,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";
import type { PersonaId } from "../types";

interface ImpactPageProps {
  onNavigate: (path: RoutePath, query?: string) => void;
}

const BARRIER_FIX_GUIDE: {
  barrier: string;
  prevalence: string;
  wcag: string;
  detect: string;
  fix: string;
  persona: PersonaId;
  preset: string;
}[] = [
  {
    barrier: "Low-Contrast Text",
    prevalence: "~79–84% of top 1M home pages (WebAIM #1)",
    wcag: "1.4.3 (AA)",
    detect: "Deterministic luminance probe flags text below 4.5:1 (3:1 large) + cataract-blur Gemini Computer Use run.",
    fix: "Live Surgery raises foreground/background contrast safely, PR updates source CSS, Extension v2.0 applies instant contrast boost.",
    persona: "low_vision",
    preset: "checkout",
  },
  {
    barrier: "Missing Alt Text & Unlabeled Icons",
    prevalence: "Top 2 WebAIM failure · ~43M blind users globally",
    wcag: "1.1.1 / 4.1.2 (A)",
    detect: "DOM probe detects visible <img> without alt and empty/symbol-only buttons (×, ›, icon buttons) using the A11y Tree.",
    fix: "Gemini 4 Neon injects descriptive aria-label/alt in live DOM & PR; Extension v2.0 'Describe Images & Icons' labels any broken page on demand.",
    persona: "screen_reader",
    preset: "checkout",
  },
  {
    barrier: "Unlabeled Form Inputs",
    prevalence: "Top 3 WebAIM failure · 15–20% cognitive/dyslexia reach",
    wcag: "3.3.2 / 1.3.1 (A)",
    detect: "Finds placeholder-only inputs lacking <label for> or aria-label, plus missing error identification.",
    fix: "Injects persistent visible labels, aria-invalid/aria-describedby errors, and Extension v2.0 'Simplify Selection / Form' explains fields in plain English.",
    persona: "cognitive_dyslexia",
    preset: "checkout",
  },
  {
    barrier: "Keyboard Traps & Empty Non-Semantic Buttons",
    prevalence: "Blocks screen-reader, ALS & power keyboard users",
    wcag: "2.1.1 / 2.1.2 (A)",
    detect: "Active forward-Tab keyboard audit catches trapped modals/cookie banners, skipped clickable <div>s, and positive tabindex jumps.",
    fix: "Converts click-only divs into role='button' tabindex='0' with Enter/Space handlers + Escape dismissal; Extension v2.0 includes an instant 'Escape Focus Trap' hotkey.",
    persona: "switch_access",
    preset: "saas-billing",
  },
  {
    barrier: "Tiny <24×24px Targets & Tremor Slips",
    prevalence: "Impacts aging 60+, Parkinson's, arthritis & mobile thumbs",
    wcag: "2.5.8 (AA) / 2.5.5 (AAA)",
    detect: "Bounding-box audit catches undersized/crowded controls; Motor Tremor simulator physically oscillates the cursor and logs misclicks.",
    fix: "Expands targets to ≥36–44px with safe spacing in Studio PRs; Extension v2.0 enlarges controls + adds a 350ms Tremor Click Guard debounce.",
    persona: "motor_tremor",
    preset: "civic-portal",
  },
  {
    barrier: "Color-Only Status & Error Cues",
    prevalence: "~300M people (1 in 12 men, 1 in 200 women)",
    wcag: "1.4.1 / 3.3.1 (A)",
    detect: "Viénot/Machado Deuteranopia, Protanopia, and Tritanopia matrices collapse red/green dots and borders live.",
    fix: "Adds ✓/✕ icons, hatching patterns, and text labels in PRs; Extension v2.0 applies inverse Daltonization SVG filters on any site.",
    persona: "color_blind",
    preset: "civic-portal",
  },
  {
    barrier: "Uncaptioned Autoplay Video & Sound-Only Alerts",
    prevalence: "1.5B hearing loss today (430M disabling) → 2.5B by 2050",
    wcag: "1.2.2 / 1.4.2 (A)",
    detect: "Checks <video>/<audio> for missing caption <track>s, missing controls, and unmuted autoplay.",
    fix: "Exposes media controls, adds caption placeholders/visual alert banners; Extension v2.0 auto-reveals controls + shows a live Audio Alert Banner.",
    persona: "deaf_hard_of_hearing",
    preset: "media-hub",
  },
  {
    barrier: "Unstoppable Animations & Vestibular Triggers",
    prevalence: "15–35% of adults experience vestibular dysfunction",
    wcag: "2.3.3 (AAA) / 2.2.2 (A)",
    detect: "Emulates prefers-reduced-motion: reduce live to catch infinite CSS animations, tickers, and marquees ignoring OS settings.",
    fix: "Wraps motion in reduced-motion guards and adds Pause/Stop controls; Extension v2.0 freezes distracting animations on load.",
    persona: "vestibular_motion",
    preset: "media-hub",
  },
  {
    barrier: "Horizontal Overflow, Broken Headings & Missing lang",
    prevalence: "Missing lang is a top-6 WebAIM failure; blocks zoom users",
    wcag: "1.4.10 (AA) / 3.1.1 (A)",
    detect: "Runs a live 640px reflow overflow audit, heading hierarchy check (honoring aria-level), duplicate ID check, and open Shadow DOM probe.",
    fix: "Fixes rigid widths for clean 200% zoom reflow, repairs heading order, and restores lang so screen readers use the right voice.",
    persona: "magnifier_reflow",
    preset: "media-hub",
  },
];

const SOURCES: { title: string; org: string; note: string; url: string }[] = [
  {
    title: "Disability Fact Sheet (1.3B people / 16%)",
    org: "World Health Organization",
    note: "Global baseline prevalence and aging/chronic-disease growth.",
    url: "https://www.who.int/news-room/fact-sheets/detail/disability-and-health",
  },
  {
    title: "Blindness and Vision Impairment (2.2B globally)",
    org: "World Health Organization",
    note: "Near/distance impairment prevalence and aging risk factors.",
    url: "https://www.who.int/news-room/fact-sheets/detail/blindness-and-vision-impairment",
  },
  {
    title: "Deafness and Hearing Loss (1.5B today → 2.5B by 2050)",
    org: "World Health Organization",
    note: "430M disabling hearing loss; 700M projected to need rehabilitation.",
    url: "https://www.who.int/news-room/fact-sheets/detail/deafness-and-hearing-loss",
  },
  {
    title: "The WebAIM Million (Top 1,000,000 Home Pages)",
    org: "WebAIM",
    note: "2026: 95.9% failed WCAG 2 A/AA (56.1 avg errors/page); 2025: 94.8% (51 errors).",
    url: "https://webaim.org/projects/million/",
  },
  {
    title: "Digital Accessibility Lawsuit Reports (5,114 in 2025)",
    org: "UsableNet",
    note: "3,210 federal + 1,904 state cases; 22–28% of sued sites had overlay widgets.",
    url: "https://blog.usablenet.com/",
  },
  {
    title: "FTC Order Against accessiBe ($1M Settlement)",
    org: "U.S. Federal Trade Commission",
    note: "Bars deceptive claims that automated one-line JS overlays guarantee WCAG compliance.",
    url: "https://www.ftc.gov/news-events/news/press-releases/2025/01/ftc-order-requires-online-marketer-pay-1-million-deceptive-claims-its-ai-product-could-make-websites",
  },
  {
    title: "European Accessibility Act (Directive 2019/882)",
    org: "European Commission",
    note: "Mandatory enforcement began June 28, 2025 across all 27 EU member states (EN 301 549 / WCAG 2.1 AA).",
    url: "https://ec.europa.eu/social/main.jsp?catId=1202",
  },
  {
    title: "ADA Title II Web & Mobile App Rule",
    org: "U.S. Department of Justice",
    note: "Requires WCAG 2.1 AA for state/local public entities (April 26, 2027 large / April 26, 2028 small).",
    url: "https://www.ada.gov/resources/2024-03-08-web-rule/",
  },
  {
    title: "Click-Away Pound & The Purple Pound",
    org: "Click-Away Pound",
    note: "Tracks £17.1B+ UK online abandonment from inaccessible sites (~75% walk away).",
    url: "https://clickawaypound.com/",
  },
  {
    title: "Web Content Accessibility Guidelines (WCAG) 2.2",
    org: "W3C WAI",
    note: "The international technical standard covering Level A, AA, and AAA success criteria.",
    url: "https://www.w3.org/TR/WCAG22/",
  },
];

export function ImpactPage({ onNavigate }: ImpactPageProps) {
  const go = (e: React.MouseEvent<HTMLAnchorElement>, path: RoutePath, query?: string) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    onNavigate(path, query);
  };

  return (
    <div className="promo-page">
      <main id="main-stage" tabIndex={-1}>
        <section className="promo-subhero">
          <div className="promo-container">
            <span className="status-chip amber promo-eyebrow">
              BUSINESS &amp; LEGAL CASE · 2025–2027 DATA
            </span>
            <h1 className="promo-h1" style={{ maxWidth: "24ch" }}>
              Why fixing accessibility pays for itself — fast.
            </h1>
            <p className="promo-lead" style={{ maxWidth: "70ch" }}>
              Accessibility is not a charity checklist. Between a <strong>$13T–$18.3T</strong> global spending
              demographic, <strong>5,114 annual US lawsuits</strong>, mandatory EU/US compliance deadlines, and a
              web where <strong>95.9% of home pages still fail WCAG 2</strong>, inaccessible software actively leaks
              revenue and invites legal risk every day.
            </p>
            <div className="promo-cta-row">
              <a href="/studio" className="primary-cta promo-btn-lg" onClick={(e) => go(e, "/studio")}>
                <Play size={16} aria-hidden="true" />
                <span>Launch Live Studio</span>
              </a>
              <a href="/extension" className="btn-secondary promo-btn-lg" onClick={(e) => go(e, "/extension")}>
                <Download size={15} aria-hidden="true" />
                <span>Get Assistive Extension v2.0</span>
              </a>
            </div>
          </div>
        </section>

        {/* 1. Revenue & Market Opportunity */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>1. The Revenue Side: A $13T–$18.3T Market You Cannot Afford to Block</h2>
              <p>
                Disabilities scale sharply with age — meaning the fastest-growing segment of excluded users overlaps
                directly with the 50+ demographic holding the largest share of household discretionary wealth.
              </p>
            </div>

            <div className="impact-kpi-grid">
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">$13T–$18.3T</span>
                <h3>Global Spending Power</h3>
                <p>
                  Annual disposable income of disabled people worldwide (WEF / Valuable 500), scaling to $18.3T with
                  friends &amp; family who choose inclusive brands (Return on Disability Group).
                </p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">1.3B (1 in 6)</span>
                <h3>People With Disabilities</h3>
                <p>
                  Global WHO baseline (16% of humanity). In the U.S., the CDC counts <strong>70M+ adults</strong>{" "}
                  (&gt;1 in 4) living with a disability.
                </p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">~75% Leave</span>
                <h3>Click-Away Abandonment</h3>
                <p>
                  Roughly 3 in 4 disabled shoppers abandon sites with friction — driving{" "}
                  <strong>£17.1B+ in lost UK e-commerce revenue</strong> out of the £274B UK Purple Pound.
                </p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">~$1B → $2B+</span>
                <h3>Accessibility Software Market</h3>
                <p>
                  Standalone compliance tooling grows at 7–9% CAGR inside QA &amp; DevSecOps budgets — plus{" "}
                  <strong>90%+ of UX leaders</strong> report curb-cut gains in SEO, mobile UX &amp; conversion.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* 2. Legal Risk & Deadlines + Why Overlays Fail */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>2. Hard Legal Deadlines — And Why Quick-Fix Overlays Fail</h2>
              <p>
                Enforcement shifted from “best practice” to binding deadlines in both Europe and the United States.
              </p>
            </div>

            <div className="three-col-grid">
              <article className="promo-card">
                <Gavel size={22} className="amber-icon" aria-hidden="true" />
                <h3>U.S. ADA Lawsuits (5,114 in 2025)</h3>
                <p>
                  UsableNet tracked <strong>5,114 digital accessibility lawsuits</strong> in 2025 (3,210 federal +
                  1,904 state, ~20% YoY increase). Typical SMB cost per demand letter or settlement:{" "}
                  <strong>$25,000–$75,000+</strong> in legal fees and mandatory remediation.
                </p>
              </article>
              <article className="promo-card">
                <TrendingUp size={22} className="cobalt-icon" aria-hidden="true" />
                <h3>EU Accessibility Act (In Force)</h3>
                <p>
                  Mandatory across all 27 EU member states since <strong>June 28, 2025</strong> for e-commerce,
                  banking, SaaS, ticketing, and consumer tech (~450M consumers), referencing EN 301 549 /{" "}
                  <strong>WCAG 2.1 AA</strong> with national fines and market-ban powers.
                </p>
              </article>
              <article className="promo-card">
                <AlertTriangle size={22} className="amber-icon" aria-hidden="true" />
                <h3>DOJ ADA Title II (April 2027)</h3>
                <p>
                  U.S. states, cities, and public universities must conform to <strong>WCAG 2.1 AA</strong> by{" "}
                  <strong>April 26, 2027</strong> (population ≥50,000) under the April 2026 IFR, and{" "}
                  <strong>April 26, 2028</strong> for smaller entities.
                </p>
              </article>
            </div>

            <div className="two-col-grid" style={{ marginTop: 18 }}>
              <article className="promo-card impact-callout-bad">
                <div className="card-top-row">
                  <span className="status-chip danger">
                    <ShieldAlert size={12} aria-hidden="true" />
                    Why Site-Owner Overlays Fail
                  </span>
                </div>
                <h3>22–28% of sued websites already had an overlay installed</h3>
                <p>
                  Plaintiff firms routinely target sites running one-line JS accessibility widgets because they fail
                  to fix broken source HTML, focus traps, and form labels. In 2025, the{" "}
                  <strong>FTC ordered accessiBe to pay $1,000,000</strong> over deceptive compliance-guarantee claims.
                </p>
              </article>

              <article className="promo-card impact-callout-good">
                <div className="card-top-row">
                  <span className="status-chip success">
                    <ShieldCheck size={12} aria-hidden="true" />
                    Wayfinder&apos;s Two-Sided Model
                  </span>
                </div>
                <h3>Real GitHub PRs for teams + User-Owned Aid for disabled users</h3>
                <p>
                  In <strong>/studio</strong>, businesses replace $15K–$50K manual audits with 2-minute live tests
                  and <strong>verified source-code Pull Requests</strong>. Meanwhile, because{" "}
                  <strong>95.9% of sites are still broken today</strong>, our opt-in{" "}
                  <strong>Wayfinder Shield v2.0 extension</strong> gives disabled users immediate relief on any site.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* 3. Every Barrier & How Wayfinder Fixes It */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>3. The Top Web Failures — And Exactly How Wayfinder Fixes Each One</h2>
              <p>
                In the <strong>2026 WebAIM Million</strong>, 95.9% of the top 1,000,000 home pages failed WCAG 2 A/AA
                (56.1 errors on average) — and ~96% of all errors trace back to the exact barriers below.
              </p>
            </div>

            <div className="arch-table-wrap">
              <table className="arch-table impact-fix-table">
                <caption className="visually-hidden">
                  Major accessibility barriers, prevalence, WCAG criteria, detection method, and Wayfinder remediation
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Barrier &amp; Reach</th>
                    <th scope="col">WCAG</th>
                    <th scope="col">How Wayfinder Detects It</th>
                    <th scope="col">How We Fix It (Studio PR + Extension v2.0)</th>
                    <th scope="col">Demo</th>
                  </tr>
                </thead>
                <tbody>
                  {BARRIER_FIX_GUIDE.map((row) => (
                    <tr key={row.barrier}>
                      <th scope="row">
                        <strong>{row.barrier}</strong>
                        <span className="impact-sub">{row.prevalence}</span>
                      </th>
                      <td className="mono" style={{ whiteSpace: "nowrap" }}>{row.wcag}</td>
                      <td>{row.detect}</td>
                      <td>{row.fix}</td>
                      <td style={{ whiteSpace: "nowrap" }}>
                        <a
                          href={`/studio?persona=${row.persona}&preset=${row.preset}`}
                          className="card-cta-link"
                          style={{ marginTop: 0, paddingTop: 0 }}
                          onClick={(e) => go(e, "/studio", `?persona=${row.persona}&preset=${row.preset}`)}
                        >
                          <span>Try live</span>
                          <ArrowRight size={13} aria-hidden="true" />
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        {/* 4. Primary Sources */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Sources &amp; Primary References</h2>
              <p>Every statistic on this page traces back to public health bodies, regulators, or primary tracking reports.</p>
            </div>

            <div className="two-col-grid">
              {SOURCES.map((src) => (
                <a
                  key={src.url}
                  href={src.url}
                  target="_blank"
                  rel="noreferrer"
                  className="promo-card impact-source-card"
                >
                  <div className="card-top-row">
                    <span className="status-chip cobalt">{src.org}</span>
                    <ExternalLink size={14} className="cobalt-icon" aria-hidden="true" />
                  </div>
                  <h3>{src.title}</h3>
                  <p>{src.note}</p>
                </a>
              ))}
            </div>
          </div>
        </section>
      </main>

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
