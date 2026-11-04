# Phase 1 report: high-priority security repairs

**Date:** 1 November 2026.
**Branch:** `integration/ovulite-complete`, `ba9126e` → **`61cc562`** (6 commits).
**Status:**
- Nothing was pushed or merged. No other branch moved.
- No schema migration was added. No model was retrained.
- The frontend was not redesigned; the only frontend change is the token-refresh logic in `AuthContext.tsx`.
- Phase 2 has **not** started.

## Result in one paragraph

Five of the six HIGH findings are fixed in code, each with regression tests that fail on the old code and pass now, and each checked live against PostgreSQL:
- organization reach (S-01);
- tenant-scoped analytics (S-02);
- cross-organization links (S-03);
- session revocation (S-05);
- fail-closed configuration (S-06).

The error-response leak (S-07, MEDIUM) is fixed too.

**S-04 (open sign-up into the real organization, with the API wider than the UI) is not fixed.** It needs your decision; see section 6.

Two parts of the fixed findings also depend on decisions:
- whether anyone may still create an organization;
- whether the Jenkins pipeline is a deployment.

## 1. Commits

| Commit | Finding | What changed |
|---|---|---|
| `76b538c` | S-03 | Refuse links between organizations' records on every write path (session-level rule, `app/services/tenancy.py`) |
| `4bc31cf` | S-01 | Members and invitations restricted to the caller's own organization; invitation tokens no longer listed |
| `ab463b3` | S-05 | Session id (`sid`) and password fingerprint (`pwv`) in every token; logout ends the session; password reset ends all sessions; refresh tokens rotate, with replay detection; frontend stores the rotated token |
| `8944563` | S-02 (+F-05) | `/analytics/*` computed per organization from PostgreSQL; the shared CSV path is retired from the API |
| `e374f2a` | S-06, S-07 | `ENVIRONMENT` required; production refuses missing, published or short keys; generic 500 bodies; `hide_parameters` on the engine |
| `61cc562` | — | CLAUDE.md documents the new rules |

## 2. Files and endpoints

**New files:**
- `backend/app/services/tenancy.py`, `backend/app/services/analytics_data.py`;
- six test modules in `backend/tests/regression/`: `two_organizations.py` (helpers) and `test_cross_organization_references.py`, `test_organization_router_isolation.py`, `test_session_revocation.py`, `test_analytics_organization_scope.py`, `test_secure_configuration.py`.

**Changed files:**
- `api/analytics.py`, `api/auth.py`, `api/organizations.py`;
- `auth/dependencies.py`, `auth/security.py`;
- `database.py`, `main.py` (removed two unused startup warmers that rebuilt the CSV artifacts), `middleware/error_handler.py`, `schemas/organization.py`;
- `ml/analytics/run_analytics.py` (a pure `compute_analytics()`; the CLI is kept), `ml/analytics/kpi.py` (fresh-vs-frozen denominator);
- `frontend/src/contexts/AuthContext.tsx`;
- tests: `conftest.py`, `test_auth_refresh.py`, `test_analytics_api.py`, `test_acceptance_cases_5_to_10.py`;
- `.github/workflows/test.yml`, `backend/.env.example`, `CLAUDE.md`.

In total: 27 files, +1,154 / −299.

**Endpoint behaviour:**

| Endpoint | Before | After |
|---|---|---|
| `GET/POST /organizations/{id}/invitations`, `GET /organizations/{id}/members` | Any `admin`, any organization | Own organization only (403 otherwise). Listing omits `token` |
| Every create / update carrying a foreign key (about 30 routes) | Stored whatever id was sent | 422 "`<field>` does not identify a record in your organization", for both foreign and missing ids |
| `POST /auth/login`, `/register-organization`, `/google`, `/google/mock` | Tokens without a session | Tokens carry `sid` and `pwv` |
| `POST /auth/refresh` | Same refresh token returned; no revocation check | New refresh token each time; the old one is spent; a replay after 30 s ends the session |
| `POST /auth/logout` | Revoked the access token only | Revokes the session: access and refresh |
| Any request after a password change | Old tokens kept working | 401 "Session is no longer valid" |
| `GET /analytics/*` (10), `POST /analytics/run` | One CSV's results for everyone | The caller's organization's records; 404 when it has none |
| Any unhandled error | `detail: str(exc)` (SQL, values, paths) | Generic message and `request_id` |

## 3. Changes people will notice

- **Everyone must log in again once after deployment.** Tokens issued before this change have no `sid`/`pwv` and are refused.
- **`ENVIRONMENT` must be set**, or the backend will not start:
  - Your `dev-env.ps1` already sets it.
  - `backend/.env.example`, CLAUDE.md and CI set or document it.
  - `seed_admin.py` and `seed_roles_local.py` need it too.
- **The Jenkins pipeline will now refuse to start the backend.** Its generated `.env` sets no `ENVIRONMENT`, and its `SECRET_KEY=ovulite-secret-key` is published in the repository, so production mode would reject it. See Q5.
- **Analytics numbers change.** They were the stale 482-transfer CSV (28.94%); they are now the organization's records. On the imported data that is 931 transfers, 263 pregnant of 919 with a result (28.6%), the same as the dashboard.
- **Fresh-vs-frozen `n` is now "transfers with a result".** It was all transfers. Example: Fresh 130 / 463 = 28.1%, Frozen 133 / 456 = 29.2%.
- **Two tabs refreshing at the same moment:** one wins, and the other adopts its tokens instead of signing the user out.

## 4. Test evidence

| Suite | Before Phase 1 (`ba9126e`) | After Phase 1 (`61cc562`) |
|---|---|---|
| Backend (`backend/tests`, SQLite) | 356 passed, 0 failed, 47 skipped | **422 passed, 0 failed, 47 skipped** |
| New regression tests, run against the old code | — | 65 tests: **52 failed, 13 passed** (the 13 cover paths that were already safe) |
| ML (`ml/tests`) | 5 passed | 5 passed |
| `tsc -p tsconfig.app.json --noEmit` | 0 errors | 0 errors |
| `npm run lint` | 0 problems | 0 problems |
| `vite build` | succeeds | succeeds |

**Skips:** the 47 skipped tests need a model artifact, which is absent from the worktree, the same as before.

**Tests rewritten because they encoded the old behaviour:**
- `test_auth_refresh.py` asserted that the refresh token is *not* rotated;
- the 16 `test_analytics_api.py` tests and 3 AT-6 tests passed only because the shared CSV was served to an empty organization. They now seed 24 synthetic transfers.

## 5. Live verification (PostgreSQL 17, throwaway databases)

| Check | Result | Evidence |
|---|---|---|
| Audit auth probes, rerun | 8 FAIL → PASS: refresh after logout; both checks after a password reset; all four organization-router checks; the 500 leak. No regressions. The 15 still failing are Phase 2 or policy items | `phase1/evidence/auth_probes_phase1.json` |
| Role matrix | 1,008 / 1,008 unchanged; 179 / 179 no-token → 401 | `rbac_sweep_phase1.json` |
| Cross-organization creates | `/opu-sessions`, `/ivf-batches`, `/embryos`, `/transfers`, `/protocol-logs` → 422; `/vet/enrollments` → 404 (all were 201 except the last two) | same, `idor_fk` |
| Cross-organization analytics | Organization B → 404 on all 10 endpoints (was organization 1's data) | same, `org_lists` |
| Concurrent refresh with one token | 20 / 20 trials: exactly one 200, three 401s; the winner's tokens work | `refresh_race_postgres.json` |
| Production startup on an empty database | 13 / 13: refusals (unset, unknown mode, no key, Jenkinsfile key, short key); clean start; no admin without `OVULITE_INITIAL_ADMIN_PASSWORD`; seed and demo login refused; generic 500; no hash or parameters in the log; first admin from the variable; dev password refused | `production_startup.json` |
| `alembic upgrade head` on a fresh PostgreSQL database | All 18 migrations; head `018_embryo_ai_assessment` | Confirms the earlier `0136d99` fix, which the audit had marked "not re-run" |

**A bug found and fixed during live testing.** The first race run let 2-3 of 4 simultaneous refreshes succeed in 2 of 5 trials. The cause: the "revoke if not already revoked" helper made a losing request skip its insert quietly. Spending a refresh token now uses a plain insert, so the primary key decides. SQLite tests cannot reproduce this, so it is covered by the live test only.

## 6. Decisions needed (nothing below has been implemented)

**Q1. Self sign-up (S-04).** Today, `/auth/register` makes an **active viewer in the organization that holds the real records**, with no approval.

| Option | Effect | Notes |
|---|---|---|
| **A (recommended): approval required** | New accounts are created inactive (or with membership `pending`) and see nothing until an admin approves them and assigns a role | The plan's preferred direction. Needs an approval screen (Phase 2) and probably email verification |
| B: off in production | `/auth/register` → 403 unless `ALLOW_SELF_SIGNUP=true`; accounts come from admins or invitations | The simplest. The signup page would need to say so |
| C: own empty organization | Each sign-up gets a new, isolated organization | Only safe together with Q2's control of organization creation |

**Q2. Organization creation.** `POST /auth/register-organization` is anonymous and makes the caller `admin` of a new organization. After Phase 1 that organization is isolated: it cannot reach other organizations' members, records or analytics. Options:
- keep it, with throttling;
- invite-only;
- created by a platform administrator only.

**Q3. Export and analytics rights (S-04).** The UI hides analytics from embryologists, vets and viewers, and hides export from viewers. The API serves both to every role. Options:
- **(recommended)** make the API match the UI: analytics for A, OA, R; export for everyone but viewer;
- or widen the UI to match the API.

**Q4. `admin` vs `organization_admin` (S-09).** Today they are equivalent, but `organization_admin` can create `admin` users.
- Should `admin` be a higher, platform role? If so, only an existing `admin` may grant it, and it needs a flag that self-registration cannot set.
- Or merge the two roles.

Phase 1 removed the only place where `admin` crossed organizations.

**Q5. Jenkins.**
- If the pipeline is a deployment, its `.env` needs `ENVIRONMENT=production` and a real `SECRET_KEY` from Jenkins credentials.
- If it is a development smoke test, it needs `ENVIRONMENT=development` stated explicitly.

I did not edit the Jenkinsfile.

**Q6 (Phase 2, listed for completeness).**
- Demo Google login: off unless `ENABLE_DEMO_GOOGLE_LOGIN=true`?
- Unique email: needs a migration.

## 7. Feature status after Phase 1

| | Items |
|---|---|
| **Implemented and verified** | Organization isolation for reads (by id), writes (foreign keys), members and invitations, and analytics; session revocation (logout, password reset, replay, races); fail-closed configuration; generic error bodies |
| **Partial** | Sign-up (server-side role and organization lock done; approval and verification missing); invitations (created, never redeemable); rate limiting (`/predict`, `/grade`, `/analytics`, `/qc` only; header spoofable) |
| **Unavailable in a fresh checkout** | Pregnancy prediction and embryo grading (git-ignored model artifacts); literature assistant (0 documents) |
| **Not tested** | Embryo image grading; CSV import commit; real Google Sign-In; mobile layouts; multi-worker deployments (the analytics and QC caches are per process, as before) |

## 8. Remaining issues (not in Phase 1 scope)

- **MEDIUM:**
  - S-08: login throttling and `X-Forwarded-For` trust;
  - S-10: tokens in `localStorage`;
  - S-11: the demo login;
  - F-01: calving under 150 days breaks `outcome-chain`;
  - F-02: embryo reuse and future dates;
  - F-03: dashboard window anchoring;
  - F-04: the prediction "confidence interval" and explanation.
- **LOW:**
  - S-12: account validation; over-long usernames still give a (now generic) 500;
  - S-13: upload size limits;
  - S-14: audit gaps;
  - S-15 and S-16;
  - `/predict/model-info` and `/grade/model-info` 503 details still include absolute server paths;
  - remaining Tailwind opacity tokens (`bg-destructive/10` and others).
- **Process:** revoked-token rows are never pruned; the table grows by one row per refresh and per logout. Pruning rows past `expires_at` (which is indexed) is a small Phase 2 task.

## 9. Cleanup

**Environment cleanup at the end of this phase:**
- **Scratch databases:** `ovulite_phase1` and `ovulite_prodcheck` are dropped.
- **Real data:** the real `ovulite_dev` was only copied, never written. Its checksums are compared before and after, in `phase1/evidence/devdb_checksums_after_phase1.csv`.
- **Servers:** stopped.
- **Worktree:** removed after its junction was detached.

The Gate 0 report (`00_BASELINE_AND_TRACEABILITY.md`) and this report are **not committed**. They sit with the private audit material until you say otherwise.

---

## Addendum (1 November 2026): owner decisions applied, Phase 1 complete

**Your answers:**

| Question | Answer |
|---|---|
| Q1 | Approval by an admin |
| Q2 | Only admins of the main organization create organizations |
| Q3 | No exports or analytics for viewers; analytics blocked for embryologists and vets for now; research views stay open |
| Q4 | `admin` and `organization_admin` are the same |
| Q5 | No action on Jenkins for now |

**Commits on `integration/ovulite-complete`:**
- `8ead978`: code and tests;
- `3091398`: CLAUDE.md.

The tip is now **`3091398`**. Nothing was pushed or merged, no other branch moved, and there is no migration.

| Change | Endpoint / screen |
|---|---|
| Sign-up, first Google sign-in, demo Google login → inactive viewer, membership `pending` | `/auth/register`, `/auth/google`, `/auth/google/mock`; signup page says "Request sent. An administrator has to approve your account" |
| Login of a pending or rejected account → 403 with the reason (only after the right password) | `/auth/login`; login page shows the message |
| Approve (optional role) / reject, audited (`admin.user.approved`, `admin.user.rejected`) | `POST /admin/users/{id}/approve`, `/reject`. Settings › Users: "N sign-ups awaiting approval" banner, "Awaiting approval" badge, Approve / Reject buttons |
| `PUT active=true` on a pending account → 409 | `/admin/users/{id}` |
| Organization creation needs an admin of `ovulite-default`; audited; returns no tokens | `/auth/register-organization` |
| Analytics → admins and researchers only; exports → every role but viewer | `/analytics/*` (10 routes), `/reports/*` (2 routes) |
| `organization_admin` = `admin` for the agent and file import | `/api/autonomous-agent/*`, `/import/*`; role list says "The same access as Administrator" |
| Demo Google login no longer ignores a deactivated account | `/auth/google/mock` |

**Tests:**

| Check | Result |
|---|---|
| Backend suite | **476 passed, 0 failed, 47 skipped** (+54) |
| The 54 new tests against `61cc562` | 31 fail; the 23 that pass cover access that was already allowed |
| `tsc` / lint / build | clean / 0 problems / succeeds |
| Live sweep (`evidence/rbac_sweep_decisions.json`, route inventory regenerated from the new code) | 194 routes (7 public, 73 any role, 114 restricted); **1,015 / 1,015** role checks as declared; 181 / 181 no-token → 401; cross-organization creates still 422 / 404 |
| Browser, real UI (`screens_decisions/`) | Sign-up → message → login refused "waiting for an administrator's approval" → admin clicks **Approve** on Settings › Users (`POST …/approve` 200) → the new account logs in → as a viewer, Reports and Analytics show the access-denied panel |

**Updated status of the six HIGH findings:** S-01, S-02, S-03, S-04, S-05 and S-06 are all fixed in code. S-09 is settled by decision (the two admin roles are the same).

**Still to note:**
- **Jenkins (Q5, no action):** once this branch is merged, Jenkins' backend will refuse to start until its `.env` sets `ENVIRONMENT`.
- **Approval is by an admin of the default organization only.** There is no email to the admin when a request arrives; it appears on Settings › Users.
- **Email verification** is still Phase 2.

### Follow-up (1 November 2026): one organization only

**Your rule:** OVULITE has exactly one organization ("Ovulite Default Organization"), and no other may exist.

**Commit:** `399bfd6` on `integration/ovulite-complete`.
- `/auth/register-organization` now returns **410 for everyone**, admins included. Its request and response schemas are removed.
- Startup logs a warning if the database ever holds more than one organization. The development database holds one.
- The organization columns and the cross-organization checks stay as a safety net.

**Tests:** backend 471 passed, 0 failed, 47 skipped.
