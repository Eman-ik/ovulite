# QA Report — Modules 0, 4, 5, 7 (Inshal's scope)

**Code tested:** branch `origin/integration/inshal` @ `32b1c5f` (2026-10-17 22:54), the newest code containing this work.
**Spec tested against:** `MODULES_0_4_5_7_COMPLETE_DEEP_DIVE.md`.
**Date:** 2026-10-18.

---

## 1. How this was tested

| Layer | What was done | Result |
|---|---|---|
| Automated tests | Full backend `pytest` suite, run as CI runs it | **489 passed, 5 failed, 51 skipped.** All 187 tests in the Module 0/7 files pass. The 5 failures are outside this scope (see §6). |
| Database | `alembic upgrade head` 001→021 on a fresh **PostgreSQL 17**, then downgrade 021→018 and upgrade again | Migrations 019, 020 and 021 work both ways. A pre-existing bug stops fresh installs at 002 (see I1). |
| Live server | Backend run as `CLAUDE.md` describes (uvicorn :8000), on a separate QA database loaded with the real dataset by `load_all_data.py` (1,682 transfers). Prediction model trained with `python -m ml.run_training`. | Server healthy |
| Live QA | 150+ scripted HTTP checks covering login, signup, lockout, tokens, password flows, admin, Google, tenancy, the role matrix, QC, analytics, and monitoring end to end (real `/predict/pregnancy` calls linked to real transfers) | Results in §3–§5 |
| Frontend | `tsc -p tsconfig.app.json --noEmit`, `vite build`, ESLint on the auth/monitoring files, and a check that every API call maps to a real route | tsc: 0 errors. Build: OK. ESLint: 2 errors (style rules). All API calls resolve. |

**Not tested:**
- Clicking through the UI in a browser. No browser automation was available, so frontend findings come from code plus the API behaviour they depend on.
- Real Google sign-in, because there is no `GOOGLE_CLIENT_ID`.
- Production configuration (`ENVIRONMENT=production`).

---

## 2. Summary: the document versus what exists

| Module | What the document claims | What is actually in the repo | Verdict |
|---|---|---|---|
| **0 Auth** | 3 roles (admin, technical_staff, viewer_researcher); `/users/*` API; lockout; reset; Google | 4 roles (admin, embryologist, veterinarian, researcher); `/admin/users/*` API, plus approve/reject/unlock; lockout, reset, forced password change, logout-all and refresh rotation are all **built and working** | **Works, with 3 high and 7 medium bugs.** The role model and endpoint names differ from the document. |
| **4 Lab QC** | IF + EWMA/CUSUM + **z-score** triangulation, **2-of-3 = CRITICAL**, **Cramér's V confound check**, month-adjusted technician rates, `/qc/confound-report`, `lab_qc_flags` table | IF + EWMA/CUSUM only. Severity comes from a single method. **No z-score rule, no triangulation, no confound check, no `/qc/confound-report` (404), no `lab_qc_flags`.** Reads the static CSV (482 rows), not the database. | **Most of the documented work is missing** |
| **5 Protocol effectiveness** | 5-step causal ladder: naive → Cramér's V → IPW → AIPW → real SHAP; `/analytics/protocols/causal-ladder`; `ProtocolEffectivenessPage` | Step 1 (naive rates with CI) only, plus logistic regression and permutation importance (in a function misnamed `protocol_shap_importance`). **No confound check, IPW, AIPW, SHAP, causal-ladder endpoint (404) or page.** Reads the static CSV (459 rows). | **Most of the documented work is missing** |
| **7 Monitoring** | Rolling Brier/ROC/PR/win-rate, KS population drift, performance drift, retrain jobs, admin-only acknowledge | **Built and working end to end**, including persistence, one snapshot per day, one open job, the 20-new-labels rate limit, and tenancy on its own tables | **Works, with 1 high and 5 medium bugs** |

> **Modules 4 and 5.** The confound, triangulation and causal-ladder work in the document was never brought into this repository. Commit `8fc632d` ported Module 7 from "Inshal's repository", but nothing equivalent exists for Modules 4 and 5. If that code exists in `ovulite-private`, it still needs porting. Until then the deliverables are not in the shared codebase.

---

## 3. Bugs, most severe first

Each bug lists what happens, how it was reproduced on the live server, and the steps to fix it in order. Line numbers refer to `integration/inshal` @ `32b1c5f`.

### HIGH

#### B1 — Google sign-in skips admin approval; any Google account can read all clinical data
**Module 0** · `backend/app/api/auth.py:834-857` (`/auth/google`) and `:879-920` (`/auth/google/mock`)

- **What happens.** Password signup creates a *pending* account that an admin must approve. Google sign-in creates the same researcher account **already active**.
  - With a real `GOOGLE_CLIENT_ID`, anyone with a Google account can sign in and read every transfer, case, donor, analytics view and monitoring report.
  - The mock endpoint does the same for anyone, with no Google account needed. It is enabled whenever `ENVIRONMENT` is not `production`, and the default is `development`.
  - The mock endpoint also ignores deactivation (G3): a deactivated `google_demo` still receives tokens.
- **Reproduced.** `POST /auth/google/mock` → 200, `pending_approval=False`. That token then read `/transfers/` (1,682 rows), `/cases/`, `/donors/`, `/analytics/kpis`, `/monitoring/drift` and `/research/protocols`, all 200.
- **Fix sequence:**
  1. In `google_login`, create new users with `pending_approval=REQUIRE_SIGNUP_APPROVAL` and a membership status of `"pending"` when approval is required. Then return 403 `PENDING_MESSAGE` before issuing tokens.
  2. Move the existing gate checks (pending, active, locked) into one helper, `_assert_can_sign_in(user)`, and call it from `/login`, `/google` and `/google/mock`.
  3. Put `/google/mock` behind an explicit flag, `ENABLE_MOCK_GOOGLE_LOGIN` (default `false`), instead of "anything except production".
  4. In the frontend, `GoogleAuthButton.tsx` should show the 403 pending message rather than a generic error.
  5. Add tests: a new Google user is pending; a pending or deactivated Google user gets 403; mock is 404/403 when the flag is off.

#### B2 — One organization can read another organization's outcomes through monitoring
**Module 7 (cause in Predictions)** · `backend/app/api/predictions.py:118-121`; `backend/app/api/monitoring.py:93-106, 129-137`

- **What happens.** `POST /predict/pregnancy` stores any `transfer_id` without checking that it belongs to the caller's organization. The monitoring queries join predictions to `et_transfers` but filter only `Prediction.organization_id`. So organization 2 can link predictions to organization 1's transfer ids, and its drift report is then computed from organization 1's pregnancy outcomes and CL/heat-day values.
- **Reproduced.** A newly registered organization linked 12 predictions to organization-1 transfer ids, and all 12 were accepted. Its `/monitoring/drift` then reported `sample_size=12, brier=0.2446, roc_auc=0.625`, all from organization 1's data. Its own tables (metrics, jobs) were correctly empty.
- **Fix sequence:**
  1. In `predict_pregnancy`, when `transfer_id` is given, load the transfer filtered by `organization_id == current_user.organization_id`. Return 404 if it isn't found.
  2. Search for every other place that sets `Prediction.transfer_id` (`grep -rn "transfer_id=" backend/app`) and apply the same check. `PATCH /predict/{id}/selection` and `/outcome` are already scoped to the caller's organization and don't change the link.
  3. In `_load_resolved_predictions` and `_count_resolved_predictions`, also filter `ETTransfer.organization_id == organization_id`. This is defence in depth.
  4. Data repair: find existing cross-tenant rows with
     `SELECT p.prediction_id FROM predictions p JOIN et_transfers t USING (transfer_id) WHERE p.organization_id <> t.organization_id;`
     then null their `transfer_id`.
  5. Add tests: a cross-org `transfer_id` gives 404; monitoring ignores rows where the two organizations differ.

#### B3 — Default configuration allows password-reset takeover of any account whose email is known
**Module 0** · `backend/app/api/auth.py:646`; `app/auth/security.py` (`ENVIRONMENT` default)

- **What happens.** `/auth/forgot-password` returns the live reset token in the HTTP response unless `ENVIRONMENT=production`, and `ENVIRONMENT` defaults to `development`. The base `docker-compose.yml` and `.env.example` both run as development. Any demo or LAN deployment therefore lets anyone who knows a user's email reset that password and log in as them, including an admin. The document says this is "to remove before real deployment", but the safe behaviour is not the default.
- **Reproduced.** `POST /auth/forgot-password {email}` returned `reset_token`. `POST /auth/reset-password` with it returned 200, and logging in with the new password worked.
- **Fix sequence:**
  1. Change the default of `SHOW_DEV_RESET_TOKEN` to `false`, so the token is returned only when it is explicitly turned on.
  2. Log the token to the server log in development instead, so the flow still works locally without a mail server.
  3. Have the backend log a startup **warning** when `ENVIRONMENT != production` and `SHOW_DEV_RESET_TOKEN` or `ENABLE_MOCK_GOOGLE_LOGIN` (B1) is on.
  4. Document both flags in `.env.example`.
  5. Add a test: by default the response has no `reset_token`.

### MEDIUM

#### B4 — Lockout reveals which usernames exist
**Module 0** · `auth.py:286-296`

- **What happens.** After 5 bad passwords an existing account returns **403 "Account temporarily locked"**, while an unknown username returns **401 forever**. Six attempts are enough to confirm whether an account exists. The document (§5, step 3) says this side channel is prevented. It isn't.
- **Reproduced.** Unknown user after 6 tries → 401. Existing, locked user → 403.
- **Fix sequence:**
  1. While the account is locked, return the same 401 "Invalid username or password" as a wrong password. Keep the "Account locked" reason in the audit event, not the response.
  2. Optionally, have the frontend show a generic hint after repeated 401s: "If you've tried several times, wait 15 minutes."
  3. Update the test that expects 403, and add one asserting that a locked user and an unknown user get identical responses.

#### B5 — Per-IP login throttle and the API rate limiter can be bypassed with `X-Forwarded-For`
**Module 0** · `auth.py:119-125` (`_client_ip`); `app/middleware/rate_limiter.py` (`_client_key`)

- **What happens.** Both read the client address from `X-Forwarded-For`, which any client can set. Sending a different value per request avoids the 30-failures-per-minute login throttle and the 120-per-minute API limit.
- **Reproduced.** 31 failures from one address gave 429, which is correct. 35 failures with a new `X-Forwarded-For` each time got 401 every time and were never throttled.
- **Fix sequence:**
  1. Add a `TRUSTED_PROXY_IPS` setting (empty by default) and honour `X-Forwarded-For` only when `request.client.host` is in it.
  2. Otherwise use `request.client.host`. Alternatively, run uvicorn with `--proxy-headers --forwarded-allow-ips=<caddy ip>` and drop the manual parsing.
  3. Use the same helper in both places.
  4. Add a test: with no trusted proxy, a spoofed header doesn't change the throttle key.

#### B6 — Duplicate emails allowed; login by email becomes unpredictable and can lock the wrong account
**Module 0** · `backend/app/api/admin.py:260-283, 286-312`; `auth.py:269-278, 630`

- **What happens.** `/auth/register` rejects duplicate emails, but `POST/PUT /admin/users` doesn't. Login and forgot-password then look the email up with `.first()` and no ORDER BY:
  - which account you log into **changes from one minute to the next**;
  - a wrong password can **lock the other person's account**;
  - a reset request is attached to an arbitrary one of the accounts.
- **Reproduced.** Two accounts shared an email. Account A's password worked, then failed with 401 a moment later, after B logged in and Postgres reordered the rows. Forgot-password set the token on A only.
- **Fix sequence:**
  1. In `create_user` and `update_user`, return 409 when another user already has that email (case-insensitive).
  2. Write migration `022` that **first** lists existing duplicates (fix them by hand), then adds a unique index on `lower(email)` where email is not null.
  3. As a safety net, make login reject an email that matches more than one row.
  4. Add tests for duplicate email on admin create and update, giving 409.

#### B7 — Organization self-registration bypasses the password policy and approval
**Module 0** · `auth.py:704-781`; `backend/app/schemas/organization.py:69`

- **What happens.** `POST /auth/register-organization` is unauthenticated and creates a new organization with an **admin** account.
  - `admin_password` is checked only for length ≥ 8, so `aaaaaaaa` is accepted. `password_policy.py` claims this path is covered.
  - There is no approval step and no audit event.
- **Reproduced.** 201 Created with password `aaaaaaaa`.
- **Fix sequence:**
  1. Apply `validate_password_strength` to `admin_password`.
  2. Decide whether public organization signup is wanted at all. If not, gate it behind `ALLOW_ORG_SIGNUP` (default `false`) or a platform-admin token.
  3. Record an `auth.org.registered` audit event.
  4. Add tests: a weak password gives 422; the flag off gives 403.

#### B8 — Parallel token refreshes cause HTTP 500
**Module 0** · `auth.py:140-155` (`_revoke`), `:370-420`

- **What happens.** `_revoke` checks `revoked_tokens` and then inserts. Two refreshes with the same token (two tabs, or two failed requests at once) both pass the check, and the second insert fails on the primary key with an unhandled `UniqueViolation`. The primary key does prevent a double spend.
- **Reproduced.** 4 parallel `/auth/refresh` calls with one token returned `[200, 401, 500, 500]`. The server log shows `Key (jti)=… already exists`.
- **Fix sequence:**
  1. Replace check-then-insert with `INSERT … ON CONFLICT (jti) DO NOTHING` (`sqlalchemy.dialects.postgresql.insert`), or catch `IntegrityError`, roll back, and treat it as "already revoked".
  2. In `/auth/refresh`, if this request didn't do the revoking, return 401 (as a reuse inside the grace window) rather than issuing tokens.
  3. Add a test that runs concurrent refreshes and expects exactly one 200, the rest 401, and no 500.

#### B9 — Frontend logs users out when the token expires while several requests are in flight
**Module 0 (frontend)** · `frontend/src/lib/api.ts:26-36`; `frontend/src/contexts/AuthContext.tsx:66-138`

- **What happens.**
  - Each 401 fires `ovulite:unauthorized`, and each event runs its own `refreshAccessToken()`. There's no single-flight lock, and refresh tokens are single-use.
  - One refresh succeeds. The others get 401 (or 500, see B8), and their `catch` **deletes both stored tokens**, wiping the ones the winner just saved, then redirects to `/login`.
  - The original failed requests are never retried, so even a successful refresh leaves the page full of errors.
- **Reproduced.** The server side, with the exact parallel calls the browser makes: `[200, 401, 500, 500]`. The client reaction (clear tokens, go to `/login`) is in `AuthContext.tsx:95-102`.
- **Fix sequence:**
  1. In `api.ts`, keep one shared `refreshPromise`. The first 401 starts it, and later 401s wait on the same promise.
  2. After it resolves, replay the failed request once with the new token (mark it `_retry` to avoid loops). If it fails, log out once.
  3. Remove the separate refresh path in `AuthContext`, or make it call the same single-flight function.
  4. Never clear storage if the stored token changed while the refresh was in flight.
  5. Test by setting `ACCESS_TOKEN_EXPIRE_MINUTES=1`, opening the dashboard (about 10 parallel calls), waiting 61 s and interacting. You should stay logged in with no errors.

#### B10 — Admin update accepts `role: null` / `active: null`; the second one also returns 500
**Module 0** · `backend/app/schemas/admin.py` (`AdminUserUpdate`); `admin.py:297-312`

- **What happens.** `PUT /admin/users/{id}` with `{"role": null}` stores a NULL role, which passes the CHECK because NULL never fails it, and returns 200. `{"active": null}` stores NULL, **commits**, and only then fails response validation with a 500. Either way the user silently loses access.
- **Reproduced.** Stored `role=None` with 200; stored `active=None` with 500 (`ResponseValidationError` in the server log).
- **Fix sequence:**
  1. In `AdminUserUpdate`, add a `model_validator` that rejects an explicit `None` for `role` and `active`. Only "absent" should mean "unchanged".
  2. Migration `022`: set `users.active` to `NOT NULL DEFAULT true`, and make `role` `NOT NULL` after backfilling any NULLs.
  3. Add tests: null role or null active gives 422, and nothing is written.

#### B11 — Monitoring counts the same transfer once per prediction
**Module 7** · `monitoring.py:79-140`

- **What happens.** Every prediction linked to a transfer is a separate row in the metrics. Predicting one case 5 times counts its outcome 5 times, which skews Brier, ROC-AUC and PR-AUC. It also inflates the "20 new labels" counter, so re-predicting old cases can satisfy the retrain rate limit.
- **Reproduced.** `sample_size` went from 50 to 55 after re-predicting one transfer 5 times.
- **Fix sequence:**
  1. Pick one prediction per transfer: the one `selected_for_case`, otherwise the latest. In Postgres, use `DISTINCT ON (transfer_id) … ORDER BY transfer_id, selected_for_case DESC, predicted_at DESC`, or a window function so SQLite tests still run.
  2. Make `_count_resolved_predictions` count distinct transfers.
  3. Add a test: repeated predictions for one transfer count once.

#### B12 — `model_version` is a label, not a filter
**Module 7** · `monitoring.py:72` (`DEFAULT_MODEL_VERSION = "pregnancy_ensemble"`), `:93-110`

- **What happens.**
  - Predictions are never filtered by `Prediction.model_version`, so every model's predictions are mixed together.
  - Snapshots and jobs are saved under the name `pregnancy_ensemble`, which matches no deployed model. The real one is `v20261018_013648`.
  - After a retrain, the old and new models' predictions are blended into one drift report, so neither is measured.
- **Reproduced.** `?model_version=no-such-model` returned the same `sample_size` (55) as the default.
- **Fix sequence:**
  1. Default `model_version` to the deployed artifact's version (`ml.predict.get_predictor().version`). Fall back to "latest version present in `predictions`" if the model can't load.
  2. Filter `Prediction.model_version == model_version` in both loaders.
  3. Show the version on `MonitoringDashboardPage`.
  4. Migration: re-label existing `model_metrics` and `retrain_jobs` rows, or leave them as history.
  5. Add a test: an unknown version gives `sample_size` 0.

#### B13 — Outcomes recorded on a prediction never reach monitoring
**Module 7** · `predictions.py` (`PATCH /predict/{id}/outcome`); `monitoring.py:93-106`

- **What happens.** The Prediction page records outcomes into `predictions.actual_outcome`, but monitoring reads only `et_transfers.pc1_result` through an inner join. Predictions without a transfer, or outcomes entered on the prediction, are invisible, so the two parts of the app disagree about the model's performance.
- **Reproduced.** `PATCH …/outcome {"actual_outcome": "Pregnant"}` returned 200, but `sample_size` stayed at 55.
- **Fix sequence:**
  1. Choose one source of truth. The recommendation: `COALESCE(et_transfers.pc1_result, predictions.actual_outcome)` with a LEFT JOIN, so unlinked predictions with a recorded outcome count.
  2. Alternatively, have `PATCH /outcome` write through to the linked transfer.
  3. Add a test: an outcome recorded via PATCH appears in `sample_size`.

#### B14 — A closed retrain job can be reopened, and that blocks all future jobs
**Module 7** · `monitoring.py:444-469`

- **What happens.** `acknowledge` accepts any status change, including COMPLETE → RUNNING. A reopened job counts as "open", so every later run reports "still RUNNING; no duplicate created" and drift never raises a new job. No column records *who* acknowledged a job; only the generic audit row does.
- **Reproduced.** COMPLETE → RUNNING returned 200.
- **Fix sequence:**
  1. Allow only PENDING→RUNNING, PENDING→COMPLETE, PENDING→FAILED, RUNNING→COMPLETE and RUNNING→FAILED. Return 409 for anything else.
  2. Add `acknowledged_by` and `acknowledged_at` columns (migration) and set them in the endpoint.
  3. Add the status CHECK to the ORM model too. It exists only in migration 019, so test databases built by `create_all` don't have it.
  4. Add tests for the transitions.

#### B15 — Performance drift is switched off while there are only 1–2 saved snapshots, and gradual drift gets absorbed
**Module 7** · `monitoring.py:225-235`; `ml/monitoring/drift.py` (`detect_performance_drift`)

- **What happens.**
  - With **no** history, the code falls back to the baseline window, which is good. With **1 or 2** snapshots the list isn't empty, so that fallback is skipped and the result is "Insufficient history". That is exactly the first days after deployment.
  - The baseline is also the average of the last 30 *daily* snapshots, each covering an overlapping 30-day window that includes today's data. A slow decline therefore shifts the baseline with it and may never cross the 0.05 threshold.
- **Reproduced.** With 2 snapshots the result was "Insufficient history to establish a baseline". With 3 good snapshots, drift was correctly flagged (M19 passed).
- **Fix sequence:**
  1. Fall back to the baseline-window metrics whenever there are fewer than 3 usable snapshots, not only when there are none.
  2. Build the performance baseline from snapshots dated before `today − CURRENT_WINDOW_DAYS`, so it doesn't overlap the window being judged. Alternatively, use the training holdout metrics recorded in the artifact.
  3. Add tests for the 2-snapshot case and for a slow linear decline.

#### B16 — Signup, password change and reset are logged as "login success"
**Module 0** · `auth.py:487, 605, 638, 681`

- **What happens.** These are recorded with event type `auth.login.success`, so filtering the audit log for logins shows password resets and signups.
- **Reproduced.** 5 such events were tagged `auth.login.success`.
- **Fix sequence:**
  1. Add `auth.signup`, `auth.password.changed`, `auth.password.reset_requested` and `auth.password.reset_completed` to the audit constants.
  2. Use them at these four calls.
  3. Update `/audit/event-types` and the tests.

---

## 4. Missing work and mismatches with the document (decisions needed, not just bugs)

| # | Gap | What to do |
|---|---|---|
| G1 | **Module 4:** z-score rule (FR-4.3), 2-of-3 triangulation (FR-4.4), Cramér's V confound check (FR-4.5), month-adjusted rates (FR-4.6), `/qc/confound-report`, `lab_qc_flags` and `ml/qc/triangulation.py` are absent | Port them from `ovulite-private` the same way Module 7 was ported (commit `8fc632d`): bring the code across, adapt the roles to `require_role` and the tenancy to `organization_id`, then add tests, including the missing `/qc/confound-report` test the document mentions |
| G2 | **Module 5:** confound check, IPW, AIPW, real SHAP, `/analytics/protocols/causal-ladder` and `ProtocolEffectivenessPage` are absent. `protocol_shap_importance` is actually permutation importance computed on the training data | Port them as in G1. Rename the existing function to `protocol_permutation_importance` |
| G3 | QC and analytics read the **static CSV** (482 and 459 rows), not the database (1,682 transfers, 1,267 with an outcome). They aren't organization-scoped, and new records never reach them. The document's "~1,200-row ET Data.csv / 931 transfers" doesn't match this repo's CSV | Build the feature frames from the database, filtered by organization, then save artifacts per organization |
| G4 | **Role model.** The document has 3 roles. The code has 4, after commits `4ec2758` and `fe295ce` ("Make the permission matrix match the spec"). Measured matrix: pipeline triggers (`/qc/run`, `/analytics/run`, `/monitoring/run`) are **admin only**, where the document says admin + technical staff. Analytics and monitoring reads are **admin + researcher only**, where the document says any role. QC reads are open to all roles. | Agree on one model with Eman and the SDS, then update the document **or** the code. If embryologists should run Lab QC, which the admin role picker says they do, change `/qc/run` to `admin, embryologist` |
| G5 | Endpoint names: the document's `/users`, `/users/{id}/role`, `/deactivate` and `/activate` are `/admin/users`, `PUT /admin/users/{id}` and `DELETE /admin/users/{id}` in the code, plus approve, reject and unlock. The `monitoring.py` docstring is out of date ("reads open to any authenticated user", "six canonical roles", "organization_admin") | Update the document and the docstring |
| G6 | Outdated claims in the document: "no `test_auth_api.py`" and "no `test_monitoring_api.py`". Both exist: 10 monitoring tests, 17 account-security tests and 4 session-revocation tests, all passing. Migrations are 019→020→021 in a straight line, so there was no `004`/`005_merge_heads` conflict here. The `auth_provider` column, `api/users.py` and `RoleBasedDashboard.tsx` don't exist. `python -m ml.monitoring.run_monitoring` refuses real-database mode (only `--synthetic` works) | Correct the document. It currently undersells the tests and describes files that aren't in this repo |
| G7 | **FR-0.9, inactivity expiry.** `AuthContext` refreshes every 25 minutes while the tab is open, and each refresh issues a new 7-day refresh token. An idle open tab never expires, and with the tab closed the effective idle timeout is 7 days | Add a client idle timer (for example, log out after 30 minutes without input). Optionally add an absolute session limit by carrying the original login time in the refresh token and refusing to refresh after N hours |

---

## 5. What passed (verified on the live server)

**Module 0**
- **Login.** Form login; JSON login correctly refused; identical 401 for a wrong password and an unknown user; the JWT carries sub, role, org_id, exp and jti with a 30-minute expiry.
- **Signup.**
  - A signup that asks for `role=admin` is created as **researcher and pending**: the critical hole is closed.
  - A pending account can't log in.
  - All 5 password-policy rules are enforced.
  - Duplicate username or email gives 409; joining another organization gives 403.
  - Admin approve-with-role works, and non-admins can't approve.
- **Lockout.**
  - 5 failures lock the account for exactly **15 minutes**; the lock is checked before the password.
  - An admin can unlock; an expired lock resets; a success resets the counter.
  - The per-IP throttle returns 429 on the 31st failure.
- **Tokens.**
  - Refresh rotates the token; reuse within 30 s is refused without killing other sessions.
  - An access token can't be used as a refresh token, or the reverse.
  - Expired tokens, wrong-key tokens, `alg=none` tokens and a mismatched org_id are all rejected.
  - Logout revokes both tokens; logout-all ends other sessions, and an immediate new login still works.
- **Passwords.**
  - Change-password rejects a wrong current password, the same password and a weak password; on success it returns fresh tokens and ends other sessions.
  - Forgot-password gives the same message for known and unknown emails.
  - Only a SHA-256 of the reset token is stored, valid for **30 minutes** and single-use. An expired token gives 400, and a reset ends existing sessions.
  - An admin-set password forces a change: other endpoints return `password_change_required` until it's done.
- **Admin.**
  - Non-admins are blocked; the password policy applies; unknown roles are rejected.
  - A role change or deactivation ends live sessions; reactivation works.
  - An admin can't deactivate themselves or demote the last admin.
  - Cross-organization user reads give 404.
- **Audit.** Login success and failure are recorded.

**Module 7**
- **Read-only drift.** With no data, the report honestly says "insufficient_data". `GET /drift` never writes, with or without data.
- **Metrics and drift.** All 4 metrics are computed. KS population drift was detected on CL.
- **Persistence.** One snapshot per day, updated in place. A drift creates exactly one PENDING AUTO job with the evidence attached, and there is no duplicate while one is open.
- **Permissions.** Researcher, embryologist and veterinarian can't run or acknowledge. Admin can; an invalid status gives 400 and an unknown job gives 404. Closing a job sets `completed_at` and is audited.
- **Rate limit and drift.** The 20-new-labels rule is enforced. Performance drift is flagged against 3 good snapshots.
- **Tenancy and load.** Another organization's monitoring tables are empty. 4 simultaneous runs gave no errors and created at most 1 job.

**Modules 4 and 5 (the parts that exist)**
- `/qc/run` and `/analytics/run` work for admin in about 0.4 s, and the server stays responsive.
- Technicians with fewer than 5 transfers are excluded.
- Naive protocol rates with Wilson CI are correct.

---

## 6. Problems outside these modules that block a clean end-to-end run

| # | Problem | Fix |
|---|---|---|
| I1 | **`alembic upgrade head` fails on a fresh Postgres at migration 002.** The revision id `002_organization_tenant_foundation` is 34 characters, and Alembic's `alembic_version.version_num` is `VARCHAR(32)`. Every new developer, CI database or production install fails. Existing databases are unaffected. | At the start of `002`'s `upgrade()`, add `op.alter_column("alembic_version", "version_num", type_=sa.String(64))`. Revision 001 has already been recorded by then, so it applies before the long id is written. Then test on an empty database. |
| I2 | **The deploy pipeline is red.** `tests/acceptance/test_acceptance_cases_1_to_4.py::TestAT1DataImport` expects 200/404/409, but `/import/seed-from-disk` now returns **410 Gone** by design. `.github/workflows/deploy-prod.yml` runs this file. | Update the test to expect 410 and assert the message. |
| I3 | The backend Docker image doesn't install the ML dependencies (`backend/requirements.txt` has them commented out), so in Docker `/monitoring/*`, `/qc/run` and `/analytics/run` return 503. Monitoring handles this cleanly. | Install `ml/requirements.txt` (which now includes scikit-image) in `backend/Dockerfile`, or ship a separate ML image. |
| I4 | Tests write into the real `ml/artifacts/{qc,analytics,monitoring}`, and `monitoring_summary.json` is one shared file that every organization's run overwrites. | Point the artifact directories at `tmp_path` in tests, and include `organization_id` in the artifact path or drop the file. |
| I5 | 4 prediction/grading tests fail when trained models aren't present (`ml/artifacts` is gitignored). | Mark them `@pytest.mark.requires_artifacts` and skip when the artifacts are missing, or train in CI first. |
| I6 | ESLint: 2 errors in `AuthContext.tsx` (`set-state-in-effect` at line 119, `only-export-components` at line 253). The bundle is 1.38 MB. `backend/seed_roles_local.py` is out of date (SQLite URL, psycopg2, old roles) and doesn't run. | Clean up when convenient. |

---

## 7. Recommended order of work

1. **Security (Module 0):** B1 → B3 → B2 → B5 → B4 → B7 → B6 → B10 → B8.
   - B1, B2 and B3 are the ones to fix before anyone outside the team can reach a running instance.
   - Write migration 022 once to cover B6 (unique email) and B10 (NOT NULL `active`/`role`).
2. **Unblock CI and new setups:** I1 → I2 → I5. Small changes, and they make the next steps verifiable.
3. **Monitoring correctness (Module 7):** B12 → B11 → B13 → B14 → B15 → B16.
   - Do B12 first: the other queries change shape once they filter by model version.
4. **Frontend session handling:** B9, then G7.
5. **Scope decisions, then porting:**
   - G4: agree the role model first, because it decides who may trigger pipelines.
   - G1 and G2: port Modules 4 and 5.
   - G3: move QC and analytics onto the database.
   - G5 and G6: correct the deep-dive document.
6. **Regression:**
   - Re-run `pytest` (expect 0 failures once I2 and I5 are fixed).
   - Re-run the live QA scripts.
   - Repeat the B9 manual test with a 1-minute token lifetime.

Each fix above ends with the test that proves it. Add those tests in the same commit as the fix, so the bug can't come back unnoticed.
