# Role and permission matrix (current version `ba9126e`)

## Roles in the system

The `ck_users_role` CHECK constraint and `CANONICAL_ROLES` define seven roles:

| Abbreviation | Role |
|---|---|
| A | `admin` |
| OA | `organization_admin` |
| E | `embryologist` |
| V | `veterinarian` |
| ET | `et team` (a legacy alias that behaves exactly like veterinarian) |
| R | `researcher` |
| Vw | `viewer` |

## Method

1. **Route inventory.** For each of the 192 routes, the `require_role(...)` sets were read from FastAPI's resolved dependency tree.
2. **Test accounts.** One synthetic user was created for each role in organization 1 of the scratch database. A second organization was created through anonymous `register-organization`, with its own admin and veterinarian.
3. **Backend calls.**
   - **No token:** every protected route was called without a token.
   - **Denied (role, route) pairs:** every one was called with an empty body. The role check runs before the handler, so nothing could be written. The expected result was 403.
   - **Allowed `GET`s:** every one was called. Allowed writes were not called (so no training, import or QC job was started), except for explicit synthetic create, edit and delete tests.
4. **Browser.** Every frontend route was opened in headless Chrome as admin, embryologist, veterinarian, researcher and viewer.

**Evidence files:**
- `evidence/rbac_sweep_current.json`: all calls.
- `evidence/role_matrix_current.csv`: the full route × role grid.
- `evidence/auth_probes_current.json`.
- `evidence/screens/current_<role>_routes.json` plus screenshots.

## Results at a glance

| Check | Result |
|---|---|
| Protected routes without a token | **179 / 179 → 401** |
| Role checks (1,008 calls, every role × every route it may `GET` or may not call) | **1,008 / 1,008 matched the declared role sets**: no 403 where access is declared, no 2xx where it is not |
| Role read from the database, not the token | A validly signed token claiming `admin` for a viewer → **403** |
| Role change takes effect | Demoted embryologist → viewer; the old token on `POST /donors/` → **403 immediately** |
| Deactivated user | Existing token → 403; refresh → 401; login → 403 |
| Cross-organization reads by id | **0 leaks** across every `GET`/`PUT`/`PATCH`/`DELETE` by id (organization B admin and veterinarian vs organization 1's real and synthetic ids) |
| Cross-organization writes by reference | **Leaks:** OPU session, IVF batch, embryo and protocol log can point at organization 1's records (S-03) |
| Cross-organization aggregate reads | **Leaks:** `/analytics/*` (S-02); `/organizations/{id}/members` and `/invitations` for any `admin` (S-01) |

The original version gave the same 1,008/1,008 and 179/179 results (`evidence/rbac_sweep_original.json`). Its role sets are identical. The security changes in the current version were made inside handlers: `/auth/register`, `/auth/seed` and the agent routes.

## Backend matrix (route groups)

✔ = the role passes the backend role check. Read = `GET`, write = `POST`/`PUT`/`PATCH`/`DELETE`. Row counts are numbers of routes.

| Router | Kind | Routes | A | OA | E | V | ET | R | Vw |
|---|---|---|---|---|---|---|---|---|---|
| `/admin` (users, roles) | read | 3 | ✔ | ✔ | — | — | — | — | — |
| `/admin` | write | 4 | ✔ | ✔ | — | — | — | — | — |
| `/audit` | read | 2 | ✔ | ✔ | — | — | — | — | — |
| `/organizations/{id}/members`, `/invitations` | read | 2 | ✔ | ✔ | — | — | — | — | — |
| `/organizations/{id}/invitations` | write | 1 | ✔ | ✔ | — | — | — | — | — |
| `/organizations/me` | read | 1 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/api/autonomous-agent` | read | 5 | ✔ | — | — | — | — | — | — |
| `/api/autonomous-agent` | write | 5 | ✔ | — | — | — | — | — | — |
| `/donors`, `/sires`, `/embryos`, `/opu-sessions`, `/ivf-batches` | read | 10 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/donors`, `/sires`, `/embryos`, `/opu-sessions`, `/ivf-batches` | write | 15 | ✔ | ✔ | ✔ | — | — | — | — |
| `/lab` (board, inventory, timeline) | read | 5 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/lab` (IVM, oocyte grades, embryo status, observations) | write | 6 | ✔ | ✔ | ✔ | — | — | — | — |
| `/recipients`, `/transfers`, `/protocols`, `/protocol-logs`, `/technicians` | read | 10 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/recipients`, `/transfers`, `/protocols`, `/protocol-logs`, `/technicians` | write | 15 | ✔ | ✔ | — | ✔ | ✔ | — | — |
| `/vet` (evaluations, checks, calving, outcome chain, retention, board) | read | 8 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/vet` | write | 13 | ✔ | ✔ | — | ✔ | ✔ | — | — |
| `/laboratories` | read | 3 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/laboratories` | write | 3 | ✔ | ✔ | — | — | — | — | — |
| `/cases`, `/case-timeline` | read | 3 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/dashboard` | read | 11 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/analytics` | read | 10 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/analytics/run` | write | 1 | ✔ | ✔ | — | — | — | — | — |
| `/qc` | read | 4 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/qc/run` | write | 1 | ✔ | ✔ | — | — | — | — | — |
| `/research` | read | 4 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/reports` (datasets, **CSV export**) | read | 2 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/predict` (model info, history, performance) | read | 3 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/predict/pregnancy` (run a prediction) | write | 1 | ✔ | ✔ | ✔ | ✔ | ✔ | — | — |
| `/predict/{id}/selection`, `/outcome` | write | 2 | ✔ | ✔ | — | ✔ | ✔ | — | — |
| `/grade` (model info, assessments) | read | 2 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/grade/embryo`, `/embryo-with-heatmap`, `/similar-cases` | write | 3 | ✔ | ✔ | ✔ | ✔ | ✔ | — | — |
| `/grade/upload`, `/grade/embryo/{id}` (store a grade) | write | 2 | ✔ | ✔ | ✔ | — | — | — | — |
| `/intake` (canonical import) | read | 4 | ✔ | ✔ | ✔ | ✔ | ✔ | — | — |
| `/intake` | write | 4 | ✔ | ✔ | ✔ | ✔ | ✔ | — | — |
| `/import` (legacy file import, reports) | read + write | 5 | ✔ | **—** | ✔ | — | — | — | — |
| `/literature` (status, documents) | read | 2 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/literature/documents`, `/seed` | write | 2 | ✔ | ✔ | ✔ | — | — | — | — |
| `/literature/query` | write | 1 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| `/health/*`, `/metrics`, `/auth/me` | read | 5 | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |

### Explicit synthetic create, edit and delete per role

The results are status codes for create, then edit, then delete. Each role created its own synthetic record, then edited and deleted it.

| Role | Donor (lab-side) | Recipient (ET-side) | Technician (ET-side) |
|---|---|---|---|
| admin | 201 / 200 / 204 | 201 / 200 / 204 | 201 / 200 / 204 |
| organization_admin | 201 / 200 / 204 | 201 / 200 / 204 | 201 / 200 / 204 |
| embryologist | 201 / 200 / 204 | 403 / 403 / 403 | 403 / 403 / 403 |
| veterinarian | 403 / 403 / 403 | 201 / 200 / 204 | 201 / 200 / 204 |
| et team | 403 / 403 / 403 | 201 / 200 / 204 | 201 / 200 / 204 |
| researcher | 403 / 403 / 403 | 403 / 403 / 403 | 403 / 403 / 403 |
| viewer | 403 / 403 / 403 | 403 / 403 / 403 | 403 / 403 / 403 |

## Frontend matrix

These are pages that render the in-place "Your role does not have access" panel. Every other page in the 55-route list rendered with data. The data comes from `evidence/screens/current_<role>_routes.json`.

| Page group | A / OA | E | V / ET | R | Vw |
|---|---|---|---|---|---|
| Dashboard, activity, animals, recipients, farms and clients, OPU and lab lists and detail, embryos, transfers (view), pregnancy worklist and detail, quality, assistant, settings, planned pages | ✔ | ✔ | ✔ | ✔ | ✔ |
| Register animal (`/animals/new`) | ✔ | ✔ | ✔ | denied | denied |
| Lab data entry (`/lab/manage`, `/lab/oocytes`, `/opu/new`) | ✔ | ✔ | denied | denied | denied |
| AI embryo grading (`/ai/embryo-grading`) | ✔ | ✔ | **denied** (API allows grading for V/ET) | denied | denied |
| Transfer entry and edit, treatments, protocols, pregnancy diagnosis | ✔ | denied | ✔ | denied | denied |
| Analytics (7 pages) | ✔ | **denied** (API allows) | **denied** (API allows) | ✔ | **denied** (API allows) |
| Pregnancy prediction | ✔ | ✔ | ✔ | ✔ (view only) | denied |
| Model performance | ✔ | denied | denied | ✔ | denied |
| Reports and export | ✔ | ✔ | ✔ | ✔ | **denied** (API allows export) |
| Data import | ✔ | ✔ | ✔ | denied | denied |
| Users, audit log | ✔ | denied | denied | denied | denied |

Denied pages per role: admin 0, embryologist 16, veterinarian 14, researcher 14, viewer 25. No page logged a console error for any role, and no page rendered blank. The only failing API call was `/vet/transfers/1863/outcome-chain` (400), on a synthetic transfer; see the functional audit.

## Where the UI and the API disagree

The backend is the real control, and it was checked independently of the UI. The UI is stricter in six places, so a user can get through the API what the screen hides:

| Data / action | UI (`frontend/src/lib/roleRoutes.ts`) | API | Effect |
|---|---|---|---|
| Analytics (`/analytics/*`) | Only A, OA, R (`canViewAnalytics`) | **Every role** | E, V, ET, Vw can read analytics directly. Combined with S-02, so can any tenant |
| CSV export (`/reports/export/*`) | Viewer: `canExportReports: false` | **Every role** | A self-registered viewer can export every transfer, embryo and OPU session |
| Embryo grading | V/ET: `canGradeEmbryos: false` | V, ET may call `/grade/embryo`, `/embryo-with-heatmap`, `/similar-cases` | API wider than the UI |
| Research views | Gated by `canViewResearch` | `/research/*` open to every role | API wider than the UI |
| Legacy import | — | `/import/*` allows A and E but **not OA** | Inconsistent with every other admin rule |
| Dashboard data-quality panel | `canViewAllData` | `/dashboard/data-quality` open to every role | API wider than the UI |

## Role-model questions to settle (need approval)

1. **Does `admin` differ from `organization_admin`?** Today they are the same, except that `admin` passes the cross-organization check in the organizations router (S-01), and only `admin` can use the agent and `/import`. An `organization_admin` can create an `admin` (S-09).
2. **Should viewers and self-registered users export and read analytics?** If not, put `require_role` on `/reports/export/*` and `/analytics/*` to match the UI.
3. **The deep-dive specification for Modules 0/4/5/7 describes three roles** (admin, technical staff, viewer/researcher); the shared repository has seven. The role model is still an open decision with the repository owner.
