# AGENTS.md — Wayfinder Development Ground Rules

Universal instructions for any AI coding agent working on **Wayfinder** (`https://wayfinder.cloud.run`, repo `wayfinder-a11y/wayfinder`).

## 1. Architecture & Layout
- **`backend/app/`** — FastAPI + WebSocket server, Playwright CDP driver (`drivers/`), Gemini API engine (`engines/direct_gemini.py` via `google-genai`), VCS providers (`vcs/`), and Private Cabinet (`auth_firebase.py`, `cabinet_store.py`, `vault_crypto.py`). Keep `AgentEngine`, `BrowserDriver`, and `RealtimeSink` protocol-agnostic.
- **`frontend/src/`** — React + TypeScript + Vite SPA built into `backend/static/` (gitignored).
- **`extension/`** — Manifest V3 Chrome Extension (strictly CSP-safe, zero `eval()` or inline event handlers).
- **Models:** Runtime Gemini calls use `gemini-helium`, `gemini-decision-2`, `gemini-4-neon`, and `gemini-3.8-flash-tts` (configured via `backend/app/config.py`). Never introduce deprecated models.

## 2. Security, Privacy & Open-Source Invariants
- **License:** GNU AGPLv3 (`LICENSE`). Never alter `LICENSE` or add incompatible dependencies.
- **No leaked secrets:** Never commit `.env`, `.pem`, or credentials, and never print secret values (`GEMINI_API_KEY`, `GITHUB_APP_*`, user tokens) in logs, tests, or responses.
- **Auth & Cabinet isolation:** All Cabinet Firestore data is scoped strictly under `users/{uid}/...` and encrypted with Cloud KMS AES-256-GCM (`AAD = uid:resource_id`). Browser session auth (`auth_secrets.py`) must remain in-memory, origin-scoped, redacted from DOM probes, and never sent to Gemini.
- **Safety guards:** Preserve SSRF validation (`ssrf.py`), patch static/runtime sanitization (`patch_safety.py`), and GitHub App installation ownership verification (`/user/installations`).
- **Public access:** Keep `/`, `/studio`, `/impact`, `/how-it-works`, `/extension`, and `/brand` 100% open without sign-in or paywall.

## 3. UI, Accessibility & Mobile Rules
- Target **0 axe-core violations** (WCAG 2.0/2.1/2.2 A/AA + best-practice) and **0 horizontal overflow (`<= 2px`)** across dark & light themes from `320px` to `1440px`.
- Prefer native web primitives (`<dialog>`, `<details>`, semantic `<table>` with `@container` responsive stacking).
- Prevent layout blowouts: use `minmax(0, 1fr)` on responsive grids, `min-width: 0; max-width: 100%` on flex/grid containers holding `<pre>`/`<code>`, and `flex-shrink: 0` on direct children of scrollable `.dialog-body`.
- Maintain `>= 44px` touch targets on `@media (pointer: coarse)`, respect `prefers-reduced-motion` and `forced-colors`, and keep desktop header height locked (`50px`) with zero route-switch jump.

## 4. Build, Test & Verification (Required Before Commit)
- **Python packages:** `uv pip install --python .venv/bin/python <pkg>` (do not assume `.venv/bin/pip` exists).
- **Frontend build:** `cd frontend && npm run build`
- **Backend tests:** `.venv/bin/pytest -v backend/tests/`
- **E2E + axe-core + mobile audit:** `.venv/bin/python scripts/verify_e2e_a11y.py`
- **Local dev server:** `PORT=8081 .venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8081` *(set `PORT` explicitly; `8080` may be occupied)*.

## 5. Git & Cloud Run Deployment
- Keep commits small, focused, and clean (`git status` free of scratch files or `.env`).
- Always pass `--quiet` to `gcloud` commands.
- **CRITICAL:** On Cloud Run (`wayfinder-studio`, `us-central1`, project `wayfinder-2027`), **ALWAYS use `--update-env-vars` — NEVER `--set-env-vars`** (which wipes `GEMINI_API_KEY`, Firebase, and GitHub App credentials).
- Verify `/api/health` (`chromium_ready: true`, `gemini_configured: true`) after every deploy.
