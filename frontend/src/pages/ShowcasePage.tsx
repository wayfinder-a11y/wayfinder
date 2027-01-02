import { useEffect, useId, useRef, useState } from "react";
import {
  ArrowRight,
  Brain,
  CircleDot,
  ExternalLink,
  Eye,
  GitPullRequest,
  Hand,
  Info,
  Keyboard,
  Mic,
  Zap,
  Palette,
  Play,
  ToggleRight,
  VolumeX,
  Wind,
  Wrench,
  X,
  ZoomIn,
} from "lucide-react";
import { HeroLens } from "../components/HeroLens";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";
import type { PersonaId } from "../types";

interface ShowcasePageProps {
  onWatchStory: () => void;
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
    reach: "~43M blind people worldwide",
    detail: "Gemini gets no picture. It reads the accessibility tree, like a screen reader does, and uses only the keyboard.",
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
    reach: "~295M with moderate or severe impairment",
    detail: "The page is blurred and pale, as with a cataract. A magnifier follows your pointer.",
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
    title: "Color Blindness (green, red, or blue)",
    reach: "~300M people worldwide",
    detail: "Three types of color blindness from a published vision model (Machado 2009). Signals that use only color disappear.",
    wcag: "1.4.1 · 3.3.1",
    wcagDetails: [
      {
        code: "1.4.1",
        name: "Use of Color",
        level: "A",
        summary:
          "Color must never be the only visual means of conveying status, required fields, or actions. Wayfinder tests Deuteranopia, Protanopia, and Tritanopia, then adds ✓, ✕, or a word next to the color.",
      },
      {
        code: "3.3.1",
        name: "Error Identification",
        level: "A",
        summary:
          "Form validation errors must be described clearly in text rather than relying on red borders alone. Wayfinder adds visible labels that stay when you type.",
      },
    ],
    preset: "civic-portal",
    icon: Palette,
  },
  {
    id: "tunnel_vision",
    category: "Vision",
    title: "Tunnel Vision & Center Loss",
    reach: "Glaucoma & macular degeneration",
    detail: "You see only a small circle around your pointer. Or change the mode: a gray patch covers the exact point that you look at.",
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
    detail: "The page is enlarged, and only a part of it fits. Wayfinder also measures what gets cut off in a narrow window.",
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
    detail: "There is no sound. Videos without captions and alerts that only make a noise become barriers.",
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
    detail: "The pointer shakes, and real clicks miss small buttons that are close together.",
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
          "Recommended 44×44 CSS pixel tap and click targets for comfortable, error-free activation under severe tremor or arthritis. Wayfinder makes small buttons larger, usually 32×32 px or more.",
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
    detail: "One switch moves forward through the page, and one selects. You cannot go back and you have no mouse.",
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
    id: "voice_control",
    category: "Motor",
    title: "Voice Control",
    reach: "Spinal cord injury, RSI & arthritis",
    detail: "You speak the words that you see. A button ignores you when its hidden name is different from its text.",
    wcag: "2.5.3 · 4.1.2",
    wcagDetails: [
      {
        code: "2.5.3",
        name: "Label in Name",
        level: "A",
        summary:
          "The accessible name of a control must contain the text that people see on it. Wayfinder compares the two for each control and corrects the hidden name.",
      },
      {
        code: "4.1.2",
        name: "Name, Role, Value",
        level: "A",
        summary:
          "Voice control software finds only elements with a control role and a name. Wayfinder gives clickable boxes a real role and a name.",
      },
    ],
    preset: "saas-billing",
    icon: Mic,
  },
  {
    id: "cognitive_dyslexia",
    category: "Cognitive",
    title: "Cognitive & Dyslexia Load",
    reach: "Up to 1 in 10 people have dyslexia (estimate)",
    detail: "Letters crowd together, and form hints disappear when you type. A reading ruler can help.",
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
    id: "photosensitive_epilepsy",
    category: "Neurological",
    title: "Photosensitive Epilepsy",
    reach: "Seizure risk from fast flashes",
    detail: "Wayfinder measures how fast an animation flashes, and covers the area. It holds these animations in every lens.",
    wcag: "2.3.1 · 2.2.2",
    wcagDetails: [
      {
        code: "2.3.1",
        name: "Three Flashes or Below Threshold",
        level: "A",
        summary:
          "Large content must not flash more than three times in one second. Wayfinder reads the animation in memory, counts the changes in light, and holds the animation when it starts. It does not measure videos or GIF files.",
      },
      {
        code: "2.2.2",
        name: "Pause, Stop, Hide",
        level: "A",
        summary: "A person must be able to stop content that blinks for more than five seconds. The repair makes the content static.",
      },
    ],
    preset: "media-hub",
    icon: Zap,
  },
  {
    id: "vestibular_motion",
    category: "Cognitive",
    title: "Vestibular & Motion Sensitivity",
    reach: "Vertigo & dizziness from motion",
    detail: "The system setting for less motion is on. Wayfinder finds the animations that ignore it.",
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
          "Moving, blinking, or auto-scrolling content (like tickers or carousels) lasting over 5 seconds must be pauseable or stoppable. Wayfinder stops the motion. It does not add a pause button.",
      },
    ],
    preset: "media-hub",
    icon: Wind,
  },
];

// 39 live runs on 2027-01-02: scripts/benchmark_personas.py --repeat 3
const BENCHMARKS = [
  {
    site: "Aurora Goods Checkout",
    lenses: "Screen reader, low vision, tunnel vision, center loss, dyslexia",
    runs: 15,
    before: 12,
    findings: "11 → 0",
    note: "With the keyboard, the simulated user can now close the pop-up and place the order.",
  },
  {
    site: "Metro Civic Portal",
    lenses: "Color blind, motor tremor",
    runs: 6,
    before: 5,
    findings: "16 → 0",
    note: "Dates got larger buttons and a check mark or a cross.",
  },
  {
    site: "Nimbus SaaS Billing",
    lenses: "Switch access, voice control",
    runs: 6,
    before: 0,
    findings: "7 → 0",
    note: "The keyboard can now leave the cookie notice and open the menu.",
  },
  {
    site: "Pulse Media Hub",
    lenses: "Deaf, motion, epilepsy, 200% zoom",
    runs: 12,
    before: 9,
    findings: "12 → 1",
    note: "The open item is a video without captions. Only a person can write real captions.",
  },
];

export function ShowcasePage({ onNavigate, onWatchStory }: ShowcasePageProps) {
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
                LIVE ACCESSIBILITY TESTING WITH GEMINI
              </span>
              <h1 className="promo-h1">
                See where your site stops disabled visitors. Then watch Gemini repair it.
              </h1>
              <p className="promo-lead">
                Gemini gets a task on a live page and the limits of a disability. It shows where it gets stuck, repairs the
                page, and does the same task again. You can try the page yourself through <strong>12 disability lenses</strong>,
                and take the change as a pull request.
              </p>

              <div className="promo-cta-row">
                <button type="button" className="primary-cta promo-btn-lg" onClick={onWatchStory}>
                  <Play size={16} aria-hidden="true" />
                  <span>Watch Gemini try it (70 seconds)</span>
                </button>
                <a href="/studio" className="btn-secondary promo-btn-lg" onClick={(e) => go(e, "/studio")}>
                  <span>Open the studio</span>
                  <ArrowRight size={15} aria-hidden="true" />
                </a>
              </div>

              <div className="proof-pill-row" aria-label="Key facts">
                <span className="status-chip amber">Works on public web pages</span>
                <span className="status-chip success">Each repair is tested again</span>
                <span className="status-chip cobalt">No account needed</span>
              </div>
            </div>

            <div className="promo-hero-media">
              <HeroLens />
            </div>
          </div>
        </section>

        {/* 3-Act Closed Loop */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Try it, repair it, prove it</h2>
              <p>
                Wayfinder works in a real browser. The lens changes what Gemini can see or do, so Gemini meets the
                same barriers as your visitors.
              </p>
            </div>

            <div className="three-col-grid">
              <article className="promo-card">
                <span className="promo-step-num mono">01</span>
                <Eye size={22} className="promo-card-icon cobalt-icon" aria-hidden="true" />
                <h3>Use the page yourself</h3>
                <p>
                  Open a live page through a lens and try to finish a task. Your pointer shakes, the edges go dark, or
                  the picture disappears and only the keyboard works. This part needs no AI.
                </p>
              </article>

              <article className="promo-card">
                <span className="promo-step-num mono">02</span>
                <Wrench size={22} className="promo-card-icon emerald-icon" aria-hidden="true" />
                <h3>Gemini tries, then repairs</h3>
                <p>
                  Gemini Helium tries the same task through the same lens and says where it gets stuck. Gemini
                  then writes a small patch. A safety filter checks the patch before it goes into the page.
                </p>
              </article>

              <article className="promo-card">
                <span className="promo-step-num mono">03</span>
                <GitPullRequest size={22} className="promo-card-icon amber-icon" aria-hidden="true" />
                <h3>The same task proves the repair</h3>
                <p>
                  Wayfinder loads the page again with the patch, and Gemini repeats the task. The result lists what is
                  fixed and what is still open. You can send the source change to GitHub as a pull request.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* Lenses */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Twelve lenses to try on a live page</h2>
              <p>
                Each lens opens in the studio with a page that shows the problem. The <strong>WCAG 2.2</strong> button
                explains the rules behind it. A lens shows barriers. It does not show what it is like to have a disability, so
                test with disabled people too.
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
                        <span className="visually-hidden">: {d.title}</span>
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
              <h2>Accessibility is also good business</h2>
              <p>
                A site that people cannot use loses customers, and it can break the law in the U.S. and the EU.
              </p>
            </div>

            <div className="impact-kpi-grid">
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">1 in 6</span>
                <h3>People with a significant disability</h3>
                <p>
                  That is 1.3 billion people (WHO).
                </p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">95.9%</span>
                <h3>Home pages with errors</h3>
                <p>
                  Of the top million, with 56 errors on average (WebAIM, 2026).
                </p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">69%</span>
                <h3>Leave a site that is difficult to use</h3>
                <p>
                  UK survey of people with access needs (Click-Away Pound, 2019).
                </p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">Apr 26, 2027</span>
                <h3>The next date in U.S. law</h3>
                <p>
                  Then the sites of states and cities with 50,000 people or more must follow WCAG 2.1 AA. In the EU, the
                  Accessibility Act applies since June 2025.
                </p>
              </article>
            </div>

            <div style={{ marginTop: 18 }}>
              <a
                href="/impact"
                className="btn-secondary promo-btn-lg"
                style={{ textDecoration: "none", display: "inline-flex", alignItems: "center", gap: 8 }}
                onClick={(e) => go(e, "/impact")}
              >
                <span>See the numbers and their sources</span>
                <ArrowRight size={15} aria-hidden="true" />
              </a>
            </div>
          </div>
        </section>

        {/* Verified Cloud Run Benchmarks */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>39 live runs, 39 tasks completed</h2>
              <p>
                We ran all 12 lenses three times each on the demo pages with the live Gemini models, and both modes of the
                Tunnel Vision lens. Before the repair, the simulated user
                was blocked in 13 runs. After the repair, the user completed the task in all 39. The largest change
                is with Screen Reader, Switch Access, and Voice Control: from 0 of 9 tasks to 9 of 9. The findings went from 447 to
                12, and all 12 are missing captions.
              </p>
            </div>

            <div className="two-col-grid">
              {BENCHMARKS.map((b) => (
                <article key={b.site} className="promo-card benchmark-card">
                  <h3>{b.site}</h3>
                  <p>{b.lenses}</p>
                  <div className="proof-grid">
                    <div className="proof-metric">
                      <span className="label">Tasks completed, before → after</span>
                      <span className="val">
                        {b.before} → {b.runs} of {b.runs}
                      </span>
                    </div>
                    <div className="proof-metric">
                      <span className="label">Problems found per run</span>
                      <span className="val">{b.findings}</span>
                    </div>
                  </div>
                  <p>{b.note}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Bottom CTA */}
        <section className="promo-section promo-cta-band">
          <div className="promo-container promo-cta-band-inner">
            <div>
              <h2>Find the first barrier on your page</h2>
              <p>Use one of the four demo pages, or enter the address of a public page. It is free, and you need no account.</p>
            </div>
            <div className="promo-cta-row">
              <a href="/studio" className="primary-cta promo-btn-lg" onClick={(e) => go(e, "/studio")}>
                <Play size={16} aria-hidden="true" />
                <span>Test your own page</span>
              </a>
              <a
                href="/extension"
                className="btn-secondary promo-btn-lg"
                onClick={(e) => go(e, "/extension")}
              >
                <span>Get the Chrome extension</span>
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
                  <span className="visually-hidden">: {activeWcagLens.title}</span>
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
