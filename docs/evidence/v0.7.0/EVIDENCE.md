# Ovulite 0.7.0: what was tested, and the evidence

| | |
|---|---|
| **Release** | 0.7.0, commit `f2e2356`, tag `v0.7.0` (pushed 21 November 2026) |
| **Tested** | 21 November 2026, on this laptop (12th Gen Intel Core i5-1235U, 12 logical CPUs, 23.7 GB, Windows 11) |
| **Where** | The Docker demo stack as it will be shown (production mode, release 0.7.0, migration 044), and the QA app (the same code on a copy of the development database, `backend/tests/e2e/make_qa_db.py`) |
| **Evidence** | The logs and reports in this folder. The screenshots (about 380 MB) were kept as zips on the laptop only, and deleted on 2 December 2026 (DEC-160); the screens as they are now are in [the full check of that day](../full-check-2026-12-02/SCREENS.md) |

## 1. Every test, its result

| # | Test | Where | Command | Result | Files |
|---|---|---|---|---|---|
| 1 | Every screen as every role, at 1280 × 720 and signed out | **Demo stack** | `node e2e/walkthrough.mjs` (the demo's admin password; the QA logins added, then the clean backup restored) | **300 visits as 5 roles, 59 at 1280 × 720, 7 signed out; 0 unexpected failures; no request refused; no staff data on a viewer's screen** | `01-demo-walkthrough/` |
| 2 | Type check, lint, dead controls, production build | Code | `npx tsc -p tsconfig.app.json --noEmit`, `npm run lint`, `node e2e/dead-controls.mjs`, `npx vite build` | **All clean** | `02-static-checks/` |
| 3 | Backend: unit, integration, regression, acceptance | Code (SQLite) | `pytest -q --ignore=tests/e2e` | **1080 passed, 11 skipped, 0 failed** | `03-backend-suite/` |
| 4 | Machine learning | Code | `pytest ml/tests` | **13 passed** | `04-ml/` |
| 5 | The datasets against the workbook | `OVULITE_DATASETS/` | `python OVULITE_DATASETS/_audit/validate_datasets.py` | **80 of 80 checks passed** | `05-datasets/` |
| 6 | The API called as every role, on PostgreSQL | QA app | `pytest tests/e2e -m e2e` | **96 passed, 0 failed, no known gap** | `06-live-api/` |
| 7 | Each role's work from start to finish in a real browser, with the idle sign-out | QA app, sessions ending after 2 idle minutes | `npm run e2e:journeys` | **167 of 167 steps; nothing left out** (the idle sign-out ran: warning, countdown, "stay signed in", the session ended, the reason given, renewal refused) | `07-journeys/` |
| 8 | Every screen as every role | QA app | `node e2e/walkthrough.mjs` | **300 + 59 + 7 visits, 0 unexpected failures, no request refused** | `08-walkthrough-qa/` |
| 9 | Text contrast (WCAG AA), measured on the rendered pages | QA app | `node e2e/contrast.mjs known` then without `known`; `python e2e/contrast_check.py e2e/out/contrast` | **The known-answer page 11 of 11; 57 pages, 0 text colours below AA** | `09-contrast/` |
| 10 | Speed under the reference workload (30 staff, 100 viewers, the public page 60 a minute), 5 minutes | QA app | `python scripts/measure_performance.py --seconds 300` | **All four met, no request failed**: animal records 1016 requests, 95th percentile 0.07 s (limit 3 s); lists and dashboards 1026, 0.16 s (4 s); estimates 162, 0.26 s (10 s); gradings 40, 0.32 s (15 s, target 5 s) | `10-performance/` |
| 11 | The demo stack: every role, each heavy feature once, the rehearsal of the demo's order, the backup and its restore | **Demo stack** | `.work/p3a_smoke.py`; `scripts/demo_rehearsal.py`; `scripts/demo.ps1 backup` / `restore` | **Smoke 16 of 16** (the grader, an estimate, a client's PDF report kept on its history, a save sent twice saved once, the literature model's answer in 60 s); **rehearsal 36 of 36**, twice; the clean backup `backups\demo\2026-11-21_123832` restored in 0.2 minutes, every counted table matching | `11-demo-stack/` |
| 12 | Continuous integration on GitHub | GitHub | `.github/workflows/test.yml` | **Run 44881040176 on `f2e2356`: all three jobs pass** (backend and ML, frontend type check, lint and build, live API on PostgreSQL) | GitHub Actions |

Earlier runs of this release's work (Phase 1 and Phase 2 end checks, the performance runs, the demo's reset and rehearsals) are in `00-earlier-runs/`.

## 2. What these tests do not show

- **The pregnancy estimate works, but the model does not tell pregnancies apart better than chance** (ROC-AUC 0.49 on 165 later transfers). Every screen that shows an estimate says it is experimental.
- **The grader answers poor or usable**, tested on public *Bos indicus* images, not on Ovulite's own; whether grades 1 and 2 are both usable is the vet team's question (OI-19).
- **Not measured:** chart text drawn in SVG, placeholders, and messages shown only after an action (contrast); speed on the demo stack itself (measured on the QA app, the same code).
- **Not tested with people:** the usability requirements (USE-1, 2, 3, 6, 9, 10, 11) need users; HTTPS (SEC-9) needs a server.

## 3. How much is complete (STATUS, 21 November 2026)

| | Total | Built | Partly built | Not built | Not checked |
|---|---:|---:|---:|---:|---:|
| Must | 243 | **174 (72%)** | 60 | **0** | 9 |
| Should | 106 | 28 | 20 | 45 | 13 |
| Could | 9 | 1 | 1 | 6 | 1 |
| All (10 removed left out) | 358 | **203 (57%)** | 81 | 51 | 23 |

What can be said: *"Of the 243 requirements that must be met, 174 (72%) are built and checked, every other one is started, and none is missing; of all 358, 203 (57%) are built. What is built was tested on 21 November in every way listed above, on the demo itself."*
