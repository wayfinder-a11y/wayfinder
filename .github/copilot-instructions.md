# Copilot Instructions — Wayfinder

Follow [AGENTS.md](../AGENTS.md) as the single source of truth for all rules and invariants, and consult [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) for module responsibilities and API contracts.

Key reminders:
- **License:** GNU AGPLv3 (`LICENSE`). Never change it or add incompatible dependencies.
- **Secrets:** Never commit `.env`, `.pem`, or credentials; never log secret values.
- **Quality gate:** Run `just check` (`build` + `pytest` + Playwright `axe-core` audit) before committing, keeping **0 axe violations** and **0 horizontal overflow (`<= 2px`)** from `320px` to `1440px`.
- **Cloud Run deploys:** Always use `--update-env-vars` (never `--set-env-vars`), pass `--quiet`, and run `just smoke` afterward.
