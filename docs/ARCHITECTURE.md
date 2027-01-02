# Wayfinder — Architecture & Contract Map

One page about the modules, the API, and the data. See also [all features](FEATURES.md) and [the measurements](BENCHMARK.md).

## 1. Repository Layout

| Path | Responsibility |
| --- | --- |
| `backend/app/main.py` | FastAPI app, REST endpoints, WebSocket `/ws/session/{id}`, static SPA & demo hosting, extension ZIP endpoint |
| `backend/app/config.py` | Pydantic `Settings` (Gemini models, Firebase Web config, Cloud KMS, GitHub App, GitLab OAuth) |
| `backend/app/models.py` | Shared DTOs (`AuthConfig`, `PatchProposal`, `RunSummary`, `SavedSiteDTO`, `VCSConnectionDTO`, etc.) |
| `backend/app/orchestrator.py` | Closed-loop run controller (Preview, Quick Scan, Phase 1 Before → Phase 2 Patch → Phase 3 Verify + Repair Pass 2) |
| `backend/app/run_helpers.py` | Parts of a run without browser or model: messages, order of findings, repairs with one measured answer |
| `backend/app/usage_guard.py` | Budget for the paid Gemini work: one for each day (shared by all instances), one for each account, and one for each visitor without an account |
| `backend/app/a2ui.py` | Compiles session state into declarative A2UI inspector cards |
| `backend/app/drivers/playwright_cdp.py` | Headless Chromium singleton, screencast streaming, `390×844` mobile touch mode, Tab/motion/reflow audits |
| `backend/app/vendor/axe.min.js` | `axe-core`, a separate checker. It counts the elements with an error before and after the repair, in its own script world. The result shows its numbers next to ours |
| `backend/app/drivers/page_scripts.py` | JavaScript for the audited page: DOM probe (22 checks + 4 mobile checks), code that adds and removes a repair |
| `backend/app/drivers/target_url.py` | SSRF guard for the audited address |
| `backend/app/engines/direct_gemini.py` | `google-genai` engine, one file for each part (`gemini_navigation`, `gemini_decisions`, `gemini_repair`, `gemini_speech`, `gemini_extension`, shared `gemini_client`): `gemini-helium`, `gemini-decision-2`, `gemini-4-neon`, `gemini-3.8-flash-tts`, unified diff normalizer |
| `backend/app/protocols/` | Provider-agnostic interfaces: `AgentEngine`, `BrowserDriver`, `RealtimeSink` |
| `backend/app/patch_safety.py` | Static CSS/JS sanitizer & visibility rollback guard (also protects `/api/heal/tab`) |
| `backend/app/visitor_limits.py` | Limits for pages, live browsers, tabs, and pull requests of one visitor; request size; security headers |
| `backend/app/drivers/egress_proxy.py` | The only way from Chromium to the network: looks up each name and refuses internal addresses |
| `backend/app/auth_secrets.py` | In-memory, origin-scoped `SecretVault`, `{{SECRET}}` resolution, `redact_probe()` |
| `backend/app/auth_firebase.py` | Firebase ID token verification (`get_current_user`, `get_optional_user`) |
| `backend/app/audit_log.py` | The saved form of an audit: `AuditLog` packs the messages, and the studio plays them again |
| `backend/app/cabinet_store.py` | `FirestoreCabinetStore` (scoped under `users/{uid}/...`) + `InMemoryCabinetStore` |
| `backend/app/vault_crypto.py` | Cloud KMS AES-256-GCM envelope encryption (`AAD = uid:resource_id`) + local test KEK |
| `backend/app/vcs/` | `github.py` (PAT + GitHub App installation mode), `gitlab.py`, `bitbucket.py`, `oauth.py` (RS256 JWT, HMAC state, OAuth 2.0) |
| `backend/app/git_pr.py` | Source diff generation & real GitHub PR / GitLab MR / Bitbucket PR creation |
| `backend/app/demos/` | 4 demo pages with typical accessibility problems (`checkout`, `civic-portal`, `saas-billing`, `media-hub`) |
| `frontend/src/pages/` | `ShowcasePage` (`/`), `CabinetPage` (`/cabinet`), `ImpactPage` (`/impact`), `HowItWorksPage` (`/how-it-works`), `ExtensionPage` (`/extension`), `BrandPage` (`/brand`) |
| `frontend/src/components/` | `StudioHeader`, `LaunchStrip`, `EmpathyPicker`, `BrowserTheater` (parts in `theater/`), Cabinet cards and dialogs (`cabinet/`), `A2UIRenderer`, `AuthModal`, `AuthSecretsDialog`, `PullRequestDialog`, `SiteFooter`, `WayfinderLogo` |
| `frontend/src/utils/exportReport.ts` | Responsive HTML report (`@container` stacked table), JSON/Markdown exports, `formatReadableDiff`, `formatReadableCss` |
| `extension/` | MV3 Chrome Extension v2.0.0 (tabs **For me** and **For developers**), strictly CSP-safe |
| `scripts/verify_e2e_a11y.py` | Offline `axe-core` + mobile layout (`320px–1440px`, dark/light) + HTML report + Auth/Heal checks |
| `scripts/smoke_live.py` | Post-deploy HTTP + `390×844` mobile Playwright smoke verifier |
| `infra/terraform/` | Terraform/OpenTofu IaC for GCP APIs, Cloud Run v2, `wayfinder.cloud.run`, Firestore, Cloud KMS, Firebase Auth, and GitHub Actions WIF |

## 2. REST API Surface

- **Public / Studio:** `GET /api/health`, `GET /api/presets`, `GET /api/firebase-config`, `GET /demo/{slug}`, `GET /downloads/wayfinder-extension.zip`
- **Extension Assist AI:** `POST /api/heal/tab`, `POST /api/assist/describe`, `POST /api/assist/simplify`
- **Source change and pull request:** `POST /api/pr/diff`, `POST /api/pr/create` (supports demo, paste, direct GitHub PAT, or `vcs_connection_id`)
- **Private Cabinet (Firebase Bearer required):**
  - `GET /api/cabinet/me`
  - `GET/POST /api/cabinet/sites`, `PATCH/DELETE /api/cabinet/sites/{site_id}`, `PUT/DELETE /api/cabinet/sites/{site_id}/auth`, `GET /api/cabinet/sites/{site_id}/runs`
  - `GET/POST /api/cabinet/vcs`, `POST /api/cabinet/vcs/{conn_id}/test`, `GET /api/cabinet/vcs/{conn_id}/repos`, `GET /api/cabinet/vcs/{conn_id}/files`, `DELETE /api/cabinet/vcs/{conn_id}`
- **VCS OAuth / GitHub App:**
  - `GET /api/cabinet/vcs/providers` *(public status & callback URLs, zero secrets)*
  - `POST /api/cabinet/vcs/github/start` → `GET /api/cabinet/vcs/github/callback`
  - `POST /api/cabinet/vcs/gitlab/start` → `GET /api/cabinet/vcs/gitlab/callback`

## 3. WebSocket Protocol (`/ws/session/{session_id}`)

- **Client → Server:** `preview_url`, `quick_scan`, `update_lens`, `start_run`, `stop_run`, `browser_input`, `a2ui.userAction`, `set_auth`, `authenticate`, `load_saved_site`, `pong`
- **Server → Client:** `connected`, `ping`, `cdp_frame`, `overlay`, `preview_ready`, `preview_slip`, `preview_idle`, `goal_suggestion`, `quick_scan_complete`, `scan_findings_shown`, `run_started`, `phase_changed`, `progress_update`, `step_frame`, `step_decision`, `caption`, `step_speech`, `step_audio`, `voice_result`, `pass_result`, `patch_applied_live`, `patch_toggled`, `control_mode`, `run_complete`, `model_activity`, `a2ui.surfaceUpdate`, `auth_updated`, `ws_authenticated`, `site_loaded`, `error`

## 4. Security & Data Invariants

- **Service limits:** `service_usage/{day}` holds one number, and no data about visitors.
- **Firestore layout:** Strictly `users/{uid}/sites/{siteId}`, `users/{uid}/sites/{siteId}/runs/{runId}`, `users/{uid}/audits/{auditId}` (facts), `users/{uid}/audit_messages/{auditId}` (packed messages and pictures, the newest 30 audits), `users/{uid}/vcs_connections/{connId}`.
- **Encryption:** Cloud KMS AES-256-GCM envelope with `AAD = f"{uid}:site:{site_id}"` or `f"{uid}:vcs:{conn_id}"`. Ciphertext is never returned to the browser.
- **GitHub App:** No long-lived PAT stored. Callbacks verify ownership via `/user/installations`; runtime mints ephemeral 1-hour installation tokens from RS256 app JWTs and calls `/installation/repositories`.
- **Browser Auth Vault:** Session-only in RAM, origin-checked route headers, host-scoped cookies, origin-guarded storage init script, `{{SECRET}}` masked typing, and `redact_probe()` before any Gemini call.
- **Public access:** All routes except `/cabinet` API actions remain 100% open without sign-in or paywall.
