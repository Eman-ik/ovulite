# Original implementation audit: `feat/admin-laboratory-ordinal-grading` at `56cf6be`

**Commit:** `56cf6be`, "Make dashboard colours and charts say only what the data supports" (2026-10-15). It is the default branch of `Eman-ik/ovulite`.

**How it was examined:**
- The code was read at that commit, from a detached worktree.
- The backend was run against a scratch copy of the development database (`ovulite_audit_base`, 931 imported transfers).
- Every one of its 192 routes was called as each of the seven roles, with no token, and from a second organization (`evidence/rbac_sweep_original.json`, `evidence/auth_probes_original.json`).
- Its test suite was run.
- The frontend was run against that backend in headless Chrome (section 13).

File references below are to `56cf6be`.

## 1. Architecture

```
React 19 SPA (Vite) ──HTTP/JSON, Bearer JWT──▶ FastAPI (uvicorn)
   frontend/src                                    backend/app
                                                     ├── api/        31 routers, 192 routes
                                                     ├── auth/       JWT, argon2, require_role()
                                                     ├── models/     35 SQLAlchemy tables
                                                     ├── services/   intake, audit, literature RAG, sync
                                                     └── middleware/ error handler, rate limiter
                                                          │
                                         SQLAlchemy 2.0 ──┼──▶ PostgreSQL (18 Alembic migrations)
                                                          │
                                       ml/ (imported in-process)  ◀── ml/artifacts/ (git-ignored)
                                         pregnancy_prediction, grading, analytics, qc
```

- **One API process.** It serves CRUD, dashboards, ML inference and analytics. The ML code is imported in-process from `ml/` (`backend/app/main.py:59-84` warms the analytics and QC caches at startup).
- **Deployment files:**
  - `docker-compose.yml`: development Postgres, backend, frontend.
  - `docker-compose.prod.yml`: nginx, `ENVIRONMENT=production`.
  - `docker-compose.literature.yml`: local LLM.
  - `deploy/`.
  - `Jenkinsfile`.
- **Schema ownership.** Alembic owns the schema. `create_all` runs only when no `alembic_version` table exists (`main.py:95-122`).

## 2. Frontend

- **Stack** (`frontend/package.json`):
  - React 19.2, React Router 6.22, Vite, TypeScript, Tailwind 3.4.
  - axios, recharts 3, framer-motion, lucide-react, `@react-oauth/google`, jwt-decode, canvas-confetti.
- **Structure:**
  - `src/pages/`: 25 page components, including `DashboardPage`, `HomepageDashboard`, `LaboratoryPage`, `OPUIVFPage`, `OocyteProcessingPage`, `GradingPage`, `PredictionPage`, `DecisionSupportPage`, `QCDashboardPage`, `AnalyticsPage`, `ResearchPage`, `LiteraturePage`, `ReportsExportPage`, `AdminPage`, `CaseRecordsPage`, `CaseDetailPage`, `DataEntryPage`, `IntakePage`, `SynchronizationPage`, `ProtocolSchedulesPage`, `PregnancyDiagnosisPage`, `ModelPerformancePage`, `LoginPage`, `SignupPage` and `OvuliteLandingPage`.
  - `src/components/`, `src/contexts/` (`AuthContext`, `ThemeContext`), `src/lib/api.ts`, `src/lib/roleRoutes.ts`.
- **Routing** (`src/App.tsx`):
  - Public: `/`, `/landing`, `/login`, `/signup`.
  - Everything else sits under `/app/*` behind `ProtectedRoute`. That is a sign-in check, plus an `allowedRoles` list on 18 routes (`App.tsx:50-186`).
- **No frontend tests.** There is no unit or component test runner.

## 3. Backend

- **Stack:** FastAPI (0.139 installed), SQLAlchemy 2.0, Alembic, psycopg2, python-jose (HS256), passlib + argon2, pydantic v2 with `EmailStr`, google-auth (`backend/requirements.txt`).
- **31 routers** (`main.py:166-201`):
  - auth, admin, organizations;
  - CRUD for donors, sires, recipients, embryos, opu-sessions, ivf-batches, transfers, technicians, laboratories, protocols and protocol-logs;
  - the `lab` and `vet` workflow routers;
  - cases and case-timeline, the intake and import routers;
  - predict, grade, qc, analytics, dashboard, research, literature, reports, audit, health;
  - `autonomous_agent`.
- **Middleware:**
  - request logging (JSON);
  - an in-process rate limiter, on `/predict`, `/grade`, `/analytics` and `/qc` only;
  - an error handler that returns `str(exc)`.
- **Tests:** 331 collected in `backend/tests` (unit, integration, acceptance, regression), plus 5 in `ml/tests`.
  - Result here: **282 passed, 2 failed, 47 skipped** (backend) and **5 passed** (ML).
  - The two failures are `test_acceptance_cases_1_to_4::test_import_api_returns_success` and `test_grading_api::test_grading_model_info`. Both were stale tests, later repaired on the fix branch.

## 4. Data model (35 tables, every clinical table has `organization_id`)

```
organizations ─┬─ users ── organization_memberships, organization_invitations
               ├─ donors ─┬─ opu_sessions ─┬─ ivm_batches ── ivf_batches ── embryos ─┬─ embryo_observations
               │          │                └──────────────── ivf_batches              ├─ embryo_images, embryo_identifiers
               ├─ sires ──┴──────────────────────────────────────────────────────────┘└─ embryo_ai_assessments
               ├─ recipients ─┬─ recipient_evaluations
               │              ├─ synchronization_enrollments ── protocol_logs ── protocol_steps ── protocols
               │              └─ et_transfers ─┬─ pregnancy_checks, calving_records, predictions
               │                               ├─ case_metadata, case_audit, transfer_provenance
               ├─ laboratories, technicians    └─ (embryo_id, protocol_id, technician_id, laboratory_id)
               ├─ intake_batches ── intake_revisions
               ├─ literature_documents ── literature_chunks
               └─ audit_events, anomalies                 revoked_tokens (no org)
```

- **Tenancy is a mixin with no automatic filter.** Every query must add `organization_id` itself (CLAUDE.md).
- **Per-organization uniqueness** comes from migrations `005` and `007`.
- **Not modelled:**
  - clients or farms as entities: only `customer_id` and `farm_location` strings;
  - several donors per OPU session;
  - undated calvings.

  `docs/SCHEMA_PROPOSAL.md` on the current branch covers these gaps.

## 5. Authentication (original)

| Part | Implementation | Status |
|---|---|---|
| Sign-up | `POST /auth/register` (`api/auth.py:233-283`). Unauthenticated; **`role` and `organization_id` taken from the body**; no password rule | **BROKEN, critical**: `{role:"admin", organization_id:1}` → 201 admin; a 1-character password was accepted (`auth_probes_original.json`) |
| Organization sign-up | `POST /auth/register-organization` creates an organization and its admin, and returns tokens | IMPLEMENTED (open to anyone) |
| Login | `POST /auth/login`, form-encoded, username or email | IMPLEMENTED |
| Hashing | argon2 via passlib (`auth/security.py:41`) | IMPLEMENTED |
| Tokens | HS256 JWT, 30-minute access token with `sub`, `role`, `org_id`, `jti`, `type`; 7-day refresh token | IMPLEMENTED |
| Per-request check | `get_current_user` re-reads the user and its role from the database, checks revocation, `active`, and that the token organization matches (`auth/dependencies.py:19-75`) | IMPLEMENTED |
| Logout | Revokes the access token's `jti` only | PARTIAL |
| Refresh | No revocation check, no rotation | PARTIAL |
| Google | Real flow only if `GOOGLE_CLIENT_ID` is set; `/auth/google/mock` is a password-less demo login outside production | IMPLEMENTED / risky |
| First admin | `admin` with the published development password, created on startup and by open `/auth/seed`, **also in production** | **BROKEN** |
| Forgot / reset password, email verification, self-service password change | — | MISSING |

## 6. Roles and permissions (original)

- **Roles** (DB CHECK `ck_users_role`):
  - `admin`, `organization_admin`, `embryologist`, `veterinarian`, `et team` (a legacy alias for veterinarian), `researcher`, `viewer`.
- **Write groups** (`auth/dependencies.py:119-141`):
  - `LAB_WRITE_ROLES` (admin, org admin, embryologist);
  - `ET_WRITE_ROLES` (admin, org admin, et team, veterinarian);
  - `PREDICTION_RUN_ROLES` (ET roles + embryologist).
- **Read access is open to every logged-in role** on 85 routes, viewer included.
- **Admin-only:**
  - `/api/autonomous-agent/*` (10 routes);
  - `/admin/*` and `/audit/*` (admin and organization_admin).
- **Backend matches its own rules.** 1,008 role × route calls returned exactly what the `require_role` sets say (`rbac_sweep_original.json`, 0 mismatches).
- **The frontend is a second, different rule set** (`lib/roleRoutes.ts` plus the `allowedRoles` lists). It hides pages the API still serves.

## 7. Organization management (original)

- **Bootstrap:** startup creates a default organization (`ovulite-default`).
- **Self-service:** `register-organization` creates more organizations.
- **Members and invitations:** `/organizations/{id}/members` and `/invitations` exist, but **no endpoint accepts an invitation**.
- **Cross-organization bypass:** `role == "admin"` bypasses the organization check in those three endpoints. This is still open (S-01).
- **User management:** `/admin/users` (create, update, deactivate, reset password) is organization-scoped, with last-admin and self-demotion guards (`api/admin.py`).
- **Organization switching:** none. Each user belongs to one organization.

## 8. Dashboards (original)

| Surface | Backend | Data source | Verified |
|---|---|---|---|
| Homepage dashboard (`/app`) | `/dashboard/*`, 11 routes: KPIs, funnel, trends, charts gallery, operations, pipeline, alerts, performance, data-quality, AI summary | Live database, organization-scoped | Live: per-organization bodies differ |
| Analytics page | `/analytics/*`, 10 routes | **Static artifacts from `docs/dataset/ovulite_cleaned_et_data.csv`** (482 transfers) | Same body for every organization (S-02) |
| QC page | `/qc/*`, 5 routes | **Static CSV pipeline** | Same body for every organization (fixed later) |
| Research | `/research/*`, 4 routes | Live database | Live |

## 9. Laboratory and embryo workflow (original)

- **CRUD** for OPU sessions, IVF batches and embryos, plus the lab workflow router `/lab/*` (11 routes):
  - board, inventory, embryo timeline, OPU processing, donor summary;
  - IVM batches, oocyte grades, embryo status, observations.
- **Consistency checks:** count checks exist (for example, viable ≤ recovered).
- **No stage order** is enforced: IVM can be skipped. In the imported data, IVM is never recorded.
- **Grading:**
  - `/grade/*`: image upload, grade with heatmap, similar cases, assessments per embryo.
  - The tabular grader artifact is not in git (`ml/artifacts/` is ignored), so a fresh checkout reports "unavailable" (`/grade/model-info`, `trained: false`).

## 10. Veterinary and transfer workflow (original)

- **Records:** recipients, transfers, synchronization protocols, steps, enrollments and treatment logs, recipient (CL) evaluations, pregnancy checks, calving, outcome chain, retention (`/vet/*`, 21 routes).
- **Missing checks:**
  - **Embryo eligibility is not checked on transfer:** an embryo already transferred can be transferred again.
  - **A future ET date is accepted.**

  Both were verified live on the current version, and the code is unchanged.

## 11. AI integration (original)

- **Pregnancy prediction** (`/predict/*`, `ml/predict.py`, `ml/pregnancy_prediction/`):
  - **Artifacts:** loaded from git-ignored `ml/artifacts/v*/`. The committed `outputs/pregnancy_prediction/trained_models/*.joblib` are **not** what serving loads. A fresh checkout therefore returns 503 ("No complete model artifact set found").
  - **The local model** (`v20261018_023917`, LogisticRegression on 311 training rows) has holdout ROC-AUC 0.489. The API itself says it is not distinguishable from chance.
  - **The "confidence interval"** is the probability plus fixed Gaussian noise (σ = 0.05). It is the same width for every case, not model uncertainty (`ml/train_pipeline.py:297-312`).
  - **The explanation can name features the case does not have**, because one-hot contributions are measured against the average (`ml/predict.py:215-232`).
- **Embryo grading:** a tabular "morphometric" grader, not an image CNN in serving. Its artifact is absent here.
- **Literature RAG:**
  - `/literature/*`, with a hash-embedding retriever and an optional local Ollama model (`/literature/status`: `enabled: false`).
  - The development database has **0 documents**, so answers say `corpus_size: 0`.
- **Autonomous agent:**
  - `/api/autonomous-agent/*`: a free-form SQL runner across all organizations, plus a watchdog.
  - In the original, `/upcoming-et-records` and `/diagnostics/low-confidence` returned **500**, and `/query` returned 500 because `langchain` is not installed (`rbac_sweep_original.json`, `agent_query_cross_org.json`).

## 12. The 11 official modules (SDS numbering, as used in `MODULE_STATUS.md`)

| # | Module | Original status | Evidence |
|---|---|---|---|
| 1 | Authentication, users, RBAC | **Implemented with a critical hole** | Live: sign-up → admin (S-00) |
| 2 | Case / animal data | Implemented; no animal registry screen | Routes `cases`, `donors`, `sires`, `recipients`; pages `CaseRecordsPage` and `CaseDetailPage`; no animal page |
| 3 | Laboratory workflow | Implemented; stage order not enforced | `/lab/*`, `/opu-sessions`, `/ivf-batches`, `/embryos` |
| 4 | Veterinary / ET workflow | Implemented; no embryo eligibility check | `/vet/*`, `/transfers`; live reuse test |
| 5 | Pregnancy prediction AI | Partial: works end to end, but at chance, with an artificial interval; no model in a fresh checkout | `/predict/performance` |
| 6 | Embryo grading AI | Partial: artifact absent; no viability score | `/grade/model-info` |
| 7 | Dashboard & analytics | Dashboard live; analytics static and cross-tenant | `org_lists` sweep |
| 8 | Quality control | Partial: static CSV, cross-tenant, alerts have no lifecycle | `org_lists` sweep |
| 9 | Research / literature | Implemented; corpus empty in this database | `/literature/documents` total 0 |
| 10 | Reports, audit, export | CSV export and audit trail; no audit screen in the original UI | `/reports/*`, `/audit/*` |
| 11 | Autonomous agent / decision support | **Prototype, broken.** Endpoints 500; the Decision Support page calls `/predictions/{id}/decision-support`, which does not exist (the API prefix is `/predict`) | `pages/DecisionSupportPage.tsx:54,72`; routes inventory |

## 13. Implemented vs placeholder (original)

- **Real, working end to end:**
  - authentication;
  - CRUD for every clinical entity;
  - the lab and vet workflow routers;
  - live dashboard and research endpoints;
  - CSV export;
  - the audit trail;
  - the data intake pipeline (preview, mapping, provenance, commit).
- **Present but not usable as shipped:**
  - prediction and grading (no artifacts in git);
  - the literature assistant (no corpus);
  - the agent (500s);
  - the Decision Support page (calls endpoints that do not exist).
- **Present but misleading:**
  - analytics and QC read a stale CSV rather than the organization's records;
  - the prediction "confidence interval".

Original frontend, in the browser: see `FRONTEND_FUNCTIONAL_AUDIT.md` § "Original frontend".
