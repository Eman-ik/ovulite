# Screen walkthrough (frontend)

Signs in through the real login form as each role (administrator, embryologist, veterinarian, researcher, viewer),
opens every screen, and checks what a user meets. Five field screens are also opened at phone width (390 px), and a
few pages signed out. It drives headless Chrome (or Edge) over the DevTools protocol; nothing extra is installed.

The live API checks are in `backend/tests/e2e/`. **Run those first**: they create the QA copy of the database and the
accounts this walkthrough signs in with.

## Run

With the backend running on the QA database (see `backend/tests/e2e/README.md`) and the frontend dev server on 5174:

```bash
npm run e2e:walkthrough
```

Settings (environment variables, all optional): `OVULITE_E2E_APP` (default `http://localhost:5174`), `CHROME_PATH`,
`OVULITE_E2E_ADMIN_PASSWORD`, `OVULITE_E2E_SETTLE_MS` (how long each screen may load, default 2600).

## What it checks

| Fails the run | Reported as a known gap (with the PLAN step that fixes it) |
|---|---|
| A JavaScript exception on any screen | Viewers can open staff screens that show data (SEC-17, PLAN 2.1) |
| An API call that fails (server error, 400 or no response) | Analytics trends fail for a month without results (FR7.22, PLAN 2.3) |
| A blank screen | Invented figures on the landing page (FR7.33, PLAN 0.4) |
| A staff screen reachable while signed out | Dead "Forgot password?" control and Terms link (USE-13, PLAN 0.4) |
| A field screen that scrolls sideways at phone width | |
| A JavaScript exception or blank page while signed out, or a demonstration Google sign-in on the public sign-up page (FR1.23) | |
| **A known gap that has closed** (remove it from `KNOWN_GAPS` and update docs/STATUS.md) | |

Results go to `e2e/out/` (ignored by git): `report.md`, `report.json` and a screenshot of every screen visited.
