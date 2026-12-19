# Ovulite: architecture

| | |
|---|---|
| **Status** | Current. How Ovulite is built: the target architecture, and for each part what the code does today. |
| **Version** | 1.50, 19 December 2026 (DEC-193). 1.49, 25 November 2026 |
| **Based on** | The system design chapter of the 60% report (Chapter 3, §3.1 to §3.6) as the starting point, which the owner chose; everything decided since in [idea.md](idea.md), [SRS.md](SRS.md), [DECISIONS.md](DECISIONS.md) and [PLAN.md](PLAN.md), which the report does not have (§12); the code on `integration/ovulite-complete`; [STATUS.md](STATUS.md) for what is built. The report itself is in `archive/` and not in git (DEC-75). |
| **Not covered** | The frontend. It is being redesigned per role: [FRONTEND_SPEC.md](FRONTEND_SPEC.md). |
| **Changes** | Updated at PLAN step 3.2, when the schema changes, and whenever a part of the system changes. Follow [Changing the documentation](README.md#changing-the-documentation). |

**How to read it.** Sections 1 to 11 start from what the 60% report describes; where the code differs, a table says
what is built today and which PLAN step closes the gap. The report was written ahead of the code in several places;
where it claims something the code does not do, this document says so rather than repeat it. The report also predates
many decisions: clients and orders, insemination, the frozen embryo bank, outsiders, review flags, model monitoring and
more. **Section 12 is the full target**, from the current documents, and is what the system is built towards.

---

## Contents

1. [The system in one picture](#1-the-system-in-one-picture)
2. [Layers](#2-layers)
3. [Architectural choices](#3-architectural-choices)
4. [Modules and how they connect](#4-modules-and-how-they-connect)
5. [Data flow](#5-data-flow)
6. [Data model](#6-data-model)
7. [Data handling rules](#7-data-handling-rules)
8. [Security](#8-security)
9. [Machine learning](#9-machine-learning)
10. [Deployment](#10-deployment)
11. [Where the code falls short of this architecture](#11-where-the-code-falls-short-of-this-architecture)
12. [The target architecture: beyond the 60% report](#12-the-target-architecture-beyond-the-60-report)

---

## 1. The system in one picture

Ovulite is a three-tier client and server application with a machine-learning layer inside the backend (report §3.1).

```mermaid
flowchart LR
    U["People<br/>admin, embryologist, veterinarian,<br/>researcher, viewer, public"] --> P["Presentation tier<br/>React single-page app"]
    P -- "HTTPS, JSON (REST)" --> A["Application tier<br/>FastAPI: authentication, roles,<br/>validation, the eleven modules"]
    A --> D[("Data tier<br/>PostgreSQL")]
    A --> M["Machine-learning layer<br/>pregnancy estimate, embryo grading,<br/>lab quality control, analytics"]
    M --> F[("Model files<br/>ml/artifacts")]
    A --> I[("Uploaded embryo images")]
    A -. "optional" .-> L["Local language model<br/>for the literature assistant"]
    T["Caddy<br/>TLS in production"] --> P
    T --> A
```

## 2. Layers

The report's five layers (Table 3.1), with what exists today.

| Layer | The report | Built today | Gap |
|---|---|---|---|
| **1 Presentation** | React 19, TypeScript, Vite, Tailwind | Same. See [FRONTEND_SPEC.md](FRONTEND_SPEC.md) | Redesign per role (PLAN Phase 4) |
| **2 Application** | FastAPI, Pydantic v2, Uvicorn, JWT, role-based access | FastAPI with 139 paths and 183 operations in 31 groups; Pydantic v2; signed tokens (HS256, PyJWT since 12 November, DEC-89): 30-minute access, 7-day refresh, both revocable | The report gives an 8-hour session; the code uses short access tokens with refresh |
| **3 Machine learning** | PyTorch, torchvision, TabPFN, XGBoost, scikit-learn, SHAP | scikit-learn and XGBoost trained; TabPFN not installed, so a calibrated logistic regression stands in; no grading model installed (DEC-78); quality control with Isolation Forest, EWMA and CUSUM | §9 |
| **4 Data** | PostgreSQL 15, SQLAlchemy 2.0 (async), Alembic | PostgreSQL 17 (in development and in the Docker demo); SQLAlchemy 2.0 with synchronous sessions; 48 Alembic migrations; 58 tables (with `animal_status_changes`, migration 038, `client_reports`, 040, and `configuration_snapshots`, 041; 042 lets a confirmed repeat of a file be its own import batch; 043 links each grading result to its stored image; 044 adds `submission_keys`; 045 adds `previous_tags` and `controlled_list_items`; 046 adds `reported_figures` and the farms register's `farm_id`; 047 adds `insemination_calvings`) | Not async. 58 tables, not the report's 20 (§6) |
| **5 Infrastructure** | Docker Compose, volumes, internal network | Three compose files and Caddy for TLS | Production runs the development servers and has no backups ([DEPLOYMENT.md](DEPLOYMENT.md)) |

## 3. Architectural choices

The report's reasons (§3.1.1) hold, and the code follows them.

| Choice | Why (report) | In the code |
|---|---|---|
| **One modular backend, not microservices** | Less to deploy, while each module stays separate | `backend/app/api/` holds one router per area; `backend/app/services/` holds shared logic (tenancy, audit, import, analytics, quality control, the transfer rules) |
| **Machine learning inside the backend** | Models load from local files; no separate service to run | `ml/` is imported by the backend. Models load on first use from `ml/artifacts/` |
| **REST, not GraphQL** | Structured, module-specific operations; automatic OpenAPI | FastAPI publishes the API description at `/openapi.json` and a browsable page at `/docs` |
| **PostgreSQL, not a document store** | Records depend on each other (donor, embryo, recipient, transfer) | Foreign keys throughout. JSON columns hold what varies: `case_metadata.data` (values with no column, and review flags), prediction explanations, audit details |

## 4. Modules and how they connect

The report's flow (§3.2): a record moves from the animal, through the laboratory and the transfer, to the pregnancy
result, and on to analytics, quality control and reports. Ovulite has eleven modules ([SRS.md](SRS.md) §2.2, DEC-11).

| Module | API groups | Main tables | Built (STATUS) |
|---|---|---|---|
| 1 Accounts and access | `/auth`, `/admin`, `/organizations` | `users`, `organization_memberships`, `organization_invitations`, `revoked_tokens` | Mostly |
| 2 Animals, cases and clients | `/donors`, `/recipients`, `/sires`, `/cases`, `/case-timeline`, `/laboratories`, `/technicians`, `/protocols`, `/lists`, `/import`, `/intake`, `/reported-figures` | `donors`, `recipients`, `sires`, `previous_tags`, `controlled_list_items`, `reported_figures`, `laboratories`, `technicians`, `protocols`, `intake_batches`, `intake_revisions`, `case_metadata`, `transfer_provenance` | Partly. No tables for clients or orders yet |
| 3 Laboratory and embryo bank | `/opu-sessions`, `/ivf-batches`, `/embryos`, `/lab` | `opu_sessions`, `opu_session_donors`, `ivm_batches`, `ivf_batches`, `embryos`, `embryo_observations`, `embryo_identifiers`, `embryo_images` | Partly. The frozen bank keeps only cane and freezing date |
| 4 Transfer and insemination | `/transfers`, `/vet`, `/protocol-logs` | `et_transfers`, `pregnancy_checks`, `recipient_evaluations`, `synchronization_enrollments`, `planned_transfers`, `protocol_steps`, `protocol_logs`, `calving_records`; `insemination_cycles` and its checks since 024 | Partly |
| 5 Pregnancy estimate | `/predict` | `predictions` | Partly. The model is at chance (§9) |
| 6 Embryo grading | `/grade` | `embryo_ai_assessments`, `embryo_images` | Partly. Option A installed: poor or usable, not three grades |
| 7 Dashboard, analytics, public results | `/dashboard` (each role's home: `/dashboard/home`), `/analytics`, `/research`, `/public`, `/viewer` | Reads the others | Partly |
| 8 Lab quality control | `/qc` | `anomalies` | Partly |
| 9 Literature assistant | `/literature` | `literature_documents`, `literature_chunks` | Built but FR9.15 (sources that disagree, not checked) and FR9.16 (retracted papers) |
| 10 Reports, audit, export | `/reports`, `/audit` | `audit_events`, `case_audit` | Partly. The datasets as CSV; the client report as PDF or CSV (FR10.14, `app/services/client_report.py`, ReportLab) |
| 11 Embryo–recipient matching | `/matching` | `match_recommendations` | Built (DEC-152); ranking is offered only when the serving model clearly beats chance (FR11.12) |
| Service | `/health`, `/metrics` | — | Built |

The modules share one database and one set of rules for sign-in, roles and the organization (§8). One module reads
another's records directly through the database, not through the API.

## 5. Data flow

### 5.1 Who sends what (report §3.6.1, context diagram)

The report had five outside parties. The SRS has six roles; the owner described each on 9 November 2026 (DEC-82,
[FRONTEND_SPEC.md](FRONTEND_SPEC.md) §2).

| Party | Sends to Ovulite | Gets from Ovulite |
|---|---|---|
| **Administrator** | Accounts, approvals, imports, reference data, quality-control runs | Everything any role sees, import reports, alerts, audit history, exports |
| **Embryologist** | OPU, maturation, fertilization, culture and freezing records; embryo images; requests for a pregnancy estimate | Lab records and their status, embryo grades, pregnancy estimates, quality-control summaries |
| **Veterinarian** | Synchronization, recipient assessments, transfers, pregnancy checks, losses, calvings | Transfer and pregnancy records and reports, pregnancy estimates, worklists |
| **Researcher** | Questions and filters | Totals, comparisons and charts counted on the server (`app/services/analysis_groups.py`, `app/services/analytics_explore.py`), with names on screen (DEC-193), the model's test, files with codes instead of names, literature passages; no record (DEC-146) |
| **Viewer** (outside, approved) | Filters | Limited totals only (FR7.31, `/viewer/results`, since 17 November). Since PLAN 2.1 every staff endpoint and screen refuses them (SEC-17) |
| **Public** (no account) | Page visits | The public results page (FR7.30, `/results`, since 17 November) |

Since 18 November (DEC-107 step 12) each staff role opens on its own home, computed on the server (`app/services/role_home.py`), with its own menu (`ROLE_MENUS` in `frontend/src/app/navigation.ts`, from [FRONTEND_SPEC.md](FRONTEND_SPEC.md) §3). Since 20 November (the Must gaps step 19, USE-12) the frontend runs on a data router (`createBrowserRouter`), so one guard can ask before a form with unsaved changes is left; each data-entry form keeps a draft in the browser until it is saved (`lib/unsavedWork.tsx`).

### 5.2 Processes (report §3.6.2)

| # | Process | The report | Built today |
|---|---|---|---|
| P1 | Accounts and access | Checks credentials and the token on every request; roles per endpoint | Built. Sessions, rotation and revocation added (§8) |
| P2 | Animals and cases | Donor, sire and recipient records, case history | Built |
| P3 | Data entry and import | Manual entry and CSV import, validated, in one transaction | Built: the dataset importer and the intake screens |
| P4 | Laboratory workflow | OPU, maturation, fertilization; checks counts and order; creates embryos with their lineage | Partly |
| P5 | Transfer workflow | Assessments, transfers, checks; refuses invalid or duplicate transfers | Partly. Since PLAN 2.2 a transfer refuses a used embryo, an unavailable recipient (FR4.15, `app/services/recipient_availability.py`) and impossible dates (`app/services/record_dates.py`), and marks its embryo Transferred (FR4.6). Not built: Reserved and Discarded embryos and the thaw rule (FR4.2), and insemination (FR4.30 to FR4.36) |
| P6 | Pregnancy estimate | Feature vector, out-of-range check, model, explanation, the model's verdict (`model_verdict.py`), stored | Partly. No interval, as none can be computed for one case (FR5.8); linked to its transfer since PLAN 2.4; every estimate says the model is experimental (DEC-107 step 15) |
| P7 | Embryo grading | Image, model, answer (poor or usable) and heatmap, linked to the embryo | Built (DEC-112, DEC-145) |
| P8 | Matching | Lists the recipients eligible for an embryo, and ranks them when the model clearly beats chance | Built (DEC-152). The general agent was removed (DEC-07) |
| P9 | Literature | Passages with their sources | Built; the collection is not loaded |
| P10 | Analytics | Rates by protocol, donor, technician and date, with intervals | Built, computed from the database |
| P11 | Lab quality control | Robust z-score, EWMA and CUSUM, Isolation Forest; alerts and runs | Built, computed from the database |
| P12 | Reports, export and audit | Reports, export, audit history for the administrator | Partly |

### 5.3 Data stores (report Table 3.24)

| # | The report | Tables today |
|---|---|---|
| D1 | Users and roles | `users` (the role is a column), `organization_memberships`, `organization_invitations`, `revoked_tokens` |
| D2 | Animals | `donors`, `recipients`, `sires`. There is no shared `animals` table |
| D3 | Lab records | `opu_sessions`, `ivm_batches`, `ivf_batches`, `embryos`, `embryo_observations`, `embryo_identifiers` |
| D4 | Reference data | `technicians`, `protocols`, `protocol_steps`, `laboratories` |
| D5 | Transfers and outcomes | `et_transfers`, `pregnancy_checks`, `recipient_evaluations`, `synchronization_enrollments`, `protocol_logs`, `calving_records`, `case_metadata` |
| D6 | Predictions | `predictions` |
| D7 | Grading results | `embryo_ai_assessments` |
| D8 | Matching recommendations | `match_recommendations` |
| D9 | Quality-control alerts | `anomalies` |
| D10 | Reports | None: exports are made on request, not stored |
| D11 | Audit log | `audit_events`, `case_audit` |
| D12 | Research index | `literature_documents`, `literature_chunks` (in the database, not outside it) |
| D13 | Files | `uploads/embryo_images/`; `embryo_images` holds the paths |
| — | Not in the report | `organizations`; `intake_batches`, `intake_revisions`, `transfer_provenance` (where each imported record came from) |

## 6. Data model

The report shows 20 tables (§3.4). The code has **66**, created by 59 migrations; Alembic's head is
`059_grade_1_to_3`. Every table except `account_links`, `revoked_tokens`, `configuration_snapshots`, `submission_keys`,
`public_page_visits` and `model_versions` carries
`organization_id` (§8). The diagram was drawn at 037: `animal_status_changes` (038), `client_reports` (040),
`configuration_snapshots` (041), `submission_keys` (044), `previous_tags` and `controlled_list_items` (045) `reported_figures` (046), `insemination_calvings` (047), `bank_stock_counts` (050), `public_page_visits` (052), `qc_runs` (053), `model_versions` and `retrain_requests` (054), `public_inquiries` (055), `match_recommendations` (056), `account_links` (057) came later.

The diagram is generated from the code's table definitions. Links to `organizations` are left out, because every table
has one.

```mermaid
erDiagram
    donors ||--o{ embryos : ""
    donors ||--o{ opu_sessions : ""
    donors ||--o{ opu_session_donors : ""
    clients ||--o{ et_transfers : ""
    clients ||--o{ laboratories : ""
    clients ||--o{ insemination_cycles : ""
    insemination_cycles ||--o{ insemination_treatments : ""
    insemination_cycles ||--o{ insemination_checks : ""
    clients ||--o{ client_orders : ""
    client_orders ||--o{ client_order_lines : ""
    client_order_lines ||--o{ et_transfers : ""
    et_transfers ||--o{ record_corrections : ""
    storage_locations ||--o| embryos : ""
    embryos ||--o{ embryo_moves : ""
    embryos ||--o| embryo_thaws : ""
    users ||--o{ consultation_requests : ""
    opu_sessions ||--|{ opu_session_donors : ""
    embryos ||--o{ embryo_ai_assessments : ""
    embryos ||--o{ embryo_identifiers : ""
    embryos ||--o{ embryo_images : ""
    embryos ||--o{ embryo_observations : ""
    embryos ||--o{ et_transfers : ""
    et_transfers ||--o{ calving_records : ""
    et_transfers ||--o{ case_metadata : ""
    et_transfers ||--o{ predictions : ""
    et_transfers ||--o{ pregnancy_checks : ""
    et_transfers ||--o{ protocol_logs : ""
    et_transfers ||--o{ recipient_evaluations : ""
    et_transfers ||--o{ synchronization_enrollments : ""
    et_transfers ||--o{ transfer_provenance : ""
    intake_batches ||--o{ intake_revisions : ""
    intake_batches ||--o{ transfer_provenance : ""
    ivf_batches ||--o{ embryos : ""
    ivm_batches ||--o{ ivf_batches : ""
    laboratories ||--o{ et_transfers : ""
    laboratories ||--o{ opu_sessions : ""
    laboratories ||--o{ recipients : ""
    literature_documents ||--o{ literature_chunks : ""
    opu_sessions ||--o{ embryos : ""
    opu_sessions ||--o{ ivf_batches : ""
    opu_sessions ||--o{ ivm_batches : ""
    protocol_steps ||--o{ protocol_logs : ""
    protocols ||--o{ et_transfers : ""
    protocols ||--o{ protocol_logs : ""
    protocols ||--o{ protocol_steps : ""
    protocols ||--o{ synchronization_enrollments : ""
    recipients ||--o{ et_transfers : ""
    recipients ||--o{ recipient_evaluations : ""
    recipients ||--o{ synchronization_enrollments : ""
    recipients ||--o{ planned_transfers : ""
    embryos ||--o{ planned_transfers : ""
    synchronization_enrollments ||--o{ planned_transfers : ""
    et_transfers ||--o| planned_transfers : ""
    sires ||--o{ embryos : ""
    sires ||--o{ ivf_batches : ""
    synchronization_enrollments ||--o{ protocol_logs : ""
    technicians ||--o{ embryo_observations : ""
    technicians ||--o{ et_transfers : ""
    technicians ||--o{ ivf_batches : ""
    technicians ||--o{ ivm_batches : ""
    technicians ||--o{ opu_sessions : ""
    technicians ||--o{ pregnancy_checks : ""
    technicians ||--o{ recipient_evaluations : ""
    technicians ||--o{ synchronization_enrollments : ""
    users ||--o{ audit_events : ""
    users ||--o{ embryo_ai_assessments : ""
    users ||--o{ organization_invitations : ""
    users ||--o{ organization_memberships : ""
    users ||--o{ anomalies : ""
    et_transfers ||--o{ review_flags : ""
    anomalies { }
    case_audit { }
    revoked_tokens { }
```

### 6.1 The lineage of an embryo

`donors` → `opu_sessions` → `ivm_batches` → `ivf_batches` → `embryos` → `et_transfers` → `pregnancy_checks`, with
`sires` on the fertilization batch and the embryo, and `recipients` on the transfer. An embryo may be graded many times
(`embryo_ai_assessments`), and every grade is kept. A transfer may have many predictions.

### 6.2 What the schema cannot hold yet

Every kind of record the workbook holds now has a table, apart from client reports. Orders have two since migration
025 (`client_orders`, `client_order_lines`, linked from the transfers they serve; since 034 versioned, with what counts as a delivered pregnancy, and served by `/orders`, whose progress `app/services/order_progress.py` computes from the linked records); insemination cycles three since
migration 024
(`insemination_cycles`, `insemination_treatments`, `insemination_checks`), and clients one since migration 023
(`clients`, linked from transfers and from the farms they own). Pooled OPU sessions (several
donors, `opu_session_donors`) have one since migration 021, and losses and calvings without a date (`date_basis`,
`recorded_as` on `calving_records`) since 022. The import holds them back ([STATUS.md](STATUS.md) §5). The tables come in
PLAN step 3.2, which updates this section ([SCHEMA_PROPOSAL.md](SCHEMA_PROPOSAL.md), approved on 14 November, DEC-94). Its first
change is built: a CL size is stored to 0.01 mm (migration 020), where it used to be rounded to 0.1 mm.

## 7. Data handling rules

The report's rules (§3.4.6), and where each stands.

| Rule | The report | Today |
|---|---|---|
| Missing values | `.` becomes NULL; NULL is the only missing marker | Done by the importer, which reads the workbook-built datasets |
| Dates | Stored as ISO dates | Done |
| Pregnancy words | P, O and R expanded; Pregnant = 1, Open = 0, Recheck excluded from training | Done. "Open" means not pregnant everywhere; the datasets write a missing result as "No result" (DEC-80) |
| One import, one transaction | A failed import leaves nothing behind | Done. The importer rolls back unless `--commit` is given, and a second run inserts nothing |
| Lab counts | Usable ≤ collected; matured ≤ in maturation; fertilized ≤ in fertilization; no skipped stage | See STATUS Module 3 |
| No duplicate transfers | A unique key on embryo, recipient and date | Not enforced: an embryo can be transferred twice (FR4.2, PLAN 2.2) |
| No hard delete | Records are deactivated, not deleted | Done (migration 026): a clinical record entered in error is voided with a reason and left out of every ORM read by one rule (`_hide_voided`, `app/models/mixins.py`); animals, protocols, technicians, users and any site a record points at are deactivated. SQL written by hand would pass the rule by; none reads the clinical tables |
| Corrections | A recorded value changes only with a reason; the old and new value are kept | Done (migration 027): every update route of a clinical record calls `note_corrections()` (`app/services/corrections.py`); the values and reasons are in `record_corrections`, apart from the audit trail, which keeps field names only |
| Concurrent edits | A save made from an older version is refused, naming who changed the record and when | Done (migration 028): `version` on the 19 kinds of record people edit (`VersionedMixin`, also the mapper's version column, so two saves at the same moment cannot both land); every update route takes `?version=` (`app/services/versions.py`). Accounts are not versioned |
| Files | Images on a volume; the database keeps the path | Images in `uploads/embryo_images/`; no backup of them |
| Model version | Each result stores the model version and a hash of the model file | The version is stored; the hash is not checked (AIG-5) |
| Audit | Important changes write an audit row; visible to the administrator only | Done: `audit_events`, written after each flush (`app/services/audit.py`) |
| Passwords | Stored only as salted hashes, never returned | Done, with argon2 |

## 8. Security

| Part | How it works | Gaps |
|---|---|---|
| Sign-in | Username or email with a password (argon2), or Google. Sign-ups wait for an administrator's approval (DEC-20). Five failed sign-ins lock an account for 15 minutes; after an administrator's reset the account can only set a new password; every user changes their own (PLAN 1.1, migration 019). Passwords: 10 characters, no very common ones (`app/auth/password_policy.py`) Failed sign-ins are throttled per address and per username (PLAN 2.5). | Staff join through an administrator's single-use invitation link (PLAN 2.5). No email is sent |
| Tokens | Signed (HS256, PyJWT). Each carries a session id, a password fingerprint and when the session began: logout ends the session, a password change ends every session, a replayed refresh token ends its session, and no session outlives 7 days. The refresh token is an HttpOnly cookie on `/auth`, the access token is kept in memory, and cookie requests need the `X-Ovulite-Request` header (PLAN 2.5). A session ends after 30 minutes without activity: the browser warns first, and the server will not renew an idle session | No script-source Content-Security-Policy until the frontend is built (DEPLOYMENT §4) |
| Roles | Five roles, checked on every endpoint. `admin` and `organization_admin` are one role (DEC-25). Routers are guarded by role group in `app/main.py` (staff, lab, analysts); `tests/regression/test_role_access.py` lists all 183 operations with the roles that reach them and fails on any new one until it is decided. Viewers reach only their own account; veterinarians no lab work; each role's dashboard data is decided on the server (PLAN 2.1) | The separate public and viewer endpoints with totals are not built (FR7.30–FR7.32, PLAN 5.1) |
| One organization | Every table carries `organization_id`. `app/services/tenancy.py` refuses any write that points at another organization's record | There is no automatic read filter: each endpoint filters itself |
| Double submission | Every write from the browser carries an `Idempotency-Key`; the same key gets the first answer again and saves nothing, one still being saved is waited for (`app/middleware/idempotency.py`, inside the rate limiter; SRS REL-9, migration 044) | Writes from scripts are guarded only when they send a key |
| Wrong input | Every written field keeps a limit; a value a column cannot hold is refused with the field's name, never a server error | Done (DEC-151): `app/schemas/rules.py` on what is written, `app/services/column_limits.py` on every flush, the database's own refusal answered 409 or 422 in fixed words (`app/middleware/error_handler.py`) |
| Input | Every request model refuses unknown fields; every update is checked against the rules of a new record (`app/services/update_rules.py`); responses carry no creation rules, so a stored row that breaks a later rule stays readable (PLAN 2.6) | — |
| Errors | Endpoints answer with fixed messages; details go to the log. Every error answer carries a request id (body and `X-Request-ID`); a 422 says where and what, never the value sent. CORS is the outermost layer, so even a generic 500 reaches the browser readable (PLAN 2.6) | — |
| Limits | A per-minute limit on `/predict`, `/grade`, `/analytics` and `/qc`; failed sign-ins limited per address and per username, sign-ups per address (PLAN 2.5). The client address comes from `X-Forwarded-For` only through a configured proxy | Counts live in each process |
| Secrets | `SECRET_KEY` from the environment; production refuses a missing or published one | — |

More in [SECURITY_REVIEW.md](SECURITY_REVIEW.md) and [DATA_PROTECTION.md](DATA_PROTECTION.md).

## 9. Machine learning

| Part | How it works | Honest state |
|---|---|---|
| Pregnancy estimate | Trained by `ml/run_training.py` from `docs/dataset/ovulite_cleaned_et_data.csv`. Each run writes a versioned folder in `ml/artifacts/`; the backend loads the newest | Trained on 476 transfers, before the workbook's 931 existed. Holdout ROC-AUC 0.49, which is chance. [Model card](models/PREGNANCY_MODEL_CARD.md) |
| Embryo grading | `ml/grading/` measures 36 features of a blastocyst image; option A (`option_a.py`) answers poor or usable, refused if its file differs from the one its figures describe | Trained and tested on another study's *Bos indicus* images only (DEC-112). [Dataset card](dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md) |
| Lab quality control | `ml/qc/detect.py`: the robust z-score, EWMA and CUSUM, and an Isolation Forest of ordinary months, on each organization's transfers and laboratory records (`app/services/qc_data.py`), cached until the records or a setting change; runs kept in `qc_runs` | Built |
| Analytics | Rates with 95% Wilson intervals, computed from the database | Built |
| Literature assistant | Passages from 60 openly licensed papers, worded by a local model (Ollama) when one runs; the server's own rules (`literature_guard.py`) decline case questions, keep text addressed to the model from it, refuse a claim its passages do not carry, and add the treatment notice | The model is small (1.5B, CPU): about a minute an answer, and short claims |

Model files are ignored by git, so a clean copy, the Docker image and CI have no model (PORT-1, PLAN 6.1). Nothing is
retrained without the owner's approval (DEC-40). No model learns from another model's output (SRS AIG-10): every
script that fits a model calls `ml/model_inputs.py` `check_training_inputs()`, which refuses any column where a
model's output is kept unless the combination was validated against outcomes (none has been).

## 10. Deployment

| Setting | How |
|---|---|
| Development | Backend and frontend run on this computer, against the PostgreSQL cluster in `.devdb/` ([RUNNING.md](RUNNING.md)) |
| Docker | `docker-compose.yml` runs the database, backend and frontend; `docker-compose.literature.yml` adds the local language model |
| Production | `docker-compose.prod.yml` adds Caddy for TLS. Details and gaps are in [DEPLOYMENT.md](DEPLOYMENT.md) |
| CI | `.github/workflows/test.yml`; runs on GitHub since 10 November 2026 ([STATUS.md](STATUS.md) MAINT-7) |

## 11. Where the code falls short of this architecture

| Gap | PLAN step |
|---|---|
| The review queue's other questions, from the import report (sires, donors, clients, treatment cycles, lab sheets, report lines: 106) | 5.6 |
| Frontend per role | Phase 4 |
| Public results page; matching | 5.1; 6.4 |
| Model files reaching a deployment; a model better than chance; a grading model | 6.1 to 6.3 |
| A production setup with built servers, migrations and backups | [DEPLOYMENT.md](DEPLOYMENT.md) |

## 12. The target architecture: beyond the 60% report

The report describes a lab-to-prediction pipeline for staff. Ovulite as now specified is wider: it serves outsiders,
runs the programme's commercial side, keeps a bank of frozen embryos, records insemination, and never hides a data
question or overstates a model. This section is the whole target. Each part names the requirements that define it and
the PLAN step that builds it.

### 12.1 The target in one picture

```mermaid
flowchart TB
    subgraph Outside["Outside the programme"]
        PUB["Public visitor<br/>no account"]
        VIEW["Viewer<br/>approved prospective client"]
    end
    subgraph Staff["Staff, each with their own screens"]
        ADM["Administrator"]
        EMB["Embryologist"]
        VET["Veterinarian"]
        RES["Researcher"]
    end
    PUB --> OUT["Outsider pages<br/>totals computed on the server only"]
    VIEW --> OUT
    ADM --> APP["Staff application"]
    EMB --> APP
    VET --> APP
    RES --> APP
    OUT --> API["One backend: one organization,<br/>roles checked on every request"]
    APP --> API
    API --> CORE["Records<br/>animals, clients and orders, lab,<br/>frozen bank, transfers, insemination"]
    API --> QUAL["Data quality<br/>review flags, corrections and void,<br/>provenance, completeness"]
    API --> AI["Decision support<br/>pregnancy estimate, embryo grade,<br/>embryo description, matching"]
    API --> OPS["Oversight<br/>analytics, lab QC, reports, audit,<br/>model monitoring"]
    CORE --> DB[("PostgreSQL")]
    QUAL --> DB
    AI --> DB
    OPS --> DB
    AI --> REG[("Model registry<br/>versions and their status")]
```

### 12.2 Parts the report does not have

| Part | What it does | Requirements | PLAN |
|---|---|---|---|
| **Outsider pages** | A public results page, and a viewer page with a little more. Both receive only totals computed on the server, never a record or a name; groups under 20 results are hidden | FR7.30–FR7.33, SEC-17 | 2.1, 5.1 |
| **Questions, sign-up and consultation requests** | A visitor asks from the public results page with no account; an administrator answers by WhatsApp or email (DEC-150). Where sign-up is open, a prospective client signs up with a reason; an administrator approves or rejects; an approved viewer can ask for a consultation | FR1.12, FR1.18, FR1.25 | 5.1 |
| **Public visits, with consent** | The administrator sees how the public page is used, in counts only; a visitor is named only if they agree to be | FR7.34 (DEC-82) | 5.1 |
| **Administrator sees every role's screens** | The administrator can open the application as any staff role or as a viewer, read-only, to check what each one sees | FR1.26 (DEC-82) | 4.2 |
| **Screens per role** | Each role has its own home and menu ([FRONTEND_SPEC.md](FRONTEND_SPEC.md)) | §2.3.1, DEC-82 | Phase 4 |
| **Clients and orders** | A client register with their farms; orders with their lines; progress computed from the transfers that serve each order | FR2.51–FR2.59 | 3.2, 5.2 |
| **Client reports** | A report per client or order, with its history, and the corrections made after it was sent | FR10.14–FR10.16 | 5.2 |
| **Frozen embryo bank** | Each frozen embryo has one storage place (tank, canister, cane, straw), a history of moves and thaws, and an owner | FR3.16–FR3.23 | 3.2, 5.3 |
| **Artificial insemination** | Insemination cycles kept apart from embryo transfer in every count, rate and model; historical results added by hand with their source | FR4.30–FR4.36, FR7.29 | 3.2, 5.4 |
| **Treatment-cycle outcome** | Every synchronization ends as transferred, inseminated, or not transferred with a reason | FR4.29 | 5.5 |
| **Data quality** | Review flags with their own lifecycle; corrections with reasons; voiding instead of deleting; where each record came from; a completeness view | FR2.27–FR2.50, FR7.25 | 3.2, 5.6 |
| **State models** | Every record that moves through stages follows one written model: account, consultation request, embryo, recipient, cycle, transfer, pregnancy outcome, insemination, order, alert, import, prediction, review flag, model version | SRS §3.12 | 3.2 onwards |
| **Model lifecycle** | A registry of model versions (candidate, approved, serving, retired); monitoring on predictions with a known outcome; retrain requests that wait for the owner | FR5.14, FR5.15, FR5.23, AIG-11 | 6.1, 6.2 |
| **Embryo description** | One embryo described from its own records and model results, after the models are trained | FR6.20 | 6.5 |
| **Matching** | Ranked recipients for an embryo, approved by a veterinarian; built only if the pregnancy model clearly beats chance; no free-form database queries | FR11.4–FR11.13 | 6.4 |
| **Lab quality-control lifecycle** | Alerts that are acknowledged and resolved; three detectors must agree before an alert is serious | FR8.2–FR8.17 | 5.7 |
| **Reports and export** | PDF as well as CSV; an anonymized export for research partners | FR10.2, FR10.13 | 5.9 |
| **Operations** | Daily backups, restore within 4 hours, a restore test each term; a stated reference workload | REL-13, PER-8 | [DEPLOYMENT.md](DEPLOYMENT.md) |
| **Proof** | CI on every change; every requirement traced to a test | MAINT-7, SRS §8 | 0.6, [TEST_PLAN.md](TEST_PLAN.md) |

### 12.3 Rules every part follows

| Rule | Where it comes from |
|---|---|
| One organization only; farms and clients are records inside it | DEC-01 |
| The server decides what each role may see and do; screens only mirror it | SRS §2.3.1, FR1.4 |
| Nothing is merged, reclassified or resolved without the vet team | DEC-33 |
| No figure shows more certainty than the data supports: every rate with its counts and interval, groups under 20 marked | DEC-41, idea §9 |
| Artificial insemination never enters an embryo-transfer count or model | DEC-06 |
| No model is retrained or promoted without the owner | DEC-40 |
| Client data stays inside the programme; anything shared outside is anonymized | DEC-16, [DATA_PROTECTION.md](DATA_PROTECTION.md) |
