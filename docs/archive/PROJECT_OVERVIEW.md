# Ovulite — Project Overview

Ovulite is a decision-support and record-keeping platform for **bovine IVF and embryo transfer (ET)**.
It follows each case from oocyte pick-up (OPU) in the lab, through IVF and embryo grading, to transfer
into a recipient cow and the pregnancy check. On top of those records it adds analytics, pregnancy
prediction, embryo-grading models, lab QC, and a literature assistant that answers questions from
licensed papers.

---

## 1. What the platform does

| Area | What it covers |
|---|---|
| **Case records & traceability** | Full timeline per case: OPU → IVF → freezing → transfer → pregnancy checks → loss / calving. Donor and recipient history, source-row provenance, audit trail. |
| **Data intake** | One canonical 58-field ET schema used by manual entry and CSV import. CSV import has column mapping, validation, duplicate detection, a preview, and a transactional commit. The original file and its checksum are kept. |
| **Laboratory workflow** | OPU sessions, oocyte processing, IVF batches, embryo records and laboratory management (embryologist role). |
| **Vet / ET workflow** | Synchronization protocols and schedules, recipient evaluation (CL measurement), transfer forms and pregnancy diagnosis (veterinarian role). |
| **Dashboard & analytics** | Role-aware homepage with KPIs, a reproductive funnel, trend charts and a 10-chart gallery driven by live transfer data. Group colours mark a difference only when its 95% Wilson interval clears the programme rate. |
| **Pregnancy prediction** | A calibrated ensemble (logistic regression, XGBoost, CatBoost) returns a pregnancy probability, explanations and decision-support output. |
| **Embryo grading** | Image-based and tabular models for IETS grades 1–3, including an ordinal (CORAL) loss so that grade order counts in training. |
| **Lab QC** | Anomaly detection, control charts and alerts for lab performance. |
| **Literature Intelligence (RAG)** | 60 licensed (CC BY / CC0) bovine reproduction papers. Answers cite their sources and can abstain. Runs on a local LLM (Ollama or llama.cpp with Qwen2.5-1.5B). No case data is sent to the model. |
| **Autonomous agent (admin only)** | Experimental: text-to-SQL, SHAP diagnostics, a watchdog for notifications, and a research scout. |
| **Reports & export** | Report generation and data export for researchers. |

### Roles

| Role | Responsibility | Lands on |
|---|---|---|
| `admin` | Runs the platform | Command Center dashboard |
| `organization_admin` | Admin for one organization | Dashboard |
| `embryologist` | IVF lab (OPU → embryo → freeze) | Lab view of the dashboard |
| `veterinarian` (legacy: `et team`) | Recipients and ET (sync → CL → transfer → PD) | Recipient view of the dashboard |
| `researcher` | Analytics, models, exports | Analytics view |
| `viewer` | Read-only | Case list |

The platform is **multi-tenant**: data belongs to an organization. Each endpoint filters by
`organization_id` itself; no query filter is applied automatically.

---

## 2. Architecture

```
┌────────────────────────┐      HTTPS (Caddy in prod)      ┌──────────────────────────┐
│  Frontend (React 19)   │ ──────────────────────────────▶ │  Backend (FastAPI)       │
│  Vite · TS · Tailwind  │      JWT auth, REST JSON        │  SQLAlchemy 2 · Alembic  │
│  Recharts · Framer     │ ◀────────────────────────────── │  ~30 routers             │
└────────────────────────┘                                 └────────────┬─────────────┘
                                                                        │
                       ┌────────────────────────────────────────────────┼──────────────────────┐
                       ▼                                                ▼                      ▼
              ┌─────────────────┐                          ┌───────────────────────┐  ┌──────────────────┐
              │  PostgreSQL 15  │                          │  ML package (ml/)     │  │ Local LLM (opt.) │
              │  (18 migrations)│                          │  prediction, grading, │  │ Ollama/llama.cpp │
              └─────────────────┘                          │  analytics, QC        │  │ for literature   │
                                                           └───────────────────────┘  └──────────────────┘
```

### Tech stack

- **Backend:** Python 3.11, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, python-jose (JWT),
  argon2/bcrypt, Google OAuth, JSON logging, rate limiting and error-handling middleware.
- **Frontend:** React 19, TypeScript 5.9, Vite 8, Tailwind 3, React Router 6, Recharts 3,
  Framer Motion, Axios, lucide-react.
- **ML:** scikit-learn, XGBoost, CatBoost, SHAP, PyTorch/torchvision (grading), joblib.
- **Infra:** Docker Compose (db + backend + frontend), a Caddy TLS overlay for production, an
  optional Ollama overlay for the literature service, GitHub Actions and Jenkins CI.

---

## 3. Repository layout

```
ovulite/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, router registration, startup seeding
│   │   ├── api/                 # ~30 routers: cases, transfers, donors, embryos, lab, vet,
│   │   │                        #   predictions, grading, qc, analytics, dashboard, literature,
│   │   │                        #   canonical_intake, audit, reports, admin, autonomous_agent …
│   │   ├── models/              # SQLAlchemy models (donor, recipient, sire, embryo, et_transfer,
│   │   │                        #   opu_session, ivf_batch, pregnancy_check, protocol, audit_event …)
│   │   ├── schemas/             # Pydantic request/response models
│   │   ├── services/            # intake, audit listener, attribution, literature RAG, sync scheduling
│   │   ├── auth/                # JWT security + role dependencies
│   │   ├── autonomous_agent/    # 4-phase experimental agent
│   │   ├── middleware/          # error handler, rate limiter
│   │   └── validation/
│   ├── alembic/versions/        # 001 → 018 schema migrations
│   ├── config/intake_schema.yaml
│   ├── resources/               # canonical ET schema JSON, literature seed corpus (XML + manifest)
│   ├── scripts/                 # ingestion, seeding, training, audit probes, literature runtime
│   └── tests/                   # unit / integration / acceptance (pytest)
├── frontend/
│   └── src/
│       ├── pages/               # ~28 pages (Dashboard, Cases, Intake, Laboratory, OPU/IVF,
│       │                        #   Grading, Prediction, Decision Support, Synchronization,
│       │                        #   Pregnancy Diagnosis, Analytics, QC, Literature, Admin …)
│       ├── components/          # dashboard widgets, case timeline, UI kit, backdrop
│       ├── contexts/            # Auth, Theme
│       └── lib/                 # api client, roleRoutes, chartPalette, types
├── ml/
│   ├── pregnancy_prediction/    # current prediction experiment (CV + holdout + calibration)
│   ├── grading/                 # embryo grading (CNN, morphometrics, ordinal/CORAL, fusion)
│   ├── analytics/               # KPI, donor, protocol, biomarker analyses
│   ├── qc/                      # anomaly detection, control charts, alerts
│   └── tests/
├── outputs/pregnancy_prediction/  # trained models, metrics, calibration and OOF reports
├── docs/                        # SRS, canonical ET dictionary, release notes, datasets
├── deploy/Caddyfile
├── docker-compose*.yml
├── Jenkinsfile, .github/workflows/
├── CLAUDE.md                    # working notes and gotchas (read before changing code)
└── REQUIREMENTS.md              # data audit + requirements
```

---

## 4. Data

- **Primary dataset:** `docs/dataset/ET Summary - ET Data.csv`, with 488 transfers and 39 columns
  (May 2025 – Feb 2026). The target is `1st PC Result`: about 29% pregnant and 71% open in the
  raw file.
- **Cleaned training file:** `docs/dataset/ovulite_cleaned_et_data.csv`. Model training reads
  this file, **not the database**, so seeded demo rows never reach the model.
- **Client pregnancy reports:** four per-client CSVs. They are used for identity cross-checks,
  not for training, because they mostly list confirmed pregnancies.
- **External data:** the Rocha 2017 bovine blastocyst dataset (images + labels) for grading.
- **Known quality issues:** duplicated columns, BCS 77.5% missing, embryo grade nearly constant
  (482/488 = Grade 1), constant lab/cow fields, and IDs entered in the wrong columns.

---

## 5. Model status (be honest about it)

The latest pregnancy-prediction run in `outputs/pregnancy_prediction/model_metrics.csv`:

| Model | CV ROC-AUC | Holdout ROC-AUC |
|---|---|---|
| Logistic | 0.53 | 0.49 |
| CatBoost | 0.55 | 0.51 |
| XGBoost | 0.56 | 0.52 |
| Equal-weight ensemble | 0.57 | 0.52 |

**On the current metadata the models perform at about chance level.** The ensemble uses a decision
threshold of 0.2, so it predicts "pregnant" for almost everything. Recall is high and precision is
low. In practice the prediction output is an experimental tool, not a validated clinical
predictor. The project's own house rule agrees: the UI must not show more certainty than the data
supports. Better features (biomarkers, recipient detail) or more data are needed before the
prediction can carry clinical weight.

Embryo grading moved to an ordinal (CORAL) loss after the cross-entropy baseline reached only
0.19 recall on Grade 2.

---

## 6. Running locally

```bash
# Backend (DATABASE_URL is required — without it the app falls back to an EMPTY SQLite file)
cd backend
DATABASE_URL="postgresql://ovulite:ovulite_dev_password@127.0.0.1:5432/ovulite" \
  ./venv/Scripts/python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# Apply migrations on a fresh DB
alembic upgrade head

# Frontend (port 5174)
cd frontend && npm install && npm run dev
```

Or start the whole stack with Docker: `docker compose up --build`. Add
`-f docker-compose.prod.yml` for TLS via Caddy, or `-f docker-compose.literature.yml` for the
local LLM.

**Dev logins:** `admin`, `lab_tech`, `et_tech`, `test_vet`, `researcher`, `test_viewer`, all with
password `ovulite2026`. `/auth/login` takes form-encoded fields, not JSON.

### Verification

```bash
cd frontend
npx tsc -p tsconfig.app.json --noEmit   # plain `npx tsc --noEmit` checks nothing
npx vite build                          # catches JSX structure errors tsc misses

cd backend
python -m pytest tests/                 # unit, integration, acceptance
```

---

## 7. Gotchas worth knowing

1. **Silent SQLite fallback.** If `DATABASE_URL` is unset or points at `@db:5432` outside Docker,
   the backend starts against an empty SQLite file.
2. **`*Update` schemas** (e.g. `OPUSessionUpdate`, `EmbryoUpdate`) don't inherit from `*Base`.
   A field missing from the Update model is silently dropped on PUT.
3. **No automatic tenant filtering.** Every query, joins included, must filter `organization_id`.
4. **Pagination cap.** `page_size` is capped at 100; use `fetchAllPages()` in the frontend.
5. **`/analytics/*` reads static artifact files**, not the DB. The dashboard uses `/dashboard/*`.
6. **Alembic owns the schema** once `alembic_version` exists. `create_all` runs only on a fresh DB.

---

## 8. Release status

According to `docs/RELEASE_60_IMPLEMENTATION.md`, the "60% release" delivered:

- **M2:** case traceability (timeline, history, provenance, audit)
- **M3:** canonical collection and intake governance
- **M5:** licensed literature and RAG

That release explicitly **does not certify** prediction accuracy, grading performance, analytics
or lab QC. The broader plan for prediction, risk stratification, biomarker integration and
clinical decision support is in
`Ovulite AI Platform — Modules 2–5_ Architecture & Implementation Plan.md`.

### Key documents

- `docs/Ovulite SRS Document.pdf`: software requirements specification
- `REQUIREMENTS.md`: data audit and requirements
- `docs/CANONICAL_ET_DICTIONARY.md`: the 58 canonical fields
- `docs/RELEASE_60_IMPLEMENTATION.md`: what shipped, and how to run the literature service
- `CLAUDE.md`: working notes, design system and gotchas
