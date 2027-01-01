import { Cpu, Layers, Radio, ShieldCheck, Volume2, Zap } from "lucide-react";
import { SiteFooter } from "../components/SiteFooter";
import type { RoutePath } from "../components/StudioHeader";

interface HowItWorksPageProps {
  onNavigate: (path: RoutePath) => void;
}

const MODELS = [
  {
    name: "gemini-helium",
    api: "Interactions API · computer_use & ARIA",
    badge: "NAVIGATION",
    tone: "cobalt",
    desc: "Stateful multi-turn explorer using previous_interaction_id and thinking_level='low'. Drives Computer Use on visual personas and keyboard-only ARIA snapshots on Screen Reader / Switch Access.",
  },
  {
    name: "gemini-decision-2",
    api: "Decisions API · zero output tokens",
    badge: "~210ms CLASSIFIER",
    tone: "amber",
    desc: "Evaluates 6 typed WCAG barrier and goal-completion questions in a single prefill pass (focus traps, unlabeled controls, color-only UI, cognitive overload, severity rubric, completion probability).",
  },
  {
    name: "gemini-4-neon",
    api: "GenerateContent · JSON Schema",
    badge: "LIVE SURGERY + PR",
    tone: "success",
    desc: "Diagnoses tagged DOM probe findings + failing trace to emit idempotent live CSS/ARIA/JS patches (50ms JS error self-check + auto-retry) and line-accurate unified git diffs for GitHub PRs.",
  },
  {
    name: "gemini-3.8-flash-tts",
    api: "GenerateContent · 24kHz WAV",
    badge: "VOICE NARRATION",
    tone: "cobalt",
    desc: "Non-blocking first-person inner monologue with one prebuilt voice for each persona, inline prosody cues (<sigh>, <short pause>), and in-memory caching so audio never stalls navigation.",
  },
];

const PHYSICS_ROWS = [
  {
    lens: "Screen Reader & Switch Access",
    aiInput: "Zero pixels — aria_snapshot() + active element only",
    clientFeel: "Blindfold spotlight + live SR/SCAN bezel + Web Speech API + Auto-Scan bar",
  },
  {
    lens: "Low Vision",
    aiInput: "Pillow Gaussian blur (2–4.5px) + contrast wash (0.73–0.44)",
    clientFeel: "Live CSS blur/contrast + 200% cursor-following Optical Magnifier Loupe",
  },
  {
    lens: "Color Blindness (Deut / Prot / Trit)",
    aiInput: "Machado 2009 matrices in linear RGB, one per deficiency",
    clientFeel: "GPU SVG <feColorMatrix> sub-mode toggle + live Split Peek curtain",
  },
  {
    lens: "200% Magnifier & Reflow",
    aiInput: "1.35×–2.2× crop with remapped click coords + 640px overflow audit",
    clientFeel: "Cursor-panned 200% zoom viewport + clipped-edge inspection HUD",
  },
  {
    lens: "Deaf / Hard of Hearing",
    aiInput: "Muted media context + uncaptioned <video>/<audio> probe",
    clientFeel: "MUTED bezel HUD + caption/transcript/visual-alert verification",
  },
  {
    lens: "Tunnel Vision & Center Loss",
    aiInput: "A mask around the last click: a clear circle in the dark (tunnel), or a gray patch on the page (center loss)",
    clientFeel: "The same mask follows your pointer",
  },
  {
    lens: "Motor Tremor",
    aiInput: "Deterministic ±5px..±15px click deflection + <24px hit check",
    clientFeel: "60 FPS oscillating cursor sending real deflected clicks to Playwright",
  },
  {
    lens: "Voice Control",
    aiInput: "Screenshot only; each spoken command must match a control role and accessible name",
    clientFeel: "Microphone or typed commands, sent to the live page",
  },
  {
    lens: "Cognitive & Dyslexia Load",
    aiInput: "Horizontal visual-crowding ghosting + contrast fatigue",
    clientFeel: "SVG offset ghost filter + toggleable Focus Ruler reading guide",
  },
  {
    lens: "Photosensitive Epilepsy",
    aiInput: "Flash meter on CSS and Web Animations; the AI cannot start while the page flashes",
    clientFeel: "A cover with the flash rate. The live browser holds each dangerous animation",
  },
  {
    lens: "Vestibular & Motion Sensitivity",
    aiInput: "emulate_media(reduced_motion='reduce') ignoring-animation audit",
    clientFeel: "MOTION bezel HUD + reduced-motion CSS healing verification",
  },
];

export function HowItWorksPage({ onNavigate }: HowItWorksPageProps) {
  return (
    <div className="promo-page">
      <main id="main-stage" tabIndex={-1}>
        <section className="promo-subhero">
          <div className="promo-container">
            <span className="status-chip amber">TECHNICAL ARCHITECTURE</span>
            <h1 className="promo-h1">Four Gemini models. Real browser physics. Zero bloat.</h1>
            <p className="promo-lead">
              Wayfinder pairs direct <code>google-genai</code> 3.12.0 calls with a warm headless Chromium CDP
              screencast over bi-directional WebSockets and a declarative A2UI inspector catalog.
            </p>
          </div>
        </section>

        {/* 4-Model Stack */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>The 2026 Gemini orchestration stack</h2>
              <p>Each model executes strictly where it excels — never sending heavy reasoning models to do fast classification.</p>
            </div>

            <div className="two-col-grid">
              {MODELS.map((m) => (
                <article key={m.name} className="promo-card">
                  <div className="card-top-row">
                    <span className={`status-chip ${m.tone}`}>{m.badge}</span>
                    <span className="mono" style={{ fontSize: 11, color: "var(--text-muted)" }}>{m.api}</span>
                  </div>
                  <h3 className="mono" style={{ fontSize: 16 }}>{m.name}</h3>
                  <p>{m.desc}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Provider-Agnostic Protocol Architecture */}
        <section className="promo-section promo-section-alt">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Provider-agnostic boundaries &amp; real-time transport</h2>
              <p>Clean Python Protocols keep the orchestrator decoupled from Gemini, Playwright, and WebSockets.</p>
            </div>

            <div className="three-col-grid">
              <article className="promo-card">
                <Cpu size={20} className="cobalt-icon" aria-hidden="true" />
                <h3>AgentEngine Protocol</h3>
                <p>Default: <code>DirectGeminiEngine</code>. Swappable to Google ADK, Vertex AI, or hybrid Gemma 4 offline routing without touching session logic.</p>
              </article>
              <article className="promo-card">
                <Layers size={20} className="emerald-icon" aria-hidden="true" />
                <h3>BrowserDriver Protocol</h3>
                <p>Default: <code>PlaywrightCDPDriver</code> (warm Chromium singleton, ~40ms contexts, <code>Page.startScreencast</code>). Mirrors our MV3 Extension driver.</p>
              </article>
              <article className="promo-card">
                <Radio size={20} className="amber-icon" aria-hidden="true" />
                <h3>RealtimeSink + A2UI</h3>
                <p>Streams JPEG frames alongside declarative A2UI JSON surfaces rendered against a strict WCAG-accessible React Component Catalog.</p>
              </article>
              <article className="promo-card">
                <Zap size={20} className="cobalt-icon" aria-hidden="true" />
                <h3>Deterministic WCAG 2.2 Probe</h3>
                <p>22 zero-AI checks (including nested <code>@media</code> hover rules, open Shadow DOM, <code>&lt;iframe&gt;</code> titles, and <code>aria-hidden</code> focusables) + empirical Tab-order, reduced-motion, and 640px reflow audits powering instant Quick Scan.</p>
              </article>
              <article className="promo-card">
                <ShieldCheck size={20} className="emerald-icon" aria-hidden="true" />
                <h3>Patch Safety &amp; Recovery</h3>
                <p>Static CSS/JS sanitizer blocks destructive rules &amp; sinks, rolls back visibility regressions automatically, and runs capped Repair Pass 2 when needed.</p>
              </article>
              <article className="promo-card">
                <Volume2 size={20} className="amber-icon" aria-hidden="true" />
                <h3>Cloud Run Gen2</h3>
                <p>Single container on <code>us-central1</code> with <code>--no-cpu-throttling</code>, 4 vCPU, 4Gi RAM, <code>--min-instances=1</code>, and <code>--session-affinity</code> for smooth <code>wss://</code>.</p>
              </article>
            </div>
          </div>
        </section>

        {/* Sensory Physics Table */}
        <section className="promo-section">
          <div className="promo-container">
            <div className="promo-section-head">
              <h2>Real sensory &amp; motor physics — never prompt-only roleplay</h2>
              <p>Every disability transforms the actual pixels, accessibility tree, or click coordinates seen by both you and Gemini.</p>
            </div>

            <div className="table-scroll" tabIndex={0} role="region" aria-label="Sensory and motor physics comparison table">
              <table className="arch-table">
                <caption>How Wayfinder transforms input for AI agents and the live interactive viewport</caption>
                <thead>
                  <tr>
                    <th scope="col">Disability Lens</th>
                    <th scope="col">Server-Side AI Constraint</th>
                    <th scope="col">Live 60 FPS Client Experience</th>
                  </tr>
                </thead>
                <tbody>
                  {PHYSICS_ROWS.map((row) => (
                    <tr key={row.lens}>
                      <th scope="row">{row.lens}</th>
                      <td>{row.aiInput}</td>
                      <td>{row.clientFeel}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      </main>

      <SiteFooter onNavigate={onNavigate} />
    </div>
  );
}
