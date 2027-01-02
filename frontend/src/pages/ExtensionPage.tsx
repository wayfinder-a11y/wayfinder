import { Download, Eye, HeartHandshake, Lock, ShieldCheck, Upload } from "lucide-react";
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
              <span className="status-chip success promo-eyebrow">CHROME EXTENSION</span>
              <h1 className="promo-h1">Make a web page work for you.</h1>
              <p className="promo-lead">
                Choose clearer colors, bigger buttons, less motion, or large letters for the text under your pointer. Keep these
                settings on every site. They work without AI. When a page is broken, Gemini can repair it, describe its images, or
                explain a text. You start that yourself.
              </p>

              <div className="promo-cta-row">
                <a
                  href="/downloads/wayfinder-extension.zip"
                  download="wayfinder-extension.zip"
                  className="btn-emerald promo-btn-lg"
                  style={{ textDecoration: "none" }}
                >
                  <Download size={16} aria-hidden="true" />
                  <span>Download for Chrome (.zip)</span>
                </a>
                <a
                  href="/studio"
                  className="btn-secondary promo-btn-lg"
                  onClick={(e) => {
                    e.preventDefault();
                    onNavigate("/studio");
                  }}
                >
                  <span>Open the studio</span>
                </a>
              </div>
            </div>

            <div className="promo-hero-media">
              <div className="promo-media-frame side-panel-picture">
                <img
                  src="/brand/side-panel.webp"
                  width="800"
                  height="1622"
                  alt="The side panel in Chrome. Low Vision and Color Blind are selected. Below are five more settings, the button Repair this page with Gemini, and two more Gemini tools."
                />
              </div>
            </div>
          </div>
        </section>

        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>One side panel, two tabs</h2>
              <p>You choose the changes, and only you see them. The site itself does not change.</p>
            </div>
            <div className="two-col-grid">
              <article className="promo-card">
                <div className="card-top-row">
                  <span className="status-chip success">
                    <HeartHandshake size={12} aria-hidden="true" />
                    TAB 1 · FOR ME
                  </span>
                </div>
                <h3>Settings that work without AI</h3>
                <p>Select what helps you. Wayfinder can use your settings on each site that you open.</p>
                <ul className="promo-list">
                  <li><strong>Color blindness:</strong> colors that are easier to tell apart, for three types.</li>
                  <li><strong>Low vision:</strong> larger text, a thick focus ring, and a box that shows the text under your pointer in large letters.</li>
                  <li><strong>Tremor:</strong> buttons of 36 px or more, and a guard that ignores fast double clicks.</li>
                  <li><strong>Dyslexia:</strong> more space between letters, words, and lines, and a reading ruler.</li>
                  <li><strong>Motion and hearing:</strong> animations and videos that start by themselves stop. Players show their controls, and a sign appears when a page plays a sound.</li>
                  <li><strong>Keyboard and switch:</strong> <kbd>Alt+1</kbd> goes to the main part of the page. <kbd>Alt+Shift+E</kbd> moves on when the keyboard is stuck. The automatic scan moves from control to control.</li>
                </ul>
              </article>

              <article className="promo-card">
                <div className="card-top-row">
                  <span className="status-chip cobalt">
                    <Eye size={12} aria-hidden="true" />
                    WITH GEMINI
                  </span>
                </div>
                <h3>Three tools for a broken page</h3>
                <p>Press a button in the side panel, or click an image or a selected text with the right mouse button:</p>
                <ul className="promo-list">
                  <li><strong>Repair this page with Gemini:</strong> Gemini gets your selected settings, so it repairs first what stops you.</li>
                  <li><strong>Describe images and icons:</strong> images and buttons without a name get a short description.</li>
                  <li><strong>Explain text or form:</strong> a difficult text or form in short, simple sentences.</li>
                  <li><strong>Read aloud:</strong> the free voice of your computer reads the answer.</li>
                  <li><strong>The second tab is for developers:</strong> it shows the open page through a lens, for example color blindness, low vision, or tunnel vision.</li>
                </ul>
              </article>
            </div>
          </div>
        </section>

        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>What goes to our server</h2>
            </div>
            <div className="three-col-grid">
              <article className="promo-card">
                <Lock size={22} className="cobalt-icon" aria-hidden="true" />
                <h3>Your settings: nothing</h3>
                <p>
                  Colors, button size, spacing, and the click guard work in your browser. Nothing about you or the page leaves it.
                </p>
              </article>
              <article className="promo-card">
                <Upload size={22} className="cobalt-icon" aria-hidden="true" />
                <h3>The three Gemini tools: parts of the page</h3>
                <p>
                  <strong>Repair</strong> sends the address, the title, the list of problems, up to 6,500 characters of the page code, and
                  your selected settings. <strong>Describe</strong> sends the address, the title, a picture of the visible part of the
                  page, images and buttons with the text next to them, and your selected settings. <strong>Explain</strong> sends the
                  address, the title, the selected text, the names of the form fields but not what you typed, and a part of the page
                  text.
                </p>
              </article>
              <article className="promo-card">
                <ShieldCheck size={22} className="cobalt-icon" aria-hidden="true" />
                <h3>What happens with it</h3>
                <p>
                  Our server sends these parts to the Gemini API and returns the answer. It does not write them to its database. The
                  extension has no tracking. Do not use the three tools on a page with private data, for example your bank or your mail.
                </p>
              </article>
            </div>
          </div>
        </section>

        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Install it in three steps</h2>
              <p>
                The extension is not in the Chrome Web Store yet, so Chrome needs its Developer mode. Install it on a computer: Chrome
                on a phone has no side panel.
              </p>
            </div>

            <div className="three-col-grid">
              <article className="promo-card">
                <span className="promo-step-num mono">STEP 1</span>
                <h3>Download and unzip</h3>
                <p>Press <strong>Download for Chrome (.zip)</strong> above, and unzip the file.</p>
              </article>
              <article className="promo-card">
                <span className="promo-step-num mono">STEP 2</span>
                <h3>Add it to Chrome</h3>
                <p>Open <code>chrome://extensions</code>, turn on <strong>Developer mode</strong>, select <strong>Load unpacked</strong>, and choose the folder.</p>
              </article>
              <article className="promo-card">
                <span className="promo-step-num mono">STEP 3</span>
                <h3>Choose what helps you</h3>
                <p>Press the Wayfinder icon, select your settings, and turn on <strong>Use my settings on each web site</strong>.</p>
              </article>
            </div>

            <p className="install-note">
              Chrome says that the extension can read and change data on all sites. It needs this because your settings change each page
              that you open.
            </p>
          </div>
        </section>
      </main>

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
