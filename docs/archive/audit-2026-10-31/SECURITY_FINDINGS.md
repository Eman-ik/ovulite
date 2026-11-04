# OVULITE security findings

**Audit date:** 31 October 2026.
**Versions compared:**
- **Original:** `feat/admin-laboratory-ordinal-grading` at `56cf6be`.
- **Current:** `integration/ovulite-complete` at `ba9126e`.

**Test environment:**
- Both versions were run from detached temporary worktrees. Neither branch was modified.
- Each backend used its own throwaway copy of the development database: `ovulite_audit` for the current version and `ovulite_audit_base` for the original, both on the isolated PostgreSQL 17 cluster at port 55460.
- The original development database `ovulite_dev` was checksummed before the copies were made (`evidence/devdb_checksums_before.csv`).
- Every account and record created during testing is synthetic: usernames start `audit_`, tags start `AUDIT-`, and emails use `example.com`.
- No password, token or secret appears in this report or its evidence. Tokens are redacted from all evidence files.

**How findings were established:**
- **Live probes:** `evidence/auth_probes_current.json`, `evidence/auth_probes_original.json`, `evidence/rbac_sweep_current.json`, `evidence/rbac_sweep_original.json` and `evidence/agent_query_cross_org.json`.
- **Route inventory:** every route's `require_role()` sets, read from FastAPI's dependency tree.
- **Code reading:** file and line references are to the current commit unless marked otherwise.

**Severity scale:**
- **CRITICAL:** an unauthenticated or low-privilege user gets control of, or broad access to, another tenant or the whole system.
- **HIGH:** cross-tenant data access or integrity loss, or a broken security control that people rely on.
- **MEDIUM:** a weakness that needs a second condition, or that exposes limited information.
- **LOW:** hardening and hygiene.

## Summary

| ID | Severity | Finding | Status in current | Status in original |
|---|---|---|---|---|
| S-01 | HIGH | Anyone can create an organization, and its `admin` can list other organizations' members and create invitations in them | **Open** | Open |
| S-02 | HIGH | `/analytics/*` serves one programme's data (donor tags, rates) to every tenant | **Open** | Open (QC also leaked; QC now fixed) |
| S-03 | HIGH | Create endpoints accept another organization's donor, OPU, IVF batch and transfer ids | **Open** | Open |
| S-04 | HIGH | Open sign-up gives instant read access, and CSV export, of the default organization's clinical records | **Open** (role no longer escalates) | Worse: see S-00 |
| S-05 | HIGH | Logout and admin password reset do not end sessions: the 7-day refresh token keeps minting access tokens | **Open** | Open |
| S-06 | HIGH (conditional) | `ENVIRONMENT` fails open; unset, the API signs tokens with a key published in the repository | **Open** | Open |
| S-07 | MEDIUM | Unhandled errors return the exception text: SQL, bound parameters (an argon2 hash), file paths | **Open** | Open |
| S-08 | MEDIUM | No login throttling or lockout; user enumeration by timing; rate limiter trusts `X-Forwarded-For` | **Open** | Open |
| S-09 | MEDIUM | `organization_admin` can create `admin` users; `admin` is treated as cross-organization in one router | **Open** | Open |
| S-10 | MEDIUM | Tokens in `localStorage`, no Content-Security-Policy | **Open** | Open |
| S-11 | MEDIUM | Password-less demo Google login is on unless `ENVIRONMENT=production` | **Open** | Open |
| S-12 | LOW | Account-data validation: duplicate emails, empty username, >100-character username → 500 | **Open** | Open |
| S-13 | LOW | Uploads are read fully into memory with no request-size limit | **Open** | Open |
| S-14 | LOW | Audit trail gaps: organizations, memberships, invitations and self-registration are not audited | **Open** | Open |
| S-15 | LOW | Development credentials in source DSNs; Postgres published on all interfaces in `docker-compose.yml` | **Open** | Open |
| S-16 | LOW | Password policy differs by path (8 / 10 / 8 characters); auth events logged to the browser console | **Open** | Open |
| S-17 | INFO | CORS is a fixed localhost list; CSRF does not apply (bearer tokens, no cookies); `/metrics` shows environment and uptime to any user | — | — |
| S-00 | CRITICAL | `/auth/register` granted any role in any organization, unauthenticated | **Fixed** (`21ee900`) | Open |
| S-0A | HIGH | Agent `/query` ran caller-written SQL over every organization | **Fixed** (`6c853c1`) | Open (latent here) |
| S-0B | HIGH | Agent watchdog and diagnostics read every organization's transfers | **Fixed** (`6c853c1`) | Open |
| S-0C | HIGH | Production bootstrap created `admin` with the published password; `/auth/seed` open | **Fixed** (`21ee900`) | Open |
| S-0D | MEDIUM | QC endpoints served one static CSV to every tenant | **Fixed** (`5e2e775`) | Open |

No SQL injection was found in application code. The only raw SQL in the current version is `SELECT 1` health checks and one constant count (`app/services/real_data_guard.py`). The original's free-form SQL endpoint (S-0A) has been removed.

## Open findings

### S-01 HIGH: Self-registered organizations get read and write reach into other organizations

- **Component:**
  - `POST /auth/register-organization` (`backend/app/api/auth.py:364-441`).
  - `/organizations/{organization_id}/members`, `GET` and `POST /organizations/{organization_id}/invitations` (`backend/app/api/organizations.py:43,79,103`).
- **Root cause:**
  1. `register-organization` is unauthenticated and creates a new organization plus an `admin` user. Nothing needs to be approved.
  2. The organizations router lets any user whose `role == "admin"` act on any `organization_id`: `if current_user.organization_id != organization_id and current_user.role != "admin"`. `admin` is a per-organization role (it is stored on a user that belongs to one organization), but this check treats it as a platform super-user.
- **Impact:** an anonymous person can:
  1. create an organization;
  2. list organization 1's memberships (user ids, roles, status);
  3. list its invitations, including the invitation **tokens**;
  4. create invitations into organization 1 with any role, including `admin`.

  No endpoint redeems an invitation today, so these invitations cannot yet be accepted. Any future accept endpoint would turn this into a full takeover.
- **Evidence:** `evidence/auth_probes_current.json`, area `org`:
  - anonymous `register-organization` → 201, new org id, role `admin`;
  - `GET /organizations/1/members` → 200 (8 memberships);
  - `POST /organizations/1/invitations` with role `admin` → 201;
  - `GET /organizations/1/invitations` → 200, with the `token` field present.

  The original version behaves the same (`evidence/auth_probes_original.json`).
- **Safe remediation:**
  - Scope the three endpoints to `current_user.organization_id` and drop the `role != "admin"` bypass. If a platform super-user is needed, make it a separate, explicit flag that self-registration can never grant.
  - Stop returning `token` in invitation listings.
  - Decide whether `register-organization` should stay open; at least throttle it (see S-08).
- **Approval needed:** product decision on whether self-service organization creation stays. The scoping fix itself changes no intended behaviour.

### S-02 HIGH: Analytics endpoints serve the same programme data to every tenant

- **Component:**
  - `/analytics/kpis`, `/trends`, `/funnel`, `/protocols`, `/protocols/regression`, `/protocols/importance`, `/donors`, `/donors/trends`, `/breeds`, `/biomarkers` (`backend/app/api/analytics.py:58-72`).
  - `ml/analytics/run_analytics.py`, run at startup by `_warm_analytics_cache()` in `backend/app/main.py`.
- **Root cause:** the endpoints read JSON artifacts from `ml/artifacts/analytics/`. The artifacts are computed from `docs/dataset/ovulite_cleaned_et_data.csv`, not from the caller's organization. Any logged-in user of any organization receives the same files.
- **Impact:**
  - **Cross-tenant disclosure.** A second organization's admin received organization 1's analytics: 482 transfers, 28.94% pregnancy rate, and per-donor rows with donor tag, breed, transfers, pregnancies and dates. Combined with S-01, this needs no invitation.
  - **Two sources of truth.** The analytics show 482 transfers from a stale CSV. The dashboard shows 931 transfers from the database.
- **Evidence:** `evidence/rbac_sweep_current.json` → `org_lists`. All ten `/analytics/*` endpoints have `same_body: true` for organization 1 and the new organization, with non-zero content; `/analytics/donors` starts with real donor tags.
- **Safe remediation:**
  - Compute analytics per organization from the database, as was done for QC in `5e2e775`, and drop the shared artifact files.
  - Until then, restrict `/analytics/*` to the organization the CSV belongs to, or turn the endpoints off.
- **Approval needed:** yes. It changes which numbers the Analytics screens show.

### S-03 HIGH: Create endpoints accept another organization's records as parents

- **Component:**
  - `POST /opu-sessions/` (`backend/app/api/opu_sessions.py:63-67`).
  - `POST /ivf-batches/` (`ivf_batches.py:71-75`).
  - `POST /embryos/` (`embryos.py:55-59`).
  - `POST /protocol-logs/` (`protocol_logs.py:53-57`).
  - The matching `PUT` endpoints use the same model-dump pattern.
- **Root cause:** each handler does `Model(**payload.model_dump(), organization_id=current_user.organization_id)` and never checks that `donor_id`, `opu_id`, `ivf_batch_id`, `sire_id` or `transfer_id` belong to the caller's organization. `POST /transfers/` does check, through `_validate_links()` (`transfers.py:233`), and returned 422. `POST /vet/enrollments` also checks, and returned 404.
- **Impact:**
  - **Integrity:** another tenant can attach OPU sessions, IVF batches, embryos and protocol logs to organization 1's donors, sessions, batches and transfers.
  - **Disclosure:** the attacker's own views follow the foreign keys. After organization B linked an embryo to organization 1's donor, organization B's `/lab/inventory` showed that donor's tag (`AUDIT-D-…`). Ids are sequential, so donor tags can be enumerated this way.
  - **Blocked deletes:** the foreign-key links can stop organization 1 from deleting its own records.
- **Evidence:**
  - `evidence/rbac_sweep_current.json` → `idor_fk`:
    - `/opu-sessions/` → 201;
    - `/ivf-batches/` → 201;
    - `/embryos/` → 201;
    - `/protocol-logs/` → 201;
    - `/transfers/` → 422;
    - `/vet/enrollments` → 404.
  - A database check on the scratch copy found `embryos` 1865 (org 5) → `donors` (org 1) and `opu_sessions` 277 (org 5) → `donors` (org 1).
  - On the real development database, all 49 foreign-key pairs have 0 cross-organization rows (`evidence/db_audit_devdb.json`). The API allows such rows, but none exist in the real data.
  - The original version behaves the same.
- **Safe remediation:** reuse `_validate_links()`, or a shared `owned(model, id, org)` helper, in every create and update that takes a foreign key. Add a regression test per endpoint, like `test_agent_organization_isolation.py`.
- **Approval needed:** no. It enforces the existing tenancy rule.

**What held up:** reads by id are scoped everywhere.
- 179 of 179 protected routes refused a missing token.
- Organization B's admin and veterinarian got 404 for every `GET`, `PUT`, `PATCH` and `DELETE` by id on organization 1's records, both real and synthetic.
- The only two 200s were `/reports/export/{dataset}`, which returned an empty CSV, and `/intake/batches/{id}/revisions`, which returned `[]`. Neither leaked data.

### S-04 HIGH: Open sign-up gives immediate access to the default organization's clinical data

- **Component:**
  - `POST /auth/register` (`auth.py:258-311`): makes an active `viewer` in the default organization.
  - The 85 routes that accept any logged-in role.
- **Root cause:**
  - Sign-up needs no approval or email verification, and the account is active at once.
  - The default organization is the one that holds the imported ET Summary records.
  - The backend lets any role read lists, details, dashboards, analytics and CSV exports. The frontend hides export and analytics from viewers (`frontend/src/lib/roleRoutes.ts`, `canExportReports: false`), but the API does not.
- **Impact:**
  - A stranger can register and, immediately, call 79 `GET` endpoints that return data. These include `/transfers/`, `/cases/`, `/donors/` and `/reports/export/transfers`: a full CSV of every transfer with recipient, donor, sire and outcome.
  - In the original version the same call could also ask for `role: "admin"` (S-00).
- **Evidence:**
  - `evidence/auth_probes_current.json`: sign-up → 201, role `viewer`, active.
  - `evidence/rbac_sweep_current.json`, matrix role `viewer`:
    - 79 `GET`s returned 200;
    - `/reports/export/{dataset}` → 200 for every role, including viewer;
    - `/analytics/donors` → 200 for viewer.
- **Safe remediation (pick one, see `docs/SECURITY_REVIEW.md` P2):**
  - new accounts start inactive or `pending` until an admin approves them;
  - or self sign-up is off in production unless `ALLOW_SELF_SIGNUP=true`;
  - or sign-up creates an empty organization.

  Separately, enforce `canExportReports` and `canViewAnalytics` on the server so the API matches the screens.
- **Approval needed:** yes (product decision).

### S-05 HIGH: Sessions cannot be ended: logout and password reset leave the refresh token valid

- **Component:**
  - `POST /auth/logout` (`auth.py:319-339`).
  - `POST /auth/refresh` (`auth.py:209-255`).
  - `POST /admin/users/{id}/password`.
  - `app/auth/security.py:38-39`: 30-minute access tokens, 7-day refresh tokens.
- **Root cause:**
  - Logout revokes only the access token's `jti`.
  - `/auth/refresh` never checks revocation, never rotates the refresh token (it returns the same one), and does not compare the token's issue time with the last password change.
  - An admin password reset changes the hash only. It does not invalidate any token.
- **Impact:** a refresh token taken from `localStorage` (see S-10) keeps working for 7 days after logout and after a password reset. The only way to cut it off is to deactivate the account.
- **Evidence:** `evidence/auth_probes_current.json`:
  - refresh after logout → 200, and the new access token → 200 on `/auth/me`;
  - access token issued before an admin password reset → still 200;
  - refresh token from before the reset → 200.

  The original version behaves the same.
- **Correction to `docs/SECURITY_REVIEW.md`:** "Logout revokes the token's `jti`" is true only for the access token. That line should not be read as "logout ends the session".
- **Safe remediation:**
  - Revoke the refresh token's `jti` on logout.
  - Check revocation in `/auth/refresh`.
  - Rotate refresh tokens on every use.
  - Add a per-user `token_version` or `password_changed_at`, compare it in `get_current_user` and `/auth/refresh`, and bump it on password reset and role change.
- **Approval needed:** no for revocation and rotation. `token_version` needs a schema change.

### S-06 HIGH (conditional): A missing `ENVIRONMENT` gives a deployment development security

- **Component:** `app/auth/security.py:17-34`, `auth.py:79-87`, `auth.py:525-566`.
- **Root cause:** `ENVIRONMENT` defaults to `development`. With it unset and `SECRET_KEY` unset, the API:
  - signs JWTs with the placeholder key that is published in the repository;
  - enables the password-less demo Google login;
  - creates `admin` with the published development password on an empty database.
- **Impact:** if a deployment omits both variables, anyone can sign their own `admin` token for any organization. `docker-compose.prod.yml` sets `ENVIRONMENT=production`, so the shipped production path is safe. Any other deployment path is not.
- **Evidence:** code. Not exercised live, because no production-mode server was started.
- **Safe remediation:** refuse to start when `ENVIRONMENT` is unset, or whenever `SECRET_KEY` is unset outside tests (`docs/SECURITY_REVIEW.md` P1).
- **Approval needed:** yes. It breaks setups that rely on the default.

### S-07 MEDIUM: Error responses carry SQL, bound parameters and server paths

- **Component:** `app/middleware/error_handler.py:16-26`, which puts `"detail": str(exc)` in every unhandled-error response, in every environment. Lines 30-40 do the same for `ValueError`.
- **Impact:** a 150-character username on `/auth/register` returned a 500 whose body contained:
  - the `INSERT INTO users …` statement;
  - the bound parameters, including the **argon2 hash** of the submitted password;
  - the server path `C:\Users\Inshal Zafar\…`.

  Response-validation errors (the calving case in the functional audit) and `/predict/model-info` also return absolute server paths.

  The same exception is logged with `logger.exception`, so the backend log stored two argon2 hashes. The hashes come from synthetic test passwords. No plain password reached the logs.
- **Evidence:** `evidence/auth_probes_current.json`, test "500 body reveals SQL / bound parameters / an argon2 hash" → `SQL=True params=True argon2_hash=True`. The 500 body itself is withheld from the evidence file.
- **Correction to `docs/SECURITY_REVIEW.md`:** "No password or token is passed to a backend logger" holds for passwords and tokens, but password hashes do reach the log through SQLAlchemy exception parameters.
- **Safe remediation:**
  - Return a generic message with the `request_id`.
  - Log the exception without SQLAlchemy parameters (`hide_parameters=True` on the engine).
  - Validate username length in `UserCreate` so this case is a 422.
- **Approval needed:** no.

### S-08 MEDIUM: No brute-force protection on login; user enumeration by timing

- **Component:** `app/middleware/rate_limiter.py:14,19,29` and `/auth/login`.
- **Root cause:**
  - The limiter covers only `/predict`, `/grade`, `/analytics` and `/qc`.
  - It keys on the first `X-Forwarded-For` value, which any client can set.
  - Unknown usernames skip the argon2 check.
- **Evidence:** `evidence/auth_probes_current.json`:
  - 40 consecutive wrong passwords → 40 × 401, no 429, and the correct password still worked;
  - median response 137 ms for a wrong password vs 30 ms for an unknown user;
  - 125 calls to `/predict/model-info` with a new `X-Forwarded-For` each time → 0 × 429. With one fixed value → 5 × 429.
- **Safe remediation:**
  - Throttle `/auth/*` per IP and per username, with backoff.
  - Trust `X-Forwarded-For` only from a configured proxy.
  - Verify a dummy hash for unknown users.

  The limiter is in-process; several workers would need a shared store.
- **Approval needed:** no, but tests that log in repeatedly need the limit raised.

### S-09 MEDIUM: Role hierarchy is undefined: `organization_admin` can mint `admin`

- **Component:** `POST /admin/users` and `PUT /admin/users/{id}` (`backend/app/api/admin.py:162-210`). Both are allowed for `ADMIN_ROLES = ("admin", "organization_admin")`, and either can set `role: "admin"`.
- **Impact:** inside one organization the two roles are equivalent, except in the organizations router, where `admin` is cross-organization (S-01). An `organization_admin` can therefore create an `admin` and gain S-01's reach.
- **Evidence:** `evidence/auth_probes_current.json`, test "organization_admin creates a full admin" → 201.
- **Safe remediation:** decide whether the two roles differ. If they do, only `admin` may grant `admin`. If not, merge them and fix S-01.
- **Approval needed:** yes (role model).

### S-10 MEDIUM: Tokens in `localStorage`, no Content-Security-Policy

- **Component:** `frontend/src/contexts/AuthContext.tsx` and `frontend/src/lib/api.ts:16`, which use the `ovulite_token` and `ovulite_refresh_token` keys.
- **Impact:** any injected script can read both tokens. Combined with S-05, a stolen refresh token lasts 7 days.
- **Evidence:** the browser audit recorded both keys in `localStorage` after login (`evidence/screens/*_routes.json`, field `tokens_in_localStorage`).
- **Safe remediation:** keep the refresh token in an `HttpOnly; Secure; SameSite=Strict` cookie, keep the access token in memory, and add a CSP (`docs/SECURITY_REVIEW.md` P5). Once tokens move to cookies, add CSRF protection.
- **Approval needed:** yes (larger change).

### S-11 MEDIUM: Demo Google login is opt-out

- **Component:** `POST /auth/google/mock` (`auth.py:525-566`).
- **Evidence:** → 200, logged in as `google_demo` (role `viewer`), with no credential. `ENVIRONMENT=development`.
- **Impact:** the same exposure as S-04, without even registering.
- **Safe remediation:** make it opt-in, with `ENABLE_DEMO_GOOGLE_LOGIN=true` (P3).
- **Approval needed:** yes.

### S-12 LOW: Account-data validation gaps

- **Evidence:** `evidence/auth_probes_*.json`:
  - a second account with the same email → 201 (email is not unique: `app/models/user.py:23`);
  - an empty username → 201 (first run; it is now taken, so the rerun returned 409);
  - a 150-character username → 500.
- **Impact:** low, with one exception.
  - Login accepts username *or* email and takes the first matching row (`auth.py:144-152`). Duplicate emails therefore make email login ambiguous.
  - **Conditional:** if `GOOGLE_CLIENT_ID` is ever configured, `/auth/google` logs a Google user into the *first* account with that email. Someone who registered that email first would own the account the real person then uses (pre-account takeover).
- **Fix:**
  - Add a unique index on `lower(email)`; this needs a migration.
  - Set `min_length` and `max_length` on `UserCreate.username`.
  - Normalise usernames.

### S-13 LOW: Upload size

- **Component:**
  - `/import/file` and `/import/csv` call `await file.read()` with no limit (`import_data.py:33`).
  - `/grade/*` reads the whole image before its 10 MB check (`grading.py:68-78,142`).
- **Impact:** an authenticated admin or embryologist could exhaust memory.
- **What is already sound:**
  - ZIP handling rejects absolute and `..` paths, encrypted members and archives that expand past 1 GB (`app/services/data_intake.py:133-152`).
  - Grading uploads are saved under a content hash, not the user's filename.
- **Fix:** a request body limit at the proxy and in the app, and streamed reads.

### S-14 LOW: Audit trail gaps

- **What is audited:**
  - Every write to 17 clinical tables and `users`, through the flush listener (`app/services/audit.py:186-204`).
  - Logins (success and failure, with the attempted identifier), logouts and admin password resets.
- **What is not:**
  - `organizations`, `organization_memberships` and `organization_invitations` (S-01's actions leave no trace);
  - self-registration through `register-organization`;
  - token refresh.
- **Fix:** add those tables to `AUDITED_TABLES` and record `auth.register` and `auth.refresh` events.

### S-15 LOW: Development credentials in code and compose

- **Component:**
  - The documented dev password is the fallback DSN in `alembic/env.py`, `app/database.py` and five scripts (P7).
  - `docker-compose.yml` publishes `5432:5432` on all interfaces (P6).
- **Fix:** require `DATABASE_URL`, and bind to `127.0.0.1`.

### S-16 LOW: Password rules differ by path; console logging

- **Password length:** sign-up 8, admin-created users 10, organization registration 8 (P8). Verified: a 6-character password is refused by `/admin/users` (422), and a 1-character password by sign-up (422).
- **Console logging:** `AuthContext` logs auth events with `console.log` (P9). No token is logged.

### S-17 INFO

- **CORS:** a fixed localhost list (`backend/app/main.py`), correct for same-origin production behind nginx.
- **CSRF:** not applicable while auth uses `Authorization` headers rather than cookies.
- **`/metrics`:** any logged-in user sees `env` and `uptime_seconds`.

## Fixed between the two versions (verified)

| ID | Original behaviour | Current behaviour | Evidence |
|---|---|---|---|
| S-00 CRITICAL | `POST /auth/register {role: "admin", organization_id: 1}` → **201, role admin**. A 1-character password was accepted | 403 for any role or organization; the password must be 8+ characters (422) | `auth_probes_original.json` vs `auth_probes_current.json`, area `signup`; `tests/regression/test_auth_bootstrap_hardening.py` |
| S-0A HIGH | `POST /api/autonomous-agent/query` passed caller SQL, behind a keyword filter, to the database over every organization's tables (`56cf6be:backend/app/api/autonomous_agent.py:36-85`) | 410 Gone | `agent_query_cross_org.json`: current → 410. **The original returned 500 here** (`No module named 'langchain.sql_database'`): the hole exists in the code but needs `autonomous_agent_requirements.txt` installed, so it was **not** exploited live. |
| S-0B HIGH | Watchdog, `/upcoming-et-records` and `/diagnostics/low-confidence` read all organizations (and returned 500 in the original) | Scoped by `organization_id`; return 200 | `rbac_sweep_original.json` (500s) vs `rbac_sweep_current.json`; `test_agent_organization_isolation.py` (7 tests) |
| S-0C HIGH | Empty production database → `admin` created with the published password; `/auth/seed` open | Production needs `OVULITE_INITIAL_ADMIN_PASSWORD` (12+ characters); `/auth/seed` → 403 in production | Unit tests only (`test_auth_bootstrap_hardening.py`); production mode was not run live |
| S-0D MEDIUM | `/qc/*` served one static CSV to every tenant (same body for org B) | Computed per organization from PostgreSQL | `rbac_sweep_original.json` vs `rbac_sweep_current.json` → `org_lists` |
| F5 | `.gitignore` did not cover `dev-env.ps1`, `.env.local` or `*.pw` | Ignored; `.env.example` still tracked | `git check-ignore` on both worktrees |

## Audit of `docs/SECURITY_REVIEW.md`

| Item | Claim | Verdict |
|---|---|---|
| F1 | Sign-up can no longer grant a role or organization | **Verified live** |
| F2 | Production first admin needs `OVULITE_INITIAL_ADMIN_PASSWORD` | Verified by unit tests, not live |
| F3 | `/auth/seed` refused in production | Verified by unit tests, not live |
| F4 | Agent `/query` retired | **Verified live** (410) |
| F5 | `.gitignore` covers env files and `*.pw` | **Verified** |
| F6 | Server enforces 8-character sign-up password | **Verified live** |
| Sound: `SECRET_KEY` | Production refuses a missing or placeholder key | True, **only when `ENVIRONMENT=production`** (S-06) |
| Sound: logging | No password or token in backend logs | Passwords and tokens: true. **Password hashes do reach the log** through exception parameters (S-07) |
| Sound: logout | "Logout revokes the token's jti" | **Access token only.** The refresh token survives (S-05) |
| Sound: inactive users | Refused at login, refresh and every request | **Verified live** (403 / 401 / 403) |
| Sound: admin users | 10-character minimum; `/admin/users` scoped to the organization | **Verified live** |
| P1-P10 | Proposals | All still open. P3, P4, P5 and P8 confirmed live; P1, P6, P7, P9 and P10 confirmed in code |

The review missed **S-01, S-02, S-03, S-05 (refresh), S-07, S-09, S-12 and S-14**.

## Attack paths that need no account

1. `POST /auth/register` → viewer → 79 data endpoints, including the full transfer CSV (S-04).
2. `POST /auth/google/mock` → the same, without registering (S-11, dev only).
3. `POST /auth/register-organization` → `admin` of a new organization →
   - organization 1's members and invitations, and admin invitations into it (S-01);
   - organization 1's analytics (S-02);
   - organization 1's donor tags via cross-organization foreign keys (S-03).
4. On the original only: `POST /auth/register {role: "admin", organization_id: 1}` → full admin of organization 1 (S-00, fixed).
