# Wayfinder — Live Accessibility Simulator, DOM Auto-Healer & PR Studio

**Experience your site in first person. Mend every barrier live.**

Built for **Build the future with the Gemini API (New Year Virtual Hackathon)**.

## Live App & Promotional Pages
- **Showcase Landing Page (`/`):** https://wayfinder-studio-771938198370.us-central1.run.app/
- **Live Studio (`/studio`):** https://wayfinder-studio-771938198370.us-central1.run.app/studio
- **Architecture & Gemini Stack (`/how-it-works`):** https://wayfinder-studio-771938198370.us-central1.run.app/how-it-works
- **MV3 Chrome Extension (`/extension`):** https://wayfinder-studio-771938198370.us-central1.run.app/extension
- **Brand & Design Language (`/brand`):** https://wayfinder-studio-771938198370.us-central1.run.app/brand

## What Wayfinder Does
Static linters give scores—they don't show what it *feels* like to be trapped behind an unlabeled modal, struggle through cataract blur on low-contrast text, collapse red & green dots together, or slip off a 14×14px date button with a motor tremor.

**Wayfinder** streams a live headless Chromium session over WebSockets (`Page.startScreencast`) while both you and an AI agent experience the web under **7 real sensory, motor & cognitive disability lenses**:
1. **Interactive Empathy Lab (Zero AI Wait):** Preview any public URL (bare domains like `example.com` auto-normalize with full SSRF blocking) under **Screen Reader**, **Low Vision (blur + 200% loupe)**, **Color Blindness (Deuteranopia matrix)**, **Tunnel Vision (radial glaucoma aperture)**, **Motor Tremor (oscillating cursor + `<24px` slip detection)**, **Switch Access (single-switch linear Auto-Scan)**, and **Cognitive & Dyslexia Load (visual crowding + Focus Ruler)** with a live **Split Peek** curtain.
2. **Experience → Live Surgery Auto-Heal → Verify:**
   - `gemini-helium` drives blindfolded ARIA keyboard navigation (Screen Reader / Switch Access) or degraded Computer Use pixels (visual/motor personas).
   - `gemini-decision-2` scores 6 typed WCAG 2.2 barrier questions per step in ~210–258ms with zero output tokens.
   - `gemini-4-neon` diagnoses tagged DOM probe findings (`aria_snapshot`, contrast, hit targets, labels, focus rings, missing `alt`, missing `<main>`) and injects a surgical, idempotent CSS + ARIA/JS patch with a 50ms zero-error JS self-check and pulsing emerald Live Surgery pins.
   - `gemini-3.8-flash-tts` streams non-blocking first-person voice narration with 7 persona voices and in-memory caching.
   - Reloads a clean browser with the patch injected to prove `Before ❌ → After ✅`, then lets you scrub any captured step frame, drag the **Before / After Patch Wipe Slider**, or toggle **Take Control**.
3. **Developer Export & Companion MV3 Chrome Extension:**
   - **3-Mode Source Diff & GitHub PR Dialog:** Generate a line-numbered unified `git diff` against a demo file, a **pasted HTML/JSX/TSX component** (no token needed), or any **GitHub repository** (opening a real PR with an in-memory PAT). Includes one-click `Copy git apply`.
   - **Standalone Audit Reports:** Export a self-contained **HTML WCAG 2.2 report** (with embedded Before/After screenshots) or copy **Markdown** for GitHub/Linear/Jira.
   - **Wayfinder Accessibility Shield (`/extension`):** CSP-safe MV3 Chrome Side Panel (zero `eval()`) with **Live Empathy Lenses** (`Color Blind`, `Low Vision`, `Tunnel Vision`, `Focus Ruler`), one-click `/api/heal/tab` patching, CSS patch download, and per-site auto-heal persistence.

## Quality & Self-Accessibility
- **40-Cell Playwright + `axe-core` Audit (`scripts/verify_e2e_a11y.py`):** **0 WCAG 2.0/2.1/2.2 A/AA & best-practice violations**, **0 horizontal overflows**, and **0 console/page errors** across all 5 routes × Dark/Light themes × Desktop (`1440×900`), Laptop (`1280×720`), Tablet (`820×1180`), and Mobile (`390×844`).
- **Automated Backend Suite (`backend/tests/test_unit.py`):** `pytest` unit & WebSocket recovery checks covering all 7 sensory transforms, SSRF protection, bare-domain normalization, extended DOM probing, A2UI surface compilation, and HTTP/OG routes.

## Runtime Gemini API Architecture
Wayfinder calls four current 2026 Gemini API models at runtime via the official `google-genai` Python SDK behind provider-agnostic protocols (`AgentEngine`, `BrowserDriver`, `RealtimeSink`):
- **`gemini-helium`** (Interactions API + `computer_use` / blindfolded ARIA mode, `thinking_level="low"`): Stateful real-time persona navigation via `previous_interaction_id`.
- **`gemini-decision-2`** (Decisions API): Zero-output-token multimodal classifier evaluating 6 typed WCAG barrier & goal-completion questions in a single ~143ms pass.
- **`gemini-4-neon`**: Synthesizes surgical live CSS/ARIA/JS patches and line-accurate unified source-code diffs for GitHub Pull Requests.
- **`gemini-3.8-flash-tts`**: Non-blocking expressive voice narration with persona-specific voices (`Aoede`, `Puck`, `Kore`) and prosody cues.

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
.venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8080 --ws-ping-interval 20 --ws-ping-timeout 20
```
Open `http://localhost:8080`.

## Cloud Run Deployment
```bash
chmod +x deploy-cloudrun.sh
GCP_PROJECT="your-hackathon-project" GEMINI_API_KEY="..." ./deploy-cloudrun.sh
```

## Open-Source & Third-Party Disclosures
- Built 100% newly during the December 31, 2026 – January 10, 2027 hackathon window.
- Open-source libraries: FastAPI, Uvicorn, Playwright, Pillow, Pydantic, httpx, React, Vite, Lucide icons.
- Official SDK: `google-genai`.
