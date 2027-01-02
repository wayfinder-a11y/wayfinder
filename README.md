# Wayfinder

**See where people get stuck. Repair it live.**

Wayfinder shows where a web page stops people with disabilities, repairs it live with Gemini, and tries the same task again to see if it works.

[Try it](https://wayfinder.cloud.run/studio?persona=voice_control&preset=saas-billing) (the demo pages need no account) · [How it works](https://wayfinder.cloud.run/how-it-works) · [Architecture](docs/ARCHITECTURE.md)

| Before | After the repair by Gemini |
|---|---|
| ![A booking calendar with 28 tiny dates. Only green or red shows which dates are free.](frontend/public/brand/civic-before.webp) | ![The same calendar. The dates are large. Each free date has a check mark, and each full date has a cross.](frontend/public/brand/civic-healed.webp) |

## Try it in two minutes

1. Open the [Voice Control lens on a demo page](https://wayfinder.cloud.run/studio?persona=voice_control&preset=saas-billing). You can use the page only with voice commands. Without a microphone, type them.
2. Give the command `Click Accept`. The cookie notice closes.
3. Give the command `Click Workspace`. Nothing happens, because in the code this menu is only a box.
4. Press **Run the audit**. One audit each day needs no login. For more audits, sign in with Google. Gemini gets the same limits and a task. It gets stuck, repairs the page, and tries again. This takes about 70 seconds. If the free AI budget of the day is used up, the home page plays a recorded audit.
5. Press **Repaired page** and give the command `Click Workspace` again. The menu opens. Press **Broken page** and give the command again: nothing happens.

Then sign in and try a public page that you know.

## What happens in one run

| Step | Who | What |
|---|---|---|
| 1. Measure | Code, no AI | 22 checks of the page, and up to 40 presses of the Tab key. |
| 2. Try | Gemini Helium (`gemini-helium`) | Works on a task with the limits of the lens (Interactions API, Computer Use). With the screen reader and switch lenses it gets no picture, only the accessibility tree and a keyboard. With Voice Control it gets the picture and can only say commands. With the other lenses it gets the changed picture, and from the second step also up to 400 characters of the page text. |
| 3. Judge | Gemini Decision 2 (`gemini-decision-2`) | Answers six fixed questions after each step, for example: is the goal reached? |
| 4. Repair | Gemini Helium | Writes a small CSS and JavaScript patch. A filter blocks unsafe code. |
| 5. Check | Code, then Gemini 4 Neon (`gemini-4-neon`) | The 22 checks run again. Code repairs what has only one correct answer, for example the nearest readable text color. Neon repairs the rest. |
| 6. Try again | Gemini Helium | Same task and same limits, with at most 11 steps in both tries. |
| 7. Ship | Gemini 4 Neon | Changes the source file. Wayfinder checks a changed HTML file in a browser, and it can open a pull request. |

The free voice of your computer reads the words of the simulated user. Gemini 3.8 Flash TTS (`gemini-3.8-flash-tts`) speaks when you select it.

## Results

39 live Gemini runs on the four demo pages: each of the 12 lenses three times, with both modes of Tunnel Vision (2027-01-02, commit `28dd232`).

| Tasks completed | Before the repair | After it |
|---|---|---|
| Screen Reader, Switch Access, Voice Control | 0 of 9 | 9 of 9 |
| Motor Tremor, Epilepsy | 2 of 6 | 6 of 6 |
| The other eight modes | 24 of 24 | 24 of 24 |
| **All** | **26 of 39** | **39 of 39** |

- With the other eight modes, the simulated user completed the task before the repair too. There the repair removes findings, but it does not change the result of the task.
- The findings went from 447 to 12. All 12 are missing captions. Wayfinder does not write captions, because Gemini did not hear the audio. A person must write them.
- The median run took 79 seconds. The median repair took 9 seconds.
- In a test of 10 repairs on 5 pages, Helium needed 10 seconds and $0.034 for one repair. Gemini 4 Neon needed 21 seconds and $0.074. That is why Helium writes the first repair.
- A test page that the prompt does not know went from 20 findings to 0 in 3 of 3 runs.

All numbers and the method: [docs/BENCHMARK.md](docs/BENCHMARK.md). Run it again: `scripts/benchmark_personas.py --repeat 3`.

## The 12 lenses

Screen Reader, Low Vision, Color Blind (three types), Tunnel Vision with Center Loss, 200% Zoom, Deaf and Hard of Hearing, Motor Tremor, Switch Access, Voice Control, Dyslexia, Motion, and Epilepsy.

A lens shows barriers. It does not show what it is like to have a disability. Automatic checks find only a part of all problems, so test with disabled people too.

The Epilepsy lens never shows a flash. Wayfinder counts the flashes in memory and holds the animation before it starts. It cannot do this for videos and GIF files.

## Also in this repository

- **Chrome extension** ([`extension/`](extension), [install it](https://wayfinder.cloud.run/extension)): clearer colors, bigger buttons, less motion, and safer clicks on any page. Three Gemini tools start only when you press them.
- **Reports** of each run as HTML, Markdown, or JSON.
- **My sites**, optional, with an account: saved pages, with login data encrypted by Cloud KMS.

All features: [docs/FEATURES.md](docs/FEATURES.md).

## Run it on your computer

You need [uv](https://docs.astral.sh/uv/) and Node 22 or newer.

```bash
cp .env.example .env     # then write your GEMINI_API_KEY into .env

uv venv .venv
uv pip install --python .venv/bin/python -r backend/requirements.txt
.venv/bin/playwright install chromium

(cd frontend && npm ci && npm run build)

PORT=8080 .venv/bin/uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8080
```

Open http://127.0.0.1:8080. Without a key, all lenses and Quick Scan work. With [just](https://github.com/casey/just), `just check` runs the build, the tests, and the accessibility check of our own pages.

## Safety

- A filter checks each patch before it touches a page. It blocks network calls, `eval`, new scripts and frames, and code that hides the whole page.
- Wayfinder does not open private or internal network addresses.
- Gemini gets the name of a secret, not its value. Wayfinder types the value.

## License

[GNU AGPLv3](./LICENSE). Commercial licenses are available: `yurii@serhiichuk.dev`.

- An entry for the hackathon "Build the future with the Gemini API". Built 100% newly during the December 31, 2026 – January 10, 2027 hackathon window.
- Open-source libraries: FastAPI, Uvicorn, Playwright, Pillow, Pydantic, httpx, React, Vite, Firebase Web SDK, Lucide icons, `axe-core` (a copy is in `backend/app/vendor`, MPL 2.0).
- Official SDK and cloud services: `google-genai`, Firebase Auth, Cloud Firestore, Cloud KMS, Cloud Run.
- Author: Yurii Serhiichuk
