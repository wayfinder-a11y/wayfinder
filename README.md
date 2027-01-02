# Wayfinder — Live Accessibility Simulator, DOM Auto-Healer & PR Studio

**Experience your site in first person. Mend every barrier live.**

Built for **Build the future with the Gemini API (New Year Virtual Hackathon)**.

## Live App & Promotional Pages
- **Showcase Landing Page (`/`):** https://wayfinder.cloud.run/
- **Live Studio (`/studio`):** https://wayfinder.cloud.run/studio
- **Private Cabinet (`/cabinet`):** https://wayfinder.cloud.run/cabinet
- **Business Case & Sources (`/impact`):** https://wayfinder.cloud.run/impact
- **Architecture & Gemini Stack (`/how-it-works`):** https://wayfinder.cloud.run/how-it-works
- **MV3 Chrome Extension v2.0.0 (`/extension`):** https://wayfinder.cloud.run/extension
- **Brand & Design Language (`/brand`):** https://wayfinder.cloud.run/brand
- **Public GitHub Repository:** https://github.com/wayfinder-a11y/wayfinder

## What Wayfinder Does
Static linters give scores—they don't show what it *feels* like to be trapped behind an unlabeled modal, struggle through cataract blur on low-contrast text, collapse red & green dots together, watch an unstoppable ticker ignore `prefers-reduced-motion`, or slip off a 14×14px date button with a motor tremor.

**Wayfinder** streams a live headless Chromium session over WebSockets (`Page.startScreencast`) while both you and an AI agent experience the web under **10 real sensory, hearing, motor & cognitive disability lenses** across **4 built-in demos** (*Aurora Checkout*, *Metro Civic Portal*, *Nimbus Billing*, and *Pulse Media Hub*) or any public URL:

1. **Interactive Empathy Lab, Mobile `390×844` Touch Testing & 0-AI Quick WCAG 2.2 Scan:**
   - Preview any public URL (bare domains like `example.com` auto-normalize; SSRF-protected; non-HTML PDF/JSON/redirect-loop rejection + SPA hydration settle) on **Desktop (`1280×800`)** or **Mobile (`390×844` touch emulation with `touchscreen.tap()`, mobile UA, portrait bezel, and 4 mobile DOM checks)** under **Screen Reader**, **Low Vision (blur + 200% loupe)**, **Color Blindness (Deuteranopia / Protanopia / Tritanopia)**, **Tunnel Vision (glaucoma aperture)**, **200% Magnifier & Reflow (coordinate-mapped zoom + 640px overflow audit)**, **Deaf / Hard of Hearing (muted audio + caption/transcript check)**, **Motor Tremor (oscillating cursor + `<24px` slip detection)**, **Switch Access (single-switch linear Auto-Scan)**, **Cognitive & Dyslexia Load (crowding + Focus Ruler)**, and **Vestibular & Motion Sensitivity (`prefers-reduced-motion: reduce` audit)** with a live **Split Peek** curtain.
   - Mobile `/studio` collapses cleanly to a compact header menu sheet + 2-bar toolbar (`Site ▾ | Lens · % ▾ | Run`) + single perspective row so the live stage sits above the fold.
   - **Ephemeral Origin-Scoped Auth & Secret Vault:** Inject headers (origin-checked `context.route`), cookies, `localStorage`/`sessionStorage` (origin-guarded init script), or `{{SECRET}}` placeholders substituted strictly inside `keyboard.type()` with masked feedback and `redact_probe()` — never leaked to third-party origins or Gemini.
   - Click **Quick Scan** for an instant ~2s deterministic probe (**0 AI tokens**) covering **20 static WCAG 2.2 checks** (plus 4 mobile usability checks when in Mobile mode), empirical Tab-order, reduced-motion, and 640px reflow audits categorized by **Level A / AA / AAA**.
2. **Experience → Patch-Safe Live Surgery → Verify:**
   - `gemini-helium` drives blindfolded ARIA keyboard navigation (Screen Reader / Switch Access) or transformed Computer Use pixels (visual, hearing, motion, reflow, and motor personas) with graceful `previous_interaction_id` recovery.
   - `gemini-decision-2` scores 6 typed WCAG 2.2 barrier questions per step (zero output tokens) to stream real-time telemetry into the declarative A2UI inspector.
   - `gemini-helium` gets the tagged DOM probe findings + measured Tab traps and writes an idempotent CSS + ARIA/JS patch. Wayfinder measures the page again, and `gemini-4-neon` repairs only what is still open. Each patch is guarded by a static CSS/JS sanitizer (`patch_safety.py`), post-injection visibility rollback guard, throttled `MutationObserver`, and a capped single-retry **Repair Pass 2**.
   - The voice of the person's own computer speaks the words of the simulated user. It is free. With **Voice off**, the words go to the person's screen reader (for example VoiceOver) through a live region. `gemini-3.8-flash-tts` speaks only when the person selects **Gemini voice**: one voice for each persona, with an in-memory cache. When its daily limit is reached, the computer voice speaks instead.
   - Reloads a clean browser with the patch injected to measure objective **Before → After deterministic DOM deltas** alongside `Before ❌ → After ✅` completion, timeline frame scrubbing, **Before / After Wipe Slider**, and **Take Control**.
3. **Private Cabinet (`/cabinet`), Business Case (`/impact`), Exports & Chrome Extension v2.0.0:**
   - **Private Cabinet (`/cabinet`, optional — all public routes remain open with zero sign-in):** Firebase Auth (Email/Password + **1-Click Guest Demo**), Cloud Firestore isolated under `users/{uid}/...`, **Cloud KMS AES-256-GCM envelope encryption** (AAD-bound to `uid:resource_id`), saved sites with encrypted auth details, redacted run history, and multi-provider VCS connections (**1-Click GitHub App with per-repo selection & short-lived 1-hour tokens**, **GitLab OAuth 2.0** + self-hosted, and **Bitbucket**).
   - **4-Mode Source Diff & PR Dialog:** Line-numbered unified `git diff` against a demo file, a **pasted HTML/JSX/TSX component** (no token needed), a **connected Cabinet repo**, or any **GitHub repository** (real PR with in-memory PAT and clear `401`/`403`/`404`/`422` diagnostics). Includes one-click `Copy git apply`. For a complete HTML file, Wayfinder opens the changed file in a browser without a network, runs the checks again, and writes the result into the dialog and the PR text.
   - **Standalone Responsive Audit Reports:** Export mobile-friendly self-contained **HTML WCAG 2.2 reports** (container-query stacked cards on narrow viewports, embedded Before/After screenshots, multi-line normalized diffs, per-kind delta breakdown), copy **Markdown**, or download CI-friendly **`wayfinder-report.json`** with A/AA/AAA tags.
   - **Wayfinder Accessibility Shield v2.0.0 (`/extension`):** CSP-safe MV3 Side Panel (zero `eval()`) with **Assist Me** (default daily-aid tab: 8 personal profiles with inverse Daltonization SVG filters, Low Vision 16px floor + Magnifier Loupe, Motor ≥36px targets + 350ms Click Guard, Vestibular animation freeze, Dyslexia WCAG 1.4.12 spacing + Reading Ruler, Switch Auto-Scanner + `Alt+1` Skip + `Alt+Shift+E` Escape Trap, Deaf controls + Visual Audio Alert, plus right-click **Read Aloud / Simplify / Describe** via `/api/assist/*`) and **Dev Simulator** (all lenses, 6 mirrored WCAG 2.2 checks, throttled SPA `MutationObserver` toggle, sanitized `/api/heal/tab` patching, CSS download, and per-site persistence).
   - **Business Case & Sources (`/impact`):** Verified 2025–2026 WHO, WebAIM, UsableNet, FTC, EAA, and DOJ data tying each barrier class directly to how Wayfinder detects and fixes it.

## Verified Quality & Benchmarks
- **39 live Gemini runs** (`scripts/benchmark_personas.py --repeat 3`, 2027-01-02, commit `28dd232`, all 12 lenses × 3, and both modes of the Tunnel Vision lens). Both passes have the same rules and the same limit of 11 steps.
  - **After the repair**, the simulated user completed the task in **39 of 39** runs. The findings went from **447 to 12**. All 12 are missing captions, which a person must write. No run needed a second repair, and the first repair by `gemini-helium` left nothing for `gemini-4-neon`.
  - **Before the repair**, the user was blocked in 13 of 39 runs: 10 times the user gave up, and 3 times the flash rule stopped the run before Gemini started. In the other 26 runs the user finished the task in spite of the findings.
  - The median run took 79 s, without voice. The median repair took 9 s.

  | Demo page | Lenses | Completed before | Completed after | Findings per run |
  |---|---|---|---|---|
  | `/demo/checkout` | Screen reader, low vision, tunnel vision, center loss, dyslexia | 12 of 15 | 15 of 15 | 11 → 0 |
  | `/demo/civic-portal` | Color blind, motor tremor | 5 of 6 | 6 of 6 | 16 → 0 |
  | `/demo/saas-billing` | Switch access, voice control | 0 of 6 | 6 of 6 | 7 → 0 |
  | `/demo/media-hub` | Deaf, motion, epilepsy, 200% zoom | 9 of 12 | 12 of 12 | 12 → 1 (real captions need a person) |

  The list of problems holds at most 8 items of one type, so a page can have more. The repair prompt does not name parts of the demo pages. A separate test page that the prompt does not know went from 20 to 0 problems in 3 of 3 runs.
- **The repair alone** (`scripts/eval_repair.py`, 2027-01-02, 10 repairs on 5 pages): 10 of 10 tasks work with the keyboard alone, 0 findings are open, 0 keyboard traps stay, and `axe-core` finds no new problem. One repair took 10 s and cost $0.034. With `gemini-4-neon` as the only model it took 21 s and cost $0.074. The script stops with an error when a model does not pass these limits.
- **The changed source file, measured separately** (2027-01-01, one run for each demo page): `git apply` accepted 4 of 4 diffs, and the findings of the four files went from 45 to 1. The open one is the missing captions.
- **Playwright + `axe-core` Audit (`scripts/verify_e2e_a11y.py`):** **56 route×theme×viewport matrix cells + 21 interactive checks** (including deep-links, live Quick Scan, all 12 lenses + Deut/Prot/Trit, mobile bottom sheets, `390×844` Auth dialog & Heal & PR blowout checks, `320×568`/`390×844`/`1280×800` exported HTML report checks, and `/demo/media-hub`) — **0 WCAG 2.0/2.1/2.2 A/AA & best-practice violations**, **0 horizontal overflows**, **0 console/page/WS errors**.
- **Automated Backend Suite (`backend/tests/`):** **228 `pytest` tests passing** covering DOM probe (22 checks + 4 mobile checks), keyboard Tab audit, patch safety & rollback, diff normalization, orchestrator deltas/Repair Pass 2/monotonic progress/Quick Scan, external-URL resilience, origin-scoped Auth & Secret Vault isolation, Cabinet envelope encryption & tenant isolation, GitHub App RS256 JWT + GitLab OAuth 2.0, multi-provider VCS, 4-client WS concurrency & mid-heal cancellation, GitHub PR diagnostics, MV3 extension CSP/parity & `/api/assist/*`, and sensory transforms.

## Runtime Gemini API Architecture
Wayfinder calls four current 2026 Gemini API models at runtime via the official `google-genai` Python SDK behind provider-agnostic protocols (`AgentEngine`, `BrowserDriver`, `RealtimeSink`):
- **`gemini-helium`** (Interactions API + `computer_use` / blindfolded ARIA mode, `thinking_level="low"`): Writes the first live patch. Also stateful multi-turn persona navigation via `previous_interaction_id` (with automatic stateless retry fallback).
- **`gemini-decision-2`** (Decisions API): Zero-output-token multimodal classifier evaluating 6 typed WCAG barrier & goal-completion questions in a single fast pass.
- **`gemini-4-neon`**: Repairs what the first `gemini-helium` patch leaves open (see the eval in `scripts/eval_repair.py`), and writes sanitized declarative tab patches, and line-accurate unified source-code diffs for GitHub Pull Requests.
- **`gemini-3.8-flash-tts`** (only when the person selects it): Non-blocking expressive voice narration with one voice for each persona and prosody cues.

## Local Quickstart
```bash
# 1. Configure your Gemini API key (never committed)
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=...

# 2. Install backend dependencies
uv venv .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt

# 3. Build frontend
cd frontend && npm install && npm run build && cd ..

# 4. Run Wayfinder Studio (serves UI, /api/*, /demo/*, and /ws/* on port 8080)
PORT=8080 .venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8080 --ws-ping-interval 20 --ws-ping-timeout 20
```
Open `http://localhost:8080`.

## Cloud Run Deployment
```bash
chmod +x deploy-cloudrun.sh
GCP_PROJECT="your-hackathon-project" GEMINI_API_KEY="..." ./deploy-cloudrun.sh
```

## Open-Source & Third-Party Disclosures
- Built 100% newly during the December 31, 2026 – January 10, 2027 hackathon window.
- Open-source libraries: FastAPI, Uvicorn, Playwright, Pillow, Pydantic, httpx, React, Vite, Firebase Web SDK, Lucide icons, `axe-core`.
- Official SDK & Cloud services: `google-genai`, Firebase Auth, Cloud Firestore, Cloud KMS, Cloud Run.
- Author: Yurii Serhiichuk
- License: [GNU AGPLv3](./LICENSE) (commercial licenses available — contact `yurii@serhiichuk.dev`).
