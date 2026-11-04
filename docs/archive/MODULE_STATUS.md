# Ovulite — Module Status vs. the SDS (60%)

Checked against the code on branch `feat/admin-laboratory-ordinal-grading` (last commit 2026-10-15).
Each module below follows the SDS numbering (Chapter 1.7). Dates come from the git history.

**How this was checked:** by reading the code, models, migrations, routes and frontend pages.
The app was not run, and the test suite was not run because `pytest` is not installed in this
environment. There are 285 tests in `backend/tests/` and `ml/tests/`.

> **Numbering warning.** `docs/RELEASE_60_IMPLEMENTATION.md` uses the *old* SRS numbering:
> its "M2 traceability", "M3 canonical collection" and "M5 literature RAG" are **SDS Modules 2 and 9**.
> Code comments also say "M4" for prediction, "M6" for analytics and "M7" for QC. Don't mix the two
> numbering schemes in the report.

---

## 1. Summary

| # | Module | Status | One-line verdict |
|---|---|---|---|
| 1 | Authentication, User Mgmt & RBAC | **Mostly done** | Solid JWT + roles + revocation, but `/auth/register` lets anyone create an admin |
| 2 | Core Case / Animal Data | **Mostly done** | Cases, timeline, provenance and 58-field intake work; no standalone animal registry screen |
| 3 | Laboratory Workflow (OPU→IVM→IVF→Embryo) | **Mostly done** | All stages recorded with count checks; the stage order is not enforced (IVM can be skipped) |
| 4 | Veterinary / ET Workflow | **Mostly done** | Sync protocols, CL evaluation, transfers, PD, calving all work; embryo eligibility is not checked on transfer |
| 5 | Pregnancy Prediction AI | **Partial** | Pipeline works end to end, but the model performs at chance and the "95% CI" is not real |
| 6 | Embryo Grading AI | **Partial** | A real trained grader (~0.59 accuracy), but on an external dataset; no viability score |
| 7 | Dashboard & Analytics | **Mostly done** | Live, filtered dashboard is strong; the separate Analytics page reads a static CSV |
| 8 | Quality Control / Monitoring | **Partial** | IF + EWMA + CUSUM implemented, but it runs on the static CSV and alerts have no lifecycle |
| 9 | Research / Literature / RAG | **Done** | 60 licensed papers, cited answers, abstention; generation needs the local LLM running |
| 10 | Reports, Audit & Export | **Partial** | Automatic audit trail is excellent; export is CSV-only with no report history or audit screen |
| 11 | Autonomous Agent / Advanced Decision Support | **Not done** | Prototype only: raw-SQL runner, hardcoded "research", no matching, broken Decision Support page |

**Overall:** 6 modules are usable end to end, 4 are partial and 1 is a prototype.
Embryo–recipient **matching** (SD-5, AD-4) is not implemented anywhere, which the SDS already states.

---

## 2. How the system is wired together

```
Browser (React 19 SPA, port 5174)
  │  axios + JWT Bearer   (frontend/src/lib/api.ts)
  ▼
FastAPI (backend/app/main.py) ── middleware: request log → rate limit → error handler
  │  get_current_user()  → verifies JWT, checks revoked-token list, active user, org match
  │  require_role(...)   → RBAC per endpoint (backend/app/auth/dependencies.py)
  │  set_audit_actor()   → every DB write in this request is audited automatically
  ▼
Routers (backend/app/api/*.py, ~30 of them, no /api/v1 prefix)
  ├──► PostgreSQL via SQLAlchemy 2.0 (18 Alembic migrations, org-scoped rows)
  │       donors / sires / recipients
  │       opu_sessions → ivm_batches → ivf_batches → embryos → embryo_observations
  │       recipients → recipient_evaluations / synchronization_enrollments
  │       et_transfers → pregnancy_checks → calving_records
  │       predictions, embryo_ai_assessments, audit_events, literature_*, intake_*
  │
  ├──► ML package (ml/), lazy-loaded singletons from ml/artifacts/   ← gitignored, not in repo
  │       ml/predict.py                 pregnancy model
  │       ml/grading/tabular_predict.py embryo grader
  │
  └──► Static JSON from the CSV (NOT the database)
          /analytics/*  ← ml/analytics  ← docs/dataset/ET Summary - ET Data.csv
          /qc/*         ← ml/qc         ← same CSV
```

**Integration points that work well**

- **One request path.** Every protected call goes through the same JWT check, RBAC dependency and
  organization scoping.
- **Audit is automatic.** A SQLAlchemy `after_flush` listener (`backend/app/services/audit.py`)
  writes an `audit_events` row for every insert, update and delete, with the actor, IP and request
  id. New routers get it without extra code.
- **Shared lineage.** The case timeline (`/case-timeline/{transfer_id}/timeline`) joins OPU →
  IVF → embryo → transfer → pregnancy checks → calving from the shared tables.
- **Predictions loop back to outcomes.** A saved prediction can be marked as the one used for a
  case and later given the actual outcome, which feeds `/predict/performance`.

**Integration gaps**

- **Two sources of truth.** The homepage dashboard reads the live database. The Analytics page
  and Lab QC read a static CSV, so records entered in the app never reach analytics or QC.
- **Model training also reads the CSV** (`docs/dataset/ovulite_cleaned_et_data.csv`), not the
  database. New outcomes don't improve the model.
- **No trained artifacts in the repo.** `ml/artifacts/` is gitignored, so on a fresh clone
  `/predict/*` and `/grade/*` return 503 until you train (see §5).
- **The Docker image can't run ML.** `backend/requirements.txt` has pandas, scikit-learn,
  xgboost, shap and torch commented out, and `backend/Dockerfile` installs only that file.
  Prediction, grading, QC and analytics fail inside Docker. They work only on a host venv with
  `ml/requirements.txt` installed.

---

## 3. Module by module

### Module 1 — Authentication, User Management & RBAC — **Mostly done**
*First code 2026-02-26 · admin user management added 2026-09-19*

**What works**
- **Login and sessions.**
  - `POST /auth/login` takes form-encoded fields and returns a 30-minute access JWT plus a 7-day
    refresh token (`/auth/refresh`).
  - `POST /auth/logout` revokes the token by `jti` (migration `004_token_revocation`).
- **Account security.** Passwords are hashed with **argon2** (passlib). Inactive users are
  blocked. The app refuses to start in production with the placeholder `SECRET_KEY`.
- **Roles.** Seven role strings, guarded by a DB CHECK constraint: admin, organization_admin,
  embryologist, veterinarian ("et team" is the legacy name), researcher, viewer.
- **Role groups** `LAB_WRITE_ROLES`, `ET_WRITE_ROLES` and `PREDICTION_RUN_ROLES` are enforced on
  the server.
- **User management.** `/admin/users` supports list, create, update, password reset and
  deactivate (`AdminPage.tsx`).
- **Multi-tenancy.** Organizations and memberships (migration `002`) and
  `/auth/register-organization`.
- **Google sign-in** (`/auth/google`). The mock login is disabled in production.
- **Frontend.** `LoginPage`, `SignupPage`, `AdminPage`, `ProtectedRoute`, and role-based landing
  pages (`lib/roleRoutes.ts`).

**Gaps**
- **Security bug.** `POST /auth/register` is unauthenticated and copies `role` from the request
  body (`backend/app/api/auth.py:233-283`). The signup page sends no role, so it defaults to
  viewer, but anyone calling the API directly can register as `admin`. This breaks BR1.2 and
  SEC-2. Make it admin-only, or force `role="viewer"`.
- **Login isn't rate-limited.** Rate limiting covers only `/predict`, `/grade`, `/analytics` and
  `/qc`, so login brute force is unthrottled.
- **SDS mismatches.** The SDS (M1 row of Table 3.21) says there is no self-registration link, but
  the app has a Signup page. The SDS specifies an 8-hour JWT, bcrypt and a `roles` table. The code
  uses 30 minutes plus refresh tokens, argon2, and a role string column.

### Module 2 — Core Case / Animal Data Management — **Mostly done**
*Cases, timeline and canonical intake 2026-09-08*

**What works**
- **CRUD and organization rules.** Donors, sires and recipients have CRUD endpoints, scoped by
  organization, with unique tag or name per organization.
- **Cases.** `GET /cases` lists cases with search by ET number, embryo id and sire. `GET
  /cases/{id}` returns detail with prediction, grading and an audit-trail tab.
- **Timeline and history.** `case_timeline` provides the event timeline, donor and recipient
  history (up to 100 earlier transfers) and source-row provenance.
- **Canonical intake** (`/intake/*`, `services/canonical_intake.py`):
  - a 58-field schema;
  - CSV inspect → column mapping → preview → transactional commit;
  - duplicate detection, revision history and source-file download;
  - manual entry through the same validator.
- **Frontend.** `CaseRecordsPage`, `CaseDetailPage`, `IntakePage`, `DataEntryPage` and
  `CanonicalEntry`.

**Gaps**
- **No animal registry.** There is no unified `animals` table and no standalone screen to
  register or edit a donor, sire or recipient. Animals are created through intake or manual entry.
  The CRUD APIs exist, but no page calls their POST or PUT.
- **No separate case entity.** A "case" is an ET transfer record.
- **SDS mismatch.** The SDS (Table 3.19) describes `animals` + `donors`/`sires`/`recipients` as
  1:1 extensions. Update it to the actual design, or build it.

### Module 3 — Laboratory Workflow (OPU → IVM → IVF → Embryo) — **Mostly done**
*Lab workflow, IVM and observations 2026-09-11*

**What works**
- **OPU sessions** have full CRUD. Count rules are enforced: recovered ≤ follicles, viable ≤
  recovered, and the A/B/C oocyte grade tally ≤ recovered.
- **IVM batches** (`/lab/ivm-batches`): medium, lot, incubation hours, temperature, CO₂, O₂,
  oocytes in and out. A DB CHECK requires mature ≤ in.
- **IVF batches** have full CRUD. Sire, semen type and batch, and the counts are checked: mature
  ≤ used, cleaved ≤ used, blastocysts ≤ cleaved.
- **Embryos.**
  - CRUD, with DB CHECKs on stage 1–9 and grade 1–4.
  - Status lifecycle: In Culture, Transferable, Frozen, Assigned, Transferred, Discarded. A
    discard reason is required.
  - Day-by-day observations (day 0–12).
  - Embryo timeline, lab board, inventory, donor summary.
- **Laboratories (sites)** have CRUD and usage counts.
- **Frontend.** `LaboratoryPage`, `OPUIVFPage`, `OocyteProcessingPage`.

**Gaps**
- **IVM can be skipped.** `ivf_batches.ivm_batch_id` is nullable and IVF links straight to
  `opu_id`, so BR3.5 / "stages cannot be skipped" (SDS 3.4.6) is not enforced.
- **IVM endpoints are incomplete.** There is create and patch, but no list or delete.

### Module 4 — Veterinary / ET Workflow — **Mostly done**
*Vet workflow 2026-09-10 · synchronization 2026-09-10/11*

**What works**
- **Recipient evaluations.** CL present, side, diameter and quality, follicles, uterine tone,
  progesterone, BCS and eligibility.
- **Synchronization scheduling.**
  - Protocol steps by day offset, including drug, dose and route.
  - Enrollments, with only one active per recipient.
  - A schedule view and treatment logging.
- **Transfers** have CRUD. Recipient, embryo, protocol and technician are checked against the
  organization, and the ET number must be unique per organization. A snapshot is audited on
  create and on edit.
- **Pregnancy checks.** One per transfer per date. Calving records (one per transfer). Outcome
  chain and retention view. Vet board.
- **Frontend.** `SynchronizationPage`, `ProtocolSchedulesPage`, `TransferFormPage`,
  `PregnancyDiagnosisPage`.

**Gaps**
- **Embryo eligibility isn't checked (BR4.2).** `create_transfer` (`api/transfers.py:171`)
  doesn't check the embryo's status, so a *Discarded* or already *Transferred* embryo can be put
  on a new transfer. It also doesn't set the embryo to *Transferred*.
- **No duplicate guard** on (embryo_id, recipient_id, transfer_date), which the SDS (3.4.4)
  promises.

### Module 5 — Pregnancy Prediction AI — **Partial**
*First code 2026-02-27 · ensemble experiment 2026-07-15 · last API change 2026-09-11*

**What works (the plumbing)**
- **`POST /predict/pregnancy`** (`api/predictions.py`, `ml/predict.py`):
  - input validation;
  - out-of-distribution flags (values outside the training 1st–99th percentile, unseen
    categories);
  - risk band, a plain-language summary and the 5 nearest similar historical cases;
  - stored with model version, feature snapshot and request id.
- **Tracking.** Prediction history, selecting a prediction as the one used for a case, recording
  the actual outcome, and `/predict/performance`, which reads the real holdout metrics rather
  than hardcoded ones.
- **Frontend.** `PredictionPage`, `ModelPerformancePage`, and an in-browser rule-based
  assistant chat (`PredictionAssistantChatbox`, which makes no API calls).
- **Training.**
  - `ml/train_pipeline.py` trains the served model with donor-grouped cross-validation and
    calibration.
  - `ml/pregnancy_prediction/experiment.py` trains a LR + XGBoost + CatBoost ensemble.

**Gaps**
- **The model predicts at chance.** The served artifact records holdout AUC 0.488. The newer
  ensemble (`outputs/pregnancy_prediction/`) reaches 0.52 and isn't wired into the API anyway.
  This is a data limit: about 470 labelled rows, near-constant embryo grade, BCS 77% missing.
- **The "95% bootstrap CI" is not a confidence interval.**
  - `compute_confidence_interval` (`ml/train_pipeline.py:297`) adds fixed N(0, 0.05) noise to the
    single probability. Every interval is therefore about ±10 points, whatever the case.
  - As a result, "uncertainty level" is nearly always "Moderate".
  - This contradicts SD-1 / Table 3.8 and the project's own rule against overstating certainty.
- **No TabPFN.** TabPFN is not installed (it isn't in `ml/requirements.txt`). Training falls back
  to calibrated logistic regression.
- **Approximate SHAP.** SHAP is a linear surrogate (coefficient × deviation). The API does label
  this honestly (`is_true_shap: false`).
- **Decision Support page is broken.** `PredictionPage` has a button that opens
  `/app/predictions/{id}/decision-support`. That page calls `GET
  /predictions/{id}/decision-support` and `POST /predictions/{id}/decision`, and neither exists
  in the backend, so the page always errors.
- **No trained model in the repo.** Run `python -m ml.run_training` to create
  `ml/artifacts/v*/`.

### Module 6 — Embryo Grading AI — **Partial**
*First code 2026-02-27 · served grader 2026-09-23 · last change 2026-10-10*

**What works**
- **`POST /grade/embryo`.** The image (JPEG or PNG, ≤10 MB, metadata stripped) goes through this
  repo's morphometric extractor and then a tabular classifier, giving grade 1 to 3 with
  probabilities.
  - Trained on the **Rocha et al. 2017** open dataset, verified byte-identical to the project's
    482 images. It has real expert labels.
  - Score: 0.597 accuracy and 0.564 macro-F1, against 0.40 for always guessing the most common
    grade.
  - The three human graders agree unanimously on only 58.7% of these images, which is the
    realistic ceiling.
- **`POST /grade/embryo-with-heatmap`.** An EfficientNet-B0 CNN with Grad-CAM. It is weaker, at
  0.542 accuracy.
- **`POST /grade/similar-cases`.** SimCLR nearest-neighbour search.
- **`POST /grade/embryo/{id}`** saves to `embryo_ai_assessments`, keeping history rather than
  overwriting. `/assessments` compares the AI grade with the manual grade.
- **Frontend.** `GradingPage` and the grading tab in `CaseDetailPage`.

**Gaps**
- **External training data.** The grader is trained on external data, not this farm's. The farm
  CSV's own grade column is 482/488 = Grade 1, so it can't be used.
- **No viability score.** The SDS (SD-2, `grading_results.viability_score`) specifies one; it
  doesn't exist. Grades are 1/2/3, not High/Medium/Low.
- **Two different models.** The heatmap endpoint uses the CNN, not the grader that `/grade/embryo`
  serves, so the two endpoints can show different grades for the same image.
- **No trained models in the repo.** Train with
  `python -m ml.grading.train_tabular_grading --features extracted`. The default `published`
  setting writes a folder the API doesn't load. The CNN and the similarity index need their own
  training runs.

### Module 7 — Dashboard & Analytics — **Mostly done**
*Dashboard 2026-09-06 → 2026-10-15 · analytics page 2026-02-28 → 2026-09-08*

**What works**
- **The homepage dashboard** (`/dashboard/*`, `HomepageDashboard.tsx`) is the strongest part of
  the app:
  - live database queries, org-scoped, with a filter bar (dates, farm, breed, donor, sire,
    technicians, protocol, fresh/frozen);
  - KPIs with sparklines, a funnel, and trends with Day/Week/Month drill-down;
  - a 10-chart gallery, operations, pipeline, alerts and performance panels;
  - role-specific layouts for admin, lab and vet.
- **Honest statistics.** Groups are coloured as above or below the programme rate only when their
  95% Wilson interval clears it. Groups with fewer than 20 results are faded.
- **The Research page** (`/research/*`) shows donor–sire, protocol comparison, outcome factors and
  attribution analysis for the researcher role.

**Gaps**
- **The Analytics page doesn't reflect the database.** `AnalyticsPage` uses `/analytics/*`, which
  serves JSON computed from the static CSV. It has no filters, isn't org-scoped and never shows
  new records.

### Module 8 — Quality Control / Monitoring — **Partial**
*First code 2026-02-28 · last change 2026-10-14*

**What works**
- **Algorithms** in `ml/qc/`: Isolation Forest, EWMA (λ=0.2, ±3σ) and CUSUM per technician and
  per month, severity classification, and synthetic anomaly injection for acceptance testing.
- **API.** `/qc/anomalies`, `/qc/charts`, `/qc/technicians` and `/qc/summary`. `POST /qc/run` is
  limited to admin and organization admin, as the SDS specifies.
- **Frontend.** `QCDashboardPage` and the QC alerts on the homepage.

**Gaps**
- **QC never sees app data.** It reads the static `ET Summary - ET Data.csv`, not the database,
  so lab records entered in the app never reach it.
- **Not org-scoped.** Results are written to shared JSON files.
- **No alert lifecycle.** There is no acknowledge, resolve or dismiss (FR8.5, STD-5). The
  `anomalies` table exists but nothing reads or writes it.
- **Wrong data monitored.** It monitors ET technicians' pregnancy rates, not lab metrics such as
  OPU recovery, maturation or cleavage rates.

### Module 9 — Research / Literature / RAG — **Done**
*2026-09-08 (part of the 60% release)*

**What works**
- **Corpus.** 60 CC BY / CC0 bovine IVF/ET papers. The manifest records authors, DOI/PMCID,
  license and checksum, and the license XML is kept in `backend/resources/literature_seed/`.
  Loading the corpus is idempotent and per organization.
- **Retrieval.** Lexical search plus a stored vector index, which by default uses a 512-dimension
  hashing embedding.
- **Generation.**
  - Through **Ollama** or **llama.cpp** with Qwen2.5-1.5B, returning a structured JSON answer.
  - Every citation number is checked against the retrieved passages.
  - It can abstain, and it falls back to showing the passages if generation fails.
  - No case data is sent to the model.
- **Frontend.** `LiteraturePage`.

**Limits (by design, not bugs)**
- **Generation is off by default** (`LITERATURE_RAG_ENABLED=false`). Without the local model
  running, users get retrieved passages only.
- **The hash embedding isn't semantic.** Set `LITERATURE_EMBEDDING_MODEL=nomic-embed-text` with
  Ollama for real semantic search.
- **Citation checks are structural.** They confirm a citation points to a retrieved passage, not
  that the passage supports the claim.

### Module 10 — Reports, Audit & Export — **Partial**
*Reports and audit service 2026-09-11 (migration `016_audit_events`)*

**What works**
- **Audit trail.** Every DB insert, update and delete is recorded automatically with actor, role,
  IP, user agent and request id, and so are login success and failure.
  `GET /audit/events` (admin roles) filters by type, actor and date. Case detail shows a
  per-record audit tab.
- **Export.** `GET /reports/export/{transfers|embryos|opu-sessions}` streams a real CSV,
  org-scoped, with date filters (`ReportsExportPage.tsx`).

**Gaps**
- **No PDF** (the SDS promises CSV and PDF), no saved report history (no `reports` table) and no
  report templates.
- **No audit screen.** There is no admin page for system-wide audit history; it's API only.
- **Exports aren't audited.** They are reads, so the write listener never sees them. The SDS
  (3.4.6) says exports should be logged.

### Module 11 — Autonomous Agent / Advanced Decision Support — **Not done (prototype)**
*2026-05-06 → 2026-09-04*

**What exists** (`/api/autonomous-agent/*`, admin-only)
- **`/query`** runs **raw SQL** you type, guarded by a keyword blocklist. There is no LLM and no
  natural-language understanding.
- **`/vector-search`** is keyword matching.
- **`/diagnose/prediction`** needs `shap`, which is not installed in the backend image.
- **`/watchdog/*`** creates a new APScheduler on every request, so nothing keeps running.
- **`/research/discover`** returns **hardcoded "insights"** with placeholder URLs
  (`https://embryo-selection.edu`) and unsourced claims ("ML models … achieve 85–90% accuracy").
  This conflicts with BR9.5 and with the project's own 0.52 AUC.
- **`IntelligenceFeed.tsx`** shows those insights but isn't used on any page.

**What's missing**
- FR11.1 to FR11.7: interpreting requests, coordinating prediction, grading and RAG, evidence-based
  recommendations, human approval, traceable agent actions (`performed_via` in the audit).
- **Embryo–recipient matching.** There is no MatchingService, endpoint, table or page.
- **The M12 Advanced Decision Support screen.** The existing `DecisionSupportPage` is broken (see
  Module 5).

---

## 4. Where the SDS doesn't match the code

Fix these in the document, or in the code, before submission.

| SDS says | Code actually does |
|---|---|
| Endpoints under `/api/v1/...` | No prefix: `/predict/pregnancy`, `/grade/embryo`, `/qc/run`, `/intake/...` |
| `animals`, `roles`, `qc_alerts`, `reports`, `grading_results`, `audit_logs`, `matching_recommendations` tables | Separate `donors`/`sires`/`recipients`; role string + CHECK; `anomalies` (unused); no reports table; `embryo_ai_assessments`; `audit_events`; no matching table |
| Not in SDS | `organizations` and memberships (multi-tenancy), `laboratories`, `recipient_evaluations`, `protocol_steps`, `synchronization_enrollments`, `embryo_observations`, `calving_records`, `case_metadata`, intake and literature tables |
| JWT 8 h, bcrypt | Access 30 min + refresh 7 days + revocation list, argon2 |
| TabPFN + 200-iteration bootstrap CI + SHAP TreeExplainer on XGBoost surrogate | Calibrated LR (TabPFN fallback), fixed-noise "CI", linear SHAP surrogate |
| EfficientNet-B0 + metadata MLP + viability head; High/Medium/Low | Morphometric tabular grader (grades 1–3); the CNN is used only for the heatmap; no viability |
| CSV import: fixed 39-column schema (SD-4, AD-3) | 58-field canonical schema with column mapping and preview; legacy positional CSV returns HTTP 410 |
| QC queries `et_transfers` from the DB; alerts Open/Acknowledged/Resolved | QC reads the CSV; alerts are JSON with no lifecycle |
| Embryo grading overwrites `embryos.ai_grade` (STD-3) | History kept in `embryo_ai_assessments` (better than the SDS) |
| ML singletons loaded at container startup | Loaded lazily on first request; the startup warm-up functions exist but aren't called |
| Fully containerised, no internet needed | The Docker image lacks ML dependencies; ML works only on a host venv |

---

## 5. Fixes in priority order

1. **Lock down `POST /auth/register`.** Make it admin-only, or ignore the `role` field. This is a
   privilege escalation.
2. **Fix or remove the confidence interval.** Either compute a real one (bootstrap the training
   set, or use conformal prediction) or stop showing a CI.
3. **Fix the Decision Support page.** Remove the button and route, or add the backend endpoints.
4. **Check embryo status on transfer.** Reject Discarded or already-Transferred embryos and set
   the status to Transferred on create.
5. **Point QC and Analytics at the database** (org-scoped) instead of the CSV, and add the alert
   acknowledge/resolve flow.
6. **Make Docker able to run ML.** Install `ml/requirements.txt` in the backend image, or add an
   ML service.
7. **Document how to produce the artifacts**, or ship them:
   - `python -m ml.run_training`
   - `python -m ml.grading.train_tabular_grading --features extracted`
   - the CNN and similarity-index training runs
8. **Remove or source the hardcoded research insights** in the agent.
9. **Decide the scope for Module 11 and matching.** Either build a minimal version (rank
   recipients with the existing predictor, plus an approval step) or mark it as future work in the
   SDS.
