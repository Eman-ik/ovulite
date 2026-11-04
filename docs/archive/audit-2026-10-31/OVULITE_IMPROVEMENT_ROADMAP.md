# OVULITE improvement roadmap

**What this is:** the order in which to fix what the audit found. It is **a proposal only: nothing below has been implemented.**

**Reference codes:**
- `S-xx`: `SECURITY_FINDINGS.md`.
- `F-xx`: `FRONTEND_FUNCTIONAL_AUDIT.md`.
- `P-x`: `docs/SECURITY_REVIEW.md`.

**Approval levels:**

| Label | Meaning |
|---|---|
| **None** | Enforces a rule the system already claims, with no behaviour change anyone relies on. |
| **Product** | Changes what users can do. Needs the owner's decision. |
| **Schema** | Needs a migration. Needs approval, as with `docs/SCHEMA_PROPOSAL.md`. |
| **Vet team** | Needs domain answers. |

## Phase 1: close tenancy and session holes (approval: none)

Each item ships with a regression test that fails on today's code, like `tests/regression/test_agent_organization_isolation.py`.

| # | Work | Fixes | Size |
|---|---|---|---|
| 1.1 | Organizations router: scope to `current_user.organization_id` and drop the `role != "admin"` bypass; stop returning invitation tokens in listings | S-01 | S |
| 1.2 | Ownership check for every foreign key on create and update in OPU sessions, IVF batches, embryos, protocol logs and any other model-dump handler. Reuse `transfers._validate_links()` | S-03 | M |
| 1.3 | Revoke the refresh token's `jti` on logout, check revocation in `/auth/refresh`, and rotate the refresh token on each use | S-05 (partly) | S |
| 1.4 | Return a generic message plus `request_id` from the error handler; set `hide_parameters=True` on the engine; length rules on `UserCreate.username` | S-07, S-12 | S |
| 1.5 | Throttle `/auth/*` per IP and per username with backoff; trust `X-Forwarded-For` only from a configured proxy; verify a dummy hash for unknown users | S-08, P4 | M |
| 1.6 | Make the cross-organization sweep (`evidence/tools/qa_rbac.py`) a pytest suite so S-01, S-02 and S-03 stay closed | all tenancy | M |

## Phase 2: data correctness that misleads users (approval: none, or vet team where marked)

| # | Work | Fixes | Size |
|---|---|---|---|
| 2.1 | Validate calving gestation on input, and make `outcome-chain` tolerate stored rows (one bad row must not break a transfer page) | F-01 | S |
| 2.2 | Refuse a transfer of an embryo already transferred or discarded; bound `et_date` (not in the future, not before 2000) | F-02 | S |
| 2.3 | Anchor the dashboard's default window to today, or ignore future-dated rows | F-03 | S |
| 2.4 | Prediction output: remove the noise-based "confidence interval", or replace it with a real one (calibration or bootstrap of the model, not of the output); explain only features present in the case | F-04 | M |
| 2.5 | Fix the wording: the access-denied panel (`states.tsx:104`); the 503 message on the prediction page; remove the "Forgot password?" button and the terms link, or build them | F-06, F-07, F-08 | S |
| 2.6 | Remaining Tailwind tokens that cannot take an opacity modifier (`bg-destructive/10` on 8 error banners, `bg-secondary/70`, `bg-muted/50`): same channel-token fix as `--primary-rgb`, then a contrast re-check | from the 2026-10-31 phase | S |

## Phase 3: decisions the owner must make (approval: product)

| # | Decision | Options | Fixes |
|---|---|---|---|
| 3.1 | **Self sign-up** | (a) pending until an admin approves; (b) off in production unless `ALLOW_SELF_SIGNUP=true`; (c) a new empty organization per sign-up | S-04, P2 |
| 3.2 | **Self-service organization registration** | Keep, with throttling; invite-only; or admin-created | S-01 |
| 3.3 | **API to match the UI's permissions** | `require_role` on `/reports/export/*` (not viewer), `/analytics/*` and `/research/*` (A, OA, R) | S-04, matrix |
| 3.4 | **Analytics source** | Compute `/analytics/*` per organization from the database (as QC was in `5e2e775`) and retire the CSV artifacts | S-02, F-05 |
| 3.5 | **Role model** | Does `admin` differ from `organization_admin`? Who may grant `admin`? Three roles (deep-dive specification) or seven (repository)? | S-09 |
| 3.6 | **Fail closed** | Refuse to start without `ENVIRONMENT` (and without `SECRET_KEY` outside tests); demo Google login opt-in | S-06, S-11, P1, P3 |

## Phase 4: schema (approval: schema, vet team)

| # | Work | Source |
|---|---|---|
| 4.1 | The four changes in `docs/SCHEMA_PROPOSAL.md`: donors per pooled OPU session (136 sessions and 136 IVF batches held back), undated calvings and losses (12 of 13 losses and 10 of 10 calvings), CL to 0.01 mm (10 values), clients table (28 clients on 592 transfers) | Proposal; three vet-team questions |
| 4.2 | Unique `lower(email)` on `users` | S-12 |
| 4.3 | `users.token_version` or `password_changed_at`, so a password reset or role change ends sessions | S-05 |
| 4.4 | Audit `organizations`, `organization_memberships` and `organization_invitations`; record `auth.register` and `auth.refresh` | S-14 |

## Phase 5: features that are missing or placeholders (approval: product)

| # | Feature | Today |
|---|---|---|
| 5.1 | Forgot and reset password, change own password, email verification | Missing. Needs an email provider |
| 5.2 | Invitation acceptance | Invitations can be created; nothing redeems them |
| 5.3 | HttpOnly refresh cookie, in-memory access token, CSP, then CSRF protection | Tokens in `localStorage` (S-10, P5) |
| 5.4 | Decision Support screen on the now organization-scoped agent API | Placeholder page; the API exists |
| 5.5 | QC alert lifecycle (acknowledge, assign, resolve) | Alerts are computed, not tracked |
| 5.6 | Literature corpus loaded into the database | 0 documents in the dev database |
| 5.7 | Client orders, artificial insemination | Placeholder pages |
| 5.8 | Embryo–recipient matching (SDS SD-5) | Not implemented anywhere |

## Phase 6: models (no retraining until approved)

| # | Work | Today |
|---|---|---|
| 6.1 | Decide how the serving artifact is distributed. Serving loads git-ignored `ml/artifacts/v*/`; the committed `outputs/pregnancy_prediction/trained_models/*.joblib` are never loaded | A fresh checkout → 503 |
| 6.2 | Retrain on the 931 imported transfers (the current model saw 311 training rows from an older CSV), and keep the shuffled-label null test | Holdout ROC-AUC 0.489, at chance |
| 6.3 | Embryo grading artifact | `trained: false` |

## Engineering hygiene (approval: none)

- **Frontend tests.** None exist. Start with a route smoke test: every route renders, no console errors, no unexpected 4xx/5xx. `evidence/tools/fe_audit.mjs` is a working prototype.
- **CI never runs on `Eman-ik/ovulite`.** Workflows trigger only on `main`/`develop`, which do not exist there. Point CI at the real default branch.
- **Performance.** The dashboard issues 68 requests on load, and the registry and transfer pages pull every transfer into the browser. Move aggregation to the server.
- **Integration status.** `integration/ovulite-complete` is local and unpushed. The user has read-only access to the shared repository, so it reaches `Eman-ik/ovulite` only through the owner or a pull request.

## Suggested order

**Phase 1 → 2.1–2.3 → 3 (decisions) → 4 → 2.4 / 6 → 5.**

Phase 1 needs no decisions and closes every confirmed cross-tenant path except S-02, which waits on decision 3.4.
