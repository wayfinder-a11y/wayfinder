## Summary
<!-- Briefly describe what changed and why. -->

## Type of Change
- [ ] Bug fix
- [ ] Feature
- [ ] Accessibility / UI / Mobile polish
- [ ] Security / Cabinet / OAuth
- [ ] Docs / DX / CI

## Verification Checklist
- [ ] `just check` passes (`build` + `pytest` + `axe-core` audit: **0 violations**, **0 overflows** across `320px–1440px`, dark & light)
- [ ] No `.env`, `.pem`, tokens, or secret values added or logged
- [ ] Public routes remain open with zero sign-in/paywall (`/`, `/studio`, `/impact`, `/how-it-works`, `/extension`, `/brand`)
- [ ] AGPLv3 invariants preserved (`LICENSE` untouched)
- [ ] *(If deploying)* Used `--update-env-vars` (never `--set-env-vars`) and `just smoke` passed
