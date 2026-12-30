# Ovulite — working notes

Bovine IVF / embryo-transfer platform. FastAPI + SQLAlchemy 2.0 + PostgreSQL backend,
React 19 + TypeScript + Vite + Tailwind frontend, Python ML.

## Running it

Full setup, the development database, checks and Docker: **`docs/RUNNING.md`**. The project documents (idea, SRS,
architecture, decisions, status, plan, test plan, deployment, data protection) are indexed in `docs/README.md`; follow
its change rule when editing any of them. How the system fits together: `docs/ARCHITECTURE.md`.

The backend reads `DATABASE_URL` from its environment and **refuses to start** if it is unset or the database
cannot be reached. It used to fall back silently to an empty local SQLite file (REL-11). The test suite gives the
app a throwaway file of its own in `tests/conftest.py`, whatever the shell says, so it never touches `.devdb`.

```bash
# Backend — the DATABASE_URL is not optional, and neither is ENVIRONMENT (PowerShell: `. .\dev-env.ps1` sets both)
cd backend && ENVIRONMENT=development DATABASE_URL="postgresql://ovulite_dev:$(cat ../.devdb/app.pw)@127.0.0.1:15460/ovulite_dev" \
  ./venv/Scripts/python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- `ENVIRONMENT` must be `development`, `test` or `production`; the API refuses to start without it rather than
  assume development (the test suite sets `test` in `tests/conftest.py`). Production also refuses a missing,
  published (placeholder, Jenkinsfile, CI) or under-32-character `SECRET_KEY`. Scripts that import
  `app.auth.security` (`scripts/seed_dev_accounts.py`) need it too.

- Frontend dev server: **port 5174** (`npm run dev` in `frontend/`).
- Postgres runs on the host, not in Docker. Docker Desktop runs here since 17 November; only the demo stack uses it
  (DEC-107).
- PostgreSQL **17** is installed (`C:/Program Files/PostgreSQL/17/bin/`, including `pg_dump.exe`); there is no 18
  directory. Its service on 5432 is not the project's database and rejects the documented `ovulite_dev_password`.
- **The development database is the PostgreSQL cluster in `.devdb/`** inside this folder: port **15460**, 127.0.0.1
  only, holding the OVULITE_DATASETS import (931 transfers). The whole folder is ignored by git. `.devdb/README.md`
  has start/stop, the password files and how it was built. Work only in this folder (docs/DECISIONS.md DEC-55, DEC-65).
- **Nothing is written outside this folder** (DEC-93, the owner's warning of 14 November): not `../`, not the user's
  Downloads, not `%TEMP%`. Temporary scripts and logs go in `.work/` (ignored through `.git/info/exclude`); a headless
  browser gets an explicit download folder under `frontend/e2e/out/` (`Page.setDownloadBehavior`), or Chrome saves
  into the user's Downloads, and its profile goes in `e2e/out/` too. The backend tests set `tempfile.tempdir` and
  pytest's basetemp to `backend/.test-tmp/` (`tests/conftest.py`); until 14 November both landed in `%TEMP%`.
- Do not use ports from 49152 up for local servers: Windows reserves ranges there after a reboot (55460 was taken
  this way, and `bind` then fails with "Permission denied"). Check `netsh interface ipv4 show excludedportrange protocol=tcp`.
- On Windows, never pipe `pg_ctl start` into another command: the pipe stays open and the shell waits for ever.
- Revision `002_organization_tenant_foundation` is 34 characters and Alembic's default `alembic_version.version_num`
  is VARCHAR(32), so `alembic upgrade head` used to fail on every fresh PostgreSQL database. `alembic/env.py` now
  creates that table as VARCHAR(64), or widens a narrower one, before migrating. Tested on a fresh database, on one
  left at 001 by the old code, and on one already at head. SQLite never showed it (no length limits).
- Logins: `admin` / `lab_tech` / `et_tech` / `test_vet` / `researcher` / `test_viewer`, password `ovulite2026`. The
  `.devdb` database has only `admin` (created at first start); `backend/scripts/seed_dev_accounts.py` adds the others.
  `/auth/login` takes **form-encoded** fields, not JSON. These are development logins only: with
  `ENVIRONMENT=production` no first admin is created unless `OVULITE_INITIAL_ADMIN_PASSWORD` (12+ characters) is set,
  and `/auth/seed` and `/auth/google/mock` are refused. `/auth/google/mock` has no button and is off everywhere
  unless `OVULITE_ENABLE_DEMO_GOOGLE=true`.
- **Matching (Module 11, DEC-152, migration 056).** `app/services/matching.py`: the pool needs no model; `recommend()` refuses unless `model_verdict`
  says the served model beats chance. Never weaken that gate, and never rank by anything else and call it a recommendation. The one exception is the demo's
  labelled model, for its estimates and ranking (DEC-157, `app/services/demonstration.py`, `OVULITE_DEMO_MODEL`, `scripts/train_demo_model.py`; since 3 December `scripts/train_all_data_model.py`, DEC-162): never named by another stack. A choice records no transfer. The shortlist shows each estimate as **Match: n%** (the pair's
  estimate; never a separate compatibility score).
- **View as a role, emailed links (DEC-153, migration 057).** `app/auth/view_as.py`: the request's user is then a copy belonging to no session; a
  write, or a flush that changes a record, is refused. `mailer.configured()` decides whether a link is offered. The app refuses to start on a migration
  it does not expect (`system_status.refuse_unexpected_schema`): migrate `.devdb` (after a backup) when a migration is added. The browser checks run
  under production's CSP (`deploy/Caddyfile`, read by `serve-dist.mjs`); `e2e/a11y.mjs` and `e2e/load.mjs` check every screen. A chart row's verdict is
  `tone`, never `role`: Recharts puts `role` on the shape as ARIA.
- **Each write has a screen (DEC-154, migration 058).** `test_every_write_has_a_screen.py` fails on a write operation no screen calls (or list it there
  with the reason). A saved record is corrected or voided with `components/common/CorrectRecord.tsx` where it is shown (closed until opened; it sends
  only what changed, with the version). A form offers no retired technician, protocol or animal. Never invent options for an empty list.
- **Every written field keeps a limit (DEC-151).** Limits are `app/schemas/rules.py` (`Written`, `RecordDate`, `Count`, ...), on `*Create`/`*Base`,
  never on an answer; `app/services/column_limits.py` refuses on every flush what a column cannot hold; an uncaught `IntegrityError` or
  `DataError` answers 409 or 422, never 500. `test_input_rules.py` fails on a request text, date or number with no limit. A screen shows a
  refusal with `apiErrorDetail()`, which names the field. Tests' tags fit their columns (a tag is 50 characters).
- **Leads and client codes (DEC-171, migration 060).** A visitor's message is a lead (farm required; city, animals, breed, service, pregnancies); Messages is a table with **Make client** (`POST /consultations/inquiries/{id}/client`) and Delete; consultation requests have no screen. A client's code is CL-n, given on every flush by `app/services/client_codes.py`, never written by a request; the dataset's own id is `clients.source_code`, which the importer matches. Phase 1 of the owner's order-driven flow (10 December).
- **The order's spine (DEC-172, migration 061).** A new order's code is CO-<year>-<nn>, given by `app/services/order_codes.py` (never by a request). `app/services/order_spine.py`: the client's animals named on a new order are found or registered on its farm and make its lines (one per donor, else per sire, else one); breeds are the `breed` controlled list, a new one added only from an order (`new_breeds`, `added_for_order_id`); `storage_months` is 0 (not frozen) or 6 to 36. OPU sessions and IVF batches take an optional `order_line_id` (`check_lab_link()`), a batch its session's, embryos their batch's. Phase 3 is DEC-174; phase 4 is DEC-175 and DEC-176 (done).
- **Starting an order (DEC-173, migration 062).** `POST /orders/{id}/start` (administrators) sets `planned_start_on` and optional `assigned_to_id` and makes a New order In progress; PUT refuses New→In progress. `app/services/order_start.py` `due()` is the worklist's `orders_to_start` until a record serves the order; `for_the_bell()` (`GET /notifications/orders`) rings only the chosen person's bell (everyone's who works if none; administrators' too once overdue). A plan change carries no correction reason (popped before `note_corrections()`).
- **Hand-offs (DEC-174).** `app/services/order_handoffs.py`: `steps()` (IVM and IVF, embryos, transfer, from the records; proposed days) feed the worklist's `order_steps` and the bell; a step is its team's (the order's chosen person if of that team). `check_recipient_breed()` and `follow_embryo()` run on every transfer save that sets the embryo or recipient. Forms fill from `GET /orders/open-lines` (`OrderLineSelect` `onPick`); the transfer form takes `?embryo=`.
- **Confirmation and handover (DEC-175, migration 063).** The commitment is a pregnancy confirmed at PC2: a new order's `delivered_basis` is "Second check" unless given, and "delivered" in `order_progress` shows as **Confirmed (PC2)**. `app/services/order_deliveries.py`: `hand_over()` (only the order's confirmed records, each once; Completed once handed over reach the number ordered), `void_handover()` (with a reason; reopens as a correction), `refuse_unlinking()` (unlinking or voiding a handed-over transfer), `history()` (`GET /orders/{id}/history`, from the records with the audit trail's who). PC1 and PC2 rows carry `order_code`.
- **Shortfall, leftovers, storage ends (DEC-176, migration 064).** `app/services/order_follow_up.py`, steps worked out from the records (never stored) and added to `order_handoffs.steps()`: `shortfall()` (confirmed + awaiting + ready below the number ordered) and `choose()` (`POST /orders/{id}/shortfall`: Frozen embryos, or Another OPU with a day, refused while the order's work is in the laboratory); `leftovers()`, `discard_leftovers()` (reason "Client: no storage, CO-…", `LEFTOVER_PREFIX`, which the client report reads) and `tell()` when `storage_months` is 0; `storage_ending()` (30 days). Its days are proposed (the vet team). The client report lists handovers and discards.
- **Nothing gets stuck (DEC-180).** A fresh embryo becomes Frozen only by `POST /embryos/{id}/freeze` (`embryo_bank.freeze()`: day, method, storage end from its order, refused on a 0-month order); a status change to Frozen is refused and `move()` places only a frozen embryo (create a brought-in frozen embryo as before). `order_follow_up.no_usable_oocytes()` and `no_embryos()` (a recorded 0, never a blank) close the IVF and embryos steps and free the shortfall. `order_start.unstarted()`: one OPU to start per donor line (a pooled session counts for each donor), bell key `start:<order>:<line>`; the shortfall waits for them.
- **The order's gaps, phase 1 (DEC-181).** Messages' **New order** (`/orders?lead=<inquiry>`, a lead with a client) opens the order form filled from the message, saving nothing. An insemination order's start link is `/insemination?new=1&order=&line=&day=`, the form filled; `POST /inseminations/` takes `order_line_id` (`order_spine.check_insemination_line()`). `order_handoffs` lists `handover:<order>` (administrators) while a confirmed pregnancy of an In progress order begun here (`started_at`: Start order, or `order_spine.begun()` on its first line or record; `started_by_id` only for Start order) is not handed over; an order imported In progress gets none. `POST /vet/results` takes `reason` null: only a change to a recorded result or date needs one.
- **An order ends cleanly (DEC-182, migration 065).** `Closed` (partly delivered, `close_reason`) beside Completed and Cancelled; reopened only as a correction. Cancelling or closing calls `order_ending.end()`: every embryo of the order still in the programme is in `embryo_fates` (Keep only for a frozen one never thawed; else Discard), its open planned transfer cancelled; `open_embryos` on the order's answer. A new order needs `pregnancies_ordered` (1+); `order_start.start()` refuses an order with no line. The OPU operator is required on the screen only (owner to decide).
- **A lead has a life (DEC-183, migration 066).** A lead is New, Contacted, Client (only by Make client; stays) or Declined (`decline_reason`); a change sends `from_status` (409 if changed since). `app/services/lead_matches.py`: phone (last 10 digits), email, farm against clients and other leads (`same_as`, `may_be_client`); Make client on a match is 409 `possible_duplicate` unless `?confirm_duplicate=true`. The bell and home count New. Consultation requests keep Open/Handled.
- **Recipients for an order (DEC-184, migration 067).** `recipient_evaluations.order_line_id` (optional; `order_recipients.check_evaluation_line()`: open order, not insemination, the order's recipient breed); a plan's order is its embryo's (no column) and `plan_transfer()` checks the breed too (`breed_refusal()`, one rule with the transfer). The order's answer has `recipients`; `/matching?order=` (`GET /matching/order/{id}`, `/matching/embryos?order_id=`, `recipient_ids` on candidates) opens Matching on the order; Matching's gate and ranking are unchanged.
- **Speed and long lists (DEC-185).** `fetchAllPages()` reads a list's pages six at a time (`PAGES_AT_ONCE`). `order_handoffs.steps()` is kept per organization until the audit trail's highest id or the day changes (at most 120 s): a record the steps read must be in `AUDITED_TABLES`, and `tests/conftest.py` clears the cache for every test; callers get a copy. A form's select of more than 25 animals or frozen embryos takes a finder (`FindInList` with `useFind()`), the select itself unchanged.
- **Edge cases (DEC-186, migration 068).** Production refuses to start without `TZ`, or at UTC unless `OVULITE_ALLOW_UTC=true` (`server_clock.check()`). A plan whose recipient is gone carries `recipient_gone` and the bell's `plan_recipient_gone` group (vets and admins); never cancel it for them. A failed transfer is `follow_up_lost_reason = 'Failed'` on the transfer's day: word it with `transfer_labels.lost_text()`, count it as `failed_transfer`, and it is `failed` on its order. `order_spine.check_breed_change()` holds an order's breeds to its work.
- **Polish (DEC-187, migration 069).** Client orders are in the vet's and the lab's menus. A tank is named by `tank_name()` (`lib/tankName.ts`, one rule). **Client told** keeps `leftover_told_way` and `leftover_told_text` (the words for administrators only). `/lab/manage` holds IVF batches only: OPU sessions are recorded on `/opu/new` and corrected or voided on `/opu/:id`.
- **Embryo codes (DEC-188, migration 070).** An embryo's code is EM-<year>-<nnnn>, given by `app/services/embryo_codes.py` on every flush (never by a request). Name an embryo by it, never by `#id`: `embryoName()` / `useEmbryoNames()` (`lib/embryoNames.ts`), `EmbryoLink` with no children, `embryo_codes.label()` on the server.
- **Where an order stands (DEC-189).** `app/services/order_stepper.py` `steps()` (`GET /orders/{id}/steps`, `OrderStepsPanel` on the order's page): each line's steps from the records (done with day and who from `_creators`, now, waiting, ended with the record's reason), never stored.
- **The bell, lighter (DEC-190, migration 071).** `BellOrders` groups an order's steps on one card and folds steps overdue over `OLD_OVERDUE_DAYS` (14); **Seen** clears one item. What each person cleared is `bell_marks` (`GET`/`PUT /notifications/seen`, its own router, open to every staff role and the researcher; not audited: it would end the steps cache); the browser's copy is the only one while viewing as a role.
- **Who the bell tells (DEC-197).** Only work the person can do: pregnancy checks ring the veterinarian's bell (`/notifications/checks` is AV, never the embryologist), and the administrator's bell is `BellOrders` with `oversees` (one card per order, overdue checks as `check:<order>`) plus new messages (`BELL_WAITING`); no quality alert, review flag or dashboard alert there. `NeedsReview` takes `correctedWith`, the permission that corrects the record. The demonstration's scores go in an `InfoTip` beside **Experimental**: keep that word beside every estimate and ranking, never a panel. The home greets with no name.
- **Only the order's breed (DEC-198).** A form opened for an order lists animals through `ofOrderBreed()` (`lib/orderBreed.ts`): the order's breed and the one
  chosen, or all with a note when none of that breed is registered. The server refuses another breed only for a recipient (transfer, plan, evaluation).
- **Issue queue and heat (DEC-199).** `/quality/issues`: the embryologist's is IVF batches only (`labIssues()`), each opening `/lab/manage?edit=<id>`; list only what that role can correct on a
  screen. The heat day and estrus date are one fact: a form that takes one fills the other with `lib/heatDates.ts`.
- **The bell empties (DEC-200).** Every successful write fires `SAVED_EVENT` (`lib/useReloadOnSave.ts`) and the bell reads again; opening an item or its order's page marks it seen; `orderKey()`
  brings an undone step back when overdue and each further week. "Due" and "overdue" are late steps: the system has no payments.
- **Shortfall from the client's bank (DEC-201).** `client_frozen()` (`order_follow_up.py`): the client's frozen embryos no order holds and no plan reserves; choosing Frozen embryos makes as many
  as needed the order's. Never offer another order's embryo.
- **Off the usual route (DEC-202).** More steps in `order_handoffs`: `planned:`, `inseminate:`, `culture:`, `freeze:`, `recipients:`, `not_started:`. `order_follow_up.planned()` (open plans) counts as on the way;
  `_needed()` is what the order still needs; an insemination order's shortfall has one remedy and `choose()` refuses it. `field_checks.check_fresh_age()` (409 `old_fresh_embryo`, `?confirm_old_embryo=true`).
  `role_home.late_leads()` is the bell's `late_messages`. A closed account's work is the team's. `_steps()` works out each order's progress once (`progress()`).
- **Many at once, and what is next (DEC-203).** The availability rules are `_transfer_rule()` and `_insemination_rule()`, read for one cow (`recipient_availability()`) or a herd (`refusals_for()`): change a rule
  there only. `predict(features, explain=False)` for every candidate, explained for the shortlist. `order_progress.progress_of()` reads many orders together. `app/services/order_next.py` is the orders list's
  **Next step** and **Days late**; insemination check days are `insemination_checks.py`. Enter results opens on `due` (the worklist's checks). A wide table becomes cards on a phone with `ov-card-table`, `data-label` and `ov-card-wide` (`index.css`).
- **The number ordered (DEC-204).** While an open order has fewer pregnancies confirmed than ordered (`order_stepper.short_of()`), its second check and handover
  are never done or ended on any line, and the tracking page's stages carry `progress` ("1 of 10"). An order's embryos, one row each: `app/services/order_embryos.py`
  (`embryos` on the order's answer, staff only; never on the tracking page).
- **Possible reasons (DEC-205).** `app/services/possible_reasons.py` (`GET /possible-reasons/`, `/possible-reasons/{transfer_id}`; vets and admins, `canViewPossibleReasons`): on a transfer not pregnant at the first check, or lost later (entered checks or a calving loss; the workbook's PC2 alone is not one),
  what stands out is a rule it breaks (`field_checks.transfer_warnings()`), a group whose whole 95% interval is on the wrong side of the programme's rate (20 results or more), or the technician's group, "worth reviewing", administrators only. Never a cause; every transfer is compared with every one recorded (the owner's choice). The panel is
  `PossibleReasonsPanel` on the transfer's page, the list **Pregnancy checks › Not pregnant** (`/pregnancy/not-pregnant`). Kept until a record changes (`_cache`, cleared by `tests/conftest.py`).
- **The review's remaining items (DEC-206, migration 073).** An early check is asked, never refused (`field_checks.early_check()`: first before 25 days, a pregnancy's second before `SECOND_CHECK_FROM` 55; 409 `early_check`, `?confirm_early_check=true`, `confirm_early` on Enter results). A lab record that does not fit its order: `lab_fit.py`, 409 `lab_mismatch`, `?confirm_mismatch=true`; tests that make the same donor's OPU twice in a day confirm. A pooled donor may serve its own order's line (`opu_session_donors.order_line_id`): ask "which OPU serves this order" only through `opu_lines.serving()`. Steps `unconfirmed:` and `ended:` (a new step kind goes in `WorklistOrderStep.step` and `lib/orderSteps.ts`); `POST /consultations/inquiries/{id}/link-client`; `POST /vet/worklist/close-old` (steps `old` after 14 days).
- **Order tracking (DEC-191, migration 072).** `app/services/order_tracking.py` gives every order a `tracking_code` (TRK-XXXX-XXXX-XXXX, never written by a request; administrators only, `POST /orders/{id}/tracking-code` replaces it). `POST /public/track` (no sign-in, throttled as sign-ins) answers `for_client()`: stages from `order_stepper`, counts from `order_progress`, through response models that name every field; never add a name, tag, ET number, embryo code, lab count, staff, terms or note. `/track` and the landing page's **Track your order** call it. `.devdb` is at 062 (063 to 073 written).
- **Freezing and completing (DEC-192).** `embryo_bank.freeze()`: `check_fresh()` (by `FREEZE_WITHIN_DAYS` 9 after `made_on()`, recorded within `FREEZE_RECORDED_WITHIN_DAYS` 7) and `check_order_for_freezing()` (order In progress, storage set and not 0; no order is allowed). `order_ending.refuse_completing()` before Completed, and `hand_over()` completes only when `in_laboratory()` is empty; steps `remaining:` (lab) and `complete:` (administrators). Name an insemination with `order_progress.insemination_label()`, never its id.
- **A visitor has no account (DEC-150, migration 055).** `signup_open()` (`app/auth/signup.py`, `OVULITE_PUBLIC_SIGNUP`, closed unless
  `true`) gates sign-up, a first Google sign-in and a viewer's sign-in and refresh; the tests, the QA app and CI's live job set it true.
  `POST /public/inquiries` keeps a visitor's question (`public_inquiries`); administrators answer on **Messages**
  (WhatsApp, email). `waiting_for_admin()` counts both kinds. The landing page shows one figure, `/public/results`' rate.
- Accounts and access (owner decisions, 2026-11-01):
  - `/auth/register` (and a first Google or demo-Google sign-in) makes an **inactive viewer awaiting approval** in the
    default organization (`organization_memberships.status = "pending"`). Login answers 403 "waiting for an
    administrator's approval". An admin approves (`POST /admin/users/{id}/approve`, optional role) or rejects it from
    Settings › Users; both are audited. `PUT active=true` is refused for a pending account.
  - **OVULITE runs as one organization** ("Ovulite Default Organization", slug `ovulite-default`, created at first
    start); no other may exist. `/auth/register-organization` returns 410 for everyone, and startup logs a warning if
    the database holds more than one organization. The `organization_id` columns and tenancy checks stay as a safety
    net; tests still build a second organization directly to prove them.
  - `admin` and `organization_admin` are the same role (`ADMIN_ROLES` in `app/auth/dependencies.py`).
  - Analytics (`/analytics/*`) and research views (`/research/*`) are for admins and researchers; exports (`/reports/*`)
    for every role but viewer (`ANALYTICS_ROLES`, `EXPORT_ROLES`), matching `frontend/src/lib/roleRoutes.ts`.
  - **The researcher reads analyses and no record (DEC-146).** `RECORD_ROLES` guards every record router in
    `app/main.py`. Since DEC-193 they read names on screen (analytics, research, the dashboard's filters, the farm filter too);
    `names_hidden(user)` still codes their files (`reports.py`: `coded-transfers` and `analytics` only) and staff filters stay
    the administrators'. Analytics' pages are `features/analytics/explore/`, drawn from `GET /analytics/explore`
    (`app/services/analytics_explore.py`); the dashboard's filters are `app/services/transfer_filters.py`. On screen: `canViewRecords`. The analysis pages read
    counts (`GET /analytics/groups`, `/analytics/laboratory`, `app/services/analysis_groups.py`), never lists of records.
  - PLAN 2.1 (DEC-85): viewers reach no staff endpoint (only `/auth/me`, `/auth/logout`, `/organizations/me`) and
    land on `/welcome`; veterinarians do no lab work (IVF, lab, QC, grading runs; they still read embryos to choose
    one). The OPU is the exception since DEC-178: the vet and the admin record and correct it (`OPU_WRITE_ROLES`), the
    lab reads it (`OPU_READ_ROLES`; screens `canViewOPU`, `canRecordOPU`). Routers are guarded by group in `app/main.py` (`STAFF_ROLES`, `LAB_READ_ROLES`, `ANALYTICS_ROLES`).
    `tests/regression/test_role_access.py` lists every operation with its roles: a new endpoint fails it until you
    decide who may use it and add it there.
  - Account security (PLAN 1.1, migration `019_account_security`, DEC-86): five failed sign-ins lock an account for
    `OVULITE_LOCKOUT_MINUTES` (15); admins unlock from Settings › Users. After an admin's reset the account answers only
    `/auth/me`, logout and `POST /auth/change-password` until a new password is set (`/change-password` screen).
    Passwords: `app/auth/password_policy.py` (10 characters, no common ones) on every path that sets one. The
    `.devdb` database is at 062 (063 to 073 are written, not applied there); its pre-migration backups are in `.devdb/backups/`.
  - Each role's dashboard is decided on the server (`DASHBOARD_SCOPE` in `app/api/dashboard.py`); the screen's copy
    is `buildRoleConfig()` and `features/dashboard/roleScope.ts`. Change them together. Each role's home at the top
    of it is `app/services/role_home.py` (`GET /dashboard/home`, DEC-107 step 12): a figure that cannot be computed
    is None with its reason, never 0, and every figure links to the records it counts.

**Do not kill or restart a server the user is running** without asking first. Ask, or add an
entry to `.claude/launch.json` and use the preview tooling.

## Verification rules

- **Live checks:** `backend/tests/e2e/` (API, every role) and `frontend/e2e/` (every screen, every role) run against a
  running app on `ovulite_qa`, a copy made by `backend/tests/e2e/make_qa_db.py`; they refuse to write anywhere else.
  A requirement not built yet is a *known gap* (strict xfail, or `KNOWN_GAPS` in the walkthrough) naming its PLAN step;
  when one closes, remove the marker and update docs/STATUS.md.
- **The owner's checks:** `scripts/start-qa-app.ps1` starts the app on a fresh QA copy with a login per role, and
  If Windows blocks the build tool (rolldown's native file: neither `vite build` nor the dev server starts), run the
  browser checks against CI's `frontend-dist` artifact served by `frontend/e2e/serve-dist.mjs`; never change the
  security setting.
  `docs/CHECKING.md` says what to try per finished step; `npm run e2e:journeys` (frontend) runs the same journeys in a
  browser. Add each finished step's checks to both.
- **CI** (`.github/workflows/test.yml`) runs on GitHub since 10 November: this branch is pushed, with the owner's permission.
  `Eman-ik/ovulite` was made private on 10 November and was **public again on 3 December** (GitHub's API): Eman made it public for a short time, to use it elsewhere; only Eman can
  change it. `sample_csv/` went on it on 3 December at the owner's word, and again that night with the rebuilt sample (DEC-163) (its names were already there in `OVULITE_DATASETS/` and the workbook, but for three sample clients, two assistants' first names and two sample visitors; no email or phone); since 4 December `demo_data/` too (DEC-166: the demo's database with placeholder emails and phones, every password `ovulite2026`, its models and a loader; clean a newer copy the same way, with `demo_data/cleaning.sql`, before pushing it; since 31 December it is the demo's backup of 28 December, before its update, brought to migration 073 and cleaned, DEC-207); push nothing else with people's names meanwhile. CI installs the newest allowed packages, unlike this machine's venv, which also
  sees the global Python: its first run found SQLAlchemy 2.1 (default driver psycopg 3) and pandas 3.1 (an empty mapped
  column keeps the string type) breaking what passed here. Read `gh run list --branch integration/ovulite-complete`
  before saying CI passes. It checks Python errors, then the tests, then the format (`python -m flake8`, settings in `.flake8`; DEC-195): keep it clean. Smart App Control blocks freshly
  downloaded native packages here, so a CI-like venv cannot be built on this machine.
- Never put files the dev server must not watch (browser profiles, screenshots) inside `frontend/` outside
  `e2e/out/`: Vite watches the folder, and a locked file crashes it.

- **Phase 7g (migration 054, DEC-145).** The served pregnancy model is the registry's (`app/services/model_registry.py`,
  `model_versions`), not the newest folder; `ml.predict.get_predictor()` swaps in one step. Never approve or serve a
  version, recalibrate or train without the owner. Monitoring, input shift and retrain requests: `model_monitoring.py`,
  `retrain_requests.py` (`consider_quietly()` after every outcome). Grading: `image_quality.py` (limits from the 407
  fitted images; re-run `measure_image_quality` only there, never on the 72 locked), `occlusion.py` (the heatmap),
  `grader_review.py` (same image, two grades apart, agreement). `morphometrics.prepare()` and `features_of()` must give
  the recorded measurements. `embryo_description.py` states records only. `literature_sides.py` finds papers that
  differ; retracted ones are left out (`scripts/check_retractions.py`, by hand).
- **Phase 7f (migration 053, DEC-144).** Quality control is `ml/qc/detect.py` (observations, three methods, alerts) fed by
  `app/services/qc_data.py` and `lab_qc.observations()`; settings in `ml/qc/config.py` (`load_settings()` reads the
  deployment's). A run under 12 operator months (an operator's month with one transfer counts, DEC-177; `.devdb` has 19, 11 judged) stops: show no figure then, never 0
  (`qc_alerts.stopped_reason()`). A finding's fingerprint is subject|id|measure|month, with the technician's id. Alerts
  about people go through `qc_alerts.visible()` (administrators; the researcher reads no quality control). Runs: `keep_run()`, `qc_runs`.
  One history: `app/services/one_history.py`; group by `operators()` and `media()`, never by a stored name.
- **Lab quality in words (DEC-149).** `frontend/src/lib/qcWords.ts` words a finding (never why; a person's month is "worth
  reviewing"), `QcAlertCards` answers it through `components/common/QcAlertState.tsx`. A new dashboard
  alert names its page per role in `_ALERT_PAGES` (`app/api/dashboard.py`).
- **Phase 7e (migration 052, DEC-143).** Comparisons are `app/services/comparisons.py` (`cases()` counts first checks as
  `outcome_counts.first_check` does): a step the records cannot support gives its reason, never a number. Technicians
  are compared there only, never under `TECHNICIAN_MIN_RESULTS`, for administrators, and for researchers as codes; filtering
  a dashboard by a person is 403 for everyone but administrators. Never call a technician better or worse ("worth reviewing"). Public
  page visits: `usePublicVisit()` sends no token, cookie or key; `public_page_visits` is a day, a page and a count.
- **Phase 7d (migration 051, DEC-141).** Reports are `app/services/report_datasets.py` (`DATASETS` with roles and
  filters, `TEMPLATES`, `history()` from the audit trail, `research_rows()`): a new report names its roles there.
  The audit chain is the PostgreSQL trigger `trg_audit_chain` (`audit_entry_text()`); `audit_chain.verify()` uses
  the same SQL. Never insert audit rows around it. A client's `research_consent` (dated) gates the research export.
- **Phase 7c (migration 050, DEC-140).** `app/services/animal_identity.py`: `recipients.donor_id` links one animal's
  two records; `follow_tag()` and `animal_status.change()` carry a tag or status to the other; `history()` is both
  roles' events. Released (FR3.15) is final and set only by `embryo_bank.release()`; the bank's summary and stock
  counts are `bank_summary()`, `record_count()` (lab readers only). A sire's `record_kind` may be Semen source.
- **Phase 7b (DEC-139).** Files reach the import through `POST /intake/read` (`app/services/spreadsheet_read.py`:
  .csv, .xlsx, .ods with the standard library; a non-UTF-8 CSV answers 422 `encoding_unconfirmed` with samples).
  A CL or BCS column needs its unit declared (`units`) or named by its header (`unit_in_header`); a repeated
  column is `Heat (2)`. The intake limits are `upload_limits` (20 MB), never a literal. Unlinkable order lines are
  `order_line_unlinked` flags (the importer).
- **Phase 7a (migration 049, DEC-138).** `app/services/field_checks.py`: synchrony, CL side, first check's day and
  fetal sex against sorted sex are `field_warnings` on every transfer answer, never refused or stored; a CL of 0
  needs FR4.18's `override_reason`. Fetal sex only on a Pregnant result. Twins: `calving_records.calf_count` and
  `second_calf_*` (only for twins); the form is `features/transfers/TransferCalving.tsx`. Tests: `test_phase_7.py`.
- **Phase 6 (DEC-136).** Training rows from the database: `app/services/training_export.py` and
  `backend/scripts/export_training_set.py --out <file outside git>`; never train into `ml/artifacts/` without the
  owner (a new folder there is served as the newest unless OVULITE_PREDICTION_MODEL names one). The laboratory's
  QC is `app/services/lab_qc.py` (`GET /qc/lab`, `LabQualityPanel`). QC dates are ISO, never day-first.
- **Module boundaries (MAINT-1, Phase 5b):** a router never imports another router, and services, models, schemas,
  auth and middleware never import a router: what two modules share goes in a service
  (`transfer_labels.et_label`, `export_render.safe_cell`, `qc_alerts.current_alerts`, ...). A feature uses another
  only through the pieces in `SHARED` (`tests/regression/test_module_boundaries.py`).
- **Usability checks (USE-1, 2, 3, 6, 9, 10, 11; Phase 5a):** `npm run check:usability` (CI) fails on a removal
  or approval that does not ask first (use `lib/confirmAction.ts`), a required field with no mark, a screen that
  writes and shows no failure, a colour-only status dot, overstated certainty, the wrong term, or a limitation
  notice after its action. Exempt a line only with `// usability-ok: <why>`.
- **No dead controls (USE-13):** `npm run check:controls` (CI runs it after the lint) fails on a button with no
  handler, submit or form, an empty handler, a link to `#`, or "coming soon" text. A planned module is hidden,
  never shown with a button that does nothing.
- **Type checking:** the root `frontend/tsconfig.json` only holds `references`, so `npx tsc --noEmit` checks
  nothing and always exits 0. Use `npx tsc -p tsconfig.app.json --noEmit`. Until this was caught, every earlier
  "tsc clean" in this repo had checked no files. `vite build` does not type-check either, so run both.

- **"An Application Control policy has blocked this file"** from `vite build` or `npm run dev` is Windows Smart App
  Control blocking Rolldown's native file (`rolldown-binding.win32-x64-msvc.node`). It happens now and then (Windows'
  Code Integrity log: 13, 30 and 31 October, 9 November) and the same build passes later. Not a code fault: retry,
  and check `Microsoft-Windows-CodeIntegrity/Operational` before changing anything. Turning Smart App Control off is
  the owner's decision.
- **"DLL load failed while importing _xxhash: An Application Control policy has blocked this file"** at pytest start
  is the same Smart App Control block (10 November). It comes from `langsmith`'s pytest plugin, installed in the global
  Python and loaded by pytest automatically; the project does not use it. Add `-p no:langsmith_plugin` to the run.
- **`tsc --noEmit` does not validate JSX structure.** It has passed on an unbalanced
  `motion.div` that rendered a blank page. Always finish with `npx vite build`.
- Before trusting a measurement script you just wrote, check it against a case you already
  know the answer to. A contrast auditor here reported 51 failures that were all artefacts of
  not compositing alpha, and later reported false positives on any text sitting on a gradient.
- Console output can mangle UTF-8. Verify an encoding bug against the raw response bytes
  before "fixing" it.
- Paginated CRUD routers cap `page_size` at **100**; asking for more returns 422. Use
  `fetchAllPages()` in `frontend/src/lib/api.ts`.

## Schema and API gotchas

- Exception text never goes into a response (SEC-18): an endpoint raises a fixed message and logs the exception,
  because driver and file errors name hosts and absolute paths. Since PLAN 2.6 every error answer carries
  `request_id` (and `X-Request-ID`), an uncaught `ValueError` answers a fixed message, a 422 lists `type`, `loc` and
  `msg` only (`public_errors()` in `app/middleware/error_handler.py`), and CORS is the outermost middleware in
  `app/main.py`, so a generic 500 reaches the browser readable. Keep CORS added last.
- **Request bodies (PLAN 2.6, SEC-14).** Every request model has `model_config = ConfigDict(extra="forbid")`: an unknown
  field is a 422, never dropped. `tests/regression/test_integrity_and_errors.py` fails on a new request model without
  it. Partial updates go through `checked_changes(record, payload, XCreate)` (`app/services/update_rules.py`), which
  applies the Create rules to the record as it would stand. Tests and fixtures must send only real fields.
- "Similar cases" on a case page (`api/cases.py`) and in a prediction (`ml/predict.py`) are built from transfer records
  and are not the similar-image search removed under FR6.13. The general agent API and the floating "Ovulite Assistant"
  (canned text presented as a chat) are gone too (FR11.1, DEC-07).
- Several `*Update` schemas (`OPUSessionUpdate`, `IVFBatchUpdate`, `EmbryoUpdate`, …) are
  standalone `BaseModel`s, not subclasses of their `*Base`. A field missing from them is now refused (422) on PUT
  instead of being dropped silently. Add new fields to the Update model too.
- Transfer responses use `ETTransferFields` (no rules); only `ETTransferBase`/`Create` carry the input
  validators. Response models used to inherit them, so one stored row breaking a rule made the whole list 500
  (without CORS headers, so the browser said "unreachable"). Stored rows that break a rule are returned with
  `data_issues` naming it. Keep validators off response models: OPU sessions, IVF batches and sites follow the same
  split since PLAN 2.6 (`*Fields` for answers, `*Base` with the rules), and a test fails on a response model with rules
  (embryos excepted: the database enforces the same ones).
- **Exports (PLAN 2.6, FR10.7, FR10.11).** Every CSV, from `/reports/export/*` and from `DataTable`'s Export CSV, opens
  with lines beginning `# ` (dataset, time, who, filters, `Rows: n`); read it with `comment="#"`. Text starting with
  = + - @ gets a leading apostrophe (`safe_cell()`). The frontend still reads the full list through
  `useAllTransfers()` / `fetchAllPagesIsolating()`, which re-reads a failed page in smaller pages, drops only the
  refused rows and shows a banner with the count; against this backend no page fails, so it only matters with an
  older server.
- **Transfer rules (PLAN 2.2, DEC-87).** A new transfer's ET number is the organization's last plus one, given by the
  server when none is sent (`next_et_number()` in `api/transfers.py`, under the organization's lock, voided included;
  DEC-178); the form shows none to type. An edit cannot remove one; tests may send their own from `tests/et_numbers.py`. A recipient awaiting a check, or recorded pregnant within
  300 days of that transfer with no calving or loss, is refused (409) for a new transfer, a transfer moved to her and a
  protocol enrolment (`app/services/recipient_availability.py`); after 300 days the response carries `notices`. A test
  that reuses a recipient must record her outcome first, or use a fresh recipient. Saving a transfer marks its embryo
  Transferred; moving or deleting the transfer frees it. Transfer, check and calving dates are refused in the future or
  before 2000 (`app/services/record_dates.py`), and a check or calving cannot precede its transfer. Each transfer save
  locks the organization's row: that lock is what stops two simultaneous saves taking one embryo (live check in
  `tests/e2e/test_transfers.py`); keep it. The transfer form never writes `/embryos`: it chooses a Transferable embryo,
  and only the lab changes embryo records. The dashboard's default window ends at the latest transfer on or before today.
- **Analytics funnel and utilization (SRS FR7.1, FR7.3):** `/analytics/funnel` holds only nested stages (transferred,
  result recorded, pregnant); the CL measure and the linked embryo are its `coverage`, never stages. Embryo utilization
  is embryos transferred over embryos available, from the embryo records (`embryo_use()` in
  `app/services/analytics_data.py`); transfer rows alone cannot give it.
- **Pregnancy estimate (PLAN 2.4, SRS FR5.5 to FR5.26):** no interval is returned (`confidence_lower` and
  `confidence_upper` are null; "Not quantified"): the old one was fixed noise, and a valid one needs a model change.
  Contributions are summed per input the case has, with its value (`case_value`), never one-hot columns. More than
  2 of the 5 key inputs missing is a 422 (`app/services/prediction_inputs.py`); the result lists `missing_inputs`.
  `GET /predict/transfer-inputs/{id}` fills an estimate from a transfer, and the screen's `?transfer=` link sends
  `transfer_id`. The screen pre-chooses nothing: a value the user did not enter must not reach the model.
  Every estimate carries the model's own verdict (`app/services/model_verdict.py`, DEC-107 step 15, AIG-8): in the
  answer (`experimental`, `evaluation_note`, `band_note`), at the start of the stored summary, in `/predict/performance`
  and on the transfer page. `AUC_CHANCE_CEILING` lives there only. A new screen that shows an estimate shows it too.
- Pregnancy results are read with `normalize_pregnancy_result()` in `app/services/pregnancy_results.py` (whole
  values; "Non Pregnant"/"Not pregnant" are Open). Never test for the substring "pregnant": the old loaders did,
  and saved "Non Pregnant" as Pregnant.
- Multi-tenancy is `OrganizationScopedMixin` with **no automatic query filtering**. Every
  endpoint must filter `organization_id` itself, including after joins. Writes are guarded centrally:
  `app/services/tenancy.py` refuses, on every flush, a row whose foreign key points at another organization's row
  (or a missing one) with 422 "`<field>` does not identify a record in your organization". Tests that share one
  session across requests must discard the refused changes (see `tests/regression/test_cross_organization_references.py`).
- Tokens are signed and checked with **PyJWT** (python-jose, with unfixed CVEs, was removed: DEC-89); `ALGORITHM` may only be
  HS256, HS384 or HS512, and a token must carry `exp` and `sub`. Tokens carry a login session id (`sid`) and a password
  fingerprint (`pwv`). Logout revokes the session (access and
  refresh); a password change invalidates every earlier token; refresh tokens are rotated and a replayed one ends its
  session. Tokens without `sid`/`pwv` are refused.
- **Sessions (PLAN 2.5, DEC-91).** The refresh token travels in the HttpOnly cookie `ovulite_refresh` (path `/auth`);
  the browser keeps the access token in memory (`setAccessToken()` in `src/lib/api.ts`), never in `localStorage`. A
  request that uses the cookie needs the `X-Ovulite-Request` header (axios sends it). The body carries the refresh token
  only when the client asks with `X-Ovulite-Refresh-Token: body`: tests and scripts that handle tokens send it
  (`tests/regression/two_organizations.py` `login()`). A refresh token lives `OVULITE_IDLE_TIMEOUT_MINUTES` (30) plus 5
  minutes and a session at most `REFRESH_TOKEN_EXPIRE_DAYS`; refresh tokens without `auth_time` are refused. Open the
  app at `localhost:5174`, not 127.0.0.1, or the cookie (on `localhost:8000`) is another site's.
- **Sign-in throttling (FR1.22).** Failed sign-ins: 10 a minute per address and per username (`app/auth/throttle.py`,
  in memory; `tests/conftest.py` resets it for every test). Ten failures from this machine in a minute pause its
  sign-ins, so live checks send deliberate failures as another address through `X-Forwarded-For`, which the QA app
  believes from 127.0.0.1 (`OVULITE_TRUSTED_PROXIES`, set by `scripts/start-qa-app.ps1`). The launcher checks accounts
  through the user list, never by trying to sign in.
- The audit listener carries its actor on `Session.info`, not a ContextVar (FastAPI runs sync
  dependencies in a worker thread), and writes in `after_flush`, not `before_flush` (no primary
  key exists yet in `before_flush`). See `backend/app/services/audit.py`.
- Model training reads `docs/dataset/ovulite_cleaned_et_data.csv`, **not the database**. Seeded
  demo rows therefore cannot reach the model.
- **A blank Heat cell means No** (owner, DEC-90): the importer stores `heat_observed = false` for it, and the 584
  blank transfers in `.devdb` were set so on 13 November. Heat is not an input of the pregnancy model.
- `OVULITE_DATASETS/` (931 transfers, built from `docs/dataset/ET Summary.ods`) is loaded by
  `backend/scripts/import_ovulite_datasets.py`. With no arguments it opens no database (offline dry run); with
  `--database-url` it rolls back; only `--commit` keeps rows, and it refuses SQLite. It never creates tables or an
  organization. Open questions (possible duplicate sires, ambiguous clients, PC1-pregnant/PC2-open, client reports
  that differ) are imported as `review_flags` in `case_metadata.data`, not resolved. Do not merge or reclassify them
  without the vet team. Its status columns say `Not Pregnant` and `No result`; the workbook's word, where "Open" means
  not pregnant, stays in `*_result_recorded`, which is what the importer reads (DEC-80). `docs/review/` lists the vet team's questions
  and the inseminations with no result; its CSVs may hold people's answers, so `_audit/write_review_lists.py` keeps them
  unless given `--force`.
- **The worklist (DEC-107 step 10, FR4.12, FR4.21).** What is due is decided once, on the server:
  `app/services/worklist.py` (`GET /vet/worklist`), drawn on Activity & Tasks. Appendix F: a first check due 25 to
  60 days after the transfer, a recheck overdue after 21 days, a second check listed with no deadline (none is set),
  lost to follow-up left out. The dashboard's "pregnancy checks due" and `pregnancyDue.ts` use the same window;
  change them together.
- **Field rules (migration 035, DEC-107 step 11, DEC-109).** `app/services/field_rules.py`. FR4.18: a transfer to a
  recipient whose latest evaluation on or before its date says Not Recommended needs `?override_reason=` (422
  `eligibility_override_required`; the API client asks), kept in `et_transfers.eligibility_override_reason`. FR4.19:
  `planned_transfers` reserve an embryo (one open plan per embryo and per recipient, partial unique indexes);
  `check_plans()` runs on every transfer save that sets an embryo or recipient, `carry_out()` marks the plan Done;
  a cancellation names the embryo's fate (thawed: Discarded only; frozen, never thawed: Returned to stock only). A
  plan more than 2 days past its day is listed on the worklist. FR4.29: an enrolment ends with `outcome` through
  `POST /vet/enrollments/{id}/end` or by its transfer (Transferred); PATCH no longer sets `status`, and a finished
  cycle is not reopened. The importer's `_check_rules` skips CASE constraints (it cannot evaluate them).
- **Literature assistant (DEC-107 step 13, DEC-111).** `app/services/literature_guard.py` holds the rules the
  server keeps whatever the model or a document says: case questions declined before any search (FR9.13); a passage
  that speaks to an AI system kept from the model; a claim needs 60% of its words in its cited passages (FR9.12); the
  treatment notice (FR9.14). Generation stops at `LITERATURE_GENERATION_TIMEOUT_SECONDS` (120). Only a question's
  candidate passages are embedded (all of them took 37 minutes). The 60 papers: `scripts/seed_literature.py`; the
  demo stack runs the model (about a minute an answer on this laptop's CPU), the dev and QA apps do not.
- **Outsider results (DEC-107 step 3).** `/public/results` (no sign-in) and `/viewer/results` return only
  totals from `app/services/outsider_results.py`, through response models that name every field: add a figure
  there and in the model, never a record or a name. Group figures go through `hide_small()` (FR7.32). The
  public read is in `PUBLIC_READS` (live checks) and the role-access test's no-account list.
- **Case history (DEC-107 step 5, FR2.5).** The transfer page's "Case history" is `events()` in
  `app/services/case_history.py`, built from the records (laboratory, bank moves, thaw, transfer, `pregnancy_checks`
  rows or else the older pc1/pc2 fields, lost to follow-up, calvings). An undated event has `date` null and comes
  last, never estimated. A new record type on a case belongs there too. Laboratory steps link to their records only
  for roles that read the laboratory.
- **The demo (DEC-106, DEC-107).** Work follows the critical path in PLAN §3, one tested commit per item. The
  demo runs in Docker (`scripts/demo.ps1`, `docker-compose.demo.yml`), production mode, its own volumes; its
  secrets are in the git-ignored `.env.demo`. Stop the development servers before `start` or `up` (ports 8000, 5174).
  Since 28 December the demo runs `4b6c37c` (DEC-204 to DEC-206; migration 073, images `:dec206-2026-12-28`, `DEMO_ML_DIR` unchanged; the backup before it is `backups\demo\2026-12-28_174501`, the images before it `:next-2026-12-20`). Its backend image was built on the packages of `:next-2026-12-20` (`.work/demo_overlay/Dockerfile`, the same COPY steps; `requirements-demo.txt` unchanged): Docker Desktop's proxy (`http.docker.internal:3128`) could not verify pypi.org's certificate that day, so `up -Build` failed at `pip install`. Before that, from the night of 20 December, it ran `a084d07` (DEC-199 to DEC-203; migration 072, images `:next-2026-12-20`, `DEMO_ML_DIR` `backups/demo/ml-2026-12-20b`; the backup before it is
  `backups\demo\2026-12-20_223309`); earlier that evening it ran `4e96c0d` (DEC-197, DEC-198; images `:bell-2026-12-20`, `DEMO_ML_DIR` `backups/demo/ml-2026-12-20`; the backup before it is
  `backups\demo\2026-12-20_183056`, the images before it `:analytics-2026-12-20`, `d85d14a`); five inseminations were added to its records that day (cycles 123 to 127; not in `demo_data/`). From 11 December (1:30 a.m.) it ran `a998781` (DEC-178, DEC-179; migration 064, images `:steps-2026-12-11`;
  the backup before it is `backups\demo\2026-12-11_012945`, the images before it `:qc-2026-12-10`), staged for the
  demonstration by `.work/demo_stage/stage.py demo` (two orders at every step, CO-2026-07 to 27, and two leads; through the
  API); its records carry no "(sample)" label since 10 December (DEC-177) and it backs up
  each day it runs (`backup-daily`, into `backups\demo\daily`); `DEMO_MODEL` in `.env.demo` names its labelled model,
  `backups/demo/model/ovulite-2026-12-03` (the same files as `sample55-2026-12-03`, renamed on 10 December so the screens
  show no "sample"; its metadata's version and manifest follow; backup before it `2026-12-10_203941`) since the night of 3 December (every row, `scripts/train_all_data_model.py`, DEC-162, DEC-163;
  before it `all-data-2026-12-03`, and `demo-2026-11-26`, DEC-157). Its sample was rebuilt that night like the programme's records
  (DEC-163: ET 2001 to 3584, 54.8% pregnant at the first check, grades 1, 2 and 3, recipients above id 1759; made through the API on a
  copy by `.work/sample2/make_sample.py`, restored with `pg_restore --no-owner`); the clean backup is `backups\demo\2026-12-04_002848` (with the owner's own entries of that night, DEC-164), with
  30 sample evaluations of 3 December for Matching (valid until 10 December) and the accounts' addresses; the demo emails resets through the owner's Gmail (DEC-153). Since 25 November: its own database plus sample records (DEC-147: ET 2001 and
  above; backup `backups\demo\2026-11-25_035627`; the database before it is `ovulite_before_2026_11_25` in the same server and
  `backups\demo\2026-11-25_031218`); its models are `backups/demo/ml-2026-11-25` (`DEMO_ML_DIR`). Never train on it:
  `scripts\demo.ps1 start` starts its containers as built; `up` and `reset` build from the code checked out and
  migrate the demo database, so they refuse without `-Build`.
  Pin a new Python package in `backend/requirements-demo.txt` too, or the demo image will not have it.
  Rehearse with `scripts\demo.ps1 backup`, `scripts/demo_rehearsal.py` (it writes records), then `restore -From
  backups\demo\<time>` (DEC-107 step 17); the demo itself is `docs/DEMO_SCRIPT.md`. The backend takes the
  laptop's UTC offset as `TZ` from `demo.ps1`: in UTC it refused today's transfers before 5 a.m. here. A raw
  `docker compose` call without `$env:DEMO_TZ` recreates it in UTC. The release is `backend/app/version.py` (also
  `frontend/package.json` and its lock; `test_version.py`), tagged `v<version>`.
- **Review flags (migration 032, DEC-104).** The import's questions on transfers are `review_flags` records;
  `case_metadata.data.review_flags` is the import's own copy and is not read for counts any more. The importer
  adds new questions through `review_flags.sync_from_cases()`, keyed by `source_key()`, which migration 032
  repeats: change one, change both. Nothing closes a flag but an administrator.
- **Lost to follow-up and the check's method (migration 033, DEC-105).** `et_transfers.follow_up_lost_*`: not a
  result and not awaiting one; rates leave it out (`_preg_counts` in dashboard.py) and no check follows. Methods
  are `CHECK_METHODS` in app/models/pregnancy_check.py, the same four in schemas/vet.py and the frontend.
- **QC-alert and prediction states (migration 031, DEC-103).** QC alerts are still computed on every request;
  only acted-on ones are stored in `anomalies`, keyed by `qc_alerts.fingerprint()` (app/services/qc_alerts.py).
  `selected_for_case` on a prediction is the SRS's "used": one per transfer (a partial unique index), before
  the transfer, never `is_retrospective`; `Prediction.state` and `counts_in_monitoring` are what monitoring
  (PLAN 6.1) must use.
- **Sign-up reasons and consultations (migration 030, DEC-102).** `/auth/register` needs `signup_reason`; every
  test or script that signs up must send one (the e2e conftest, the journeys, `scripts/start-qa-app.ps1`).
  `/consultations/` is the one router a viewer reaches beyond their own account (`VIEWER_MAY` in the role-access
  test): their own requests only.
- **The laboratory chain (FR3.13, the Must gaps step 20, DEC-118).** `app/services/lab_chain.py`: oocytes put to
  IVM or IVF stay within those recovered, an IVF batch within its IVM batch's mature ones, cleaved and blastocyst
  counts at or above the embryos recorded from the batch, and dates in order (OPU, IVM, IVF, then freezing,
  observations, transfer). Called by the OPU, IVM, IVF and embryo create and edit routes; a rule runs only when its
  values are given. A corrected OPU date or donors, or IVF sire or session, is carried to the embryos with a
  correction each. `test_chain_propagation.py` proves every screen follows a new record: keep it passing.
- **An animal's status (FR2.27, Phase 1 step 21, migration 038, DEC-120).** Donors, recipients and sires have
  `status` (Active, Sold or moved, Died, Culled) with `status_date` and `status_reason`, set only by
  `POST /{kind}/{id}/status` through `app/services/animal_status.py` (history in `animal_status_changes`).
  `unavailable()` refuses scheduling from the status date on (OPU for donors; transfer, enrolment, insemination,
  plan for recipients through `recipient_availability()`); a sire's status blocks nothing. Forms use
  `goneOn()` (`src/lib/animalStatus.ts`), the same rule. A new way to schedule an animal must call it too.
- **Natural heat and insemination protocols (FR4.10, FR4.27, FR4.33; Phase 1 step 22, migration 039, DEC-122).**
  `app/services/protocol_rules.py`: `protocols.protocol_type` (Synchronization, Natural heat: no steps); a
  transfer on natural heat needs `estrus_date` and its heat day follows (checked on create and on edits touching
  protocol, estrus or transfer date); an insemination cycle with a protocol and decision "Not recorded" runs it:
  `insemination_schedule()`, `POST /inseminations/{id}/treatments` and `/decision`, the worklist's
  `insemination_steps`.
- **Configurable values (MAINT-8, Phase 1 step 24, migration 041, DEC-124).** `app/services/configuration.py`
  lists every value of SRS Appendix F, each read from the constant or setting the code uses; a test holds it equal
  to Appendix F. A new configurable value goes into both. The start of the app records any change
  (`configuration_snapshots`); `GET /admin/configuration` gives administrators the list (its Settings panel was removed, DEC-165). Nothing sets a value on screen.
- **Evidence (release 0.7.0, DEC-129).** A later run clears `frontend/e2e/out/`, so each test's output is copied at
  once into `.work/evidence/<release>/<n>-<test>/` (screenshots zipped there, on the laptop only); the text goes to
  `docs/evidence/<release>/` with `EVIDENCE.md` after `.work/v_secret_scan.py <folder>` finds no secret.
- **Speed (PER-1 to PER-4, Phase 2 step 33).** `scripts/measure_performance.py` against the QA app only (it
  writes); each simulated person has an `X-Forwarded-For` of their own, or the per-address limits on `/predict`
  and `/grade` refuse the load (429). Run it on a quiet machine; re-measure after a grader or model change.
- **Progress (PER-6, Phase 2 step 32).** An operation that can take a second or more renders
  `components/common/Working.tsx` with what it is doing while it runs (no percentage: the server sends none). The
  journeys check it by holding the request (`progressWhileHeld`, CDP `Fetch`). A new slow operation does the same.
- **Double submission (REL-9, Phase 2 step 31, migration 044, DEC-128).** The API client adds `Idempotency-Key`
  to every write (`src/lib/api.ts`); `app/middleware/idempotency.py` replays an answered key
  (`Idempotent-Replayed: true`) and waits for one in flight. A script that must not save twice sends its own key.
  The fresh-embryo form's check submits the form twice directly: the disabled button hides a second click.
- **Accounts and data entry (Phase 4a, migration 045, DEC-130).** An email is one account in any letter case
  (`app/services/user_email.py` `refuse_if_taken()`, on every path that sets one; `uq_users_email_lower`). A donor is
  one per tag and farm (`donors.farm_location`, `uq_donors_org_tag_farm`, `animal_tags.refuse_duplicate_donor()`);
  the tag is written as on the animal, never with its farm, and the importer keys donors by both. A changed recipient
  or donor tag goes to `previous_tags` (`remember_previous_tag()`). The case search is `app/services/case_search.py`
  (`/transfers/?search=`, the case list's **Find a case**), with `farm`, `client_id`, `date_from`, `date_to`. Culture
  media and semen suppliers are `controlled_list_items` (`/lists/{name}`, Settings › Lists, retired never deleted): a
  route that takes one calls `controlled_lists.check_values()` (with the record on an edit, so an unchanged value is
  not checked again). A blank heat observed on a form is Unknown and is sent as null. The QA app can run beside the
  demo stack on 8010 and 5175 (`docs/RUNNING.md`).
- **The import and the records' safeguards (Phase 4b, migration 046, DEC-131).** Bulk import routes take
  `require_data_manager` (administrators, and staff with `users.data_manager`); the screen's `canImportData` comes
  from `permissionsOf(user)`. Farms are the sites with `laboratories.is_farm`; `app/services/farms.py` sets
  `farm_id` from the written farm on every flush (a new name becomes a farm, nothing merged), so write the farm's
  name or `farm_id` and let it link. Limits are `app/services/upload_limits.py` (Appendix F). The importer checks
  every table against `API_RULES`, keeps `reported_figures` (never count them) and files every question as a review
  flag on its record (`sync_from_plan`). OPU and IVF answers carry `data_issues` (`record_issues.broken_rules`).
  Monitoring is `GET /predict/monitoring`, worked out from the predictions that count.
- **Phases 4c to 4e (migration 047, one for all three; DEC-132).** Sorted sex is `app/services/semen.py` (order
  lines, IVF batches, inseminations; `SortedSexSelect` on screen). An embryo's `origin` is IVF (needs its batch),
  MOET or Brought in (`embryo_lineage.origin_for()`): every `POST /embryos/` in a test sends one. Transferred,
  Discarded and Released (Phase 7c) are final (`embryo_bank.FINAL`). A transfer's date follows its embryo's OPU, IVF,
  freezing and thaw (`_check_freezing_before` in `api/transfers.py`), and date refusals name both dates. A loss between checks is
  `pregnancy_course.lost_between()`; an insemination's calving is `insemination_calvings` and frees the cow. Rates
  are named and their left-out counts come from `app/services/outcome_counts.py`; QC's minimum is
  `MIN_GROUP_CASES` (10) with `too_few_cases`. `OVULITE_PREDICTION_MODEL` names the served model; each estimate
  keeps `model_sha256`; `OVULITE_GRADER_LOW_CONFIDENCE` moves the grader's line. Training labels are
  `ml/features.py training_labels()`. A rate with nothing to count shows "— (no data)" (`NO_DATA`). The tests
  are one file, `tests/regression/test_phase_4.py`.
- **Phase 4f (migration 048, DEC-134).** A new table people change goes into `AUDITED_TABLES`; an action that
  writes no record calls `record()` (refresh, sign-up, export, QC run do). Logs never hold a path's secret:
  `app/services/log_safety.py loggable_path()`. Accounts carry `version`, raised by every change but sign-in
  bookkeeping (`SIGN_IN_BOOKKEEPING` in `app/models/user.py`); Settings sends it. Exports take
  `?format=csv|pdf|json` (`app/services/export_render.py`); a screen's table export calls
  `POST /reports/export-note`. Both backend images migrate on start. The walkthrough opens every screen at
  768 and 390 px wide; the contrast check reads SVG text and placeholders (`contrast_known.html` holds them).
  How to add a feature or fix a defect: `docs/DEVELOPING.md`.
- **Failed transactions (REL-7, Phase 2 step 30).** `tests/regression/test_transaction_failures.py` fails a write
  at each flush and each COMMIT, on its own SQLite file with foreign keys on and a session per request, and
  checks every table's count and `foreign_key_check` after each. A write that commits part of its work before the
  rest fails there: commit once per request. A new multi-record write belongs in it.
- **Training inputs (AIG-10, Phase 2 step 29).** Every script that fits a model calls
  `ml/model_inputs.py` `check_training_inputs(model, columns)` first: another model's output (named in
  `MODEL_OUTPUTS`) is refused unless `VALIDATED` lists the combination with its outcome evaluation (none does).
  `ml/tests/test_model_inputs.py` fails on a fitting script without the call and on a new column of
  `predictions`, `embryo_ai_assessments` or `anomalies` not named an output or not.
- **Grading results (FR6.9, Phase 2 step 28, migration 043, DEC-127).** Every grading route keeps its answer
  through `app/services/grading_record.py` (`keep_image`, `record`): model version, SHA-256 of the measured bytes,
  the stored copy (`image_id`), user, time; `ck_embryo_ai_provenance` refuses a row without them. Images go to
  `OVULITE_UPLOADS_DIR` (the compose files set the volume; the tests their scratch folder). A new grading route
  must keep its answer the same way.
- **A repeated file (FR2.35, Phase 2 step 27, migration 042, DEC-126).** A preview of a file (SHA-256) already
  imported answers 409 `repeat_file` naming it; `?confirm_repeat=true` (asked by the API client) makes a new batch
  with `repeat_of`. One open preview per file (partial unique index). `/import/file` checks its ledger the same way.
- **The import's checks (FR2.30, FR2.34, FR2.36, FR2.38, FR2.44; Phase 1 steps 25-26, DEC-125).**
  `app/services/canonical_intake.py` (`clean_value`, `parse_date`, `near_duplicates`, `near_duplicate_tag` on
  entry) and `app/services/import_review.py` (differences, side effects, `apply_update` with a reason). The
  preview's report is schema 2.2; commit takes `confirm_near_duplicates`, `updates` {row: reason} and
  `require_no_errors`.
- **Implausible timing (FR3.14, the Must gaps step 20b, DEC-119).** `app/services/lab_timing.py`: a look whose
  day is not the days since the IVF date, a frozen embryo transferred under 10 days after OPU, an IVM outside 18
  to 30 hours. Flagged (`timing_flags` on transfers, looks and IVM batches; `issues=timing`), never refused, never
  stored. The thresholds are proposed. ET 267 to 303 are flagged (OI-22): do not change them without the vet team.
- **The grader's scope (FR6.16) and synthetic data (FR7.26, migration 037; the Must gaps, DEC-114).**
  `app/services/grader_scope.py`: an embryo recorded as Discarded or at IETS stage 1 to 4 gets 422 `outside_model`
  from `/grade/embryo` (with `embryo_id`) and `/grade/embryo/{id}`, before the image is measured; the page shows
  its sentence (`data-grader="outside"`). `transfer_provenance` and `case_metadata` refuse `synthetic_demo`: a
  synthetic import stays in staging, and the import page says so (`data-synthetic`).
- **Fresh embryos and lineage (DEC-107 step 16, FR3.4, BR3.4).** `app/services/embryo_lineage.py`: an embryo
  with an IVF batch takes its OPU session, donor, sire and OPU date from it; a value that disagrees is a 422, and
  a pooled session's embryo has no single donor (`lineage_of()` uses `OPUSession.pooled`, not `donor_id`).
  `POST /embryos/` fills and checks; an update checks when it sets the batch or a lineage field.
  `POST /lab/ivf-batches/{id}/embryos` records fresh embryos by hand (`RecordFreshEmbryos.tsx` on the batch's
  page). Quality is graded 1 to 3 everywhere (DEC-155, migration 059): a degenerated embryo is Discarded with that reason and no grade. Nothing is chosen in advance on the
  lab's forms (step 20a): a fresh embryo's stage and grade and a look's day, stage and grade start empty (930 of
  the 931 imported embryos carry the grade 1 the form used to choose); keep it so on any new form. The transfer
  form names a blank BCS or heat day before saving and saves anyway. BCS is in quarter points (508 transfers are
  3.25): never a 0.5 step or one decimal, on a form or the estimate. A transfer's follow-up table
  (`buildCheckRows()`) shows a PC1/PC2 field only when no logged check has the same day and result.
- **Frozen embryo bank (migration 029, DEC-101).** `app/services/embryo_bank.py` holds the rules: a place is set
  only by `move()` (one embryo per straw, also a partial unique index), a thaw only by `thaw()` (once; Thawed, or
  Discarded "failed thaw"; never frozen again). Every status change calls `check_status_change()`, and a transfer
  calls `check_transferable()` (BR3.20) and `_check_freezing_before()`. Thawed is never set by hand. Veterinarians
  thaw (DEC-82); placing and moving are the lab's. Places (DEC-179): canister a letter, cane and position whole numbers, positions numbered on from the cane's last (`POST /storage-locations/batch`). Screens (DEC-107 step 9): **Embryos › Embryo bank**
  (`features/embryos/EmbryoBankPage.tsx`, `/embryos/bank`, `?embryo=` opens one) and the bank panel on an embryo's
  page. Say "no thaw recorded", never "not thawed": the 468 imported frozen embryos were thawed with no record.
- **Record versions (migration 028, DEC-100).** Records people edit have `VersionedMixin` (`version`, also the
  mapper's `version_id_col`). Every update route takes `version: int | None = EXPECTED_VERSION` and calls
  `check_version(db, record, version)` (`app/services/versions.py`) right after loading the record, before anything
  else: a stale save is 409 `changed_since_read` with who and when from the audit trail; a `StaleDataError` is 409
  too. Answers carry `version`; edit screens send it back as `?version=`. A new edit route or screen must do the
  same. Accounts are not versioned: every sign-in updates them.
- **Corrections (migration 027, DEC-99).** Every update route of a clinical record calls `note_corrections()`
  (`app/services/corrections.py`) with the fields it sets, before setting them: a recorded key field (a `Date`
  column, a link to an animal or lineage record, an outcome, the ET number) changes only with `reason`, and each
  change is kept in `record_corrections` with its old and new value. A new update route must do the same; call
  `follow_outcome()` where a first-check result can change. The frontend's API client asks for the reason when the
  server answers 422 `correction_reason_required`. Since Phase 4f `audit_events` keeps each changed field's value
  before and after (FR10.3), never a password, token or hash (`_SECRET_COLUMN` in `app/services/audit.py`).
- **Void and deactivate (migration 026, DEC-98).** Never delete a clinical record: models with `VoidableMixin`
  (transfers, embryos, OPU sessions, IVF batches, treatment logs, pregnancy checks) are voided with
  `app/services/voiding.py` `void()` and a reason. `_hide_voided` in `app/models/mixins.py` leaves voided rows out of
  every ORM read; read them with `.execution_options(include_voided=True)` (administrators only, `voided_view()`) or
  `session.info["include_voided"]` (the importer, only while it runs). A count that guards a hard delete or a
  foreign key must include voided rows. Hand-written SQL bypasses the rule: do not read clinical tables with it.
  Donors, sires, recipients and protocols have `DeactivatableMixin` (`active`); a delete deactivates them.
- **Client orders (migration 025, DEC-97).** `client_orders` and `client_order_lines`; `et_transfers` and
  `insemination_cycles` carry `order_line_id` (one line each, FR2.55). The `reported_*` columns are what the sheets
  wrote: never add them to computed progress (FR2.57). Order terms are for administrators only (FR2.58). Since DEC-107
  step 6 (migration 034, DEC-108): `/orders` (staff read, administrators write; terms blanked for others), and
  progress is `app/services/order_progress.py`, from the linked transfers and inseminations only. "Delivered" counts
  only under the order's `delivered_basis` (first check, second check, or `delivered_min_days` after); with none it
  is null, never guessed from the terms. A CHECK passes on NULL: write a conditional rule as a CASE. Screens
  (step 7): `features/orders/OrdersPages.tsx`, `/orders` and `/orders/:id` (`?line=` opens a line); each client's
  page lists its orders. The sheets repeat a line number: show the sheet's line type beside it.
- **Client report (DEC-107 step 8, FR10.14).** `app/services/client_report.py` builds it once; `as_csv` and
  `as_pdf` (ReportLab, in `requirements.txt` and `requirements-demo.txt`) render it. `/reports/client/{id}` and
  `/reports/order/{id}`, administrators only. It holds that client's records only: a new section must filter by the
  client or its order lines. The CSV's `#` lines turn commas into spaces (`reports._plain`): word them without one.
  Every report produced is kept as its own bytes in `client_reports` (FR10.15, migration 040,
  `app/services/report_archive.py`): `/reports/kept/{id}` serves the stored copy, never a rebuild; `.../sent`
  records the sending once; the client's page lists them.
- **Internet Download Manager is installed on this laptop** (the demo laptop), and its Chrome extension loads in every
  Chrome profile, the headless test browser's too. It takes a PDF answer away from the page that asked for it: the
  page gets an empty 204, which the browser reports as a CORS "Network Error", while the server logs 200 and curl
  gets the file. So the app's report button asks for `delivery=json` (the file base64-encoded) and saves it itself.
  A new download of a PDF, ZIP, image or other file type IDM handles must do the same.
- Run the browser journeys on a quiet machine: started while the backend suite ran, six timing-sensitive steps
  failed that pass alone.
- **Inseminations (migration 024, DEC-96).** `insemination_cycles` (decision Inseminated only with its date; Not
  recorded where the sheet has none), `insemination_treatments`, `insemination_checks` (Open = not pregnant, no
  estimated date). Never counted in transfer rates. The importer holds back the 19 cycles the owner removed
  (`OWNER_REMOVED_AI`). Since DEC-107 item 2: `/inseminations/` and the Artificial Insemination page; a cow that
  may be pregnant from an insemination is held by `recipient_availability()` too (FR4.35), matched by her record
  or, for imported cycles, her tag.
- **Clients (migration 023, DEC-94).** `clients` holds the register's clients; `et_transfers.client_id` and
  `laboratories.client_id` link to them. `customer_id` is the register's *customer* column, a different field:
  never use it as the client. Names are not unique (clients that may be another client stay separate rows until the
  review answers are applied). Contact details are blank in `/clients` answers for anyone but administrators. The
  importer fills links in `LINKS_ADDED_LATER` on existing rows when they are empty.
- **Pooled OPU sessions (migration 021, DEC-94).** A session's donors are `opu_session_donors` (order, tag as
  written); `opu_sessions.donor_id` is the donor only when there is one, null for a pooled session. Select a donor's
  sessions with `OPUSession.donor_links.any(OPUSessionDonor.donor_id == x)`, never `donor_id ==`: a pooled session
  counts whole for each donor and is flagged (`pooled`), and its totals are never split. A listener in
  `app/models/opu_session_donor.py` gives a session saved with only `donor_id` its row. The importer finds a session
  by its donors and date. Labels come from `OPUSession.donor_label` ("612 + 2/4 (pooled)").
- **NUMERIC precision (migration 020, DEC-94).** Every NUMERIC column in the models declares the precision its
  migration gives it; `tests/regression/test_cl_precision.py` fails on one that does not. Without it a schema built
  from the models (as the tests build theirs) rounds nothing, while PostgreSQL rounds silently. `cl_measure_mm` is
  NUMERIC(5,2) since 020 (it was (5,1), and 10.25 mm was stored as 10.3); the API refuses a third decimal and sends
  the size without the column's padding zeros (`CLSize` in `app/schemas/et_transfer.py`). The migration drops and
  recreates the view `vw_et_features`, which uses the column: a later type change to a column it selects must do
  the same. The importer reads the real scale and reports anything it would round.

## Frontend structure

Restructured on `refactor/frontend-restructure` (2026-10-25); `docs/FRONTEND_RESTRUCTURE.md` has the decisions,
route map and feature matrix.

- **Unsaved work (USE-12, the Must gaps step 19).** The app runs on a data router (`createBrowserRouter` in
  `App.tsx`, every route still in `AppRoutes`), so `components/UnsavedWorkGuard.tsx` can hold a page. A data-entry
  form calls `useUnsavedWork({ form, values, initial, onRestore, ready })` (`lib/unsavedWork.tsx`), renders
  its `banner`, calls `saved()` before navigating after a save and `cancel()` from a Cancel button. A new form
  does the same; never for a password field. Drafts live in localStorage per person, cleared at sign-out
  (`clearAllDrafts()` in `lib/unsavedWorkStore.ts`). The journeys accept and list any unexpected browser dialog.
- **Routes are top-level** (`/dashboard`, `/transfers/:id`, `/lab/batches`, …). Every old `/app/*` URL redirects
  through `src/app/LegacyRedirect.tsx`. Screens live in `src/features/<module>/`; `src/pages/` is gone.
- **`src/app/navigation.ts` is the single source** for the sidebar, the module tabs above a page, global search and
  each screen's availability (`connected` / `partial` / `planned`). Add a screen there and in `App.tsx`. The
  sidebar is each role's own menu, `ROLE_MENUS` there (DEC-107 step 12, DEC-110): add a new screen to the menus of
  the roles that use it. An entry must be a page or tab of `NAV_SECTIONS`; `menuFor()` drops what the role cannot
  open, and the walkthrough fails an entry that refuses or redirects its role.
- **Route permissions** use `RequirePermission` with a permission key, resolved through `normalizeRole()` like the
  sidebar. `ProtectedRoute` only checks that someone is signed in. Staff screens need `canViewStaffData` (viewers are
  sent to `/welcome` before the shell loads), lab screens `canViewLab`; write screens are limited to the roles the API
  lets write. A screen open to a role must not ask the API for what that role is refused: pass `enabled = false` to
  the lab lists in `src/lib/resources.ts` and leave the part out, never show it as zero.
- **Transfers are named by ET number**, never by `transfer_id`: `etLabel()` / `etLabelFor()` in `src/lib/etNumber.ts`
  (backend messages: `et_label()` in `app/api/transfers.py`). `transfer_id` is the database key and stays in URLs and
  API calls; for imported records it differs (ET 278 is transfer_id 1209). Search sends a typed number to
  `/transfers/by-et/:n`, which looks it up (`GET /transfers/?et_number=`).
- **Quality control** (`/qc/*`) is computed from the signed-in organization's transfers in the database
  (`app/services/qc_data.py`, cached per organization until its records change), through the `ml/qc` detectors.
  It no longer reads the `ml/artifacts/qc` files built from the 482-row CSV; the CLI pipeline still writes them.
- **Pregnancy results** go through `readPregnancy()` in `src/lib/pregnancy.ts`. In this data "Open" is the recorded
  word for *not pregnant*; blank is unresolved and shows as "No result yet". Never label an unresolved case "Open".
- **Shared UI** is in `src/components/common/` (PageHeader with its farm/date `scope` line, DataTable, MetricCard,
  StatusBadge/PregnancyBadge, EntityLink, Timeline, states). Record URLs come from `src/lib/entityPaths.ts`.
- **Reads** use `useApiQuery()` (`src/lib/useApiQuery.ts`); the topbar's farm and date range are
  `useWorkspace()`. A screen that cannot honour them says so through PageHeader `scope` (or in an (i) of its own, with
  `dates: false`).
- **A line that explains a heading goes in its (i)** (DEC-168): `components/common/InfoTip.tsx`, or `info` on `PageHeader`
  and `Panel`, never a sentence under the heading. It opens on hover, tap and focus and is the button's description;
  `document.body.innerText` leaves a closed one out.
- **No planned module is left** (DEC-161): decision support is Matching (DEC-07), and the notice page with `PlannedFeature` was
  removed on 2 December. A feature not built is hidden, never shown as a notice or a button that does nothing.
- **Farms' and clients' pages are the administrators'** (DEC-161): `canViewFarmsAndClients` gates them and the farm comparison;
  elsewhere a farm or client is `FarmClientLink` (plain text for other roles). Client orders stay staff-readable (FR2.58).
- **Group rates** show their rate with its 95% Wilson interval, the `verdict()` colour and a mark under `SMALL_SAMPLE` (20,
  `lib/chartPalette.ts`, the one place it is written), sorted by number of results. Never rank by rate or raw count.
- **Tailwind purges class names it cannot see.** A class built at runtime (`ov-tone-${tone}`) inside `@layer` is
  dropped from the build; every status badge rendered untinted until the rules moved outside `@layer`. Check the
  built CSS (`grep ov-tone dist/assets/*.css`) when adding one.
- Landing pages that only one team can use (`/lab`, `/quality`) go through `RouteByPermission`, which sends other
  roles to the module's read-only page instead of an access notice.

## Design system — blue-grey palette ("Sebum to Antibiotics")

Adopted 2026-10-15 for the whole website, replacing Minimal Green. Reference swatches:
`#596070` Sebum, `#757F99` Cartilage, `#94A9BE` Substantia Grisea, `#B2CDDF` Lymphatic,
`#C9D9E6` Neutrophils, `#EAF1F1` Antibiotics.

- **Theme tokens** are in `frontend/src/index.css` under `:root` (light) and `[data-theme="dark"]`.
  Components use the tokens, so changing a token changes every screen that uses it.
- **Sidebar** is dark: `--sidebar-bg` #2E3645 to #262D3A with #EAF1F1 text (10.6:1), #B2CDDF muted (7.3:1) and
  #94A9BE section labels (5.0:1). `[data-theme="dark"]` must not override `--sidebar-bg`; it did, and the top of the
  sidebar went light with unreadable labels.
- **Status badges** (`.ov-tone-*` in `index.css`): pregnant uses the chart's positive role (Wave), not pregnant the
  negative role (Sea), no result yet the dashed pending role; text measured 4.8–7.1:1 on each tint.
- **Text** is `#2E3645` on the light grounds, or `#EAF1F1` on dark fills. `#3F4758` for secondary
  text. Never Cartilage `#757F99` as text. Never light text on Lymphatic or Neutrophils.
- **Status colours keep their meaning** and are not part of the palette: danger `#9d3730`, warning
  `#7a5a12`, info `#35748a`. Do not recolour them to match the theme.
- **Entering results (DEC-146).** `/pregnancy/results` and `app/services/result_entry.py`: both checks of every transfer, changes
  saved as corrections with one reason; each refusal comes before anything is set. `sync_first_check()` is in `pregnancy_course.py`.
- **Dashboard chart gallery:** it and the trends are `components/dashboard/AnalysisView.tsx`: the researcher's dashboard,
  not the administrator's (DEC-146); Analytics has its own pages (DEC-193). No dashboard shows the model's test. `components/dashboard/ChartGallery.tsx` shows ten programme charts. Each has its
  own controls (View, Measure, Period, Min transfers) and a "What it shows" takeaway computed from the rows it
  draws. Data comes from `GET /dashboard/charts` (`backend/app/api/dashboard.py`), computed from transfer records
  under the dashboard filters; with no date range it covers the whole programme. The `/analytics/*` endpoints are
  computed per organization from the database (`app/services/analytics_data.py`) but take no dashboard filters, so
  the gallery does not use them. Clicking a bar, slice, bubble or
  period sets the matching dashboard filter (breed, fresh/frozen, protocol, donor, or the period's dates); the active
  filters show as chips above the charts. Faded bars, segments, bubbles and columns have fewer than 20 transfers with
  a result. Live births are not in the funnel's steepest-drop claim, and their stage carries no conversion but a
  note of how many pregnancies have an outcome recorded: most calvings are never written down, so few births is
  missing data. Undated losses and calvings (migration 022) have `calving_date` null, `date_basis`
  'not_recorded' (set by the server, never by a caller) and `recorded_as`; never estimate a date or a gestation. The lab-side funnel and figures are computed from the OPU sessions and IVF batches (checked 20 November). The homepage has no
  Data Quality panel; `/dashboard/data-quality` remains in the API.
- **Awaiting and incomplete (FR7.22, PLAN 2.3):** a transfer without a result, or a batch whose next count is not recorded, is counted as awaiting and left out of every rate; it is never a zero or "not pregnant" (lab sums go through `_paired_sums` in `app/api/dashboard.py`). A trend period is incomplete while such a record is recent: 60 days for the first check, 7 for lab counts (`app/services/trend_periods.py`, mirrored in `ml/analytics/config.py`). Incomplete periods are drawn hollow, keyed under the chart and left out of takeaways. The pregnancy KPI carries `n`, `awaiting`, `detail` and `delta_clear`: under 20 results it is low evidence and not compared, and a change is called an improvement or a decline only when a two-proportion test says it is clear (FR7.7, FR7.8).
- **Takeaways:** the gallery, the two trend charts and the funnel each state a finding. The text is computed, and it
  must say when a difference is not clear. The donor takeaway also reports how many "clear" donors chance alone would
  give (about 5% of the donors tested).
- **Dashboard interaction:** the filter bar drives every panel and chart on the homepage. The administrator's programme
  overview, donut and "No result yet" read `/dashboard/kpis` `scope` (the same records as its KPIs and funnel, in the
  window the server resolves), never the top bar's workspace or a registry count (Chapter 5, DEF-08). *Drill level* (Auto / Day /
  Week / Month above the trends) passes `granularity` to `/dashboard/trends`; Day is refused over a year (422).
  *Slicing*: clicking a row or bar in the Performance panel sets the matching filter, and clicking it again clears it.
  Pivoting and zoom/pan are not built. Dates reach the server only as a whole range (`datesReady()` in
  `dashboardFilters.ts`: a date field reports every half-typed value), and the server reads a start before 2000 as 2000
  (`test_dashboard_dates.py`; it once answered 500 while a year was typed).
- **KPI card colours:** `KPI_COLORS` in `components/dashboard/KpiCard.tsx` uses the Sea / Heaven / Shine /
  Blush / Wave reference palette. Each card has a soft tint, the icon tile takes the solid colour, and the
  sparkline uses a darker shade derived from the palette so it stays visible on white.
- **Colour is a verdict, not a ranking.** A group is coloured `positive` or `negative` only when its whole
  95% Wilson interval sits above or below the programme rate (`verdict(k, n, programme)` in
  `frontend/src/lib/chartPalette.ts`). Otherwise it takes `volume`, the "no clear difference" colour, however far
  its point estimate sits from the programme rate. Colouring a point estimate that is 1-2 points off, with
  overlapping intervals, was the old behaviour and it read noise as findings. `roleProps(role)` gives fill and
  outline, `textOn(fill)` the label colour. Counts that are not rates keep fixed roles (pregnant, open, pending,
  transfers). Never colour a series by its position in a list. **Every dashboard chart has a legend**: a Recharts
  `Legend`, or the shared `RoleKey` component when the swatches are cells or shapes. Any new chart needs one.
  The programme rate is pregnant ÷ transfers with a result (Pregnant or Open; Recheck is not a result) under the
  current filters. The "53.2%" once quoted here came from demo-seeded data; on the imported ET Summary records PC1 is
  263 ÷ 919 = 28.6%.
- **Chart palette:** all chart series colours come from `frontend/src/lib/chartPalette.ts`
  (`CHART_SERIES`, from the pastel reference palettes). Teal and lime were removed from the series on
  2026-10-15 to make the dashboard less green; the set is now wave, watermelon, mango, grape, blush,
  old rose, lemon and hazelnut. Don't hard-code chart
  colours; import from there. Axes, gridlines and status colours are not part of it. The pastels are
  light, so strokes sit near 1.5:1 on white. Charts rely on hue plus labels.
- **Site background:** `components/backdrop/SilkBackdrop.tsx` is the one shared background. It shows the silk
  picture (`/backdrop/silk.jpg`) with a light wash, and twelve glassy bubbles of different sizes drifting over
  it. It is a fixed layer at z -10, so its parent needs the `isolate` class. It is used on login, signup, the
  app shell and the landing page. Cards keep their glass (74% white, blurred), so text stays readable.
- **Retired:** the Minimal Green values (`#051F20`, `#235347`, `#8EB69B`, `#DAF1DE`, `#f2f7f3` and
  the green rgba family). Do not reintroduce them.
- **Scoping:** `.dash-blue` (dashboard) is now redundant with the global tokens but harmless.
- **Landing page** keeps its black-text rule and its own scroll character and background story. It shows no figure the
  system did not compute, and claims only what exists (FR7.33); the walkthrough fails on any percentage there.
  The programme's results are on `/results` (`PublicResultsPage`, linked as "Our results"); there the
  walkthrough accepts only rates `/public/results` computed (axis ticks aside). The viewer's welcome page uses the
  same `ResultsPanel` with `/viewer/results`.
- **Companion character:** removed (below).
- **Fonts are in the app (DEC-159):** `frontend/src/assets/fonts/` (Google's own rules, SIL OFL, `LICENCES.md`). Never import a font or
  stylesheet from another site: production's CSP allows fonts from the site only, and `test_quality_left.py` fails on a Google font link.
- **Login and signup** share the same light frosted-glass design over the site background. Signup shows the Google button only when `VITE_GOOGLE_CLIENT_ID` is set; login has none.
- **Contrast (ACC-3, DEC-107 step 16):** `node e2e/contrast.mjs known` and `python e2e/contrast_check.py
  e2e/out/contrast` first (11 known ratios must all match), then without `known`: every page, each role's home,
  0 below AA on 18 November. It captures with the window as tall as the page (a full-page capture paints the
  fixed sidebar only at the top: 475 false failures) and waits for fades to stop. Never fade text with
  `opacity-*` (muted text at 70% fails); never write a palette swatch lighter than Sebum as text; give a banner a
  solid ground. Run it after any colour change. Chart text in SVG and placeholders are not measured.

## Companion character: removed

The lilac companion that walked and reacted to actions on app and auth pages was removed on
2026-10-15 at the owner's request. It is no longer rendered anywhere. The landing page keeps its own
scroll-driven character (`OvuliteLandingPage.tsx`, `RollingCharacter` and `HitBubble`), which is a
separate piece of code. Login and signup use the shared `components/backdrop/SilkBackdrop.tsx`
(see the site background note above).

## On hold by the owner (5 and 9 November 2026)

- **Frontend revamp** (DEC-82, DEC-83): **every role gets its own screens**, never one layout for all.
  `docs/FRONTEND_SPEC.md` §2 has the roles as the owner described them: the administrator sees everything and can view
  the app as any role; the embryologist is the central role (lab, grading, pregnancy estimate); the veterinarian has
  everything about transfers and **no lab work**; the researcher reads analyses and no record (DEC-146). The owner's earlier
  reference images are withdrawn. No frontend work until the owner restarts it; then each role's home is prototyped in
  the real app and approved before the rest. The rules above (blue-grey palette, landing page character) describe
  today's code and change at PLAN 4.1.
- **Embryo grader: option A since 18 November** (DEC-107 step 14, DEC-112, migration 036). It answers poor (grade 3) or
  usable (grades 1 and 2), never a grade (the owner's answer to OI-19, confirmed by the vet team on 2 December, DEC-156). `ml/grading/option_a.py` serves the model
  in `ml/artifacts/grading/option_a_v1/` (git-ignored) and refuses it if its SHA-256 differs from its metadata; every
  figure the screen shows comes from that metadata. Tested once: 61 of 72 (74.7 to 91.2%), always usable 59.7%.
  `train_option_a.py` refuses a second run (it would re-read the locked images); do not retrain without the owner.
  An answer goes in `embryo_ai_assessments.answer`, never in `embryos.grade`. The measurements need scikit-image,
  which Smart App Control blocks here now and then: train or check in the demo's Linux image. The dataset card
  holds every figure. 58.7% is how often all three graders agree, not a ceiling; the wording is fixed.
- `docs/Blastocystimages/` is unpacked from the tracked `docs/dataset/Blastocystimages.zip` (`docs/RUNNING.md` §9).
  The licensed photos once in `frontend/public/images/` were deleted on 2 December (unused; DEC-160); those there now are Eman's (3 and 4 December), used, with their sources in `CREDITS.md`. A photo from a
  Google search has no known licence and does not go on the site.

## House style

Do not ship UI that implies more certainty than the data supports. Several fixes in this repo
exist solely because a screen did: a hardcoded ROC-AUC 0.78, an export button that fired
confetti and produced no file, a "Prediction Confidence 95%" tile that was really form
completeness, a "retained 286.5%" from comparing independent cohorts. If a number cannot be
computed honestly, say so on the screen instead.
