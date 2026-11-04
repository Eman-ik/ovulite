# Development change history: `56cf6be` → `ba9126e`

**Range:** 30 commits, of which 27 are ordinary commits and 3 are merges. 205 files changed, +52,665 / −2,989 lines.
- Most added lines are data: `OVULITE_DATASETS/` holds 42 files and +40,030 lines.
- Code: the frontend has 114 files changed (+8,755 / −2,154); the backend has 39 files changed (+3,103 / −687).
- No database migration was added. The schema is still at Alembic head `018_embryo_ai_assessment`.
- No model was retrained.

**How each change was checked:**
- **Verified:** the claim was confirmed by a test run or live call in this audit.
- **Claimed:** the claim comes from a commit message or document and was not re-tested here.

## Phases

| Phase | Dates | Branch of origin | Commits | Purpose | Effect |
|---|---|---|---|---|---|
| A. Frontend restructure | 2026-10-25 | `refactor/frontend-restructure` | `4fddedb` `57fc59b` `752359b` `d5ea568` `e004b81` `e1d1368` | Rebuild the UI to the master specification: feature folders, a dark shell, top-level routes (`/dashboard`, `/animals`, `/opu`, …) with `/app/*` redirects, permission-based navigation | 62 route paths (13 with parameters). New screens: animal registry, farms and clients, activity, OPU/lab/embryo/recipient/transfer/pregnancy detail pages, analytics sections, data-quality issue queue, settings, audit log. Three screens are **labelled "Planned"**: Client Orders, Artificial Insemination, Decision Support |
| B. Real dataset and importer | 2026-10-30 | `data/et-summary-datasets` | `32ee00a` `9e4dab9` `00424e1` `330a9cd` `58ffbd7` `b0426c7` | Turn `ET Summary.ods` (931 transfers) into structured CSVs and import them into the existing schema; record open questions as review flags | `OVULITE_DATASETS/`; `backend/app/services/dataset_import.py` (1,168 lines); `scripts/import_ovulite_datasets.py` (dry run / rollback / `--commit`, refuses SQLite); PostgreSQL rounding report |
| C. Transfer and result fixes | 2026-10-30 | `fix/transfer-list-and-pregnancy-results` | `e0fa08d` `eed5940` | Stop one bad stored row from returning a 500 for the whole list; read "Non Pregnant" as Open; take Recheck out of rate denominators; retire legacy loaders; guard real imports from demo seeding | Response schemas without input validators, plus `data_issues` and `issues=` filter; `services/pregnancy_results.py`; `services/real_data_guard.py` |
| D. Open questions in the UI | 2026-10-30 | `feat/transfer-open-questions` | `324bce0` `c62bae6` | Show review flags and broken entry rules on the transfer page; Data column and filter | `TransferDetailPage`, `TransfersPage` |
| E. Integration | 2026-10-30 | — | merges `c36c2a0` `9cb2398` `60f63ac` | Combine A–D into `integration/ovulite-complete` | Two conflicts resolved (`CaseTimeline.tsx`, CLAUDE.md) |
| F. Post-merge fixes | 2026-10-30 | integration | `0136d99` `ac22fab` `5e2e775` `2288207` `d2b4084` `f6c8f9a` | Make `alembic upgrade head` work on fresh PostgreSQL; show the register's ET number; compute QC per organization from PostgreSQL; clear lint; fix a flaky auth test | `alembic/env.py` (VARCHAR(64) version table); `services/qc_data.py`; lint 0/0 |
| G. Security and tenancy | 2026-10-31 | integration | `6c853c1` `21ee900` `03edcde` | Scope the agent to the signed-in organization; stop sign-up and bootstrap granting admin; record the security review | Agent `/query` → 410; watchdog per organization; `/auth/register` viewer-only; production first admin from `OVULITE_INITIAL_ADMIN_PASSWORD`; `.gitignore` for secrets |
| H. UI tints | 2026-10-31 | integration | `bc8b7ff` | Make `bg-primary/NN` classes render | `--primary-rgb` token; badge and banner text recoloured for AA contrast |
| I. Schema proposal | 2026-10-31 | integration | `ba9126e` | A proposal only: pooled OPU, undated outcomes, CL precision, clients | `docs/SCHEMA_PROPOSAL.md`; **nothing implemented** |

## Component table

| Component | Original | Change | Current | Commits | Main files | Tests added | Remaining limitations | Verified? |
|---|---|---|---|---|---|---|---|---|
| Sign-up | Unauthenticated; role and organization from the body; any password | Viewer-only in the default organization; 403 for a role or organization; 8-character minimum | As changed | `21ee900` | `backend/app/api/auth.py` | `regression/test_auth_bootstrap_hardening.py` (10) | Still open to anyone, still active at once (S-04); duplicate emails; empty username | **Verified live** (403 / 422) |
| First admin and seed | Published password, also in production; open `/auth/seed` | Production needs `OVULITE_INITIAL_ADMIN_PASSWORD` (12+); seed → 403 in production | As changed | `21ee900` | `auth.py`, `.env.example` | same file | Depends on `ENVIRONMENT=production` (S-06) | Tests only |
| Secrets hygiene | `.gitignore` covered `.env` only | Adds `.env.*`, `dev-env.ps1`, `*.pw` | As changed | `21ee900` | `.gitignore` | — | Protects only branches that carry this file | **Verified** (`git check-ignore`) |
| Decision-support agent | Free-form SQL across organizations; watchdog over all organizations; 5 routes returned 500 | `/query` → 410; ORM queries scoped by organization; per-organization watchdog; `/diagnose` → 404 for other organizations, 422 without inputs | Admin-only, scoped | `6c853c1` | `api/autonomous_agent.py`, `phase3_watchdog/watchdog.py`, `phase1_semantic/text_to_sql.py` | `regression/test_agent_organization_isolation.py` (7) | SHAP diagnose → 500 without a model; vector store in memory and empty | **Verified live** (410; 200 instead of 500) |
| QC | Static CSV pipeline, the same for every tenant | Computed per organization from PostgreSQL | Live, scoped | `5e2e775` `2288207` | `api/qc.py`, `services/qc_data.py`, `ml/qc/*` | `integration/test_qc_api.py` (modified) | Alerts still have no lifecycle (acknowledge / resolve) | **Verified live** (organization B bodies differ) |
| Analytics | Static CSV artifacts | Unchanged | Still static and cross-tenant | — | `api/analytics.py` | — | S-02; 482 vs 931 transfers | **Verified live** |
| Transfer list robustness | One invalid stored row → 500 for the whole list | Response schemas without input validators; `data_issues` per row | List always loads | `e0fa08d` `eed5940` | `schemas/et_transfer.py`, `api/transfers.py` | `test_transfer_list_with_invalid_rows.py`, `test_transfer_issue_filter.py` | Other response validators still break reads: a calving under 150 days breaks `/outcome-chain` | Tests pass; calving case found live |
| Pregnancy result reading | "Non Pregnant" counted as not-Open; Recheck in denominators | Shared `normalize_pregnancy_result()`; Recheck excluded | PC1 = 263 / 919 = 28.6% | `e0fa08d` `eed5940` | `services/pregnancy_results.py`, `api/dashboard.py` | `test_non_pregnant_is_not_pregnant.py`, `test_recheck_not_in_rate_denominator.py` | — | **Verified** (database: 263 Pregnant, 656 Open, 4 Recheck, 8 empty; screen shows the same plus 2 synthetic) |
| Legacy loaders | `load_all_data.py` and others could write demo rows over real data | Retired; demo seeding refuses a real-data database | — | `eed5940` | `services/real_data_guard.py`, `scripts/*` | `test_legacy_loaders_retired.py` | — | Tests |
| Dataset import | CSV exports were stale subsets | `OVULITE_DATASETS/` (931 ETs) plus importer; review flags stored, not resolved | Dev database holds 10,546 imported rows | `32ee00a` `9e4dab9` `58ffbd7` | `services/dataset_import.py`, `scripts/import_ovulite_datasets.py` | `integration/test_dataset_import.py` | 136 pooled OPU sessions and 136 IVF batches not importable; 12 of 13 losses and all 10 calvings undated (schema) | **Verified** (database counts, see `db_audit_devdb.json`) |
| ET numbers | API exposed only `transfer_id` | `et_number` in timeline, cases, dashboard, lab, vet | Shown in the UI | `ac22fab` `2288207` | several API modules and schemas | `test_et_number_display.py` | Synthetic transfers without an ET number show "Transfer record N" | Live (UI) |
| Alembic on fresh PostgreSQL | `upgrade head` failed (revision id longer than VARCHAR(32)) | `env.py` creates `alembic_version` with VARCHAR(64) | Works | `0136d99` | `alembic/env.py` | — | — | Claimed. The dev database was built with the manual step, so `env.py` was not re-run here |
| Frontend shell and routes | `/app/*`, 25 pages, Decision Support page broken | 62 route paths, permission map, legacy redirects | See frontend audit | A, D, `2288207` | `frontend/src/**` (114 files) | **No frontend tests** | Three planned placeholder pages; UI permissions not enforced by the API | **Verified in browser** |
| Lint | 34 problems (26 errors) | Cleared | 0 problems | `2288207` | — | — | — | **Verified** |
| Tints | `bg-primary/NN` silently dropped | `--primary-rgb` channel token; AA text on tints | Renders | `bc8b7ff` | `index.css`, `tailwind.config.ts`, `badge.tsx` | — | `bg-destructive/10`, `bg-secondary/70`, `bg-muted/50` are still not generated | Verified in the earlier session; screens render in this audit |
| Schema | — | Proposal only | Unchanged | `ba9126e` | `docs/SCHEMA_PROPOSAL.md` | — | Needs approval and vet-team answers | n/a |

## Test results

| Suite | Original `56cf6be` | Current `ba9126e` |
|---|---|---|
| Backend (`backend/tests`, SQLite in memory) | 331 collected: **282 passed, 2 failed, 47 skipped** | 403 collected: **376 passed, 0 failed, 27 skipped** |
| ML (`ml/tests`) | 5 passed | 5 passed |
| `tsc -p tsconfig.app.json --noEmit` | 0 errors | 0 errors |
| `npm run lint` | **34 problems (26 errors, 8 warnings)** | 0 problems |
| `vite build` | succeeds | succeeds |

- **Why the current skip count differs.** The current backend run had the local prediction artifact (`ml/artifacts/v20261018_023917`) copied into the temporary worktree. That made 20 more model tests run. The previous session's run without it was 356 passed and 47 skipped.
- **The original's 2 failures** are the stale import and grading-model-info tests that phase C repaired.
- **72 new tests** (403 − 331). They cover the agent, auth bootstrap, the importer, ET numbers, pregnancy results, legacy loaders and transfer-list robustness.
- **Not covered by any test:**
  - the cross-organization holes S-01, S-02 and S-03;
  - refresh after logout;
  - login throttling;
  - the frontend.

## Unverified claims, kept separate

- **The 2026-10-31 AA contrast figures** (badges 8.42:1, banner 4.80:1) were measured in the previous session. They were not re-measured here; the screens were re-checked visually.
- **The `alembic/env.py` fresh-database fix** (`0136d99`) was not re-run against an empty PostgreSQL database in this audit.
- **The production-mode bootstrap** (F2, F3) is covered by unit tests only.
- **`MODULE_STATUS.md` and `docs/Ovulite 60% Implementation.docx`** are untracked documents in the main checkout. Statements taken from them are marked as such wherever they are used.
