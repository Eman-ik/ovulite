# Screen walkthrough (frontend)

> When this machine cannot build the frontend (on 16 November 2026 Windows blocked the build tool's native file),
> serve CI's build instead of the dev server: `gh run download <run id> -n frontend-dist -D .work/frontend-dist`,
> then `node frontend/e2e/serve-dist.mjs .work/frontend-dist` from the repository root. Both checks below run
> against it unchanged.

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
| A JavaScript exception on any screen | None open: PLAN 2.3 closed the last one (FR7.22) |
| An API call that fails (server error, 400 or no response) | |
| A viewer who signs in anywhere but `/welcome`, or stays on any staff screen (SEC-17, DEC-21) | |
| A laboratory screen a veterinarian can open (DEC-82) | |
| A request the server refuses (401 or 403): a screen asked for something its role may not read | |
| A blank screen | |
| A staff screen reachable while signed out | |
| A field screen that scrolls sideways at phone width | |
| A JavaScript exception or blank page while signed out, or a demonstration Google sign-in on the public sign-up page (FR1.23) | |
| A percentage or a known invented claim on the landing page (FR7.33) | |
| "Forgot password?" or a Terms line while neither works, a planned module in the sidebar, or a floating button on any screen (USE-13) | |
| **A known gap that has closed** (remove it from `KNOWN_GAPS` and update docs/STATUS.md) | |

Results go to `e2e/out/` (ignored by git): `report.md`, `report.json` and a screenshot of every screen visited.

# User journeys

`journeys.mjs` follows one person's work from start to finish as each role, in the same headless browser: the
embryologist; the veterinarian (the transfer form and its rules, the pregnancy estimate from the transfer, a pregnancy
check, the refusal that follows for a pregnant recipient); the administrator (dashboard and analytics); the researcher
(reads everything, changes nothing); the viewer (kept out); the estimate screen without a model; an invitation
accepted (PLAN 2.5); the idle sign-out, run only when the app was started with `-IdleTimeoutMinutes 2`; and
sign-in throttling, last, because sign-in from this computer then waits a minute. It refuses any database but
the QA copy, and creates the QA logins it needs. Between users it clears the sign-in cookie as well as storage.
The administrator's journey exports the transfers (PLAN 2.6); the browser saves the file in
`e2e/out/journeys/downloads/`, never in your Downloads folder, and the journey reads it.

```bash
npm run e2e:journeys
```

The report (`report.md`, one line per step) and a screenshot per journey go to `e2e/out/journeys/`. The owner's guide
to the same journeys, by hand, is [docs/CHECKING.md](../../docs/CHECKING.md).
