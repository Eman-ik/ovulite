# Authentication workflow audit

**Versions:** original `56cf6be`; current `ba9126e`. Statuses below are for the **current** version, and the original is noted where it differs.

**Status key:**

| Status | Meaning |
|---|---|
| IMPLEMENTED | Works as intended (tested). |
| PARTIAL | Exists, but has a gap. |
| MISSING | Does not exist. |
| BROKEN | Exists and is wrong. |
| NOT TESTED | Exists and was read, but not exercised. |

**Evidence:**
- `evidence/auth_probes_current.json` and `evidence/auth_probes_original.json`: 71 live probes per version.
- `evidence/screens/current_flows.json`: browser flows.

## 1. End-to-end trace

```
SignupPage.tsx ──POST /auth/register {username: email, email, password, full_name}──▶ auth.py:register
   (frontend checks: match, terms box, ≥8 chars)                                        │ 403 if role≠viewer or organization_id set
                                                                                         │ 422 if password < 8
                                                                                         ▼
                                                     users (argon2 hash, role=viewer, active=true, org=default)
                                                     organization_memberships (status=active)

LoginPage.tsx ──POST /auth/login (form: username, password)──▶ auth.py:login
   #email, #password, #loginBtn                               │ lookup: lower(username)=x OR lower(email)=x, first row
                                                              │ argon2 verify → 401 "Invalid username or password"
                                                              │ inactive → 403 "Account is disabled"
                                                              │ audit: auth.login.success / auth.login.failure (own session)
                                                              ▼
                     {access_token (30 min: sub, role, org_id, type=access, jti), refresh_token (7 d), organization_id}
                                                              │
AuthContext.tsx: localStorage['ovulite_token'], ['ovulite_refresh_token']; GET /auth/me; refresh every 25 min and on 401
api.ts: Authorization: Bearer <access> on every request
                                                              ▼
Every protected route ── get_current_user (auth/dependencies.py:19-75)
   verify signature + exp + type=access → revoked jti? → user by username → active? → token org = user org?
   → set audit actor on Session.info → require_role(*roles) reads role FROM THE DATABASE, not from the token

Logout (Topbar "Log out") ── POST /auth/logout ──▶ RevokedToken(jti of the ACCESS token); localStorage cleared
```

## 2. Feature status

| Feature | Status | Where | Evidence and notes |
|---|---|---|---|
| Signup form | IMPLEMENTED | `frontend/src/features/auth/SignupPage.tsx` | Full name, email (used as the username), password, confirm, terms checkbox. The terms link is a button with no target. Browser run: section 5 |
| Registration API | PARTIAL | `backend/app/api/auth.py:258-311` | Current: viewer only, default organization, 403 for role or organization. **Original: BROKEN**, any role in any organization → 201 admin |
| Password validation | PARTIAL | `auth.py:281`, `schemas/admin.py:19`, `schemas/organization.py:69` | Sign-up 8 (current; original none), admin-created users 10, organization registration 8. Length only: no breached-password or complexity check |
| Password hashing | IMPLEMENTED | `auth/security.py:41-51` | argon2 (passlib). Hashes do reach the log on database errors (S-07) |
| Email validation | PARTIAL | `schemas/user.py:17` (`EmailStr`) | Format is checked (and `.test`/`.local` domains are rejected); **uniqueness is not**: a second account with the same email → 201 |
| Email verification | **MISSING** | — | `/auth/verify-email` → 404; accounts are active at once |
| Login form | IMPLEMENTED | `features/auth/LoginPage.tsx` | Browser: the wrong password shows the error and the right one signs in (section 5) |
| Login endpoint | IMPLEMENTED | `auth.py:134-206` | Form-encoded (JSON → 422). The same 401 body for an unknown user and a wrong password, but **timing differs**: median 137 ms vs 30 ms |
| Brute-force protection | **MISSING** | `middleware/rate_limiter.py` | 40 wrong passwords → 40 × 401, no lockout (S-08) |
| JWT creation | IMPLEMENTED | `auth/security.py:54-77` | HS256; `jti`, `type`, `exp`. `alg=none`, tampered signature, expired token and wrong type → 401 |
| Role in token vs database | IMPLEMENTED | `auth/dependencies.py:144-157` | A validly signed token claiming `admin` for a viewer → 403. The role is read from the database on each request |
| Token storage | PARTIAL | `contexts/AuthContext.tsx`, `lib/api.ts:16` | Both tokens in `localStorage`; no CSP (S-10) |
| Token expiration | IMPLEMENTED | `security.py:38-39` | Access 30 min, refresh 7 days (measured from issued tokens) |
| Refresh | PARTIAL | `auth.py:209-255`; `AuthContext.tsx:45-104` | Works, every 25 min and on a 401. **No rotation** (the same refresh token is returned), **no revocation check** |
| Logout | PARTIAL | `auth.py:319-339`; `AuthContext.tsx:162-178` | The access token is revoked (→ 401). **The refresh token still mints new access tokens after logout** (→ 200) |
| Session revocation | **BROKEN** | — | An admin password reset leaves existing access and refresh tokens valid (S-05). Deactivation is the only effective revocation |
| Forgot password | **MISSING** | — | `/auth/forgot-password` → 404. The Settings page says changes are made by an administrator |
| Password reset | PARTIAL | `POST /admin/users/{id}/password` (`admin.py:213-238`) | Admin-only, organization-scoped, audited as `admin.password.reset`; no self-service; sessions are not ended |
| Change own password | **MISSING** | — | `/auth/change-password` → 404 |
| Account activation | PARTIAL | `users.active` (default true) | No pending or approval state. Sign-up is active at once |
| Account deactivation | IMPLEMENTED | `DELETE /admin/users/{id}` (`admin.py:241-252`) | Existing token → 403; refresh → 401; login with the correct password → 403 "Account is disabled"; with a wrong password → 401. Self-deactivation and the last admin are guarded (409) |
| Organization assignment | PARTIAL | `auth.py` register / register-organization; `admin.py:180` | Sign-up → default organization; admin-created users → the admin's organization; `register-organization` → a new organization for anyone. **Invitations cannot be accepted** (no endpoint) |
| Role assignment | PARTIAL | `admin.py:162-210` | Admin or organization_admin via `/admin/users`; roles are validated against `CANONICAL_ROLES` (unknown → 422). `organization_admin` can grant `admin` (S-09) |
| Permission enforcement | IMPLEMENTED (backend), INCONSISTENT (UI) | `require_role` on 99 routes | 1,008 role × route checks matched exactly. The UI hides analytics and export from some roles; the API does not (see `ROLE_PERMISSION_MATRIX.md`) |
| Google Sign-In | NOT TESTED (real) / IMPLEMENTED (mock) | `auth.py:456-566` | Real: 503 without `GOOGLE_CLIENT_ID`. Mock: password-less viewer login whenever `ENVIRONMENT≠production` (→ 200) |
| Multi-factor | **MISSING** | — | — |

## 3. What a new user can do immediately after sign-up

A stranger who completes `/signup` is an **active `viewer` in the default organization**, which is the organization that holds the 931 imported transfers. With no approval step, that account can:

- **See in the UI:** dashboard, activity, the animal registry, recipients, farms and clients, OPU, lab, embryos, transfers, pregnancy monitoring, quality, the literature assistant and settings. The UI denies analytics, reports and export, user management and audit for this role (section 5).
- **Read through the API, including endpoints the UI hides:** 79 `GET` endpoints return data, including:
  - `/transfers/`, `/cases/`, `/donors/`, `/recipients/`, `/embryos/`;
  - `/dashboard/*` and `/research/*`;
  - **`/analytics/*`** and **`/reports/export/{transfers|embryos|opu}`** (full CSVs).
- **Not:** create, edit or delete any record (403 on every write), run predictions or grading, see users or the audit log, or use the agent.

In the **original**, the same sign-up could ask for `role: "admin"` and `organization_id: 1` and receive full admin rights.

## 4. Administrator workflow

| Question | Answer | Evidence |
|---|---|---|
| Development first admin | On startup, if the `users` table is empty: default organization `ovulite-default` plus `admin` with the documented development password, or `OVULITE_INITIAL_ADMIN_PASSWORD` if set. `POST /auth/seed` does the same when no user exists | `auth.py:48-131`, `342-361` |
| Production first admin | Only when `ENVIRONMENT=production` **and** `OVULITE_INITIAL_ADMIN_PASSWORD` is at least 12 characters and is not the development password. Otherwise none is created, and a warning is logged without the value. `/auth/seed` → 403 | `auth.py:79-87`; unit tests (not run live in production mode) |
| Required configuration | `DATABASE_URL` (otherwise a silent SQLite fallback); `SECRET_KEY` (required in production); `ENVIRONMENT=production`; `OVULITE_INITIAL_ADMIN_PASSWORD` for the first production start; optional `GOOGLE_CLIENT_ID`, `RATE_LIMIT_PER_MINUTE`, token lifetimes | `backend/.env.example`, `app/database.py`, `auth/security.py` |
| How admins authenticate | The same login and JWT as everyone else; there is no second factor | — |
| How users are created or approved | (a) Self sign-up → active viewer, no approval; (b) `register-organization` → admin of a new organization; (c) admin creates users through Settings › Users (`/admin/users`). No approval queue | `admin.py` |
| How roles are assigned | `PUT /admin/users/{id}` by `admin` or `organization_admin`; takes effect on the next request (a demoted embryologist's old token → 403 at once) | `auth_probes_current.json` |
| Can admins manage other organizations? | `/admin/users`: **no**, scoped (organization B's admin saw only its own user). Organizations router: **yes, wrongly**: any `admin` can list another organization's members and invitations and create invitations there (S-01) | `auth_probes_current.json`, area `org` |
| Is the backend the enforcer? | Yes. Every one of 1,008 role-restricted calls matched the `require_role` sets, independent of what the UI shows | `rbac_sweep_current.json` |
| Are admin actions audited? | User create, update and deactivate through the `users` flush listener; password reset as an explicit `admin.password.reset` event; logins (with failures) and logouts. **Not audited:** organizations, memberships, invitations, `register-organization`, token refresh | `services/audit.py:186-204` |

## 5. Browser flows (current version)

These were run in headless Chrome against the current frontend and backend, with a new synthetic account (`audit.ui.*@example.com`). The evidence is `evidence/screens/current_flows.json` and the `current__flow_*.png` screenshots.

| Step | Result |
|---|---|
| Open `/dashboard` signed out | Redirected to `/login` |
| Fill in and submit `/signup` | `POST /auth/register` → 201; redirected to `/login` about 2 s later |
| Log in with a wrong password | `POST /auth/login` → 401; the form shows "Wrong username or password. Please try again." |
| Log in with the right password | Lands on `/transfers` (the viewer landing page), with the full transfer list loaded (10 pages of 100) |
| New account opens `/dashboard`, `/transfers`, `/animals` | All render real organization data |
| New account opens `/reports`, `/analytics`, `/settings/users`, `/audit` | The UI shows "Your role does not have access…". **The panel then says "The server enforces the same rule". That is untrue for reports and analytics** (`components/common/states.tsx:104`; see S-04) |
| Account menu → **Log out** | `POST /auth/logout` → 204; both `localStorage` tokens removed; redirected to `/login` |
| Open `/dashboard` after logout | Redirected to `/login` |

**Dead controls on the auth pages:**
- **"Forgot password?"** on the login page is a `<button type="button">` with no handler (`features/auth/LoginPage.tsx:130-133`). It looks like a reset flow that does not exist.
- **The terms link** on the sign-up page is also a button with no target.

## 6. Summary of gaps, in priority order

1. Session revocation: refresh tokens survive logout and password reset (S-05).
2. Open sign-up straight into the real organization, with API access wider than the UI shows (S-04).
3. No login throttling, and user enumeration by timing (S-08).
4. Missing self-service flows: forgot or reset password, change password, email verification. The "Forgot password?" control is dead.
5. Email is not unique; the username is unvalidated (S-12).
6. Tokens in `localStorage` (S-10).

Fixes 1, 3 and 5 need no product decision. Fix 2 does. Fixes 4 and 6 are larger features.
