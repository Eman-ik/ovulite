# Gate 0: baseline and traceability

**Date:** 1 November 2026.
**Branch:** `integration/ovulite-complete`.
**Status:** this report is not committed. It is kept with the private audit material, as the plan asks, until you authorise committing it.

## 1. Baseline (verified, not assumed)

| Item | Value | How it was checked |
|---|---|---|
| Integration tip before Phase 1 | `ba9126e` (unchanged since the audit) | `git rev-parse` |
| Protected baseline | `feat/admin-laboratory-ordinal-grading` = `56cf6be`, unchanged | `git rev-parse`, before and after |
| Other local branches | `data/et-summary-datasets` b0426c7, `fix/…` eed5940, `feat/transfer-open-questions` c62bae6, `refactor/frontend-restructure` e1d1368: all unchanged | `git rev-parse`, after Phase 1 |
| Main checkout | On `data/et-summary-datasets`, with untracked files intact: `audit-2026-10-31/`, `dev-env.ps1`, `MODULE_STATUS.md`, `RUNNING.md`, `docs/SRS.md`, `scripts/` and others | `git status` |
| Work location | Separate worktree `../ovulite-integration`; the main checkout was never switched | `git worktree list` |
| Backend routes | 192: 8 need no login, 85 accept any logged-in role, 99 are role-restricted | Route inventory from FastAPI's dependency tree (`audit-2026-10-31/evidence/tools/routes_dump.py`) |
| Frontend routes | 62 route paths (13 with parameters); 3 are labelled "Planned" (Client Orders, Artificial Insemination, Decision Support) | `frontend/src/App.tsx` |
| Tables and migrations | 35 tables; Alembic head `018_embryo_ai_assessment`; no migration added in Phase 1 | `alembic current` on a fresh database |
| Tests before Phase 1 | Backend **356 passed, 0 failed, 47 skipped** (no model artifact in the worktree); ML 5 passed; `tsc` clean; lint 0; build OK | Run in the worktree |
| Model dependencies | Prediction and grading load git-ignored `ml/artifacts/`. A trained prediction artifact exists only in the main checkout (`v20261018_023917`). A fresh checkout has none → `/predict/*` returns 503 and the grading model reports `trained: false` | Audit and this phase |
| Configuration | `DATABASE_URL` (silent SQLite fallback); `ENVIRONMENT` (defaulted to development before Phase 1); `SECRET_KEY`; `OVULITE_INITIAL_ADMIN_PASSWORD`; `GOOGLE_CLIENT_ID`; `RATE_LIMIT_PER_MINUTE`; token lifetimes | `backend/.env.example`, `app/auth/security.py`, `app/database.py` |
| Deployment files | `docker-compose.yml` (development, reads `.env`); `docker-compose.prod.yml` sets `ENVIRONMENT=production`. The **Jenkinsfile** writes a `.env` with `SECRET_KEY=ovulite-secret-key`, sets no `ENVIRONMENT`, and runs the development compose stack | Repository files |

### Rendered vs end-to-end verified (from the audit)

**Rendered for every role in a browser:** all 55 audited routes. "Rendered" means:
- the page showed content;
- no console errors;
- the expected access-denied panels appeared.

**Verified end to end in the browser:**
- sign-up → login → restricted pages → logout;
- wrong-password message.

**Verified end to end through the API:**
- synthetic create, edit and delete per role;
- every role check;
- cross-organization reads.

**Never verified end to end:**
- embryo image upload and grading;
- CSV import commit;
- each form's full field set;
- mobile layouts;
- the dark theme;
- real Google Sign-In.

## 2. Audit evidence scripts: sensitive material and side effects

The harness is in `audit-2026-10-31/evidence/tools/` and `phase1/evidence/tools/`.

| Script | Sensitive material | Side effects | Safe use |
|---|---|---|---|
| `routes_dump.py` | None | None (imports the app only) | Anywhere |
| `qa_auth.py` | The documented dev login `admin`/`ovulite2026`. It reads a signing key from a file passed as an argument, and never prints it | Creates synthetic users and organizations, sends 40 failed logins and 250 `/predict/model-info` requests, creates invitations | **Scratch database copy only** |
| `qa_rbac.py` | Dev login. Reads the database password from `../ovulite-devdb/app.pw` | Creates synthetic users, an organization, and a full synthetic chain (donor → OPU → IVF → embryo → transfer → checks); calls denied writes (refused before the handler runs) | **Scratch database copy only** |
| `fe_audit.mjs` | Takes a password as an argument; stores tokens in a Chrome profile under the output folder (profiles were deleted after the audit) | Signs up one synthetic account | Scratch backend only; delete `.chrome-*` folders afterwards |
| `qa_refresh_race.py` | Dev login | Creates a synthetic viewer, 20 logins and 100 refreshes | Scratch database copy only |
| `prod_check.py` | Generates throwaway keys and passwords in memory; reads `app.pw` | Starts servers on port 8014 against the database it is given; creates a first admin | **An empty throwaway database only** |

No evidence file contains a password, token, password hash, the database password or a signing key. The folder was searched for them; see the audit README.

## 3. Traceability matrix

**Status values:**

| Status | Meaning |
|---|---|
| **Fixed** | Done in Phase 1, with a test that fails on the old code. |
| **Fixed earlier** | Fixed before this phase. |
| **Policy** | Waiting for your decision. |
| **Phase 2** | Out of scope for this phase. |
| **Open** | Not started. |

| Finding | Affected files / endpoints | Regression test | Fix | Verification | Status |
|---|---|---|---|---|---|
| S-01 Any `admin` reaches other organizations' members and invitations | `api/organizations.py` (3 routes), `schemas/organization.py` | `test_organization_router_isolation.py` (8 tests; 5 fail on old code) | `4bc31cf` | Live: the new organization's admin → 403 on organization 1's members, invitations and invite creation (`phase1/evidence/auth_probes_phase1.json`) | **Fixed** (organization creation limited to main-organization admins in `8ead978`, `test_organization_creation.py`) |
| S-02 Analytics served one CSV to every tenant | `api/analytics.py` (11 routes), `services/analytics_data.py`, `ml/analytics/*` | `test_analytics_organization_scope.py` (5; the 4 run against old code all fail); `test_analytics_api.py` and AT-6 now seed their own data | `8944563` | Live: organization B → 404 "no transfer records"; organization 1 → 931 / 919 / 263 (28.6%), matching the dashboard; all 10 endpoints 200, no NaN | **Fixed** |
| S-03 Create and update accept another organization's parent ids | Every write path (session-level), notably `/opu-sessions`, `/ivf-batches`, `/embryos`, `/protocol-logs`, `/recipients` and `/transfers` `laboratory_id` | `test_cross_organization_references.py` (35; 30 fail on old code) | `76b538c` | Live: all six cross-organization creates → 422 / 404 (were 201) (`phase1/evidence/rbac_sweep_phase1.json` → `idor_fk`) | **Fixed** |
| S-04 Open sign-up → active viewer in the real organization; API wider than UI | `/auth/register`, `/auth/google*`; `/reports/*`, `/analytics/*` | `test_sign_up_approval.py` (8), `test_analytics_and_export_access.py` (38) | `8ead978` (owner decisions Q1, Q3) | Live: browser approval journey; sweep 1,015/1,015 | **Fixed** |
| S-05 Logout and password reset leave the refresh token valid | `api/auth.py` (login, refresh, logout, register-organization, Google), `auth/dependencies.py`, `auth/security.py`, `AuthContext.tsx` | `test_session_revocation.py` (7; 6 fail on old code); `test_auth_refresh.py` updated | `ab463b3` | Live: refresh after logout → 401; after password reset → 401; 20/20 concurrent-refresh trials → exactly one 200 (`refresh_race_postgres.json`) | **Fixed** |
| S-06 `ENVIRONMENT` fails open | `auth/security.py`, `tests/conftest.py`, CI, `.env.example`, CLAUDE.md | `test_secure_configuration.py` (9 configuration tests; 5 fail on old code) | `e374f2a` | Live on an empty PostgreSQL database: 5 refusals, a clean production start (`production_startup.json`, 13/13) | **Fixed**. The Jenkins pipeline: **Policy** (Q5) |
| S-07 Errors carry SQL, bound values, hashes, paths | `middleware/error_handler.py`, `database.py` | `test_secure_configuration.py` (2 tests; both fail on old code) | `e374f2a` | Live: the 500 body is generic; no `$argon2` or `[parameters:` in the production log | **Fixed**. Other path-bearing 503 details (`/predict/model-info`): **Open** (LOW) |
| S-08 No login throttling; timing enumeration; `X-Forwarded-For` trusted | `middleware/rate_limiter.py`, `/auth/login` | — | — | Still 40 × 401, 137-209 ms vs 25-30 ms | **Phase 2** |
| S-09 `organization_admin` can mint `admin` | `api/admin.py`, agent, import | `test_analytics_and_export_access.py` (admin roles) | `8ead978` | The two roles are the same (owner decision Q4) | **Settled** |
| S-10 Tokens in `localStorage`, no CSP | Frontend | — | — | — | **Phase 2** (cookie session) |
| S-11 Demo Google login is opt-out | `/auth/google/mock` | — | — | Still 200 in development; 403 in production (verified) | **Phase 2 / Policy** |
| S-12 Duplicate email; empty / over-long username | `schemas/user.py`, `models/user.py` | — | — | The over-long username now gives a generic 500 (no leak), but is still a 500 | **Phase 2** (unique email needs a migration) |
| S-13 Upload size limits | `import_data.py`, `grading.py` | — | — | — | **Open** (LOW) |
| S-14 Audit gaps (organizations, memberships, invitations, register, refresh) | `services/audit.py` | — | — | — | **Open** (LOW) |
| S-15 / S-16 / S-17 | Dev DSNs, compose binding, password lengths, console logs, CORS | — | — | — | **Open** (LOW / INFO) |
| S-00, S-0A–0D | Sign-up escalation, agent SQL, agent scope, bootstrap, QC | Earlier tests | `21ee900`, `6c853c1`, `5e2e775` | Audit | **Fixed earlier** |
| F-01 Calving < 150 days saved, then breaks `outcome-chain` | `api/vet.py`, `schemas/vet.py` | — | — | Still 500 on create (now a generic body) | **Open** (functional) |
| F-02 Embryo transferred twice; future ET date | `api/transfers.py` | — | — | — | **Open** |
| F-03 Dashboard window follows the latest ET date | `api/dashboard.py` | — | — | — | **Open** |
| F-04 Prediction "confidence interval" and explanation | `ml/predict.py`, `ml/train_pipeline.py` | — | — | — | **Open** (no retraining) |
| F-05 Analytics overview vs tabs disagree | `features/analytics/AnalyticsPage.tsx` | — | Fixed as a side effect of S-02: the overview now reads the database | Live: KPIs 931 / 263 | **Fixed** |
| F-06–F-11 Dead controls, wording, heavy pages, empty corpus, no frontend tests | Frontend | — | — | — | **Open** |
