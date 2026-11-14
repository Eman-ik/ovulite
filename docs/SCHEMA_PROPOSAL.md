# Schema proposal: pooled OPU, undated outcomes, CL precision, clients and farms

**Status: approved on 14 November 2026 (DEC-94), built one change at a time in the suggested order.** **All four are built** (migrations `020_cl_measure_precision`, `021_opu_session_donors`, `022_undated_outcomes`, `023_clients`, 14 and 15 November 2026). Alembic head today: `023_clients`. The migration numbers in the sections below were written when the head was 018.

The numbers below come from the `OVULITE_DATASETS/` import into the isolated development database (931 transfers
from `docs/dataset/ET Summary.ods`, imported 2026-10-30; report in
`OVULITE_DATASETS/_audit/import_runs/2026-10-30_postgres_first_import.md`). Each section names
what the current schema cannot hold, what is lost because of that, and how to change it.

| # | Change | What the current schema loses | Migration | Risk |
|---|---|---|---|---|
| 1 | Several donors per OPU session | 136 pooled sessions and 136 IVF batches are not imported | **Built: 021**, new table, `donor_id` nullable | Medium: per-donor statistics need a counting rule (decided: each donor, flagged) |
| 2 | Calving and loss records without a date | 12 of 13 losses and all 10 calvings are not imported, so the live birth count is 0 | **Built: 022**, nullable date + `date_basis` | Medium: period views must say what they leave out |
| 3 | CL size to 0.01 mm | 10 CL sizes are stored rounded (10.25 becomes 10.3) | **Built: 020**, NUMERIC(5,1) to (5,2) | Low |
| 4 | Clients, and farms that belong to them | 28 clients on 592 transfers exist only as text in case metadata; the Clients page shows 3 groups | **Built: 023**, `clients` table + foreign keys | Medium: 6 clients are ambiguous and must not be merged |

They are independent and can be approved one at a time. Suggested order: 3, 1, 2, 4 (smallest first).

---

## 1. Several donors per pooled OPU session

### Today

- `opu_sessions.donor_id` is `NOT NULL`, a single foreign key to `donors`.
- `OVULITE_DATASETS/opu_session_donors.csv` links 274 sessions to their donors: 138 have one donor and **136 have
  two** (the lab pooled two cows' oocytes, recorded as e.g. `612+2/4`).
- The importer holds back every pooled session, because the schema cannot store one: 135 for pooling, plus 2 with
  no OPU date (one of them is also pooled). 137 sessions are imported and 137 held.
- **136 IVF batches** are held back because their session is. Only 27 IVF batches are in the database.
- 2 transfers come from a pooled session. The register gives their donor as `612+2/4`, so their embryo has no single
  donor, and `embryos.donor_id` is correctly empty.

### Proposal

New table `opu_session_donors`:

| Column | Type | Notes |
|---|---|---|
| `organization_id` | INTEGER NOT NULL, FK `organizations` | `OrganizationScopedMixin`; every query filters it |
| `opu_id` | INTEGER NOT NULL, FK `opu_sessions` ON DELETE CASCADE | |
| `donor_id` | INTEGER NOT NULL, FK `donors` | |
| `position` | SMALLINT NOT NULL | order as recorded (1, 2, …) |
| `donor_tag_as_recorded` | VARCHAR(100) | the register's text, kept verbatim |
| `oocytes_recovered` | INTEGER NULL | per donor **only if recorded**; pooled sessions usually record the total |
| `notes` | TEXT NULL | |

Primary key `(opu_id, donor_id)`, unique `(opu_id, position)`, index `(organization_id, donor_id)`.

`opu_sessions.donor_id` becomes **nullable** and means "the donor, when there is exactly one". It is kept, not
dropped, so existing single-donor code keeps working. Session totals (`oocytes_recovered`, grades) stay on
`opu_sessions`. They are not split between donors, because nothing records how they split.

Rejected alternative: keeping `donor_id NOT NULL` and storing the first donor. It credits one cow with oocytes that
partly came from another, and every per-donor yield would be wrong without saying so.

### Migration `021_opu_session_donors` (built 15 November 2026)

1. Create the table.
2. Backfill one row (`position` 1) per existing session from `opu_sessions.donor_id`, copying `organization_id`.
3. `ALTER TABLE opu_sessions ALTER COLUMN donor_id DROP NOT NULL`.
4. Optional database guard that a session and its donors share an organization: a composite FK
   `(donor_id, organization_id)` → `donors (donor_id, organization_id)`. That needs a unique constraint on that pair in
   `donors`, which is cheap because `donor_id` is already unique.

**Downgrade** refuses if any session has more than one donor. Otherwise it restores `NOT NULL` and drops the table.

**As built.** Step 4's composite foreign key is not added: the central guard (`app/services/tenancy.py`) already
refuses a donor row whose session or donor belongs to another organization, on every flush. A listener
(`app/models/opu_session_donor.py`) gives a session saved with a `donor_id` and no donor rows its row, so code that
writes one donor (the case intake, tests) keeps working. The importer finds a session again by its set of donors
and its date, which is unique for all 272 dated sessions: 135 pooled sessions, 270 donor rows and 134 IVF batches
were added to the development database, the repeat import inserted nothing, and the 2 undated sessions and their
2 IVF batches stay held. The donor filters (session list, dashboard, donor summary, the lab's donor table) count a
pooled session whole for each donor and say so; both OPU forms take a second donor ("Pooled with"), so an edit
keeps both. Tried on a copy of the development database (up, import twice, downgrade refused while pooled
sessions exist), on a fresh database as CI builds it, and up-down-up on an empty one.

### Code impact

- **Schemas:** `OPUSessionCreate` accepts `donor_ids: list[int]` (1 or more; `donor_id` still accepted for one).
  `OPUSessionUpdate` is a standalone model, so the field must be added there too or a PUT silently drops it.
  Responses add `donors: [{donor_id, tag}]` and `pooled: bool`.
- **`api/dashboard.py`:** the donor filter (`OPUSession.donor_id == f.donor_id`, lines 213 and 230) and the breed
  filter (`_apply_breed(q, OPUSession.donor_id, …)`) become `EXISTS` over the association table. The joins at
  lines 205, 980 and 995 load `donors` instead of `donor`.
- **`api/ivf_batches.py`:** `opu_donor_tag` becomes a list, or a joined label like `612 + 2/4 (pooled)`.
- **`api/lab.py`:** the session list loads donors through the new relationship.
- **Frontend:** `OPUIVFPage` shows `s.donor_tag ?? s.donor_id` in three places. It gets a "pooled" label with both
  tags, and the new-session form gets a multi-select.
- **Importer:** the pooled hold rule becomes an insert. That adds about 135 sessions; the undated ones stay held
  (see 2). The 136 IVF batches are then re-checked against their own rules.

### Decision needed before building

**How should pooled sessions count in per-donor statistics?** Options: (a) leave them out of per-donor yields and
show them separately; (b) count the session for each donor, flagged. Splitting the totals between donors would be
invented data. Recommendation: (a).

**Decided on 14 November 2026: (b)** (DEC-94, SRS OI-6). A donor's figures include each pooled session the donor was part of, flagged
as pooled; the session's totals are never split between its donors.

---

## 2. Calving and pregnancy-loss records without a date

### Today

- `calving_records.calving_date` is `NOT NULL`. `outcome` is one of `Live Birth`, `Stillbirth`, `Abortion`, at most
  one row per transfer. A pregnancy loss is a `calving_records` row with outcome `Abortion` (migration 013).
- The register records **13 losses**. One has a date and is imported. **12** give only an age, e.g. `Abort 152 days`
  or `Abort at 185 Day`.
- The register records **10 calvings** (8 `Calved`, 2 `Stillbirth`), **none with a date**.
- So the database holds 1 calving record. The 22 undated outcomes exist only in `case_metadata.data` as recorded
  text. This is why the dashboard treats live births as missing data rather than zero (CLAUDE.md).

### Proposal

On `calving_records`:

| Change | Detail |
|---|---|
| `calving_date` → NULL allowed | a missing date stays missing |
| add `date_basis` VARCHAR(20) NOT NULL DEFAULT `'recorded'` | CHECK in (`'recorded'`, `'not_recorded'`) |
| add `recorded_as` VARCHAR(200) NULL | the register's text verbatim, e.g. `Abort 152 days` |
| add CHECK | `(calving_date IS NOT NULL) = (date_basis = 'recorded')` |

**No date is estimated.** `et_date + 152` would look like a recorded date, and nothing marks it as a guess. If an
estimate is ever wanted, it should be a separate, labelled column.

**Open question for the vet team:** in `Abort 152 days`, is 152 days of gestation or days since transfer? Today
`gestation_days` is computed in `api/vet.py:461` as `calving_date − et_date`, which is days since transfer. Until
the vet team answers, the number stays in `recorded_as` and `gestation_days` stays empty.

The same gap exists for pregnancy checks: `pregnancy_followups.csv` has 185 checks with no date, and
`pregnancy_checks.check_date` is `NOT NULL`. That is out of scope here, but the same pattern would apply.

### Migration `022_undated_outcomes` (built 15 November 2026)

1. Add `date_basis` with default `'recorded'`, so every existing row is correct immediately. Add `recorded_as`.
2. Drop `NOT NULL` on `calving_date`. Add the CHECK.
3. No existing row changes. The importer then adds up to 22 rows (12 `Abortion`, 8 `Live Birth`, 2 `Stillbirth`),
   subject to its existing checks.

**Downgrade** refuses while any row has `calving_date IS NULL`. Those rows can be deleted first and re-imported
later from the dataset.

**As built.** `date_basis` is set by the server from the date and is not accepted from a caller (sending it is a
422), so no request can claim a recorded date it did not send; an edit that adds, moves or removes the date moves
the basis with it and recomputes or clears the gestation. The importer added 12 losses (`Abortion`), 8 `Live
Birth` and 2 `Stillbirth`, each with `recorded_as` and no date; the repeat import inserted nothing. An undated
outcome frees the recipient like a dated one (DEC-87). Live births are counted against the transfer's date, so an
undated birth still falls in its period; the dashboard funnel's live-births stage gives no conversion and says how
many pregnancies have an outcome recorded, because most calvings are not. The owner's answer on "Abort N days"
was "days after the transfer", but the two records checked against it were already open at their second check, so
it stays an open question (OI-9) and no gestation is computed. ET 459 ("Dead (200 days of Pregnancy)") is imported
as written; the owner said it is pregnant, and that answer is applied with the other review answers (PLAN 5.4).
Tried on a copy of the development database, on a fresh database as CI builds it, and up-down-up on an empty one.

### Code impact

- **`api/vet.py` create and update:** compute `gestation_days` only when a date exists. Accept `date_basis` and
  `recorded_as`, and add them to `CalvingRecordUpdate`.
- **`api/case_timeline.py:50`:** an undated outcome is shown as "date not recorded" and is ordered last, not
  dropped.
- **`api/dashboard.py:646-656` (live births):** counts `outcome == 'Live Birth'` and does not read the date, so
  undated births count in all-time views. In a date-filtered view, a row with no date cannot be placed in the
  period. The UI must then say "N calvings without a date are not in this period". The funnel's live-birth step and
  its "steepest drop" text need revisiting, because live births stop being an all-zero column.
- **Frontend:** `calving_date` becomes `string | null` in `lib/types.ts`, and `PregnancyDiagnosisPage`,
  `PregnancyPages` and `TransferDetailPage` render the null.
- **Not affected:** the 46 transfers flagged `pc1_pregnant_pc2_open` stay review flags. They are **not** losses
  until the vet team says so.

---

## 3. CL-size precision

### Today

- Migration: `et_transfers.cl_measure_mm NUMERIC(5,1)`. Model: `mapped_column()` with no precision. The API accepts
  any `Decimal` from 0 to 50.
- 885 transfers have a CL size. **10 are recorded to 0.01 mm**, and PostgreSQL rounds them silently on insert: 10.25
  → 10.3, 10.37 → 10.4, 8.15 → 8.2, and 7 more (`stored_rounded` in the import report). SQLite does not round, so
  the tests pass either way.
- None of the 10 crosses a dashboard CL bin edge (10, 15, 18, 20, 22, 25 mm), so no chart changes. The model is not
  affected either: training reads `docs/dataset/ovulite_cleaned_et_data.csv`, not the database.

### Proposal

`NUMERIC(5,2)`: 0.01 mm resolution with room to 999.99, well past the 50 mm validator. Declare `Numeric(5, 2)` on
the model, so that a schema built with `create_all` matches the migration.

The same audit found 9 other columns where the model declares no precision and the migration does:

| Column | Database |
|---|---|
| `bc_score` | NUMERIC(4,2) |
| `donors.birth_weight_epd`, `sires.birth_weight_epd` | NUMERIC(6,2) |
| `predictions.probability`, `predictions.confidence_lower`, `predictions.confidence_upper` | NUMERIC(5,4) |
| `embryos.ai_viability` | NUMERIC(5,4) |
| `anomalies.metric_value`, `anomalies.baseline_value` | NUMERIC(8,4) |

None of these loses recorded data today. They need **model-only** declarations, with no migration. There are also 50
nullability drifts (mostly `created_at`/`updated_at`: nullable in the database, `NOT NULL` in the model).
`users.organization_id` is the reverse. Aligning those is a separate, later migration, run after checking that no
`NULL` exists.

### Migration `020_cl_measure_precision` (built 14 November 2026)

1. `ALTER TABLE et_transfers ALTER COLUMN cl_measure_mm TYPE NUMERIC(5,2)`. 931 rows, so the table rewrite is
   instant.
2. Backfill the 10 values from the import report's `stored_rounded` list, **only where the current value still
   equals the stored rounded value**, so a later manual edit is never overwritten. Run it through the ORM with an
   actor in `Session.info`, so the audit trail records the change.

**Downgrade:** back to NUMERIC(5,1). PostgreSQL rounds the 10 values again.

Tests: add one test on the PostgreSQL CI job (`.github/workflows/test.yml` already starts one). It stores 10.25 and
reads back 10.25. SQLite cannot catch this.

**As built.** Two changes from the steps above. The backfill reads the value as recorded from `case_metadata.data`
(`cl_size_mm`), which the importer keeps, because the import report is not in the database; and it writes its audit
rows itself (shaped like the listener's, with the migration as actor), because a migration has no signed-in session.
The view `vw_et_features` depends on the column, so the migration drops it and recreates it unchanged. Also built:
the API refuses a third decimal instead of letting the database round it; it sends a size without the zeros the
column adds (18, not 18.00); the transfer form and the estimate form take 0.01 mm steps; the model-only
declarations above are made. Checked on a copy of the development database first (up, down, up with one value
edited by hand, which was kept), then on a fresh database built from the migrations and the importer (the repeat
import inserted nothing). The live check `test_dr_1_cl_size_is_stored_to_a_hundredth_of_a_millimetre` runs on CI's
PostgreSQL.

---

## 4. Clients, and the farms that belong to them

### Today

- **There is no client table.** `et_transfers.customer_id` VARCHAR(50) holds the register's *customer* column, which
  has 3 values: `DZF` on 918 transfers, and two Karachi buyers on 13.
- The register's *client* is a different field: 35 clients in `clients.csv`, 28 of them on 592 transfers. It is
  kept only as text in `case_metadata.data` (`client_id`, `client_as_recorded`).
- The Clients page (`features/farms/ClientsPages.tsx`) groups transfers by `customer_id`, so it shows **3 groups,
  not 28 clients**.
- **Farms** are rows in `laboratories` with `site_type` `Farm` (11 sites from `farms.csv`). `farm_location` is also
  free text on transfers, recipients and OPU sessions.
- **Donors have no farm column.** Tags repeat across farms (tag 600 is at two), so the importer writes the farm into
  `donors.tag_id` (`600 (Farm name)`) to keep the animals apart. `uq_donors_org_tag_id` would otherwise reject them.
- **6 clients are ambiguous** ("may be the same client as …"). They are imported as `ambiguous_client` review flags
  and **must not be merged without the vet team**.
- In the data, each client uses one farm, and each farm has at most one client. Client orders (20) and order lines
  (379) are out of scope here.

### Proposal

New table `clients` (`OrganizationScopedMixin`):

| Column | Type | Notes |
|---|---|---|
| `client_id` | SERIAL PK | |
| `organization_id` | INTEGER NOT NULL | |
| `code` | VARCHAR(50) NULL | the dataset id (`CLI-…`); unique per organization when set |
| `name` | VARCHAR(200) NOT NULL | as recorded; **not** unique, because ambiguous names stay separate rows |
| `also_recorded_as` | TEXT NULL | spellings seen in the register |
| `contact_name`, `contact_phone`, `contact_email` | NULL | personal data: see access below |
| `active` | BOOLEAN NOT NULL DEFAULT true | |
| `notes` | TEXT NULL | |

New foreign keys, all nullable:

- `et_transfers.client_id` → `clients`. `customer_id` stays as the customer *as recorded*. It is a different field,
  so it is not repurposed.
- `laboratories.client_id` → `clients`: the client that owns a `Farm` site. A client can own several sites.
- Phase 2, separately approved: `donors.farm_id` → `laboratories`, with uniqueness moved to
  `(organization_id, farm_id, tag_id)` and the farm taken out of `tag_id`. That rewrites 385 donor tags, so it gets
  its own migration and review.

### Migration `023_clients` (built 15 November 2026)

1. Create `clients`. Add the two FK columns with indexes.
2. Backfill from `clients.csv`: 35 rows, the 6 ambiguous ones as separate rows with their notes. Then set
   `et_transfers.client_id` for the 592 transfers from `case_metadata.data.client_id`. Then set
   `laboratories.client_id` for the 9 farms whose client is recorded.
3. Report: rows linked, rows left unlinked, ambiguous clients untouched.

**Downgrade:** drop the FKs and the table. `case_metadata` still holds the original text.

**As built.** Step 2's backfill is done by the importer, which reads `clients.csv`, rather than by the migration:
a migration does not read dataset files, and CI builds its database the same way. Links a later migration added
(`et_transfers.client_id`, `laboratories.client_id`) are filled on rows already in the database when they are
empty, without `--fill-missing`; a link that differs is still reported. On the development database: 35 clients,
592 transfers and 9 farms linked, the repeat import inserting nothing. The six clients that may be another client
are separate rows; the owner's answers (for example Ahmad = Ahmed Masood) are applied with the other review
answers (PLAN 5.4). `/clients` is read by staff and changed by administrators; contact details are blank for
everyone but administrators. The Clients page and the analytics rate by client group by client, with the customer
column kept as recorded. Phase 2 (`donors.farm_id`) is not done: it needs its own approval.

### Code impact

- **New `/clients` router.** It is organization-scoped: every query filters `organization_id`, including joins,
  because the mixin does not.
- **Contact fields:** visible to roles that manage clients. Viewers and researchers see only the name.
- **Transfer schemas:** `ETTransferCreate` and `ETTransferUpdate` gain `client_id`. Without it in the standalone
  Update model, a PUT drops it silently. Responses add `client_name`.
- **Clients page:** group by `client_id`, show ambiguous clients with their flag, and keep "customer as recorded" as
  its own column.
- **Importer:** maps the client and farm instead of holding them back.

---

## Testing and rollout, for every change

- Run each migration on a copy of the development database (`.devdb/`, port 15460, DEC-65), then
  `verify_schema`-style comparison against the models, then the importer twice (second run must insert nothing).
- Backend suite on SQLite **and** the PostgreSQL CI job (precision and `NOT NULL` only show on PostgreSQL).
- Organization-isolation tests for every new table and route (pattern: `tests/regression/test_cross_organization_references.py`).
- `npx tsc -p tsconfig.app.json --noEmit` and `npx vite build` for the frontend changes.

## Questions for the vet team

1. Pooled sessions in per-donor statistics: leave out and show separately (recommended), or count for each donor?
2. `Abort 152 days`: days of gestation, or days since transfer?
3. The 6 ambiguous clients: keep separate (the default), or confirm which are the same client?
