# Measurements

Each number has a date and a script. The numbers belong to the version of that date.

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
- **A separate checker, and new prompts** (2027-01-02, one live run each). After the 39 runs, the prompts changed: the simulated user now writes plain sentences, without feelings. The results stayed as before. `axe-core` counted the elements with a WCAG A or AA error in the same runs:

  | Demo page, lens | Task before → after | Our findings | `axe-core` |
  |---|---|---|---|
  | `/demo/checkout`, screen reader | blocked → completed | 11 → 0 | 3 → 0 |
  | `/demo/checkout`, low vision | completed → completed | 11 → 0 | 3 → 0 |
  | `/demo/civic-portal`, motor tremor | blocked → completed | 16 → 0 | 31 → 0 |
  | `/demo/saas-billing`, voice control | blocked → completed | 7 → 0 | 1 → 0 |

- **The repair alone** (`scripts/eval_repair.py`, 2027-01-02, 10 repairs on 5 pages): 10 of 10 tasks work with the keyboard alone, 0 findings are open, 0 keyboard traps stay, and `axe-core` finds no new problem. One repair took 10 s and cost $0.034. With `gemini-4-neon` as the only model it took 21 s and cost $0.074. The script stops with an error when a model does not pass these limits.
- **The changed source file, measured separately** (2027-01-01, one run for each demo page): `git apply` accepted 4 of 4 diffs, and the findings of the four files went from 45 to 1. The open one is the missing captions.
- **Our own pages** (`scripts/verify_e2e_a11y.py`): 7 pages in 2 themes and 4 screen sizes, and the main actions of the studio. `axe-core` finds 0 violations of WCAG 2.0, 2.1 and 2.2 A/AA and of its best-practice rules. No page scrolls sideways.
- **Automated tests** (`backend/tests/`): more than 200. They cover the page checks, the keyboard audit, the patch filter, the complete run, parallel visitors, the limits of the paid work, logins, encrypted data, and pull requests.
