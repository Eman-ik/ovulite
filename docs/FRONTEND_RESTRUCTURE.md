# Frontend restructure

Branch `refactor/frontend-restructure`, started 2026-10-25 from `feat/admin-laboratory-ordinal-grading` (`56cf6be`).

This file records what the restructure found, what it decided, and what each screen actually does. It is
updated at the end of every phase. The target design is the *OVULITE — Complete Frontend Master
Specification* (the "spec"); where this file and the spec disagree, this file says why.

Frontend only. No backend, database, migration or dataset file is changed by this work.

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

6. **`normalize_pc_result` in `backend/scripts/ingest_et_data.py` tests `"pregnant" in s` first**, so a source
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

*Implemented*: the screen exists. *Connected*: it reads (and, where stated, writes) the real API.
*Demo*: shows labelled fixture data. *Planned*: no backend; the screen says so and does nothing else.

Filled in at the end of each phase.
