# Security review: provisioning, credentials and secrets (2026-10-31)

Scope: how the first admin is created, development credentials, secret handling, sign-up and login paths, and
whether secrets reach logs or git. Branch `integration/ovulite-complete`. No secret value is reproduced here.

This is a record of the review on 31 October 2026, and the text below describes that date. What has happened to each
item since is in the next section, and that section is kept current.

## Where these stand on 20 December 2026

| Item | State | Evidence or where it goes |
|---|---|---|
| F4 | Done, and gone further | The agent API was deleted in PLAN 0.4 and now answers 404, so its isolation test went with it (`tests/regression/test_retired_features.py`) |
| P1 `ENVIRONMENT` fails open | Done | The API refuses to start without it (`app/auth/security.py`) |
| P2 open sign-up | Done, option (a) | Sign-ups wait as inactive viewers until an administrator approves them (DEC-20) |
| P3 demonstration Google login | Done (PLAN 0.3) | Off unless `OVULITE_ENABLE_DEMO_GOOGLE=true`, never in production, no button |
| P4 login throttling | Done (PLAN 2.5, 13 November) | Failed sign-ins limited per address and per username, with longer waits for an address that returns; `X-Forwarded-For` believed only from a configured proxy (`app/auth/throttle.py`, `app/services/client_address.py`; `tests/regression/test_sign_in_and_sessions.py`) |
| P5 tokens in `localStorage` | Done (PLAN 2.5, 13 November; the script-source CSP since 25 November, SEC-16) | Refresh token in an HttpOnly, SameSite=Strict cookie; access token in memory; cookie requests need the `X-Ovulite-Request` header. The production proxy's Content-Security-Policy limits scripts to the site's own (one `script-src` rule), and the browser checks run under it |
| P6 Docker database on all interfaces | Done (PLAN 0.2) | Bound to 127.0.0.1 (SEC-19) |
| P7 passwords in source | Done (PLAN 2.5, 13 November) | The five scripts take their connection from `DATABASE_URL` or `OVULITE_AUDIT_DATABASE_URL`, and `backend/.env.example` holds a placeholder; a test fails if any tracked file but the documents carries the published database password |
| P8 password length | Done (PLAN 1.1, 11 November) | 10 characters on every path, in the API and on the sign-up and change screens, and very common passwords refused (`app/auth/password_policy.py`) |
| P9 auth logging in the browser | Done (PLAN 2.5, 13 November) | `AuthContext` and `GoogleAuthButton` write nothing to the console |
| P10 CORS list | No action | Informational, as written below |
| New, 5 November: the repository is public | **Closed 10 November: private** (checked through GitHub's API). **Open again 3 December: public** (GitHub's API; Eman made it public for a short time, to use it elsewhere); only the owner can make it private. **Since 19 December public by the team's choice** (DEC-193). What was public may have been copied | `Eman-ik/ovulite` is public. Its default branch holds the programme's workbook, with client names across its 38 sheets. A scan of the workbook and of the 43 commits not yet pushed found no phone number or email in the client data, no real password and no file over 20 MB. Pushing this branch would add the client, order and client-report files, the vet team's questions and this review. Recommendation: make the repository private first (DEC-16) |

## Fixed on this branch

| # | Severity | Finding | Fix | Test |
|---|---|---|---|---|
| F1 | **Critical** | `POST /auth/register` is unauthenticated and took `role` and `organization_id` from the request body. Anyone could create an `admin` in any organization and read all its records, defeating tenant isolation. | Sign-up now makes only a `viewer` in the default organization and refuses a `role` or `organization_id` with 403. Roles and other organizations are assigned by an admin through `/admin/users`, which was already scoped to the admin's own organization. The signup page never sent either field, so it is unaffected. | `tests/regression/test_auth_bootstrap_hardening.py` |
| F2 | High | With no users, startup creates `admin` with the password published in the repository, in production too. | In production, the first admin's password must come from `OVULITE_INITIAL_ADMIN_PASSWORD` (12+ characters, not the development password). Otherwise no admin is created, and a warning is logged without the value. Development is unchanged. | same file |
| F3 | High | `POST /auth/seed` is unauthenticated, and creates that admin on an empty database. | Refused with 403 in production. | same file |
| F4 | High | `POST /api/autonomous-agent/query` ran any caller-written SQL over every organization's tables. | Retired (410). The agent's reads are organization-scoped. | `tests/regression/test_retired_features.py` (the agent API is gone; its isolation test went with it) |
| F5 | Medium | `.gitignore` ignored only `.env`. `.env.local`, `.env.production`, a PowerShell env script holding a `SECRET_KEY` (`dev-env.ps1`), and the dev database's `*.pw` password files could all be committed. | Now ignores `.env.*`, `dev-env.ps1` and `*.pw`. The `*.example` files stay tracked; checked with `git check-ignore`, and no tracked file is newly ignored. | — |
| F6 | Low | Sign-up checked the 8-character minimum only in the browser. | Checked by the API too (422). | same file |

`backend/.env.example` now documents `SECRET_KEY` and `OVULITE_INITIAL_ADMIN_PASSWORD` with empty values.

## Already sound

- `SECRET_KEY` comes from the environment. Startup refuses to run in production without one, or with the documented
  placeholder (`app/auth/security.py`).
- No `.env` file is tracked. `.env.example` holds only the documented development database password, and CI uses
  throwaway service-container credentials.
- `docker-compose.prod.yml` sets `ENVIRONMENT=production`.
- No password or token is passed to a backend logger. Logins and logouts log the username only. The frontend logs
  auth events and the username, but no token.
- Logout revokes the token's `jti`. Inactive users are refused at login, at refresh and on every request.
- Admin-created users need 10+ characters, and `/admin/users` is scoped to the admin's organization.

## Proposed, not implemented

Ordered by risk. Each needs a decision or touches behaviour that people rely on, so none was changed here.

**P1. `ENVIRONMENT` fails open (high).** It defaults to `development`. A deployment that forgets to set it gets the
placeholder signing key, the published admin password and the password-less demo Google login, all at once.
*Fix:* refuse to start when `ENVIRONMENT` is unset, outside tests. Local `.env` files and `dev-env.ps1` set
`development` explicitly. This breaks any setup that relies on the default, so announce it first.

**P2. Open sign-up reads real records (high, product decision).** Sign-up is open to anyone and the account is
active at once, as a viewer in the default organization. That organization holds the imported clinical records.
*Fix (pick one):* (a) new sign-ups get membership status `pending` and an inactive user until an admin approves
them; (b) disable `/auth/register` in production unless `ALLOW_SELF_SIGNUP=true`; (c) sign-up creates a new empty
organization, like `/auth/register-organization`.

**P3. Demo Google login is opt-out (medium).** `/auth/google/mock` logs anyone in as a viewer of the default
organization, with no credential, whenever `ENVIRONMENT` is not `production`. *Fix:* make it opt-in with
`ENABLE_DEMO_GOOGLE_LOGIN=true`, and set that in development `.env` files.

**P4. No login throttling (medium).** The rate limiter covers only `/predict`, `/grade`, `/analytics` and `/qc`.
`/auth/login`, `/auth/register` and `/auth/register-organization` have no limit and no lockout. *Fix:* a per-IP and
per-username limit on `/auth/*` (e.g. 10 attempts a minute), with backoff after repeated failures. The limiter is
in-process, which is fine for one worker; several workers would need a shared store. The tests log in often from
one client, so they need the limit raised or disabled.

**P5. Tokens in `localStorage` (medium).** Any script injected into the page can read both tokens, and the
refresh token lasts 7 days. *Fix:* keep the refresh token in an `HttpOnly; Secure; SameSite=Strict` cookie and the
access token in memory, and add a Content-Security-Policy. This is a larger change to `AuthContext` and `/auth/refresh`.

**P6. Development Postgres is published on all interfaces (medium).** `docker-compose.yml` maps `"5432:5432"`,
which binds to every network interface, with the documented password. *Fix:* `"127.0.0.1:5432:5432"`. It was not
changed here because Docker does not run in this environment, so the change could not be tested.

**P7. Passwords in source DSNs (low).** The documented development password is the fallback DSN in
`alembic/env.py`, `app/database.py` and five scripts: `seed_demo_data.py`, `generate_predictions.py`,
`check_db.py`, `api_audit_runner.py` and `prediction_audit_probe.py`. It is not a real secret, but it makes passwords
in code look normal. *Fix:* read `DATABASE_URL` and stop with a clear message when it is unset. (`app/database.py`
already falls back to SQLite for the docker hostname; see CLAUDE.md.)

**P8. Password length is inconsistent (low).** Sign-up needs 8 characters, admin-created users 10, and organization
registration 8. *Fix:* 10 everywhere, front and back, in one change.

**P9. Auth logging in the browser console (low).** `AuthContext` and `GoogleAuthButton` log auth events and the
username, but no token. *Fix:* gate them behind `import.meta.env.DEV`.

**P10. CORS is a hard-coded localhost list (informational).** Production is served same-origin behind nginx, so
this is correct today. If the frontend ever moves to its own origin, make the list configurable rather than
widening it.

## Handling notes

- `dev-env.ps1` exists untracked in the main checkout and holds a `SECRET_KEY`. The new ignore rule protects it
  only on branches that carry this `.gitignore`. On other branches, do not `git add -A` there.
- The development database's passwords are in `.devdb/*.pw`, inside this folder and ignored by git (DEC-65). Keep them
  out of chat and out of git.
