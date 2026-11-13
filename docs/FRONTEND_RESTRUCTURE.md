# Frontend restructure

Branch `refactor/frontend-restructure`, started 2026-10-25 from `feat/admin-laboratory-ordinal-grading` (`56cf6be`).

This file records what the restructure found, what it decided, and what each screen actually does. It is
updated at the end of every phase. The target design is the *OVULITE — Complete Frontend Master
Specification* (the "spec"); where this file and the spec disagree, this file says why.

Frontend only. No backend, database, migration or dataset file is changed by this work.

> **Read this as a record of 25 October 2026.** Since then the agent API, the SQLite fallback and the similar-image search
> have been removed, the analytics are computed from the database, and the development database has moved into `.devdb/`.
> The frontend is to be redesigned per role ([FRONTEND_SPEC.md](FRONTEND_SPEC.md), DEC-82, DEC-83).
> This file moves to the archive when the PLAN 4.1 specification replaces it.

---

## 1. Decisions

| Topic | Spec says | Decision | Why |
|---|---|---|---|
| Palette | Forest #102B2B, emerald #187D67, teal #29A38E | **Keep the blue-grey palette** ("Sebum to Antibiotics"). The spec's dark collapsible sidebar is built from the palette's own dark shades (#2E3645, #596070) with #EAF1F1 text. | The blue-grey palette was adopted site-wide on 2026-10-15 and Minimal Green retired; teal was removed from the charts the same day to make the product less green. The spec's palette would reverse that. |
| Routes | Top-level (`/dashboard`, `/farms`, …) | **Spec routes exactly**, with every old `/app/*` URL redirected to its new home. The landing page stays at `/`. | Bookmarks and links in old documents keep working. |
| Stack | Prefer what is installed; TanStack Query, RHF + Zod, shadcn only for a greenfield build | **Keep the installed stack**: React 19, Vite, Tailwind 3, React Router 6, axios, Recharts, Lucide, Framer Motion. No new runtime dependency. | The spec itself says to keep the existing framework when it is not greenfield. |
| Pregnancy "Open" | Blank/unconfirmed → *Open* | Blank/unconfirmed → **"No result yet"**. A recorded `Open` → **"Not pregnant"**, with the source term shown alongside. The word "Open" is never used for an unresolved case. | See §4. In this programme's data "Open" is the recorded word for *not pregnant*; using it for unresolved cases as well would make one word mean two opposite things on the same screen. |
| Delivery | Six phases | One commit per phase on this branch, type-checked and built before each commit. Not pushed. | |

---

## 2. What exists (audit, Phase 1)

**Stack.** React 19 + TypeScript 5.9 + Vite 8 beta + Tailwind 3.4. Routing is React Router 6 with every app
screen under `/app/*`. Data fetching is axios (`src/lib/api.ts`) with a JWT interceptor and
`fetchAllPages()` for the 100-row page cap; each page manages its own `useEffect` + `useState`. No query
cache, no form library. 33 page files, ~21k lines.

**Baseline.** `tsc -p tsconfig.app.json` and `vite build` both pass. The build is one 1.36 MB chunk
(374 kB gzip): every page, including the 2,589-line landing page, loads on first visit.

**Backend coverage of the spec's modules.** Every list router caps `page_size` at 100. All `GET`s are open to
any signed-in user; writes are role-restricted (`LAB_WRITE_ROLES`, `ET_WRITE_ROLES`,
`PREDICTION_RUN_ROLES` in `backend/app/auth/dependencies.py`).

| Spec module | Backend | Notes |
|---|---|---|
| Dashboard | `/dashboard/*` (kpis, funnel, trends, charts, operations, pipeline, alerts, performance) | Live, filterable by date, farm, breed, donor, sire, technician, protocol, fresh/frozen. |
| Farms & Clients | `/laboratories` (sites with `site_type` Laboratory / Satellite / Farm / Customer) and the free-text `farm_location` on recipients, OPU sessions and transfers | **No farm or client entity.** A farm is either a registered site or a `farm_location` string. `customer_id` on transfers is a free-text client reference. |
| Animal Registry | `/donors`, `/sires`, `/recipients` (separate CRUD) | No unified animal entity or endpoint. Donors and sires carry no farm. Recipient `tag_id` is unique per organisation *and* farm. |
| OPU | `/opu-sessions` CRUD, `/lab/opu-sessions/{id}/processing`, oocyte grades, IVM batches | Filter by donor only. |
| IVF Laboratory | `/ivf-batches` CRUD, `/lab/board` | Filter by OPU or sire. |
| Embryos | `/embryos` CRUD, `/lab/inventory`, `/lab/embryos/{id}/timeline`, observations, status | |
| Recipients & treatments | `/recipients` CRUD, `/vet/recipients/{id}/evaluations`, `/vet/enrollments`, `/vet/schedule`, `/vet/board`, protocol steps | |
| Embryo Transfer | `/transfers` CRUD, `/cases` (transfer + lineage), `/case-timeline/{id}/timeline` | `/transfers` filters by protocol, technician, PC1 result and a search over `customer_id` / `farm_location` only. No filter by recipient or farm id, so per-animal ET history is filtered client-side. |
| Pregnancy | `/vet/transfers/{id}/pregnancy-checks`, `/vet/transfers/{id}/outcome-chain`, `/vet/retention`, calving | `pc1_result` / `pc1_date` on the transfer row; additional checks in `pregnancy_checks`. |
| Artificial Insemination | **None** | No model, no endpoint. |
| Client Orders | **None** | No model, no endpoint. |
| Pregnancy Prediction | `/predict/pregnancy`, `/predict/model-info`, `/predict/history`, `/predict/performance` | |
| Embryo Grading | `/grade/embryo`, `/grade/embryo-with-heatmap`, `/grade/model-info`, per-embryo assessments | |
| Quality Control | `/qc/anomalies`, `/qc/charts`, `/qc/summary`, `/qc/technicians` | |
| Analytics | `/research/*` (live), `/dashboard/charts` (live), `/analytics/*` | `/analytics/*` reads static artifact files, not the database. Live screens must not use it. |
| Data Import | `/intake/*` (inspect, preview, batches, commit, revisions) | |
| Reports | `/reports/datasets`, `/reports/export/{dataset}` | CSV only. No PDF endpoint. |
| Research Assistant | `/literature/*` (documents, query, status) | |
| Decision Support | **None that the frontend can use** | `autonomous_agent.py` has diagnostics and a watchdog, but no decision-support endpoint. |
| Users, settings, audit | `/admin/users`, `/admin/roles`, `/organizations/me`, `/audit/events`, `/audit/event-types` | No settings or preferences endpoint. |

### Defects found

Frontend, fixed in this restructure:

1. **`DecisionSupportPage` calls two endpoints that do not exist** (`GET /predictions/{id}/decision-support`,
   `POST /predictions/{id}/decision`; predictions are mounted at `/predict`). The page can only show an error.
   The Prediction page's "Decision support" button leads to it.
2. **Case detail's "Download PDF" calls `GET /cases/{id}/download-pdf`, which does not exist.** The button can
   only fail. Print (`window.print()`) works and stays.
3. **The logo import is the wrong case.** `AppLayout` imports `../pages/icon.png`; the tracked file is
   `src/pages/icon.PNG`. Windows resolves it; a Linux build fails.
4. **`ProtectedRoute` compares raw role strings** while the sidebar uses `normalizeRole()`. A role the
   sidebar accepts (e.g. "lab technician" → embryologist) can be bounced by the route guard.
5. **One 1.36 MB bundle.** No route-level code splitting.

Backend, recorded and **not** changed (out of scope):

6. **`normalize_pc_result` in `backend/scripts/ingest_et_data.py` (deleted on 14 November 2026) tests `"pregnant" in s` first**, so a source
   value of "Non Pregnant" or "Not Pregnant" would be stored as **Pregnant**. The current cleaned CSV only
   contains `Open`, `Pregnant`, `Recheck` and blank, so no stored row is affected today; any new source that
   writes "Not Pregnant" would be.

7. **One stored transfer that fails `ETTransferBase`'s validators turns its whole page of `GET /transfers/` into a
   500**, with no CORS headers, so the browser reports "server unreachable". In the QA copy, 1,200 of 1,682 rows fail
   (mostly synthetic rows with numbers in `pc2_result`; one real-looking row has PC1 dated before its transfer).
   `/cases` and the `/dashboard/*` aggregates do not validate rows and are unaffected. The frontend reads the
   transfer list with `fetchAllPagesIsolating()` (`src/lib/api.ts`): a failed page is re-read in pages of 10, then 1,
   so only refused rows are lost, and a banner states how many and roughly where. Verified against the known answer
   on the QA copy: 482 loaded, 1,200 refused, no duplicates, order kept.

Environment:

8. CLAUDE.md gives `ovulite:ovulite_dev_password@127.0.0.1:5432/ovulite` and PostgreSQL 18. This machine runs
   PostgreSQL 17 and that password is refused. The SQLite fallback (`backend/ovulite_local.db`) has one user
   and no clinical rows. Screens were therefore built against the typed schemas, not exercised against real
   data, until a working `DATABASE_URL` is supplied.

### QA setup used for screenshots

A copy of an earlier session's throwaway QA cluster (PostgreSQL 17, database `ovulite_dev` at revision
`018_embryo_ai_assessment`, 1,682 transfers including the synthetic `New_Records_*` rows) was started on port 55442,
with the backend on 8010 and the frontend on 5176 (`VITE_API_URL=http://127.0.0.1:8010`). It has no OPU, IVF,
pregnancy-check or site rows, so those screens were checked in their empty states. Numbers in screenshots from it are
not programme figures.

---

## 3. Route map

Old `/app/*` URLs redirect to the new paths.

| New route | Screen | Old URL |
|---|---|---|
| `/dashboard` | Dashboard | `/app` |
| `/activity` | Activity & tasks | — |
| `/farms`, `/farms/:id` | Farms (sites + farm locations) | — |
| `/clients`, `/clients/:id` | Clients | — |
| `/animals`, `/animals/new`, `/animals/:id` | Animal registry | — |
| `/orders`, `/orders/:id` | Client orders — planned | — |
| `/insemination`, `/insemination/:id` | Artificial insemination — planned | — |
| `/opu`, `/opu/new`, `/opu/:id` | OPU sessions | `/app/opu-ivf` |
| `/lab` | Laboratory board & inventory | `/app/laboratory` |
| `/lab/batches`, `/lab/batches/:id` | IVF batches | — |
| `/lab/oocytes` | Oocyte assessment & IVM | `/app/oocyte-processing` |
| `/embryos`, `/embryos/:id` | Embryos | — |
| `/recipients`, `/recipients/:id` | Recipients | — |
| `/treatments` | Synchronisation | `/app/synchronization` |
| `/treatments/protocols` | Protocol schedules | `/app/protocol-schedules` |
| `/transfers` | Transfer records | `/app/cases` |
| `/transfers/manage` | Edit transfer records | `/app/data-entry` |
| `/transfers/new` | New transfer | `/app/data-entry/new` |
| `/transfers/:id` | Transfer detail | `/app/cases/:id` |
| `/transfers/:id/edit` | Edit transfer | `/app/data-entry/:id` |
| `/pregnancy`, `/pregnancy/calendar`, `/pregnancy/:id` | Pregnancy monitoring | `/app/pregnancy-diagnosis` |
| `/ai/pregnancy-prediction` | Pregnancy prediction | `/app/predictions` |
| `/ai/embryo-grading` | Embryo grading | `/app/embryo-grading` |
| `/ai/model-performance` | Model performance | `/app/model-performance` |
| `/quality`, `/quality/issues` | Quality control | `/app/lab-qc` |
| `/assistant` | Research assistant | `/app/literature` |
| `/intelligence` | Decision support — planned | `/app/predictions/:id/decision-support` |
| `/analytics` (+ `/lab`, `/et`, `/pregnancy`, `/farms`, `/technicians`, `/research`) | Analytics | `/app/analytics`, `/app/research` |
| `/reports` | Reports & export | `/app/reports` |
| `/data/import` | Data import | `/app/intake` |
| `/settings`, `/settings/users` | Settings, users & sites | `/app/admin` |
| `/audit` | Audit log | — |

---

## 4. Pregnancy outcome terminology

Facts from `docs/dataset/ovulite_cleaned_et_data.csv` (523 rows): `1st PC Result` is `Open` 340, `Pregnant`
136, blank 45, `Recheck` 2. `target_pregnant` codes `Open` as 0 and `Pregnant` as 1; blank is missing. The
dashboard counts `Open` as a resolved outcome (`backend/app/api/dashboard.py`). So in this programme
**`Open` is the recorded word for a negative check**, as in common bovine usage, and blank is the
genuinely unresolved case.

The spec uses "Open" for *unresolved*. Using both meanings would put one word on screen for two opposite
states. The frontend therefore maps, in one place (`src/lib/pregnancy.ts`):

| Recorded value | Shown as | Counts in pregnancy rate |
|---|---|---|
| `Pregnant` | Pregnant | numerator and denominator |
| `Open`, `Not Pregnant`, `Non Pregnant`, `Negative` | Not pregnant (recorded term shown) | denominator |
| blank / null | No result yet | excluded |
| `Recheck` | Needs review | excluded |
| `Lost`, abortion | Pregnancy lost (the earlier positive stays in the history) | per check stage |

The original recorded value is always shown next to the interpreted one.

---

## 5. Feature matrix

*Connected*: the screen reads (and, where it says so, writes) the live API. *Partial*: connected, but part of
what the spec describes has no backend. *Planned*: no backend; the screen explains what exists and what is
missing, and shows nothing else. **No screen uses demo data**: there are no fixtures anywhere in the frontend.
The same table is live in the app under Settings → What is live, generated from `src/app/navigation.ts`.

| Module | Routes | Status | Reads | Writes | Notes |
|---|---|---|---|---|---|
| Dashboard | `/dashboard` | Connected | `/dashboard/*`, counts | — | Farm and dates now come from the topbar. Programme-records strip from `/dashboard/charts`, so the page has one pregnancy rate. |
| Activity & Tasks | `/activity` | Connected | `/dashboard/operations`, `/vet/schedule`, transfers, `/audit/events` (admin) | — | |
| Farms & Clients | `/farms`, `/farms/:id`, `/clients`, `/clients/:id` | Partial | sites, transfers, recipients, OPU | — | No farm or client entity in the backend: registered sites and recorded farm names are listed separately, never merged. Client = the `customer_id` on transfers. |
| Animal Registry | `/animals`, `/animals/:id`, `/animals/new` | Connected | donors, sires, recipients, `/lab/donors/{id}/summary`, embryos, OPU, IVF | `POST /donors/`, `/sires/`, `/recipients/` | Review step; success only on 201. |
| Client Orders | `/orders`, `/orders/:id` | Planned | — | — | No orders backend. |
| Artificial Insemination | `/insemination`, `/insemination/:id` | Planned | — | — | No insemination backend. |
| OPU Sessions | `/opu`, `/opu/:id`, `/opu/new` | Connected | `/opu-sessions`, `/lab/opu-sessions/{id}/processing`, IVF | `POST /opu-sessions/` | Counts checked as the API checks them before review. |
| IVF Laboratory | `/lab`, `/lab/batches`, `/lab/batches/:id`, `/lab/oocytes`, `/lab/manage` | Connected | `/lab/board`, `/ivf-batches`, embryos | existing lab board and OPU & IVF editor | Non-lab roles land on the batch list. Stage rates only over batches recording both counts. |
| Embryos | `/embryos`, `/embryos/:id` | Connected | `/embryos`, `/lab/embryos/{id}/timeline`, transfers | — | Embryos made from the transfer sheet are labelled "recorded at transfer". |
| Recipients & Treatments | `/recipients`, `/recipients/:id`, `/treatments`, `/treatments/protocols` | Connected | recipients, evaluations, enrolments (all statuses), checks | existing synchronisation and protocol pages | |
| Embryo Transfers | `/transfers`, `/transfers/:id`, `/transfers/new`, `/transfers/:id/edit`, `/transfers/manage` | Connected | `/transfers`, `/cases/{id}`, outcome chain, case timeline | existing transfer form | **The spec's step-by-step new-ET wizard was not built**; the existing single form is kept. Detail falls back to `/cases/{id}` when `/transfers/{id}` refuses a row. |
| Pregnancy Monitoring | `/pregnancy`, `/pregnancy/calendar`, `/pregnancy/:id`, `/pregnancy/diagnosis` | Connected | transfers, outcome chain | existing check recorder | Recorder no longer preselects "Pregnant". Calendar window dates are computed, not booked. |
| Pregnancy Prediction | `/ai/pregnancy-prediction`, `/ai/model-performance` | Connected | `/predict/*` | prediction runs, outcomes | Existing pages; organisation name now from the API. |
| Embryo Image Grading | `/ai/embryo-grading` | Connected | `/grade/*` | grading runs | Existing page. In the QA copy the grading model reports itself untrained; Settings shows this. |
| Quality Control | `/quality`, `/quality/issues` | Connected | `/qc/*`, transfers, recipients, donors | — | Issue queue is computed; resolving an issue is not stored (no backend). |
| Research Assistant | `/assistant` | Connected | `/literature/*` | document upload | Existing page. |
| Decision Support | `/intelligence` | Planned | — | — | The old page called endpoints that do not exist and was removed. |
| Analytics | `/analytics` + `/lab`, `/et`, `/pregnancy`, `/farms`, `/technicians`, `/research` | Connected | transfers, OPU, IVF, `/research/*` | — | Overview is the existing page. Sections give rate, 95% interval and the dashboard verdict; never ranked by raw count. |
| Reports | `/reports` | Connected | `/reports/*` | — | CSV export (existing). No PDF backend. Every new table also exports its filtered rows as CSV. |
| Data Import | `/data/import` | Connected | `/intake/*` | commit | Existing page. |
| Users & Roles | `/settings/users` | Connected | `/admin/*`, `/laboratories` | users, sites | Existing page. |
| Settings | `/settings` | Partial | `/organizations/me`, model info | — | No self-service profile edits or notification preferences in the backend. |
| Audit Logs | `/audit` | Connected | `/audit/events`, `/audit/event-types` | — | Admin only, server-paged. |

## 6. Running it

```bash
# Backend: DATABASE_URL is required (see CLAUDE.md); without it the app silently uses an empty SQLite file.
cd backend && DATABASE_URL="postgresql://…/ovulite" ./venv/Scripts/python.exe -m uvicorn app.main:app --port 8000
# Frontend on 5174, pointing at that backend (VITE_API_URL defaults to http://localhost:8000)
cd frontend && npm run dev
```

Checks run before every commit on this branch: `npx tsc -p tsconfig.app.json --noEmit`, `npx vite build`, and
`npx eslint` on the files the phase added (the rest of the repo has older lint errors, untouched).

## 7. QA notes

- Screenshots were taken with headless Chrome over the DevTools protocol against the QA copy described in §2, at
  1440 px and 390 px. No screen scrolls horizontally at 390 px.
- Every sidebar link was opened signed in as admin, researcher, veterinarian and viewer. None is refused; the
  write pages a role lacks (`/animals/new` for researcher and viewer, `/opu/new` for all but lab and admin) are.
  Changed by PLAN step 2.1 (10 November 2026): a viewer now sees no staff screen and is sent to `/welcome`, and a
  veterinarian is refused the laboratory screens (OPU, IVF, embryos, quality control).
- `fetchAllPagesIsolating()` was checked against the known answer on the QA copy: 482 rows load, 1,200 are
  reported refused, with no duplicates and order kept.
- Contrast was measured with a script first checked on known pairs (21:1, 4.48:1): sidebar text 10.6:1, labels
  5.0:1, badge text 4.8–7.1:1.
- Found during QA and fixed: status badges rendering untinted (Tailwind purged classes built at runtime), the
  sidebar going light under `[data-theme="dark"]`, duplicate React keys in the issue queue, and the transfer
  list failing outright on one invalid row.
- Not exercised against real programme data: the documented PostgreSQL credentials do not work on this machine.
  Run the same pages against the real database before relying on any number.

## 8. Not built

- The spec's new-ET wizard (recipient → preparation → embryo → procedure → review). The existing form is kept.
- Backends for client orders, artificial insemination, decision support, issue resolution, profile edits and
  notification preferences. Their screens say so.
- PDF export (no endpoint). Print uses the browser.
- In-app navigation blocking for unsaved forms: the app uses `BrowserRouter`, which has no `useBlocker`, so the
  new forms warn on tab close or reload and ask before Cancel, but not on a sidebar click.
