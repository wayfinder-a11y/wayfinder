# All features

The [README](../README.md) explains the main story. This page lists the rest.

## The studio (`/studio`)

- **Any public page.** Write an address, for example `example.com`. Wayfinder opens it in a Chromium browser on the server and streams the picture to you. It does not open private network addresses, and it says so when an address is a PDF, JSON, or a redirect loop.
- **Four demo pages** with typical problems: Aurora Checkout, Metro Civic Portal, Nimbus Billing, and Pulse Media.
- **12 lenses.** You use the page yourself through a lens. "Split" shows the original and the lens side by side. "Strength" changes how strong the lens is.
- **Desktop or phone.** The phone view has 390×844 px and touch, and four more checks.
- **Quick Scan, no AI.** It runs 22 checks for WCAG 2.2 in the code of the page. It also presses the Tab key, asks for less motion, and makes the page narrow (640 px). The result has one card for each kind of problem. Red boxes on the live page show where it is, with the number of the card. A phone page gets the four phone checks too.
- **Page login.** For a page behind a login, give headers, cookies, storage values, or secrets. They stay in the memory of the server for this session, and they go only to the address of your page. Gemini gets the name of a secret, not its value.
- **Your voice.** The voice of your own computer reads the words of the simulated user. With "Voice off", your screen reader gets the words. Gemini 3.8 Flash TTS speaks only when you select it.

## The repair

- Each patch goes through a filter for CSS and JavaScript before it touches the page. When a patch hides the page, Wayfinder removes it.
- After the audit, switch the patch off and on, compare the page before and after, and use the repaired page yourself.
- **Source change.** Gemini 4 Neon changes a demo file, HTML or JSX that you paste, or a file in a repository. Wayfinder opens a complete HTML file in a browser without a network, runs the checks again, and writes the result into the pull request.
- **Reports.** Save the result as HTML, Markdown, or JSON.

## My sites (`/cabinet`), optional

On wayfinder.cloud.run, your own pages, source changes, and more than one live audit each day need a Google login. Each account has an AI budget for each day. The demo pages, their lenses, Quick Scan on them, and the recorded audit need no login. On your own server, no login is necessary. With an account, or as a guest, you can:

- save pages with their login data, encrypted with Cloud KMS (AES-256-GCM),
- see the results of earlier audits,
- connect GitHub (an app with access to the repositories that you select, and keys that work for one hour), GitLab, or Bitbucket.

## Chrome extension (`/extension`)

- **For me** helps on any page: clearer colors, larger text, bigger buttons, a guard against accidental clicks, less motion, text distances from WCAG 1.4.12, a reading ruler, and a scan for one switch.
- **Read aloud, explain, and describe images** start only when you press them. Explain and describe use Gemini, and the side panel says what leaves your computer.
- **For developers** shows the open page through a lens, and saves the CSS of a repair.

## Limits of the free service

- The service has an AI budget for each day, and a limit for each visitor and hour. Then the lenses and Quick Scan still work, and the studio plays a recorded audit.
- Three live browsers run on one server at the same time. More servers start when they are necessary.
