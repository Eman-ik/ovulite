# OVULITE implementation and security audit: executive summary

**Date:** 31 October 2026.
**Scope:** original `feat/admin-laboratory-ordinal-grading` at `56cf6be`, compared with current `integration/ovulite-complete` at `ba9126e`.
**Type:** audit only. No application code, branch, database record or model was changed, and nothing was committed or pushed.

## The short version

**The original application was broader than it was safe.**
- Any visitor could make themselves an administrator of any organization with one unauthenticated request.
- Two AI features shipped without the files they need.
- Two dashboards read a stale CSV instead of the database.

**The development work since then (30 commits) did the following:**
- closed the critical sign-up hole;
- scoped the decision-support agent to one organization;
- moved quality control onto each organization's own records;
- imported the real 931-transfer dataset;
- rebuilt the frontend into 62 routes. Three pages are honestly marked "planned"; the rest show live data.

**Tests:** the backend went from 2 failing tests to 0 (376 passed), and frontend lint from 34 problems to 0.

**What is still wrong:**
- Six HIGH findings remain open. Four of them let a stranger reach data or records of an organization they do not belong to, and none of the four needs an invitation:
  - anyone can create an organization, and its admin can list other organizations' members and plant admin invitations in them (S-01);
  - the Analytics API serves one programme's donor-level data to every tenant (S-02);
  - lab records can be attached to another organization's donors, sessions and transfers (S-03);
  - open sign-up gives instant read access to the real organization, including full CSV export that the UI hides (S-04).
- Logout and password reset do not end sessions (S-05).
- A deployment that omits `ENVIRONMENT` signs tokens with a key published in the repository (S-06).
- Reads by record id are properly isolated: 0 leaks in every by-id test.
- The backend enforces its declared role rules exactly: 1,008 of 1,008 calls.

| | Original `56cf6be` | Current `ba9126e` |
|---|---|---|
| Critical findings | 1 (sign-up → admin) | 0 |
| High findings (open) | 9 | 6 |
| Medium findings (open) | 6 | 5 |
| Backend tests | 282 passed, **2 failed**, 47 skipped | **376 passed, 0 failed**, 27 skipped |
| ML tests | 5 passed | 5 passed |
| TypeScript (`tsc -p tsconfig.app.json`) | 0 errors | 0 errors |
| Lint | **34 problems** | 0 |
| Production build | succeeds | succeeds |
| Routes without a token → 401 | 179 / 179 | 179 / 179 |
| Role checks matching the declared rules | 1,008 / 1,008 | 1,008 / 1,008 |
| Browser: pages with console errors | 1 (missing React key) | 0 of 290 page views |

## End to end

### 1. Original repository

- **Stack:** a FastAPI + SQLAlchemy + PostgreSQL backend (31 routers, 192 routes, 35 tables, every clinical table carrying `organization_id`), and a React 19 + Vite frontend with 25 pages under `/app`.
- **Tenancy:** a mixin with no automatic filter, so every query must scope itself.
- **Roles:** seven, enforced per route with `require_role`. Reads are open to every logged-in role.
- **Authentication:** argon2 hashing and 30-minute JWTs; the role is re-read from the database on every request.
- **Biggest flaw:** `/auth/register` took `role` and `organization_id` from the caller.
- **The 11 SDS modules:** six usable end to end, four partial, one broken prototype (decision support, whose page called an API that does not exist).

Details: [`ORIGINAL_IMPLEMENTATION_AUDIT.md`](ORIGINAL_IMPLEMENTATION_AUDIT.md).

### 2. Development changes

There were nine phases:
1. frontend restructure;
2. real dataset and importer;
3. transfer and result fixes;
4. open-questions UI;
5. integration merges;
6. post-merge fixes (Alembic on fresh PostgreSQL, ET numbers, QC from the database, lint);
7. security and tenancy (agent scoped, sign-up and bootstrap hardened, `.gitignore`);
8. UI tints;
9. a schema proposal, not implemented.

No migration was added and no model was retrained. 72 tests were added.

Details: [`DEVELOPMENT_CHANGE_HISTORY.md`](DEVELOPMENT_CHANGE_HISTORY.md). It separates verified changes from claims.

### 3. Current implementation

- **Data:** the development database holds the 931 imported transfers, all in organization 1. Every foreign key stays inside one organization. 136 transfers carry review flags.
- **PC1:** 263 / 919 = 28.6%. The screens show the same figure.
- **Predictions:** work only when a locally trained artifact is present. The one on this machine is at chance (ROC-AUC 0.489), and the app says so.
- **Grading:** has no trained artifact.
- **Research assistant:** has no documents loaded.

### 4. Security posture

[`SECURITY_FINDINGS.md`](SECURITY_FINDINGS.md) lists:
- 17 open findings: 6 HIGH, 5 MEDIUM, 5 LOW, 1 INFO;
- 5 findings fixed between the versions.

Each has a root cause, impact, evidence and a safe fix. It also audits every item in `docs/SECURITY_REVIEW.md`:
- 3 of that review's "already sound" statements need correcting: logout, logging, and `SECRET_KEY` outside production.
- The review missed 8 findings.

**Authentication** ([`AUTHENTICATION_WORKFLOW_AUDIT.md`](AUTHENTICATION_WORKFLOW_AUDIT.md)):
- **Works:** sign-up, login, JWT validation, role checks, deactivation and logout of the access token.
- **Missing:** forgot or reset password, password change, email verification, MFA, login throttling.
- **Broken:** session revocation.
- **After sign-up:** a new account can read 79 data endpoints of the real organization at once, with no approval.
- **Administrators:** the role model is the open question (see [`ROLE_PERMISSION_MATRIX.md`](ROLE_PERMISSION_MATRIX.md)).

### 5. Frontend behaviour

Every route rendered for every role in a real browser, with no console errors ([`FRONTEND_FUNCTIONAL_AUDIT.md`](FRONTEND_FUNCTIONAL_AUDIT.md)). Problems found:
- the UI hides analytics and export from roles the API still serves;
- a calving under 150 days breaks a transfer's page from then on;
- an embryo can be transferred twice;
- one future-dated transfer shifts the dashboard window off all real data;
- the prediction screen shows a fixed-width "confidence interval" and explanations naming features the case does not have;
- "Forgot password?" is a dead button.

### 6. Remaining improvements

[`OVULITE_IMPROVEMENT_ROADMAP.md`](OVULITE_IMPROVEMENT_ROADMAP.md):
- **Phase 1 needs no decisions:** tenancy and session fixes, error handling, throttling, regression tests.
- **Decisions needed:** sign-up policy, organization self-registration, aligning API permissions with the UI, the analytics source, the role model, failing closed.
- **Then:** the schema proposal; missing features; models.

## Reports

| File | Content |
|---|---|
| [`ORIGINAL_IMPLEMENTATION_AUDIT.md`](ORIGINAL_IMPLEMENTATION_AUDIT.md) | Architecture, stack, data model, auth, roles, organizations, dashboards, workflows, AI, the 11 modules, real vs placeholder |
| [`DEVELOPMENT_CHANGE_HISTORY.md`](DEVELOPMENT_CHANGE_HISTORY.md) | Phases, a per-component table (original → change → current, commits, files, tests, limits), test results |
| [`AUTHENTICATION_WORKFLOW_AUDIT.md`](AUTHENTICATION_WORKFLOW_AUDIT.md) | Frontend-to-database trace, status of 26 auth features, what a new user can access, administrator workflow, browser flows |
| [`SECURITY_FINDINGS.md`](SECURITY_FINDINGS.md) | Ranked findings, fixed findings, audit of `docs/SECURITY_REVIEW.md`, attack paths |
| [`FRONTEND_FUNCTIONAL_AUDIT.md`](FRONTEND_FUNCTIONAL_AUDIT.md) | Every screen in a browser, five roles, both versions; functional findings F-01 to F-11 |
| [`ROLE_PERMISSION_MATRIX.md`](ROLE_PERMISSION_MATRIX.md) | Backend matrix by router, synthetic create/edit/delete per role, frontend matrix, UI vs API gaps |
| [`OVULITE_IMPROVEMENT_ROADMAP.md`](OVULITE_IMPROVEMENT_ROADMAP.md) | Prioritised work with the approval each item needs |

## Evidence (`evidence/`)

| File | What it is |
|---|---|
| `auth_probes_current.json`, `auth_probes_original.json` | 71 auth and account probes per version (tokens redacted) |
| `rbac_sweep_current.json`, `rbac_sweep_original.json` | No-token, role-matrix, create/edit/delete, cross-organization and aggregate-leak sweeps |
| `role_matrix_current.csv` | Every route × role, allowed or denied, and the observed status |
| `agent_query_cross_org.json` | Agent `/query` from a self-registered organization: original 500 (dependency missing), current 410 |
| `db_audit_devdb.json` | Read-only checks of the real development database: counts, ownership, foreign keys, completeness, flags |
| `devdb_checksums_before.csv`, `devdb_checksums_after.csv` | Per-table row counts and MD5 checksums of `ovulite_dev` before and after the audit |
| `screens/` | 330 screenshots plus per-page JSON for the 5 roles (current), admin (original) and the auth flows |
| `tools/` | The harness: route inventory, auth probes, RBAC sweep, browser audit, contact sheets, route lists |

## How the audit protected the real data

- **Worktrees:** both versions ran from detached temporary worktrees (`../ovulite-audit-base`, `../ovulite-audit-int`). Neither branch was checked out or changed.
- **Scratch databases:** each backend used its own throwaway copy of the development database (`ovulite_audit`, `ovulite_audit_base`), created with `createdb -T ovulite_dev` and dropped at the end. `ovulite_dev` was only read, in a read-only session, and its per-table checksums are identical before and after (`evidence/devdb_checksums_*.csv`).
- **Synthetic test data:** every test account and record was synthetic and lived only in the scratch copies.
- **Model artifact:** the local model artifact was copied into the temporary worktree for testing. No model was trained.
- **No secrets in the evidence:** this folder holds no passwords, tokens, hashes, the database password or the session signing key. That was checked by searching the folder.
