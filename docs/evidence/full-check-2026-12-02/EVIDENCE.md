# The whole project run once: what was tested, and the evidence

| | |
|---|---|
| **Tested** | 2 December 2026, 00:15 to 01:17, on this laptop (12th Gen Intel Core i5-1235U, 12 logical CPUs, 23.7 GB, Windows 11) |
| **Code** | Commit `a8d59bc` (branch `integration/ovulite-complete`), with four documents changed and not yet committed (the human image set's deletion noted) |
| **Where** | The QA app: the code checked out, on a fresh copy of the development database (931 transfers, migration 059), backend on port 8010 and the production build of the frontend on 5175. The demo stack: Docker, production mode, release 0.11.0 with the code of 26 November and the Matching screen of 1 December, on 8000 and 5174 |
| **Why** | The owner asked for the whole project to be run before a clean-up, so that nothing in use is deleted: the 643 clean-up candidates (1.25 GB) were set aside in `.work/_quarantine/` first (the list: `00-set-aside/MOVED.txt`). Everything below ran without them |
| **Evidence** | The logs and reports in this folder, and **every screen as each role sees it**: [SCREENS.md](SCREENS.md), grouped by the SRS module (455 views, 447 images, 16.8 MB as WebP; an identical image is stored once). The journeys' screenshots and files, the speed run's every request and the Matching screenshot are kept on the laptop only, in `.work/evidence/full-check-2026-12-02/` |

## 1. Every test, its result

| # | Test | Where | Command | Result | Files |
|---|---|---|---|---|---|
| 1 | Where everything runs | Laptop | `docker ps`, the listening ports, the development database | Demo: 5 containers up (frontend, backend, database, literature model, daily backup); development database on 15460 at migration 059 with 931 transfers | `01-where-it-runs/` |
| 2 | Documents: links and versions | Docs | `.work/check_docs.py` | **43 files, 0 broken links**, every version in step with the index | `02-documents/` |
| 3 | Frontend: type check, lint, usability rules, dead controls | Code | `npx tsc -p tsconfig.app.json --noEmit`, `npm run lint`, `npm run check:usability`, `npm run check:controls` | **All clean** | `03-frontend-checks/` |
| 3b | Frontend production build | Linux (Docker) | `vite build` in `node:22-alpine`, as the demo image builds it | **Built in 2.65 s.** On Windows the build tool was blocked by Smart App Control (`try_build.log`), as before; the security setting was not changed | `03-frontend-checks/` |
| 4 | Machine learning | Code | `pytest ml/tests` | **13 passed** | `04-ml/` |
| 5 | Backend: unit, integration, regression, acceptance | Code (SQLite) | `pytest -q --ignore=tests/e2e` | **1,307 passed, 10 skipped, 0 failed** | `05-backend-suite/` |
| 6 | The 10 skipped: tests that need a PostgreSQL test database | A throwaway database on the development server, dropped afterwards | `TEST_DATABASE_URL=... pytest -rs tests/integration/...` | **6 passed, 4 failed** (§2) | `06-postgresql-only-tests/` |
| 7 | The API called as every role, on PostgreSQL | QA app | `pytest tests/e2e -m e2e` | **116 passed, 0 failed** | `07-live-api/` |
| 8 | Each role's work from start to finish in a real browser, the idle sign-out included | QA app, sessions ending after 2 idle minutes | `npm run e2e:journeys` | **283 of 283 steps** | `08-journeys/` |
| 9 | Every screen as every role | QA app | `npm run e2e:walkthrough` | **323 visits as 5 roles, 63 at 1280 × 720, 126 at 768 and 390 px wide, 7 signed out: 0 unexpected failures, no request refused, no staff data on a viewer's screen** | `09-walkthrough/` |
| 10 | Accessibility (axe-core, WCAG 2.1 A and AA; keyboard reach and visible focus) | QA app | `node e2e/a11y.mjs` | **61 screens: 0 violations, 0 controls out of reach, 0 focus not shown** | `10-accessibility/` |
| 11 | Load and reach: requests and time per home, clicks to what each role looks for | QA app | `node e2e/load.mjs` | **No failure**; homes ready in 0.5 to 1.2 s (median) | `11-load/` |
| 12 | Speed under the reference workload (30 staff, 100 viewers, the public page 60 a minute), 3 minutes | QA app | `python scripts/measure_performance.py --seconds 180` | **PER-1 to PER-4 all met, 0 of 1,812 requests failed**; 95th percentiles 0.07 s (animal record), 0.23 s (lists and dashboards), 0.24 s (estimate), 0.32 s (image graded) | `12-performance/` |
| 13 | The demo stack: each role signs in, then the rehearsal of the demo's order between a backup and its restore | **Demo stack** | `.work/demo_smoke.py`; `scripts/demo.ps1 backup`; `scripts/demo_rehearsal.py`; `scripts/demo.ps1 restore` | Every role signed in and its home opened. **Rehearsal 39 of 41** (§2). Restored in 0.3 minutes, every counted table equal to the backup | `13-demo/` |
| 14 | Continuous integration on GitHub | GitHub | `.github/workflows/test.yml` | **Run on `a8d59bc`: success** | `14-ci/` |
| 15 | What is extra and what is missing in the tracked files | Code and docs | `.work/fullcheck/audit.py`, each finding then checked by hand | §3 | `15-extra-and-missing/` |

Nothing set aside was needed: every check that passed before passed without the 643 candidates.

## 2. What did not pass, and why

| Test | What happened | Cause | The application |
|---|---|---|---|
| Rehearsal: "estimates the pregnancy chance, says the model is experimental and keeps its file's hash" | Answered 200, experimental, with its 64-character hash; the check failed on the summary's first word | The rehearsal still expects the summary to begin "Experimental". Since 26 November the demo estimates with its labelled model, whose summary begins "Demonstration: ..." on purpose (DEC-157) | Correct; the rehearsal is out of date |
| Rehearsal: "the local model answers from the papers, every claim citing its passages" | The server showed the passages instead of the answer: "The generated answer said something its cited passages do not say" | The small local model wrote a claim its passages do not support, and the server's check refused it (FR9.12). The model's answers vary from run to run: the same question passed on 24 November | Correct; the guard did its work. On the day the question may show passages instead of an answer |
| 4 of the 10 PostgreSQL-only tests | `test_transfers_crud` 422; `test_import_csv_and_seed_from_disk` and `test_predict_with_real_et_record_payload` 410; `test_analytics_and_qc_endpoints_smoke` 404 | They were written before later rules and never ran since (skipped here and in CI): a transfer edit now meets the rules of a new record (422); the old CSV upload was replaced by Data Import (410, "use /intake/preview"); analytics on an organization with no transfers says so instead of showing 0 (404) | Correct; the tests are out of date |

## 3. Extra and missing (each finding checked by hand)

| Kind | Finding |
|---|---|
| Extra code | The grading code from before option A: `ml/grading/grade_classifier.py`, `train.py`, `run_training.py`, `train_ordinal_fusion.py`, `train_real_grading.py`, `run_ablation.py`, with `models.py` and `preprocessing.py` that only they use. The application serves option A (`option_a.py`) and imports none of them; they are how the earlier evaluations in the dataset card were made |
| Extra code | `ml/pregnancy_prediction/run_experiment.py`, a command no document or script runs; `frontend/src/lib/caseRecord.ts`, which no file imports |
| Extra files | 13 pictures in `frontend/public/` that no page shows (12 licensed photos kept for later, `CREDITS.md` there, and `auth/login-bg.png`) |
| Missing in the documents | `DEPLOYMENT.md` names `OVULITE_SMTP_HOST` but not `OVULITE_SMTP_PORT`, `_USER` and `_PASSWORD` (they are in `HANDOVER.md`); the literature model's settings (`LITERATURE_OLLAMA_URL`, `LITERATURE_GENERATION_MODEL`, `LITERATURE_EMBEDDING_MODEL`, `LITERATURE_MODEL_URL`) and `OVULITE_EMBRYO_STORAGE_YEARS` are in no current document but the configuration list |
| Missing in the documents | `SECURITY_REVIEW.md` F4 names `tests/regression/test_agent_organization_isolation.py` as its evidence; the test was removed with the agent (FR11.1, 5 November) |
| Not a finding | The other paths the documents name that no longer exist are written as removed (FR6.13, FR11.1, PLAN 0.4) |

## 4. What these tests do not show

- Whether people understand the screens (USE-1 to USE-11) and whether a screen reader user can work (ACC-1, ACC-2): only the usability test with people shows it ([USABILITY_TEST.md](../../USABILITY_TEST.md)).
- Text contrast was not measured again in this run (last: 21 November, 57 pages, 0 below AA).
- The work without the internet was shown on 26 November ([offline-2026-11-26](../offline-2026-11-26/)), not again here.
- Speed was measured for 3 minutes, not the 5 of release 0.7.0.
