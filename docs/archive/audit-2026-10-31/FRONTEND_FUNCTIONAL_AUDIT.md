# Frontend functional audit

## How this was tested

- **Browser:** headless Chrome 1440×900, driven over the DevTools protocol by `evidence/tools/fe_audit.mjs`.
- **Servers:**
  - current frontend (`ba9126e`): Vite dev server on 127.0.0.1:5175, backend on :8012, database `ovulite_audit`;
  - original frontend (`56cf6be`): :5176, backend :8013, database `ovulite_audit_base`.

  Both databases are scratch copies of the 931-transfer development database.
- **Runs:**
  - **Current version:** all 55 routes in the route list (54 frontend routes plus one followed detail link) as admin, embryologist, veterinarian, researcher and viewer.
  - **Original version:** 25 routes, as admin.
  - **UI flows (current):** sign-up, wrong and correct login, and logout through the real forms.
- **Recorded per page:**
  - final URL, headings and a text excerpt;
  - table rows and chart count;
  - every failed API call;
  - console errors and uncaught exceptions;
  - whether the access-denied panel showed;
  - a screenshot.

  The data is in `evidence/screens/<version>_<role>_routes.json`, plus 330 PNGs.
- **How "visually verified" is used here:**
  - **Looked at by eye:** 15 screenshots, through contact sheets. Current: dashboard, animals, transfer detail, lab, pregnancy, QC, transfer analysis, pregnancy prediction, reports, login error, viewer access-denied, decision support. Original: dashboard, decision support, lab QC.
  - **Everything else:** checked through the DOM evidence above (rendered text, rows, charts, errors), not by eye.
- **Not tested:**
  - image upload for embryo grading;
  - CSV import commit;
  - each form's every field;
  - mobile widths;
  - dark theme.

**Caveat on the data.** The scratch database also contained synthetic records added by the security tests. The dashboard's default window ends on the latest transfer date. Two synthetic transfers dated 2026-10-01 therefore moved that window, and the default-window KPIs on screenshots show those 2 records (for example a 100% "Pregnancy Rate"). On the real database the latest ET is in May 2026.

## Overall result (current version)

| Measure | Admin | Embryologist | Veterinarian | Researcher | Viewer |
|---|---|---|---|---|---|
| Routes opened | 58 views (55 routes + 3 follow-throughs) | 58 | 58 | 58 | 58 |
| Rendered with content | all | all | all | all | all |
| Access-denied panel | 0 | 16 | 14 | 14 | 25 |
| Console errors / uncaught exceptions | 0 | 0 | 0 | 0 | 0 |
| Failed API calls | `503 /predict/model-info` (before the model artifact was copied in), `400 /vet/transfers/1863/outcome-chain` | 400 outcome-chain | 400 outcome-chain | 400 outcome-chain | 400 outcome-chain |
| Unknown URL | `/no-such-page` → redirected to `/` (landing) | | | | |
| Legacy URL | `/app/predictions` → `/ai/pregnancy-prediction` | | | | |

## Screen by screen (current version, admin unless noted)

| Screen | Route | Works? | What was seen | Issues |
|---|---|---|---|---|
| Landing | `/` | Yes | Hero and scroll story; no API calls | — |
| Sign-up | `/signup` | Yes | Form → `POST /auth/register` 201 → `/login` | Terms link is a dead button. Account is active at once (S-04) |
| Login | `/login` | Yes | Wrong password → message; right → role landing page | **"Forgot password?" is a dead button** |
| Logout | Account menu | Yes | `POST /auth/logout` 204; tokens cleared; → `/login` | Refresh token still valid server-side (S-05) |
| Dashboard | `/dashboard` | Yes | KPIs, "Today" operations, programme record counts (387 donors, 631 recipients, 139 OPU, 29 IVF, 933 embryos and transfers, PC1 265 / 656, including 2 synthetic of each), 30 charts, filters | **68 API calls on load.** Default window anchored to the latest ET date (see F-03). `503 /predict/model-info` while no model artifact exists |
| Activity & tasks | `/activity` | Yes | 20 task rows | — |
| Animal registry | `/animals` | Yes | 1,063 animals (donors, sires, recipients), search, column picker, CSV export | Loads **all** transfers (10 × 100) in the browser to compute counts |
| Animal profile | `/animals/donor-386`, `/animals/sire-44` | Yes | Profile header and history | — |
| Register animal | `/animals/new` | Yes (form) | Form renders | Submission not exercised |
| Recipients | `/recipients`, `/recipients/630` | Yes | List of 25 per page; detail | — |
| Farms & clients | `/clients` → `/clients/DZF`; `/farms` → `/farms/loc-DayZee Farms` | Yes | Client and farm detail with 5 charts | Clients are free-text `customer_id` (only 3 values); see the schema proposal |
| Client orders | `/orders` | **Placeholder** | "PLANNED MODULE": honest, with no fake data | — |
| Artificial insemination | `/insemination` | **Placeholder** | "PLANNED MODULE" | — |
| Laboratory | `/lab` | Yes | Today's board, production workflow (474 oocytes → 300 cleaved → 99 blastocysts → 933 embryos → 931 transferred), embryo bank | "Mature (IVM): n/a, never recorded": honest |
| OPU & IVF batches | `/lab/manage`, `/opu`, `/opu/138`, `/opu/new` | Yes | Lists, detail, new-session form | Pooled (two-donor) sessions are absent: 136 not importable (schema) |
| Oocytes & IVM | `/lab/oocytes` | Yes | 1 row | No IVM data in the source |
| IVF batches | `/lab/batches`, `/lab/batches/28` | Yes | 27 batches imported (136 more held back, pooled) | — |
| Embryos | `/embryos`, `/embryos/932` | Yes | List and detail | — |
| Embryo grading | `/ai/embryo-grading` | Renders | Upload area, similar-case search | **Upload not tested.** The grader artifact is absent (`/grade/model-info` trained=false) |
| Transfers | `/transfers`, `/transfers/932`, `/transfers/manage`, `/transfers/new`, `/transfers/932/edit` | Yes | List with a data-issue filter; detail with procedure, embryo, recipient, pregnancy follow-up; edit and new forms | Synthetic transfers without an ET number show "Transfer record N" |
| Treatments & protocols | `/treatments`, `/treatments/protocols` | Yes | Synchronization and protocol schedules | — |
| Pregnancy monitoring | `/pregnancy`, `/pregnancy/932`, `/pregnancy/calendar`, `/pregnancy/diagnosis` | Yes | Worklist with status chips (PC1 28.8% = 265 / 921, including 2 synthetic; real: 263 / 919 = 28.6%), calendar, record checks | — |
| Quality control | `/quality`, `/quality/issues` | Yes | "Computed from 933 transfer records of your organization, read from the database"; EWMA and CUSUM charts; issue queue (39 rows) | Alerts have no acknowledge or resolve lifecycle |
| Analytics | `/analytics` + 6 tabs | Yes | Tabs compute in the browser from transfer records | **The overview tab reads the static pipeline (482 transfers); the other tabs read the database (921 with a result)** (F-05) |
| Pregnancy prediction | `/ai/pregnancy-prediction` | Yes | Form, stats tiles, decision-support disclaimer | Without a model: "Request failed with status code 503… need the backend running", which blames the wrong thing. With a model: **fixed-width "confidence" band; explanation names absent features** (F-04). The "Observed Pregnancy Rate" tile has no n |
| Model performance | `/ai/model-performance` | Yes | "No model artifact available"; with the model, ROC-AUC 0.489, "not distinguishable from chance" | Honest |
| Reports & export | `/reports` | Yes | Date range plus 3 CSV downloads, server-generated and organization-scoped | Viewer is denied in the UI, but the API serves the export (S-04) |
| Research assistant | `/assistant` | Renders | Question box, evidence panel | **Corpus is empty (0 documents)**; answers have no citations; the local LLM is disabled |
| Decision support | `/intelligence` | **Placeholder** | "PLANNED MODULE … Nothing here is simulated", listing what exists and what is needed | Honest. The agent API exists, but no UI uses it |
| Data import | `/data/import` | Renders | Mapping wizard, template download | Commit not exercised |
| Settings | `/settings` | Yes | Account, organization, interpretation rules, "which parts are live" | States that there is no self-service password change: honest |
| Users | `/settings/users` | Yes | 33 rows (includes audit users) | — |
| Audit log | `/audit` | Yes | 100 rows | — |

## Functional findings

| ID | Severity | Finding | Evidence | Fix |
|---|---|---|---|---|
| F-01 | MEDIUM | **A calving dated less than 150 days after the ET is accepted on write, then breaks every read of that transfer.** `POST /vet/transfers/{id}/calving` saved the row but returned 500 (response validation). From then on `/vet/transfers/{id}/outcome-chain` → 400 on every transfer page. A user who retries creates duplicates | Synthetic transfers 1863 / 1864; `rbac_sweep_current.json` → `synthetic_chain`; browser `api_errors` | Validate gestation on input (`CalvingCreate`) or make the response tolerate stored values (the same pattern as the `ETTransferBase` fix) |
| F-02 | MEDIUM | **An embryo can be transferred twice**, and **a 2031 ET date is accepted** | Live: second transfer of the same embryo → 201; `et_date 2031-01-01` → 201 (both deleted afterwards) | Check embryo status on transfer; bound dates |
| F-03 | MEDIUM | **The default dashboard window follows the latest ET date.** One mistyped future date moved it to 2030-10-04 – 2031-01-01, which hid every real record | `/dashboard/kpis` → `date_from`/`date_to` before and after F-02's test record | Anchor to today, or ignore future-dated rows |
| F-04 | MEDIUM | **The prediction output overstates what it knows.** The "confidence interval" is the probability ± fixed noise (σ = 0.05), not uncertainty. The plain-language explanation names `fresh_or_frozen__Frozen` and `cl_side__Right` for a Fresh, Left case. The model itself is at chance (ROC-AUC 0.489), which the page does state | `ml/train_pipeline.py:297-312`; `ml/predict.py:215-232`; live `POST /predict/pregnancy` | Drop the interval or compute a real one; explain only the features present in the case |
| F-05 | MEDIUM | **The Analytics overview and its tabs disagree.** The overview (`/analytics/*`, static CSV: 482 transfers, 28.94%) sits next to tabs computed from the database (921 with a result, 28.8%) | `features/analytics/AnalyticsPage.tsx:236-248`; page excerpts | Compute the overview from the database (also fixes S-02) |
| F-06 | LOW | **Dead controls:** "Forgot password?" on login; terms link on sign-up | `LoginPage.tsx:130-133` | Remove them, or build the flows |
| F-07 | LOW | **The access-denied panel claims the server enforces the same rule.** For reports, export and analytics it does not | `components/common/states.tsx:104` | Fix the API (S-04) or the text |
| F-08 | LOW | **The 503 message on the prediction page blames the backend**, not the missing model artifact | Page excerpt, `/ai/pregnancy-prediction` | Show the API's `detail` |
| F-09 | LOW | **Heavy pages.** The dashboard makes 68 requests on load; animals and transfers fetch all transfer pages | `api_calls` in `current_admin_routes.json` | Server-side aggregation and pagination |
| F-10 | LOW | **The research assistant has no corpus** in this database; questions return no citations | `/literature/documents` total 0 | Load the licensed corpus (`/literature/seed`) after approval |
| F-11 | INFO | **No frontend tests exist** | `frontend/package.json` | Add a smoke test of the 55 routes, like this audit's script |

## Original frontend (`56cf6be`), admin

| Screen | Route | Result |
|---|---|---|
| Dashboard | `/app` | Renders: KPIs, 30 charts, filters. `503 /predict/model-info` (no artifact) |
| Case records | `/app/cases`, `/app/cases/932` | Render |
| Data entry | `/app/data-entry`, `/new`, `/932` | Render (list, new and edit forms) |
| Intake | `/app/intake` | Renders |
| Laboratory | `/app/laboratory` | Renders; **React console warning: missing `key` in `LaboratoryPage` list** |
| OPU & IVF, oocyte processing, embryo grading | `/app/opu-ivf`, `/app/oocyte-processing`, `/app/embryo-grading` | Render |
| Synchronization, protocol schedules, pregnancy diagnosis | `/app/synchronization`, `/app/protocol-schedules`, `/app/pregnancy-diagnosis` | Render |
| Predictions | `/app/predictions` | Renders; 503 (no artifact) |
| **Decision support** | `/app/predictions/932/decision-support` | **Broken:** the only content is "Request failed with status code 404". It calls `/predictions/932/decision-support`, which does not exist |
| Lab QC | `/app/lab-qc` | Renders **482 records** from the static CSV (not the 931 in the database) |
| Analytics, model performance, research, literature, reports, admin | `/app/...` | Render |
| Unknown URL | `/app/no-such-page` | → `/` |

**What changed for users between the two versions:**
- **New screens:** the animal registry, farms and clients, activity, audit log, settings, the data-quality issue queue, and analytics tabs.
- **Fixed:** QC now reads the organization's records; Decision Support is an honest placeholder instead of a 404.
- **Lint:** clean (it had 34 problems).
- **Unchanged:** the prediction and analytics-overview issues.
