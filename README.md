# Wayfinder — Live Accessibility Simulator, DOM Auto-Healer & PR Studio

**Experience your site in first person. Mend every barrier live.**

Built for **Build the future with the Gemini API (New Year Virtual Hackathon)**.

## Live App & Promotional Pages
- **Showcase Landing Page (`/`):** https://wayfinder-studio-771938198370.us-central1.run.app/
- **Live Studio (`/studio`):** https://wayfinder-studio-771938198370.us-central1.run.app/studio
- **Architecture & Gemini Stack (`/how-it-works`):** https://wayfinder-studio-771938198370.us-central1.run.app/how-it-works
- **MV3 Chrome Extension v1.1.0 (`/extension`):** https://wayfinder-studio-771938198370.us-central1.run.app/extension
- **Brand & Design Language (`/brand`):** https://wayfinder-studio-771938198370.us-central1.run.app/brand

## What Wayfinder Does
Static linters give scores—they don't show what it *feels* like to be trapped behind an unlabeled modal, struggle through cataract blur on low-contrast text, collapse red & green dots together, watch an unstoppable ticker ignore `prefers-reduced-motion`, or slip off a 14×14px date button with a motor tremor.

**Wayfinder** streams a live headless Chromium session over WebSockets (`Page.startScreencast`) while both you and an AI agent experience the web under **10 real sensory, hearing, motor & cognitive disability lenses** across **4 built-in demos** (*Aurora Checkout*, *Metro Civic Portal*, *Nimbus Billing*, and *Pulse Media Hub*) or any public URL:

1. **Interactive Empathy Lab + 0-AI Quick WCAG 2.2 Scan:**
   - Preview any public URL (bare domains like `example.com` auto-normalize; SSRF-protected; non-HTML PDF/JSON/redirect-loop rejection + SPA hydration settle) under **Screen Reader**, **Low Vision (blur + 200% loupe)**, **Color Blindness (Deuteranopia / Protanopia / Tritanopia)**, **Tunnel Vision (glaucoma aperture)**, **200% Magnifier & Reflow (coordinate-mapped zoom + 640px overflow audit)**, **Deaf / Hard of Hearing (muted audio + caption/transcript check)**, **Motor Tremor (oscillating cursor + `<24px` slip detection)**, **Switch Access (single-switch linear Auto-Scan)**, **Cognitive & Dyslexia Load (crowding + Focus Ruler)**, and **Vestibular & Motion Sensitivity (`prefers-reduced-motion: reduce` audit)** with a live **Split Peek** curtain.
   - Click **Quick Scan** for an instant ~2s deterministic probe (**0 AI tokens**) covering **20 static WCAG 2.2 checks** (including nested `@media` hover rules, open Shadow DOM, `<iframe>` titles, and `aria-hidden` focusables) plus empirical Tab-order, reduced-motion, and 640px reflow audits categorized by **Level A / AA / AAA**.
2. **Experience → Patch-Safe Live Surgery → Verify:**
   - `gemini-helium` drives blindfolded ARIA keyboard navigation (Screen Reader / Switch Access) or transformed Computer Use pixels (visual, hearing, motion, reflow, and motor personas) with graceful `previous_interaction_id` recovery.
   - `gemini-decision-2` scores 6 typed WCAG 2.2 barrier questions per step (zero output tokens) to stream real-time telemetry into the declarative A2UI inspector.
   - `gemini-4-neon` diagnoses tagged DOM probe findings + empirical Tab traps and injects an idempotent CSS + ARIA/JS patch guarded by a static CSS/JS sanitizer (`patch_safety.py`), post-injection visibility rollback guard, throttled `MutationObserver`, and a capped single-retry **Repair Pass 2**.
   - `gemini-3.8-flash-tts` streams non-blocking first-person voice narration across 10 persona voices with in-memory caching.
   - Reloads a clean browser with the patch injected to measure objective **Before → After deterministic DOM deltas** alongside `Before ❌ → After ✅` completion, timeline frame scrubbing, **Before / After Wipe Slider**, and **Take Control**.
3. **Developer Export & Companion MV3 Chrome Extension (v1.1.0):**
   - **3-Mode Source Diff & GitHub PR Dialog:** Line-numbered unified `git diff` against a demo file, a **pasted HTML/JSX/TSX component** (no token needed), or any **GitHub repository** (real PR with in-memory PAT and clear `401`/`403`/`404`/`422` diagnostics). Includes one-click `Copy git apply`.
   - **Standalone Audit Reports:** Export self-contained **HTML WCAG 2.2 reports** (embedded Before/After screenshots + per-kind delta breakdown), copy **Markdown**, or download CI-friendly **`wayfinder-report.json`** with A/AA/AAA tags.
   - **Wayfinder Accessibility Shield v1.1.0 (`/extension`):** CSP-safe MV3 Side Panel (zero `eval()`) with `Deuteranopia`, `Protanopia`, `Tritanopia`, `Reduced Motion`, `Low Vision`, `Tunnel Vision`, and `Focus Ruler` lenses, 6 mirrored WCAG 2.2 checks, throttled SPA `MutationObserver` toggle, sanitized `/api/heal/tab` patching, CSS download, and per-site persistence.

## Verified Quality & Benchmarks
- **Full 10/10 Live Gemini E2E Sweep (`scripts/benchmark_personas.py`):** **10/10 completed after heal**, **10/10 `self_check_ok=True`**, **aggregate deterministic DOM delta `108 → 12` (`−96`, `88.9%` reduction)**; Pass B prompt polish achieved **100% (`→ 0`)** on **5/5 targeted demo×persona pairs** (`color_blind` `/demo/civic-portal` **`16 → 0`**, `deaf_hard_of_hearing` `/demo/media-hub` **`9 → 0`**, `vestibular_motion` `/demo/media-hub` **`9 → 0`**, `magnifier_reflow` `/demo/media-hub` **`9 → 0`**, `switch_access` `/demo/saas-billing` **`5 → 0`**).
- **Playwright + `axe-core` Audit v2 (`scripts/verify_e2e_a11y.py`):** **40 route×theme×viewport cells + 7 interactive E2E checks** (deep-links, live Quick Scan, all 10 lenses + Deut/Prot/Trit, `/demo/media-hub`) — **0 WCAG 2.0/2.1/2.2 A/AA & best-practice violations**, **0 horizontal overflows**, **0 console/page/WS errors**.
- **Automated Backend Suite (`backend/tests/`):** **64/64 `pytest` tests passing, 0 warnings** covering DOM probe (20 checks), keyboard Tab audit, patch safety & rollback, orchestrator deltas/Repair Pass 2/monotonic progress/Quick Scan, external-URL resilience, 4-client WS concurrency & mid-heal cancellation, GitHub PR diagnostics, MV3 extension CSP/parity, and sensory transforms.

## Runtime Gemini API Architecture
Wayfinder calls four current 2026 Gemini API models at runtime via the official `google-genai` Python SDK behind provider-agnostic protocols (`AgentEngine`, `BrowserDriver`, `RealtimeSink`):
- **`gemini-helium`** (Interactions API + `computer_use` / blindfolded ARIA mode, `thinking_level="low"`): Stateful multi-turn persona navigation via `previous_interaction_id` (with automatic stateless retry fallback).
- **`gemini-decision-2`** (Decisions API): Zero-output-token multimodal classifier evaluating 6 typed WCAG barrier & goal-completion questions in a single fast pass.
- **`gemini-4-neon`**: Synthesizes surgical live CSS/ARIA/JS patches, sanitized declarative tab patches, and line-accurate unified source-code diffs for GitHub Pull Requests.
- **`gemini-3.8-flash-tts`**: Non-blocking expressive voice narration with 10 persona-specific voices and prosody cues.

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
- Open-source libraries: FastAPI, Uvicorn, Playwright, Pillow, Pydantic, httpx, React, Vite, Lucide icons, `axe-core`.
- Official SDK: `google-genai`.
