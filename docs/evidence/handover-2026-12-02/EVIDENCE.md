# Before the handover: every check run twice, and the dashboard's dates fixed

| | |
|---|---|
| **Tested** | 2 December 2026, on this laptop (12th Gen Intel Core i5-1235U, 12 logical CPUs, 23.7 GB, Windows 11). First run 14:02 to 15:33, second run 15:35 to 16:33 (Pakistan time; the reports' own times are UTC) |
| **Code** | Commit `dbe116d` (branch `integration/ovulite-complete`) with the changes committed together with this folder: DEC-161 (farms' and clients' pages and the farm comparison for administrators only, the planned decision-support page removed), the PostgreSQL-only tests brought up to date and run in CI, and, for the second run, the fix of the dashboard's dates |
| **Where** | The QA app: the code checked out, on a fresh copy of the development database (931 transfers, migration 059), backend on port 8010 and the production build of the frontend (built in Linux, Docker) on 5175. The demo stack: Docker, production mode |
| **Why** | The owner asked for everything to be checked once more before the project is handed to Eman. During the first run the owner found the administrator's dashboard saying "Unable to load dashboard data from the server" while a date was being typed; the second run is after its fix |
| **Evidence** | The logs and reports in this folder: `01-before-the-fix/` and `02-after-the-fix/`. The screenshots stay on the laptop (`.work/evidence/handover-2026-12-02/`, four zips) |

## 1. Every check, its result

| Check | Command | First run | Second run (after the fix) |
|---|---|---|---|
| Backend: unit, integration, regression, acceptance (SQLite) | `pytest -q --ignore=tests/e2e` | **1,307 passed, 10 skipped, 0 failed** | **1,314 passed, 10 skipped, 0 failed** (7 new: `tests/regression/test_dashboard_dates.py`) |
| The 10 skipped: tests that need PostgreSQL | `TEST_DATABASE_URL=... pytest tests/integration/test_critical_endpoints_api.py tests/integration/test_grading_api.py` on a throwaway database | **15 passed** (the 4 out of date on the morning's run rewritten; CI now runs them too) | not repeated: no file they test changed |
| Machine learning | `pytest ml/tests` | **13 passed** | not repeated |
| Frontend: type check, lint, usability rules, dead controls | `npx tsc -p tsconfig.app.json --noEmit`, `npm run lint`, `npm run check:usability`, `npm run check:controls` | **All clean** | the two date files' lint checked again: clean |
| Documents: links and versions | `.work/check_docs.py` | **0 broken links**, versions in step with the index | — |
| The API as every role, on PostgreSQL | `pytest tests/e2e -m e2e` | **116 passed, 0 failed** | **116 passed, 0 failed** |
| Every screen as every role | `npm run e2e:walkthrough` | 318 visits, 62 at 1280 × 720, 124 at 768 and 390 px, 7 signed out: **2 unexpected failures** (§2) | same visits: **0 unexpected failures** |
| What each role may open (DEC-161) | `.work/fullcheck/access_matrix.mjs`: each role's menu read, then every screen opened | Each menu as expected (administrator 29 entries, laboratory 14, veterinarian 15, researcher 7, viewer none; the QA laboratory and veterinarian accounts are not data managers, so Imports is not in their menus); farms, clients and the farm comparison open for the administrator only | the same (`access.md`) |
| Each role's work in a real browser, idle sign-out included | `npm run e2e:journeys` | **283 of 283 steps** | **283 of 283 steps** |
| Accessibility (axe-core, WCAG 2.1 A and AA; keyboard) | `node e2e/a11y.mjs` | **61 screens: 0 violations, 0 controls out of reach, 0 focus not shown** | — |
| Load and reach | `node e2e/load.mjs` | **No failure** | — |
| Speed (30 staff, 100 viewers, the public page 60 a minute, 3 minutes) | `scripts/measure_performance.py --seconds 180` | **PER-1 to PER-4 all met, 0 failed requests** (`perf.log`) | — |
| The demo: each role signs in; the rehearsal between a backup and its restore | `.work/demo_smoke.py`; `scripts/demo.ps1 backup`; `scripts/demo_rehearsal.py`; `scripts/demo.ps1 restore` | Every role signed in; **41 of 41 rehearsal steps**; the restore matched its manifest in every counted table (18) | the demo rebuilt with the fix; every role signed in |
| The owner's dates typed on the demo, key by key | `.work/fullcheck/dash_typing.mjs` | the error appeared | **no error**; 6 requests, each for the whole range (`typing.log`) |

The PostgreSQL-only tests, ML, documents, accessibility, load and speed were not run again: nothing they cover changed between the runs.

## 2. What did not pass, and why

| Run | What happened | Cause | Done |
|---|---|---|---|
| First | The walkthrough found the administrator's `/analytics/charts` and `/settings` blank | Other checks were running on the same laptop at the same time; the pages had not drawn when they were read. Both open, and drew, in the quiet second run | Run again alone: 0 failures |
| First | The owner's report: typing a date in the dashboard's From field showed "Unable to load dashboard data from the server" | A date field reports every half-typed value: after two digits of the year it holds `0002-01-02`. Each value was sent at once; the server answered 500 for a start before year 1 (the previous period overflowed) and 400 while only one date was set | §3 |

## 3. The dashboard's dates (fixed 2 December)

- **Server** (`backend/app/api/dashboard.py`): a date before 2000 is read as 1 January 2000 (`EARLIEST_RECORD_DATE`; no record is older), and the previous period stops at the earliest date instead of failing. A start before 2000 now answers exactly what a start in 2000 does.
- **Screen** (`FilterBar.tsx`, `Topbar.tsx`, `datesReady()` in `dashboardFilters.ts`): the From and To fields keep what is typed and send a range only when it is whole: both dates, each from 2000 on, the first not after the second. Until then a line says so and the figures keep the last full range.
- **Tests** (`tests/regression/test_dashboard_dates.py`): starts in years 1, 2, 20, 202 and 1999 answer 200 on the KPIs, funnel, pipeline, charts and trends; an early start gives the same figures as 2000; a range with one date is refused with its reason.
