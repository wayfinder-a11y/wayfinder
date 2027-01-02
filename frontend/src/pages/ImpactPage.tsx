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
    barrier: "Faint text",
    prevalence: "83.9% of the top million home pages (WebAIM, 2026)",
    wcag: "1.4.3 (AA)",
    detect: "Wayfinder measures the contrast of each text. Normal text needs 4.5:1, and large text needs 3:1.",
    fix: "The text gets the nearest color that people can read. The extension shows the text under the pointer in large letters, and draws a thick focus ring.",
    persona: "low_vision",
    preset: "checkout",
  },
  {
    barrier: "Images and icon buttons without a name",
    prevalence: "53.1% of home pages have images without a text (WebAIM, 2026)",
    wcag: "1.1.1 / 4.1.2 (A)",
    detect: "Images without a text, and buttons that show only a sign, for example × or ›.",
    fix: "The repair adds a name. Check each picture text yourself, because Gemini can describe a picture in a wrong way. The extension describes images on any page when you ask.",
    persona: "screen_reader",
    preset: "checkout",
  },
  {
    barrier: "Form fields without a label",
    prevalence: "51% of home pages (WebAIM, 2026)",
    wcag: "3.3.2 / 1.3.1 (A)",
    detect: "Fields without a label, and fields that have only a hint inside.",
    fix: "The repair adds a visible label that stays when you type. The extension explains a form in plain words.",
    persona: "cognitive_dyslexia",
    preset: "checkout",
  },
  {
    barrier: "The keyboard gets stuck, or cannot reach a button",
    prevalence: "Stops people who use a keyboard, a screen reader, or a switch",
    wcag: "2.1.1 / 2.1.2 (A)",
    detect: "Wayfinder presses the Tab key up to 40 times. It also looks for boxes that react only to a mouse.",
    fix: "These boxes become real buttons that react to Enter and Space, and the trap is opened. In the extension, Alt+Shift+E moves the focus out of a trap.",
    persona: "switch_access",
    preset: "saas-billing",
  },
  {
    barrier: "Small buttons",
    prevalence: "Hard to hit with a tremor, with arthritis, or with a thumb on a phone",
    wcag: "2.5.8 (AA) / 2.5.5 (AAA)",
    detect: "Buttons smaller than 24×24 px without enough space around them. The Motor Tremor lens shakes the pointer and shows each miss.",
    fix: "Larger buttons, usually 32×32 px or more. The extension makes them 36 px or more, and it can ignore a second click that comes too fast.",
    persona: "motor_tremor",
    preset: "civic-portal",
  },
  {
    barrier: "Color is the only sign",
    prevalence: "1 in 12 men and 1 in 200 women are color blind, about 300 million people",
    wcag: "1.4.1 (A)",
    detect: "The Color Blind lens uses a published vision model (Machado 2009) for three types. The checks find items that differ only in red and green.",
    fix: "The repair adds ✓, ✕, or a word next to the color. The extension can change the colors for three types of color blindness.",
    persona: "color_blind",
    preset: "civic-portal",
  },
  {
    barrier: "Video without captions, and alerts that only make a sound",
    prevalence: "430 million people have a disabling hearing loss (WHO)",
    wcag: "1.2.2 / 1.4.2 (A)",
    detect: "Videos without captions, players without controls, and sound that starts by itself.",
    fix: "The repair shows the controls of the player, a message when the page plays a sound, and a note that captions are missing. It does not write captions, because Gemini did not hear the audio. A person must do that.",
    persona: "deaf_hard_of_hearing",
    preset: "media-hub",
  },
  {
    barrier: "Motion that does not stop",
    prevalence: "About 35% of U.S. adults aged 40 or older had a balance problem in a test (2001-2004)",
    wcag: "2.2.2 (A) / 2.3.3 (AAA)",
    detect: "The system setting for less motion is on. Wayfinder lists each animation that still runs.",
    fix: "The repair stops the motion. It does not add a pause button. The extension stops animations and videos that start by themselves.",
    persona: "vestibular_motion",
    preset: "media-hub",
  },
  {
    barrier: "The page does not fit, headings are wrong, or the language is missing",
    prevalence: "13.5% of home pages do not name their language (WebAIM, 2026)",
    wcag: "1.4.10 (AA) / 1.3.1, 3.1.1 (A)",
    detect: "Wayfinder opens the page at a width of 640 px and finds the parts that do not fit. It also checks the order of the headings and the language.",
    fix: "The repair corrects widths, heading levels, and the language. With the correct language, a screen reader uses the correct voice.",
    persona: "magnifier_reflow",
    preset: "media-hub",
  },
];

const SOURCES: { title: string; org: string; note: string; url: string }[] = [
  {
    title: "Disability and health",
    org: "World Health Organization",
    note: "1.3 billion people, 16% of all people, 1 in 6.",
    url: "https://www.who.int/news-room/fact-sheets/detail/disability-and-health",
  },
  {
    title: "Adults with a disability in the U.S., 2022",
    org: "CDC",
    note: "More than 1 in 4 adults, more than 70 million people.",
    url: "https://www.cdc.gov/media/releases/2024/s0716-Adult-disability.html",
  },
  {
    title: "Magnitude of vision loss (PDF)",
    org: "IAPB Vision Atlas",
    note: "43 million blind people, and 295 million people with a moderate or severe vision loss. Used on the home page.",
    url: "https://www.iapb.org/wp-content/uploads/2021/02/Vision-Atlas_Evidence-Series_Magnitude-of-VIsion-Loss_24022021.pdf",
  },
  {
    title: "Deafness and hearing loss",
    org: "World Health Organization",
    note: "430 million people with a disabling hearing loss.",
    url: "https://www.who.int/news-room/fact-sheets/detail/deafness-and-hearing-loss",
  },
  {
    title: "The WebAIM Million, 2026",
    org: "WebAIM",
    note: "95.9% of the top million home pages have errors, 56.1 on average. Six types make 96% of all errors.",
    url: "https://webaim.org/projects/million/",
  },
  {
    title: "Web accessibility lawsuits in 2025",
    org: "UsableNet",
    note: "5,114 lawsuits. The monthly numbers for sites with a widget add up to 1,416, or about 28%.",
    url: "https://blog.usablenet.com/ada-web-lawsuit-trends-2026",
  },
  {
    title: "Final order against accessiBe, 2025",
    org: "U.S. Federal Trade Commission",
    note: "$1 million, for the claim that a widget can make any site follow WCAG.",
    url: "https://www.ftc.gov/news-events/news/press-releases/2025/04/ftc-approves-final-order-requiring-accessibe-pay-1-million",
  },
  {
    title: "European Accessibility Act",
    org: "European Commission",
    note: "The products and services that the act covers. It applies since June 28, 2025.",
    url: "https://commission.europa.eu/strategy-and-policy/policies/justice-and-fundamental-rights/disability/european-accessibility-act-eaa_en",
  },
  {
    title: "EN 301 549 V4.1.1, September 2026 (PDF)",
    org: "ETSI",
    note: "The technical rules of the EU. For web pages, this version follows WCAG 2.2.",
    url: "https://www.etsi.org/deliver/etsi_en/301500_301599/301549/04.01.01_60/en_301549v040101p.pdf",
  },
  {
    title: "The act and very small companies",
    org: "CCPC, Ireland",
    note: "Very small companies that offer services are exempt.",
    url: "https://www.ccpc.ie/enforcement-and-regulation/market-surveillance/accessibility/accessibility-for-businesses/european-accessibility-act-guidelines-for-microenterprises",
  },
  {
    title: "ADA Title II: the rule for web sites and apps",
    org: "U.S. Department of Justice",
    note: "WCAG 2.1 AA for states, cities, and public universities.",
    url: "https://www.ada.gov/resources/2024-03-08-web-rule/",
  },
  {
    title: "ADA Title II: the new dates",
    org: "Federal Register, April 2026",
    note: "April 26, 2027 for areas with 50,000 people or more, and April 26, 2028 for smaller areas.",
    url: "https://www.federalregister.gov/documents/2026/04/20/2026-07663/extension-of-compliance-dates-for-nondiscrimination-on-the-basis-of-disability-accessibility-of-web",
  },
  {
    title: "Click-Away Pound Survey 2019 (PDF)",
    org: "Click-Away Pound",
    note: "UK survey: 69% leave a site that is difficult to use, and 8% tell the owner.",
    url: "https://www.clickawaypound.com/downloads/cap19final0502.pdf",
  },
  {
    title: "Annual report 2024",
    org: "Return on Disability Group",
    note: "An estimate: $18.3 trillion of yearly spending power, with friends and family.",
    url: "https://www.rod-group.com/research-insights/annual-report-2024/",
  },
  {
    title: "Color blindness",
    org: "Colour Blind Awareness",
    note: "1 in 12 men and 1 in 200 women, about 300 million people.",
    url: "https://www.colourblindawareness.org/colour-blindness/",
  },
  {
    title: "Balance problems in U.S. adults, 2001-2004",
    org: "Agrawal et al., 2009",
    note: "About 35% of adults aged 40 or older in a balance test.",
    url: "https://pubmed.ncbi.nlm.nih.gov/19468085/",
  },
  {
    title: "Neurodiversity at work",
    org: "Doyle, British Medical Bulletin, 2020",
    note: "An estimate: up to 1 in 10 people have dyslexia. Used on the home page and in the studio.",
    url: "https://pmc.ncbi.nlm.nih.gov/articles/PMC7732033/",
  },
  {
    title: "Web Content Accessibility Guidelines (WCAG) 2.2",
    org: "W3C",
    note: "The international rules, with the levels A, AA, and AAA.",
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
              IMPACT
            </span>
            <h1 className="promo-h1" style={{ maxWidth: "24ch" }}>
              Why accessible sites are good business.
            </h1>
            <p className="promo-lead" style={{ maxWidth: "70ch" }}>
              <strong>One in six people</strong> lives with a significant disability. <strong>95.9%</strong> of the top
              million home pages have errors that can stop some of them. In the EU and the U.S., the law now has dates. Each
              number on this page has a source at the end.
            </p>
            <div className="promo-cta-row">
              <a href="/studio" className="primary-cta promo-btn-lg" onClick={(e) => go(e, "/studio")}>
                <Play size={16} aria-hidden="true" />
                <span>Try it on a demo page</span>
              </a>
              <a href="/extension" className="btn-secondary promo-btn-lg" onClick={(e) => go(e, "/extension")}>
                <Download size={15} aria-hidden="true" />
                <span>Get the Chrome extension</span>
              </a>
            </div>
          </div>
        </section>

        {/* 1. Revenue & Market Opportunity */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>1. People leave a site that they cannot use</h2>
              <p>
                Most people with access needs do not complain about a broken site. They leave. In a UK survey of 2019, only 8%
                told the owner of the site about the problem.
              </p>
            </div>

            <div className="impact-kpi-grid">
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">1.3B</span>
                <h3>People with a significant disability</h3>
                <p>
                  That is 16% of all people, or 1 in 6 (WHO). In the U.S., more than 70 million adults reported a disability in
                  2022 (CDC).
                </p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">69%</span>
                <h3>Leave a site that is difficult to use</h3>
                <p>
                  UK survey of people with access needs, 2019. The authors estimate that 4.9 million people in the UK leave such
                  sites, with £17.1 billion to spend online.
                </p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">96%</span>
                <h3>Of all errors belong to six types</h3>
                <p>
                  Most errors that WebAIM finds on the top million home pages belong to six common types, for example low contrast
                  and missing labels. Wayfinder checks for all six.
                </p>
              </article>
              <article className="promo-card impact-kpi-card">
                <span className="impact-kpi-value mono">$18.3T</span>
                <h3>Yearly spending power, with friends and family</h3>
                <p>
                  An estimate for the whole world (Return on Disability, 2024). It counts disabled people together with their
                  friends and family.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* 2. Legal Risk & Deadlines + Why Overlays Fail */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>2. The law has dates, and a widget does not protect a site</h2>
              <p>
                This is general information and not legal advice.
              </p>
            </div>

            <div className="three-col-grid">
              <article className="promo-card">
                <Gavel size={22} className="amber-icon" aria-hidden="true" />
                <h3>U.S. lawsuits: 5,114 in 2025</h3>
                <p>
                  UsableNet tracked <strong>5,114 digital accessibility lawsuits</strong> in 2025 in federal and
                  state courts. Most of them are about online shops.
                </p>
              </article>
              <article className="promo-card">
                <TrendingUp size={22} className="cobalt-icon" aria-hidden="true" />
                <h3>EU Accessibility Act: since June 28, 2025</h3>
                <p>
                  It applies to online shops, banking, e-books, tickets, phones, computers, and more. Very small companies
                  that offer services are exempt. The technical rules are in the EU standard EN 301 549. Its version of
                  September 2026 follows <strong>WCAG 2.2</strong>.
                </p>
              </article>
              <article className="promo-card">
                <AlertTriangle size={22} className="amber-icon" aria-hidden="true" />
                <h3>U.S. public sites: April 26, 2027</h3>
                <p>
                  The sites and apps of states, cities, and public universities must follow <strong>WCAG 2.1 AA</strong>.
                  The date is April 26, 2027 for areas with 50,000 people or more, and April 26, 2028 for smaller areas.
                </p>
              </article>
            </div>

            <div className="two-col-grid" style={{ marginTop: 18 }}>
              <article className="promo-card impact-callout-bad">
                <div className="card-top-row">
                  <span className="status-chip danger">
                    <ShieldAlert size={12} aria-hidden="true" />
                    Widgets
                  </span>
                </div>
                <h3>About 28% of the U.S. lawsuits in 2025 were against sites with an accessibility widget</h3>
                <p>
                  A widget runs a script on top of the page, and the code below does not change. In the data of UsableNet,
                  sites with a widget did not get fewer lawsuits. In 2025 the{" "}
                  <strong>FTC ordered accessiBe to pay $1 million</strong> for its claim that a widget can make any site
                  follow WCAG.
                </p>
              </article>

              <article className="promo-card impact-callout-good">
                <div className="card-top-row">
                  <span className="status-chip success">
                    <ShieldCheck size={12} aria-hidden="true" />
                    What Wayfinder does
                  </span>
                </div>
                <h3>Repair the code. Help people on the sites that are still broken.</h3>
                <p>
                  In the <strong>studio</strong>, a team finds a barrier, tests a repair, and sends the source change as
                  a <strong>pull request</strong>. The live repair is a test. The real repair goes into your source code, not on top of the page. Most sites are still
                  broken today, so the optional <strong>browser extension</strong> lets disabled people adjust a page
                  for themselves. Automated checks do not find every problem, so a manual audit is still necessary.
                </p>
              </article>
            </div>
          </div>
        </section>

        {/* 3. Every Barrier & How Wayfinder Fixes It */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>3. Nine common barriers, and what Wayfinder does about them</h2>
              <p>
                Six types of errors make 96% of all errors that WebAIM finds. Wayfinder checks for all six, and also for
                barriers that you meet only when you use the page.
              </p>
            </div>

            <div className="arch-table-wrap">
              <table className="arch-table impact-fix-table">
                <caption className="visually-hidden">
                  Nine barriers: how common they are, the WCAG rule, how Wayfinder finds them, and what the repair does
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Barrier</th>
                    <th scope="col">WCAG</th>
                    <th scope="col">How Wayfinder finds it</th>
                    <th scope="col">What the repair does</th>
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
              <h2>Sources</h2>
              <p>Each number on this page and on the home page has a source here. Some numbers are estimates, and the text says so.</p>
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

            <div className="promo-cta-row" style={{ justifyContent: "center", marginTop: 32 }}>
              <a href="/studio" className="primary-cta promo-btn-lg" onClick={(e) => go(e, "/studio")}>
                <Play size={16} aria-hidden="true" />
                <span>See a page stop a person, and repair it</span>
              </a>
            </div>
          </div>
        </section>
      </main>

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
