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
Static linters give scores—they don't show what it *feels* like to be trapped behind an unlabeled modal, struggle through cataract blur on low-contrast text, or slip off a 14×14px date button with a motor tremor.

**Wayfinder** streams a live headless Chromium session over WebSockets (`Page.startScreencast`) while an AI agent navigates your site under **real sensory & motor constraints**:
1. **Experience (Before):**
   - **Screen Reader & Keyboard Only:** Zero pixels are sent to Gemini—the agent navigates strictly via the live Accessibility Tree (`aria_snapshot`) and keyboard keys while the studio renders a live "blindfold spotlight" and Tab focus trail.
   - **Low Vision (200% Zoom + Blur):** Pillow applies optical cataract blur and contrast wash to the frames fed into Gemini Computer Use, while the studio lets you toggle **User's Eyes ⇄ Dev View** instantly.
   - **Motor Tremor & Precision:** Deterministic ±9px click deflection plus `<24×24px` WCAG 2.5.8 target-size slip detection.
   - Every step streams live **first-person voice narration** (`gemini-3.8-flash-tts`) and **~143ms real-time barrier scoring** (`gemini-decision-2`) into a declarative **A2UI Component Catalog**.
2. **Live Surgery Auto-Heal:** `gemini-4-neon` analyzes the failing DOM, accessibility tree, and Decision 2 telemetry to synthesize a surgical, idempotent CSS + ARIA/JS patch, injects it live onto the stuck page (with a 50ms JS self-check, emerald element callouts, and an interactive **Before / After Wipe Slider**).
3. **Closed-Loop Proof & GitHub PRs:** Wayfinder reloads the page with the patch injected and re-runs the exact same disabled persona to prove the journey now completes (`Before ❌ → After ✅`). Toggle the live patch **ON/OFF**, press **Try With My Keyboard** to feel the fix firsthand, or generate a line-accurate unified `git diff` and open a real **GitHub Pull Request**.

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
