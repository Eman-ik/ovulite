# Ovulite: implementation status

| | |
|---|---|
| **Status** | Current. What is built, partly built or missing, requirement by requirement, against [SRS.md](SRS.md) 2.6. |
| **Version** | 1.47, 18 November 2026 (each role's home and menu, DEC-107 step 12; field rules and migration 035, step 11; the veterinarian's worklist, step 10; the embryo bank's screens, step 9; the client report, step 8; the orders screens, step 7; the orders backend and migration 034, step 6; the case history on the transfer page, step 5; the outsider results pages, step 4; their backend, step 3; insemination, DEC-107 item 2; the demo stack, DEC-107; migrations 032 and 033, review flags, lost to follow-up and the check's method; 031, QC-alert and prediction states; 030, sign-up reasons and consultation requests; 029, the frozen embryo bank; the browser checks for 027 and 028; migration 028, record versions, 027, corrections with a reason, 026, void and deactivate instead of delete, 025, client orders, 024, inseminations, and the schema proposal's four migrations of PLAN step 3.2: 023 clients, 022 undated losses and calvings, 021 pooled OPU sessions, 020 CL to 0.01 mm; the repository clean-up of 14 November; 1.1 plus PLAN steps 0.2 to 0.6, 2.1, 1.1, 1.2 and 2.2 to 2.6, the analytics funnel fix, the token library and the owner's Heat rule, and the documentation of 5 and 9 November; §7 has the latest test results) |
| **Checked against** | Branch `integration/ovulite-complete` the development branch (DEC-60), at `3b714d7` (PLAN step 2.1, pushed 10 November 2026) plus the first part of PLAN step 1.1. File paths below are on that branch. |
| **Scope** | This repository only (DEC-55): its local branches and the branches on `origin` (`Eman-ik/ovulite`). |
| **Method** | Reading the code, migrations and routes on the development branch, the archived audit of 31 October 2026, and the import reports in `OVULITE_DATASETS/_audit/import_runs/`. Version 1.1 adds a **QA session on 1 November 2026**: the backend and frontend run against a copy of the development database; accounts for every role created through the real sign-up and approval flow; every parameter-free read endpoint called as each role; about 30 journeys exercised through the API; and every one of the 57 screens opened in a browser as each of the five roles, plus phone width and signed out. Rows marked "QA 1 November" were observed live. |
| **Changes** | Updated at the end of every phase of work, following [Changing the documentation](README.md#changing-the-documentation). |

**Status words.** **Built**: the requirement is met in code. **Partly**: some of it is built; the note says what is
missing. **Not built**: nothing yet. **Not checked**: not verified for this edition. **Removed**: the SRS removed
the requirement; the note says if code for it is still present. A note *on integration/inshal* means that branch of
this repository has work towards the requirement which the development branch lacks (§2).

---

## Contents

1. [Summary](#1-summary)
2. [Branches of this repository](#2-branches-of-this-repository)
3. [Functional requirements](#3-functional-requirements)
4. [Non-functional requirements](#4-non-functional-requirements)
5. [Data in the development database](#5-data-in-the-development-database)
6. [Findings from the October audit](#6-findings-from-the-october-audit)
7. [Tests, CI and build](#7-tests-ci-and-build)
8. [Repository clean-up candidates](#8-repository-clean-up-candidates)

---

## 1. Summary

| Area | Built | Partly | Not built | Not checked | Removed | Total |
|---|---:|---:|---:|---:|---:|---:|
| 1 Accounts and access | 18 | 5 | 2 | 0 | 1 | 26 |
| 2 Core case, animal and client data | 23 | 21 | 14 | 1 | 0 | 59 |
| 3 Laboratory and embryo bank | 12 | 6 | 4 | 0 | 1 | 23 |
| 4 Veterinary: transfer and insemination | 20 | 9 | 6 | 1 | 0 | 36 |
| 5 Pregnancy prediction | 15 | 5 | 4 | 1 | 1 | 26 |
| 6 Embryo grading | 6 | 3 | 6 | 3 | 2 | 20 |
| 7 Dashboard, analytics and public results | 22 | 6 | 4 | 2 | 0 | 34 |
| 8 Quality control | 7 | 3 | 7 | 0 | 0 | 17 |
| 9 Literature assistant | 10 | 2 | 2 | 3 | 0 | 17 |
| 10 Reports, audit and export | 5 | 3 | 6 | 1 | 1 | 16 |
| 11 Matching | 1 | 0 | 9 | 0 | 3 | 13 |
| Non-functional | 28 | 22 | 6 | 24 | 1 | 81 |
| **All requirements** | **167** | **85** | **70** | **36** | **10** | **368** |

**The five gaps that matter most now**

1. **Some of the programme's records are still outside the database**: the 189 client-report lines and 139 reported
   summary figures (no report table yet) and 587 treatment cycles linked to no transfer (§5). Everything else came in
   with migrations 021 to 025: pooled OPU sessions, undated losses and calvings, clients, inseminations, orders.
2. **The pregnancy model does not beat chance** in its recorded evaluation (AIG-8), and model files are not in git, so a
   clean checkout has none (PLAN 6.1, 6.2).
3. **No order counts a delivered pregnancy yet**: since 17 November orders are recorded, linked and followed on
   screen (DEC-107 steps 6 and 7), but none of the 20 imported orders records what counts as delivered, so none
   counts one until the owner or the vet team decides (DEC-108); only 13 of their transfers are linked.
   Since migrations 026 to 029, nothing is deleted, corrections need a reason, two people cannot overwrite each
   other, and the frozen embryo bank is recorded.
4. **Production runs the development servers**: the frontend is Vite's development server and the backend reloads on
   every file change, so nothing is built for real traffic and no script-source Content-Security-Policy can be set
   (SEC-16; DEPLOYMENT §4).
5. **The screens are one layout for every role**: each role is to get its own screens (DEC-82), which waits for the
   owner to restart the frontend work (Phase 4, DEC-83).

Closed on 13 November (PLAN 2.6), which ends Phase 2: integrity and error answers. Every request refuses fields its
record does not have, instead of dropping them with 200; an update meets the rules of a new record, so an edit can no
longer save an embryo stage of 99 or remove a donor's tag; exports cannot run a spreadsheet formula and open with
lines saying what they hold; and every error answer is generic, carries its request id and reaches the browser
readable, never "unreachable" (SEC-14, FR10.11, FR10.7, SEC-18).

Closed on 13 November (PLAN 2.5): sign-in and sessions. Failed sign-ins are limited per address and per username, with
longer waits for an address that keeps coming back; a session ends after 30 minutes without activity, with a warning
first, and the server refuses to renew an idle one; the refresh token is an HttpOnly cookie that page scripts cannot
read; staff join through a single-use invitation link; the published database password left the five scripts; nothing
about sign-in is written to the browser console; administrators are told when accounts were locked (FR1.7, FR1.19,
FR1.22; SEC-16 partly, until the frontend is built and can have a script-source policy).

Closed on 12 November (PLAN 2.4): the pregnancy estimate claims only what its model supports. No fixed-noise interval;
an explanation that names only the inputs the case has, with their values; a refusal when key inputs are missing; an
estimate offered from the transfer, filled from its record and stored against it; and a plain message when no model is
installed (FR5.5, FR5.6, FR5.8, FR5.9, FR5.22, FR5.26).

Closed on 12 November (PLAN 2.3): trends over months still awaiting results. Such a month no longer breaks the
analytics trend; transfers awaiting a result are counted apart and left out of every rate; recent periods are marked
incomplete and left out of the takeaways; a lab count not recorded yet is not a zero; and the dashboard's pregnancy
card and "What Changed" no longer claim a change that one or two results cannot show (FR7.22, FR7.21, FR7.7, FR7.8).

Closed on 12 November (PLAN 2.2): the transfer rules. Saving a transfer marks its embryo Transferred; a recipient who
is pregnant or awaiting a check is refused, naming the transfer that holds her (300 days for a pregnancy with no
recorded outcome, DEC-87); dates in the future or before 2000 are refused; a new transfer needs its ET number; the
dashboard's default window ignores future records; an implausible calving is refused instead of breaking the outcome
page; and a veterinarian's transfer form chooses the lab's embryo instead of writing it (FR4.6, FR4.15, FR4.28, FR2.3,
FR7.28, FR4.9, FR4.3).

Closed on 10 November (PLAN 2.1): viewers no longer reach any record. Every staff endpoint refuses them and every
staff screen sends them to `/welcome`; the results page they will read is PLAN 5.1 (SEC-17, DEC-21).

**Closed outside the code:** the shared repository `Eman-ik/ovulite` was public, with the programme's workbook and
client names on its default branch (DEC-16). It is private (checked through GitHub's API on 10 November), and this
branch was pushed that day with the owner's permission. Whatever was public before may have been copied; that cannot
be checked.

---

## 2. Branches of this repository

| Branch | Where | Tip | What it holds | State |
|---|---|---|---|---|
| `integration/ovulite-complete` | Local and `origin` (pushed 10 November 2026, the repository being private); **checked out in this folder** | `3b714d7`, PLAN step 2.1 | Four earlier local branches merged (the datasets and importer, the transfer-list fixes, the open-questions panel, the frontend restructure), the Phase 1 security repairs, the owner's access decisions, one organization, and PLAN steps 0.1 to 0.5 with the documents (DEC-75). Later changes stay uncommitted until the owner gives permission (DEC-56) | **Development branch** |
| `feat/admin-laboratory-ordinal-grading` | Local and `origin` (default) | `56cf6be` | The shared base | Never touched (DEC-60) |
| `integration/inshal` | `origin` only | `53a68ae` | 26 commits on the shared base, the last 4 pushed on 18 October: model monitoring (migration 019), account security with lockout, password policy and resets (020), four roles (021), per-role dashboards, the SDS test plan as tests, nine workflow rules, form rules, IVM on the timeline | **Not in the development branch.** A merge would conflict in 28 files, and the four-role model and invitation-only sign-up contradict DEC-20, DEC-23 and SRS FR1.3 |

The four merged local branches (`data/et-summary-datasets` `b0426c7`, `fix/transfer-list-and-pregnancy-results`
`eed5940`, `feat/transfer-open-questions` `c62bae6`, `refactor/frontend-restructure` `e1d1368`) were deleted on
1 November 2026 with the owner's approval; every commit in them is in the development branch. The stale `qa-inshal`
worktree was removed on 2 November (§8).

---

## 3. Functional requirements

### 3.1 Module 1 — Authentication, accounts and access

| ID | Status | Evidence or gap |
|---|---|---|
| FR1.1 | Built | Sign-in by username or email, case-insensitive (`backend/app/api/auth.py`, `login`) |
| FR1.2 | Built | `/admin/users`: create, update, deactivate |
| FR1.3 | Built | `ck_users_role` allows the five roles plus the synonyms `organization_admin` and `et team` (`backend/app/models/user.py`) |
| FR1.4 | Built | PLAN 2.1 (10 November): every one of the 183 operations is listed with the roles that reach it in `backend/tests/regression/test_role_access.py`, which fails on any operation added without a decision and calls each read as each role; checks there pin the owner's rules (viewers reach no record, veterinarians no lab work, researchers change nothing). Lab, analytics, research and staff routers are guarded in `app/main.py` |
| FR1.5 | Built | Logout and password reset end sessions; refresh credentials rotate; a replayed one is refused (Phase 1, `ab463b3`) |
| FR1.6 | Built | PLAN 1.1 (11 November; migration `019_account_security`, DEC-86): five consecutive failed sign-ins lock the account for `OVULITE_LOCKOUT_MINUTES` (15 by default). A locked account is refused before its password is checked, an unknown username never reads as locked, and a successful sign-in clears the count. An administrator unlocks it from Settings › Users (`POST /admin/users/{id}/unlock`, audited). Live check passes |
| FR1.7 | Built | 13 November (PLAN 2.5): a session ends after `OVULITE_IDLE_TIMEOUT_MINUTES` (30) without mouse, keyboard, touch or scroll activity in any open tab; 2 minutes before, a warning counts down with **Stay signed in**; the sign-in page then says why. The server enforces it too: a refresh token lives for the idle period plus the 5-minute renewal interval and is renewed only while the user is active, and no session outlives 7 days (`auth_time`). Tests: `tests/regression/test_sign_in_and_sessions.py`, `tests/e2e/test_sessions.py`, journey "Idle sign-out" |
| FR1.8 | Removed | — |
| FR1.9 | Built | PLAN 1.1 (11 November): one rule, `app/auth/password_policy.py`, on every path that sets a password here: sign-up, an administrator creating an account, and an administrator's reset. At least 10 characters, at most 128, and 35 very common passwords refused (among them `ovulite2026`, the development password published in this repository), each with its reason. Adapted from `5f175c8`, whose rule (8 characters and four character classes) is not the SRS's. Changing one's own password and accepting an invitation do not exist yet; they must use the same rule |
| FR1.10 | Partly | An administrator resets a password, and since PLAN 1.1 the user must set a new one at the next sign-in: until then the API answers only `/auth/me`, sign-out and the change, and every screen leads to `/change-password`. No self-service reset by email link: it needs an email service, which does not exist, so the "Forgot password?" control stays removed (USE-13) |
| FR1.11 | Partly | Format checked; email addresses are not unique regardless of letter case (audit S-12) |
| FR1.12 | Built | Migration 030 (16 November, DEC-102): the form asks for full name, email, phone, farm or business name, the reason (required) and a password; a request without a reason is refused (422), and the approval queue shows the reason, phone and business. Since 1 November a sign-up is an inactive viewer pending approval, and `role=admin` is refused (403) |
| FR1.13 | Built | QA 1 November: creating an organization returns 410 for everyone; startup warns if more than one exists (`399bfd6`) |
| FR1.14 | Partly | Self-deactivation and removing the last administrator are refused (`api/admin.py`); the case of a missing or empty "active" value is not re-tested |
| FR1.15 | Built | QA 1 November: a pending account gets 403 "Your account is waiting for an administrator's approval" after a correct password; unknown user and wrong password share one message |
| FR1.16 | Built | `auth.login.success` and `auth.login.failure` audit events (`models/audit_event.py`) |
| FR1.17 | Built | 18 November (DEC-107 step 12): each role's sidebar is its own menu (`ROLE_MENUS` in `frontend/src/app/navigation.ts`, from FRONTEND_SPEC §3 on today's pages): its work, in its words and order; `menuFor()` leaves out any entry the role may not open or that is not built, and the walkthrough fails a menu entry that refuses or redirects its role, two roles with the same menu, and a laboratory entry in the veterinarian's. A deep link outside the role shows the access-denied panel ("Your role does not have access to …; the server enforces the same rule"), and a viewer's deep link to a staff screen leads to `/welcome`, which shows the viewer results (FR7.31, since 17 November). Before: PLAN 2.1: the sidebar, search and routes follow what the API allows each role (`canViewStaffData`, `canViewLab` in `frontend/src/lib/roleRoutes.ts`); a veterinarian's link to a lab screen shows an access-denied panel, and lab parts of the farm and animal pages are left out for them rather than shown as zero. A viewer signs in to `/welcome`, which reads nothing, and every staff URL sends them back there: the viewer results page it should lead to is FR7.31, PLAN 5.1 |
| FR1.18 | Partly | PLAN 2.1: approval grants only the viewer role; a request to approve with another role is refused (422), and a staff role is a separate, audited change. The queue has no applicant's reason, no count of waiting requests and no note |
| FR1.19 | Built | 13 November (PLAN 2.5): an administrator invites from Settings › Users with a staff role (administrator, embryologist, veterinarian or researcher; viewers sign up); the server sets 7 days; the link is shown once and only its SHA-256 digest is stored; `/auth/invitations/{token}` shows and accepts it (404 unknown, 410 expired or cancelled, 409 already used), creating an active account with the invitation's role and email, password rules applied; one open invitation per email; creating, accepting and cancelling are audited. Ovulite sends no email: the administrator copies the link |
| FR1.20 | Built | The role is read from the database on every request; a deactivated user's credentials are refused |
| FR1.21 | Built | PLAN 1.1: a reset or a change of password ends every other session (tokens carry the password's fingerprint); a change returns fresh tokens to the session that made it. Every role, viewers included, changes their own password at `/change-password` (`POST /auth/change-password`), with the FR1.9 rule |
| FR1.22 | Built | 13 November (PLAN 2.5): failed sign-ins are limited to 10 a minute per address and per username (`OVULITE_SIGN_IN_ATTEMPTS_PER_MINUTE`), refused with 429 and Retry-After before the password is checked; an address that reaches the limit again within 15 minutes waits twice as long each time, up to 15 minutes, while a username never waits more than a minute, so failures sent from elsewhere cannot keep a real user out; sign-up is limited per address; refused refreshes, Google sign-ins and invitation links count; `X-Forwarded-For` is believed only from `OVULITE_TRUSTED_PROXIES` (limiter, throttle and audit log); the dashboard tells administrators how many accounts were locked in the last 24 hours. The counts live in the process's memory (one process today). There is no password-reset request to limit: Ovulite sends no email |
| FR1.23 | Partly | 5 November (PLAN 0.3): the demonstration login is off unless `OVULITE_ENABLE_DEMO_GOOGLE=true`, never works in production and has no button on the sign-up page. The real Google button shows only when a client ID is set, and now works: without `GoogleOAuthProvider` it blanked the page. Missing: a Google sign-up asks for no contact details or reason (PLAN 5.1) |
| FR1.24 | Not built | — |
| FR1.25 | Built | Migration 030: an approved viewer sends a request with a message from the welcome page and sees its status (Open or Handled); administrators see every request, with the requester's contact, in Administration › Consultations and mark it handled; a viewer sees only their own; audited; handling changes nothing else |
| FR1.26 | Not built | New 9 November (DEC-82); PLAN 4.2 |

### 3.2 Module 2 — Core case, animal and client data

| ID | Status | Evidence or gap |
|---|---|---|
| FR2.1 | Partly | Recipients are unique by farm and tag. Donors have no farm, so the importer writes the farm into the tag text to keep same-tag donors apart |
| FR2.2 | Built | Donor, sire and recipient models carry these fields (not re-verified field by field) |
| FR2.3 | Built | PLAN 2.2: a new transfer without an ET number is refused (422), a repeated one too (409; unique within the organization since migration `005`), and an edit cannot remove one (422). All 931 imported transfers have one. QA on 1 November had saved four without one. The owner confirmed the rule on 12 November (DEC-88). Regression, integration, live and browser checks pass |
| FR2.4 | Built | Links to another organization's records are refused on every write path (`76b538c`) |
| FR2.5 | Built | 17 November (DEC-107 step 5): the transfer page draws the "Case history" from the records (`app/services/case_history.py`): OPU (with the donor), IVM, IVF (with the sire), freezing, each placing or move in the embryo bank, the thaw and whether the embryo survived it, the transfer, every pregnancy check with its method and day, lost to follow-up, and each calving or loss. An event with no date recorded is listed last as "Date not recorded", with the register's words, never given a date; an unrecorded stage is left out. The case's review flags show their state, the vet team's answer and the action taken, with a link to the review queue for those who may answer them. Laboratory steps link to their records only for roles that read the laboratory (veterinarians see them as text, DEC-82). Since PLAN 1.1 the timeline includes the IVM stage (`53a68ae`) |
| FR2.6 | Built | Donor and recipient history on the case (60% release) |
| FR2.7 | Partly | Search by ET number, embryo and sire; client and farm only as free text; no earlier tags |
| FR2.8 | Partly | Filters by protocol, technician, PC1 result and data issue; farm and client are free text |
| FR2.9 | Built | Paginated lists, page size capped at 100 |
| FR2.10 | Built | Case and transfer detail pages |
| FR2.11 | Built | Shared loading, empty and error states |
| FR2.12 | Partly | Technicians, protocols and laboratories or sites are lists. No lists for culture media, semen suppliers or storage locations |
| FR2.13 | Built | Migration 026 (15 November, DEC-98): a delete deactivates a donor, sire, recipient, protocol or technician (`active`; an update makes it active again); users were already deactivated, and a site any record points at, voided ones and insemination cycles included, is hidden, not deleted. The live check `test_fr2_13_delete_keeps_the_record` passes and is no longer a known gap. Lists still show deactivated records, marked inactive; leaving them out of pickers belongs to the screens (Phase 4) |
| FR2.14 | Built | Provenance in case metadata and intake governance (migration `011`) |
| FR2.15 | Built | Manual canonical entry (`/intake/manual`) |
| FR2.16 | Partly | PLAN 2.2: a new transfer needs its ET number and transfer date; the recipient, technician and protocol are chosen from existing records. Heat observed is true or false, not Unknown / Yes / No |
| FR2.17 | Built | Inspect, map, preview, commit (`backend/app/api/canonical_intake.py`) |
| FR2.18 | Partly | Normalization exists; no declared date format; a blank heat observed is not mapped to Unknown |
| FR2.19 | Built | Valid rows commit in one transaction |
| FR2.20 | Built | Import report and rejection log (60% release; not re-tested) |
| FR2.21 | Built | Duplicates by ET number and embryo identifier (migration `011`) |
| FR2.22 | Built | Original file and checksum kept; downloadable (`/intake/batches/{id}/source`) |
| FR2.23 | Built | Mapping revisions (`/intake/batches/{id}/revisions`) |
| FR2.24 | Built | Synthetic files quarantined; demonstration seeding refuses a database holding real records |
| FR2.25 | Partly | `/intake/schema` publishes the definition; a downloadable blank template was not found |
| FR2.26 | Partly | QA 1 November: a veterinarian can inspect an import file; only administrators and data managers should (Appendix G, OI-11) |
| FR2.27 | Not built | — |
| FR2.28 | Not built | — |
| FR2.29 | Not built | — |
| FR2.30 | Not built | — |
| FR2.31 | Partly | The offline importer reads identifiers as displayed text; the screen import was not checked |
| FR2.32 | Not built | A sire needs a full record |
| FR2.33 | Partly | Farms exist as sites (`laboratories`, type Farm), each linked to its client where known (9, migration 023). Transfers and recipients also hold the farm as free text |
| FR2.34 | Not built | — |
| FR2.35 | Not checked | The checksum is stored; whether a repeat import is stopped was not checked |
| FR2.36 | Not built | — |
| FR2.37 | Not built | — |
| FR2.38 | Not built | No handling of multi-values, ranges or placeholders in `backend/app/services/canonical_intake.py` |
| FR2.39 | Not built | — |
| FR2.40 | Not built | — |
| FR2.41 | Not built | — |
| FR2.42 | Partly | `.ods` only through the offline importer (`backend/scripts/import_ovulite_datasets.py`); the screen takes CSV |
| FR2.43 | Not built | No file-size or row limit in the intake code |
| FR2.44 | Not built | — |
| FR2.45 | Partly | The legacy loaders are retired and seeding is guarded. The offline importer is a second path with its own validation |
| FR2.46 | Partly | Migration 027 (16 November, DEC-99): changing a recorded date, outcome, animal or lineage link or the ET number of a clinical record, through any of its 11 update routes, is refused (422) without a reason; with one, each field is kept in `record_corrections` with its old and new value, who and when, and listed with the case (`GET /corrections/`, the case timeline, the transfer's page). Filling an empty field needs none. Analytics follow the corrected record; a corrected first-check result reaches the predictions that had recorded an outcome. The screens ask for the reason when the server does. Not built: model monitoring, which will read those outcomes (PLAN 6.1); an import that updates a record (FR2.36) |
| FR2.47 | Partly | Migration 026 (DEC-98): transfers, embryos, OPU sessions, IVF batches, treatment logs and pregnancy checks are voided with a reason (422 without one), with who and when; one rule in the data layer (`_hide_voided`, `app/models/mixins.py`) leaves them out of every list, count, statistic, export and check; administrators read them (`GET /admin/voided`; `include_voided=true` on a transfer), others get 403. The OPU and IVF screens ask for the reason. Not built: training still reads a fixed file, not the database (PLAN 6.2), and no screen lists voided records (Phase 4) |
| FR2.48 | Partly | Migration 032 (17 November, DEC-104): the 183 questions on 136 transfers are records in `review_flags`, listed in the review queue (Data › Review Flags), answered by a veterinarian or an administrator and closed only by an administrator with the action taken or as not an issue; the transfer list counts those not yet closed; an import adds new ones once. Not yet: the 106 other questions in the import report (18 possible duplicate sires, 2 donor codes, 6 ambiguous clients as clients, 32 treatment cycles, 57 lab-sheet differences, 2 report lines and other values recorded differently) are not records yet |
| FR2.49 | Partly | Transfer responses tolerate old rows and mark data issues; other lists were not checked |
| FR2.50 | Partly | Client-report differences are kept as review flags on the transfer; there is no record of reported figures |
| FR2.51 | Partly | Migration 023 (15 November): `clients` with code, name, contacts and notes, and the farms each owns (`laboratories.client_id`); the 35 register clients imported, the six that may be another client kept separate and flagged; `/clients` read by staff, changed by administrators, contacts shown to administrators only. Not built: a screen to add or edit a client |
| FR2.52 | Partly | Transfers link to their client (`client_id`, migration 023; 592 linked) and show "Client" with the customer as recorded beside it; inseminations and client-owned frozen embryos have no link yet |
| FR2.53 | Built | Migration 025 (15 November): orders with client, pregnancies ordered, state (§3.12.9), terms as written, and columns for what counts as delivered and who supplies donor, semen and recipients; the 20 orders imported. 17 November (DEC-107 step 6, migration 034): `/orders` records and changes an order (administrators only), with what counts as a delivered pregnancy as first check, second check or days after (DEC-108); states follow §3.12.9, Completed only when the delivered pregnancies reach the number ordered, a reopening only as a correction with its reason, a cancellation with its reason; each save carries its version (REL-8). Since step 7 on screen: **Client Orders** (`/orders`, `/orders/:id`), and each client's page lists its orders. Administrators record an order (client, code, date, pregnancies ordered, what counts as delivered, who supplies donor, semen and recipients, terms, notes), change it, and move it through its states from the order's page; a refusal (completing with too few delivered) shows the server's reason |
| FR2.54 | Partly | Migration 025: lines with the pairing as written, semen type, quantity and purpose where the sheet says it (379 imported); dam and sire are not yet linked to donor and sire records. 17 November (DEC-107 step 6, migration 034): administrators add, change and remove lines (pairings with donor and sire records, semen type, quantity, purpose); a recorded donor or sire changes only with a reason, and a line from the order sheets is never removed. Since step 7 on screen: **Client Orders** (`/orders`, `/orders/:id`), and each client's page lists its orders. Administrators add a line, change its pairing (donor and sire records, beside what the sheet wrote), semen type, quantity and purpose, and remove a line of their own. Not built: the sex the semen was sorted to (only Conventional or Sexed is recorded) |
| FR2.55 | Built | Migration 025: a transfer and an insemination link to one order line (`order_line_id`); the 13 transfers the order sheets name are linked. 17 November (DEC-107 step 6, migration 034): administrators link and unlink transfers and inseminations to a line: one line each (409 naming the line it already serves), the order's client and the line's kind only, and only while the order is New or In progress. Embryos name their line on the embryo record (migration 029). Since step 7 on screen: **Client Orders** (`/orders`, `/orders/:id`), and each client's page lists its orders. On a line's panel administrators link a transfer by its ET number or an insemination found by the cow's tag, and unlink one. Since step 9 a client's embryo is given its order line on the embryo bank, from the client's orders |
| FR2.56 | Built | 17 November (DEC-107 step 6, migration 034): each order's progress is computed from its linked transfers and inseminations (`app/services/order_progress.py`): delivered under the order's definition, delivered then lost, awaiting a check, not pregnant at the first check, lost, lost to follow-up, and still to deliver; with no definition recorded (all 20 imported orders) delivered is not counted and the answer says why, and a pregnancy reads "pregnant", not awaiting. The client's frozen embryos are listed with their storage end dates, past ones marked. On the imported data: 13 linked transfers in 6 orders. Since step 7 on screen: **Client Orders** (`/orders`, `/orders/:id`), and each client's page lists its orders. The order's page shows each count, "Not counted" with the reason where the order records no definition, and every linked record with its state and why; the list shows each order's delivered and still to deliver |
| FR2.57 | Built | Migration 025: the sheets' figures are stored as reported figures (`reported_*`), apart from anything computed; since 17 November (DEC-107 step 6) the order's answer returns them beside the computed figures and lists each one that differs (pregnant at the first and second check, remaining; per line pregnancies, aborted, pending, embryos in stock), never adding them. Since step 7 on screen: **Client Orders** (`/orders`, `/orders/:id`), and each client's page lists its orders. The order's page shows the sheets' figures beside the records' and lists each difference, for the order and for each line |
| FR2.58 | Built | 17 November (DEC-107 step 6, migration 034): the order's terms are blank in every answer to anyone but an administrator; progress and pairings are read by all staff; viewers reach no order endpoint (403). Since step 7 on screen: **Client Orders** (`/orders`, `/orders/:id`), and each client's page lists its orders. The terms show to administrators only, marked so; other staff see the progress and pairings and no edit control; a viewer is sent to the welcome page |
| FR2.59 | Partly | Migration 025: the 20 orders and 379 lines imported with their reported figures; a line names its transfer where the sheet gives one. Not built: a flag on the lines that cannot be linked |

### 3.3 Module 3 — Laboratory workflow and frozen embryo bank

| ID | Status | Evidence or gap |
|---|---|---|
| FR3.1 | Built | Migration 021 (15 November): a session lists its donor or donors (`opu_session_donors`); usable and graded oocytes are checked against those recovered |
| FR3.2 | Built | IVM batches (`models/ivm_batch.py`, `/lab`) |
| FR3.3 | Partly | Semen type, no sorted sex |
| FR3.4 | Partly | Stage, grade, status and lineage; no mixed lineage for pooled sessions. No screen records a fresh embryo from its IVF batch: since 18 November only the embryo bank's form records an embryo, a frozen one (DEC-107 step 9) |
| FR3.5 | Partly | PLAN 1.1: a new IVF batch needs an IVM batch of its own OPU session (422), and a change of session or IVM batch must still match (from `19ac319`); an embryo's OPU session and IVF batch must belong together (from `32b1c5f`). Not enforced: an embryo without an IVF batch |
| FR3.6 | Built | Lab board, inventory and embryo timeline (`/lab`) |
| FR3.7 | Partly | Statuses are In Culture, Transferable, Frozen, Thawed, Assigned, Transferred and Discarded (not all the SRS's names; renaming waits for the owner); a discard needs a reason; Thawed is set only by a thaw and never frozen again, and a frozen embryo leaves the bank only by its thaw (migration 029); QA 1 November: a transferred embryo stayed Transferable (FR4.6) |
| FR3.8 | Built | Migration 029 (16 November, DEC-101): the inventory names each frozen embryo's place ("location not recorded" when it has none) and owner; the transfer form offers Transferable and Thawed embryos, and frozen ones for their thaw |
| FR3.9 | Partly | `/lab/donors/{id}/summary` (read by the frontend through `lib/resources.ts`): sessions, oocytes, embryos, transfers and the pregnancy rate; since migration 021 a pooled session counts whole for each donor and is flagged (`pooled_sessions`, DEC-94). An embryo from a pooled session has no single donor and is not yet counted for its donors |
| FR3.10 | Removed | Merged into FR2.12 |
| FR3.11 | Built | Counts accept zero (`ge=0` in the lab schemas) |
| FR3.12 | Built | Migration 021 (15 November): several donors per session in the order recorded, with the tag as written; totals stay on the session and are never split; 135 pooled sessions imported (DEC-94) |
| FR3.13 | Not built | No re-check of child records when a parent count is edited |
| FR3.14 | Not built | — |
| FR3.15 | Not built | — |
| FR3.16 | Built | Migration 029: `storage_locations` (tank, canister, cane, straw position), a controlled list (`/storage-locations/`); a frozen embryo has one place, and two embryos cannot share a straw (refused, and a partial unique index). Placing on a screen is not built (the API only). Since 18 November (DEC-107 step 9) on screen: **Embryos › Embryo bank** (`/embryos/bank`): the places by tank, canister and cane with the embryo each holds; the laboratory adds places (a range at once) and removes free ones, and places an embryo in a free straw |
| FR3.17 | Built | Migration 029: freezing method, operator and straw label beside the date; the freezing follows the IVF date and precedes any transfer (DR-5). Since 18 November (DEC-107 step 9) on screen: **Embryos › Embryo bank** (`/embryos/bank`): the laboratory records a frozen embryo with its freezing date, method, operator and straw label |
| FR3.18 | Partly | Migration 029: the owner is the programme or a client with the order line, which must be the client's; a client-owned embryo's storage ends 2 years after freezing unless another date is given. Not built: reading the end date from the order's terms, which are free text. Since 18 November (DEC-107 step 9) on screen: **Embryos › Embryo bank** (`/embryos/bank`): the owner, the client's order line and the storage end date, set on the embryo's bank panel; a change of a recorded end date asks why (FR2.46) |
| FR3.19 | Built | Migration 029: every placement and move (`embryo_moves`) with the date, the person and who recorded it; audited. Since 18 November (DEC-107 step 9) on screen: **Embryos › Embryo bank** (`/embryos/bank`): each move from and to, with its date and who recorded it, on the embryo's bank panel and its page |
| FR3.20 | Built | Migration 029: the thaw (`embryo_thaws`, one per embryo) with the time, the person, whether it survived, stage and grade after thawing, the place it came from and the transfer it was for; a failed thaw discards the embryo ("failed thaw"); a frozen embryo is transferred only after its thaw (BR3.20). Veterinarians record it on the transfer form |
| FR3.21 | Built | 18 November (DEC-107 step 9): the embryo bank lists the frozen embryos whose storage ends within 30, 60 (the default), 90 or 180 days, and those past it, with the owner, for an administrator to contact; the figures count both. Nothing is discarded automatically (BR3.21) |
| FR3.22 | Not built | — |
| FR3.23 | Built | Migration 029: a frozen embryo's bank record and inventory row say "location not recorded" and "freezing date not recorded" |

### 3.4 Module 4 — Veterinary workflow: embryo transfer and insemination

| ID | Status | Evidence or gap |
|---|---|---|
| FR4.1 | Built | Recipient evaluations (`/vet/recipients/{id}/evaluations`) |
| FR4.2 | Partly | PLAN 1.1: an embryo already marked Transferred, or already in a transfer, is refused (409), on a new transfer and when a transfer is moved to another embryo; editing a transfer that keeps its own embryo still works. PLAN 2.2: the recipient must be available (FR4.15), and two saves at the same moment cannot take one embryo, because each transfer save holds a lock on the organization's row in the database. Live check, six simultaneous saves: one accepted and five refused, for one embryo and for one recipient; with the lock removed, four to six were accepted. Not built: Reserved, Discarded and the thaw rule for frozen embryos |
| FR4.3 | Partly | Transfer recorded; since PLAN 1.1 a new transfer without a recipient is refused (BR4.3; older records stay editable); no check that the recipient is active; farm and client as text. PLAN 2.2: the form chooses an embryo the lab recorded as Transferable and never writes the embryo record, so a veterinarian can save a transfer with its embryo (browser check as `qa_vet`, 12 November: no write to `/embryos`). Its lists of recipients, donors, sires, technicians and protocols now read every page; they read only the first 100, so most of the 629 recipients could not be chosen. Frozen embryos are not offered until the thaw step exists (FR3.20) |
| FR4.4 | Built | Checks with number, result and method (migration 033: the SRS's methods, FR4.23) |
| FR4.5 | Built | Transfer history by recipient, embryo and case |
| FR4.6 | Built | PLAN 2.2: saving a transfer sets its embryo to Transferred. Moving a transfer to another embryo, or deleting it, frees the first unless another transfer uses it: a frozen embryo goes back to Frozen, a fresh one to Transferable. QA on 1 November had found a transferred embryo still Transferable. Regression, live and browser checks pass |
| FR4.7 | Built | PLAN 1.1: an exact duplicate (same embryo, recipient and date) is refused because its embryo is already in a transfer (409); a repeated ET number by its unique key (409). Live check passes. Two transfers with no embryo are not compared, as the SRS's triple names the embryo |
| FR4.8 | Built | A Recheck is not counted as a result |
| FR4.9 | Built | PLAN 2.2: a calving dated before its transfer, or whose gestation works out outside 150 to 330 days, is refused (422), new or edited (an edited date recomputes the gestation), and the message points to recording a loss instead; QA on 1 November got 500 for a calving 100 days after transfer, and every later read of the outcome chain failed (audit F-01). The range is the one the calving form already applied to a typed gestation. A calving stored before these rules is read back as recorded, so the outcome page keeps working. A check or loss dated before its transfer is refused too. Since migration 022 (15 November) a loss or calving whose date was never recorded is saved with no date, `date_basis` 'not_recorded' and the register's words (`recorded_as`), and no date or gestation is estimated; the 22 undated ones are imported |
| FR4.10 | Partly | Protocol templates exist; no natural-heat type |
| FR4.11 | Built | Enrolment and day-by-day schedule (migration `014`) |
| FR4.12 | Built | 18 November (DEC-107 step 10): the worklist is computed on the server (`GET /vet/worklist`, `app/services/worklist.py`) and drawn on Activity & Tasks: treatment steps overdue, due today or within 7 days; transfer days due today or past with no transfer, with the latest evaluation; pregnancy checks, a first check due 25 to 60 days after the transfer and overdue after it, a recheck overdue 21 days after it (Appendix F), a cow pregnant at the first check listed for her second check with no deadline (none is set), a transfer lost to follow-up left out; inseminations awaiting a check for the roles that read them (the part is left out for the others). On the real data: 8 first checks overdue, 2 rechecks unresolved since June (ET 877, ET 885), 37 second checks to schedule, 4 inseminations awaiting a check |
| FR4.13 | Partly | QA 1 November: a first check dated before its transfer is refused (422). PLAN 2.2: a check recorded on the diagnosis screen, a loss included, is refused too; it used to be saved and copied onto the transfer's first check, which then broke the transfer's own rule. The other date-order rules were not tested |
| FR4.14 | Built | Audit snapshots (migration `016`) |
| FR4.15 | Built | PLAN 2.2, DEC-87: a new transfer, a transfer moved to another recipient, and a protocol enrolment are refused (409) for a recipient awaiting a check or recorded pregnant within 300 days of that transfer, and the refusal names the transfer and its date. After 300 days with no calving or loss recorded, the transfer is accepted with a notice asking for that outcome. Open, a loss or a calving frees her; a back-dated entry is judged on its own date. In the development database on 12 November: 111 recipients refused as pregnant, 10 awaiting a check, 95 accepted with a notice, 362 free. QA on 1 November had accepted a transfer to a pregnant recipient. Since 17 November (DEC-107 item 2) inseminations count too (FR4.35), and a transfer lost to follow-up frees her |
| FR4.16 | Not built | — |
| FR4.17 | Not built | — |
| FR4.18 | Built | 18 November (DEC-107 step 11, migration 035): a transfer to a recipient whose latest evaluation on or before the transfer date said Not Recommended is saved only with the reason it went ahead (422 `eligibility_override_required` otherwise; the browser asks for it), kept on the transfer (`et_transfers.eligibility_override_reason`), audited with it, shown on the transfer's page and counted in the analytics funnel's coverage ("Eligibility override recorded"). "Ineligible" is the evaluation's own word: a recipient with no CL is ineligible only once FR4.17 is built |
| FR4.19 | Built | 18 November (DEC-107 step 11, migration 035): a plan (`planned_transfers`, `/vet/planned-transfers`) reserves an embryo for a recipient on a date (a fresh embryo becomes Assigned; one open plan per embryo and per recipient, a partial unique index); another recipient's transfer cannot take the embryo, and her transfer form names the plan and chooses its embryo; saving her transfer marks the plan Done with the transfer it became; a cancellation records the reason and the embryo's fate as §3.12.3 allows (frozen and never thawed: returned to stock; thawed: discarded; fresh: either); a plan more than 2 days past its day is listed for action on Activity & Tasks (DEC-109) |
| FR4.20 | Partly | Migration 033 (DEC-105): recorded on the check page with the date, reason and note; refused for a transfer with a result; no check follows; cleared only by an administrator's correction. The dashboard's pregnancy rate leaves it out and counts it apart; the analytics screens do not show that count yet |
| FR4.21 | Built | 18 November (DEC-107 step 10): transfers past the first-check window with no result and rechecks unresolved after 21 days are listed as overdue on the worklist, overdue first; inseminations by their own rule. Tested by rule, each switched off in turn |
| FR4.22 | Not built | — |
| FR4.23 | Built | Migration 033: Ultrasound, Rectal Palpation, Blood Test (PAG) or Blood Test (P4), in the API, the database and the check form |
| FR4.24 | Partly | Imported PC1-pregnant/PC2-open transfers are flagged (46); new entries are not recorded as losses |
| FR4.25 | Not checked | — |
| FR4.26 | Not built | Calving outcome is one field |
| FR4.27 | Not built | — |
| FR4.28 | Built | PLAN 2.2: transfer, check and calving dates in the future or before 1 January 2000 are refused (422), on new records and on edits; a back-dated entry is allowed, and each record keeps its date of entry (`created_at`). QA on 1 November had accepted a transfer dated 2031. Inseminations are not recorded yet (FR4.30); their dates will need the same rule |
| FR4.29 | Built | 18 November (DEC-107 step 11, migration 035): each synchronization enrolment ends with an outcome (`synchronization_enrollments.outcome`, `outcome_reason`, `ended_on`): Transferred when her transfer is saved, or Inseminated, Not transferred (with a reason, for example No CL) or Cancelled (with a reason) from **End this cycle** on the synchronization page; a finished cycle is not reopened, and the PATCH route no longer sets the status. The 764 imported enrolments, all completed with a transfer, read Transferred |
| FR4.30 | Partly | Migration 024 (15 November): cycles with their treatment steps, follicle check and decision (`insemination_cycles`, `insemination_treatments`); the 38 historical cycles imported. Since 17 November (DEC-107 item 2): the Artificial Insemination page records a cycle with its treatment steps, follicle check and decision, and refuses an insemination without its date or a cycle not inseminated without a reason. Not built: the farm, which cycles do not record |
| FR4.31 | Partly | Recorded on the Artificial Insemination page since 17 November: date and time, sire, semen type, straw batch and technician. Not built: the semen's sorted sex, which has no column |
| FR4.32 | Partly | Migration 024: pregnancy results of inseminations are stored (`insemination_checks`, 19 imported); since 17 November a check is recorded on the page by the transfer rules (not before the insemination, one a day, "Lost" only after a Pregnant check). Not built: calvings against an insemination |
| FR4.33 | Not built | — |
| FR4.34 | Built | 17 November: the page's worklist lists inseminations awaiting a check, due from day 30 and overdue after day 45, and a Recheck unresolved after 21 days (FR4.21's default) |
| FR4.35 | Built | 17 November: a cow inseminated within 60 days without a later Open result, or recorded pregnant from an insemination, is refused a transfer, a protocol and another insemination, with the refusal naming the insemination; a cow awaiting a transfer's check is not inseminated. Imported cycles count by the cow's tag |
| FR4.36 | Built | Migration 024 (15 November): the historical cycles are imported with their decision kept, "Not recorded" where the sheet has none, and only a recorded insemination counts as one; the client-view rows were linked in the dataset on 5 November (PLAN 0.5). The 19 cycles the owner removed are held back with that reason (DEC-96). Since 17 November a missing result is added on the page; the audit trail records who and when, and the check's note its source |

### 3.5 Module 5 — Pregnancy prediction AI

| ID | Status | Evidence or gap |
|---|---|---|
| FR5.1 | Built | Inputs validated before inference |
| FR5.2 | Built | — |
| FR5.3 | Partly | QA 1 November: the locally trained LogisticRegression `v20261018_023917` serves predictions; it is not in the repository (`ml/artifacts/` is ignored by git) and is at chance (ROC-AUC 0.489) |
| FR5.4 | Built | Probability, band and summary (thresholds open, OI-7). Since PLAN 2.4 the screen no longer adds an "AI-Assisted Recommendation" chosen by the probability ("favorable conditions... proceed", "select an alternative recipient"), which went beyond experimental decision support (BR5.4) for a model not distinguishable from chance |
| FR5.5 | Built | PLAN 2.4: an estimate opened from a transfer is stored against it and names it by its ET number; another organization's transfer is refused. Inputs, version and user are saved. QA on 1 November: the screen never sent the transfer, so 5 predictions all read "Awaiting Outcome". Regression, live and browser checks pass |
| FR5.6 | Partly | PLAN 2.4: a saved transfer's page and its edit form offer "Estimate pregnancy chance", pre-filled from the transfer, its embryo, donor, sire and IVF batch (`GET /predict/transfer-inputs/{id}`). The form for a new transfer offers it only once the transfer is saved |
| FR5.7 | Built | Out-of-distribution warning (`api/predictions.py`). Found 12 November: an input not entered was flagged as an unseen category ("Unseen cl_side category: None"); since PLAN 2.4 it is listed as not entered instead |
| FR5.8 | Built | PLAN 2.4: no interval is shown, because none can be computed for one case by a valid method with this model, and the result says its uncertainty cannot be quantified. QA on 1 November: every interval was the estimate plus or minus about 0.09 whatever was entered (fixed noise in `compute_confidence_interval`, still used for the training report only). A valid interval needs a model change (Phase 6) |
| FR5.9 | Built | PLAN 2.4: the factors are summed per input the case has, each shown with this case's value; inputs not entered are left out; the method is named ("Linear surrogate (approximate, not SHAP)") and said to be approximate. QA on 1 November: a Fresh embryo with the CL on the left and no technician, client or protocol had `cl_side__Right`, `fresh_or_frozen__Frozen`, `technician_name__Ruben`, `customer_id__DZF` and a protocol named; the screen had also been sending the client "DZF" and the signed-in user as technician by default |
| FR5.10 | Built | Prediction history |
| FR5.11 | Not checked | — |
| FR5.12 | Built | Model performance page from the recorded evaluation |
| FR5.13 | Built | Outcome recorded against a prediction (`/predict/{id}/outcome`); a corrected first-check result reaches the predictions that recorded one (migration 027) |
| FR5.14 | Not built | *Monitoring on integration/inshal* (`8fc632d` to `a4c8907`) |
| FR5.15 | Not built | *Retrain jobs on integration/inshal* |
| FR5.16 | Partly | Training reads `docs/dataset/ovulite_cleaned_et_data.csv` (`ml/config.py`), not the database |
| FR5.17 | Built | Run reports (`ml/artifacts/v…/MODEL_COMPARISON.md`, `outputs/pregnancy_prediction/`) |
| FR5.18 | Built | Each prediction response includes `similar_cases` |
| FR5.19 | Removed | — |
| FR5.20 | Partly | Migration 031 (16 November, DEC-103): an estimate made for a transfer whose first-check result, or a pregnancy check, is already on record is stored as retrospective, shown as such, and can never be the one that counts (`counts_in_monitoring` false). No live monitoring exists yet to leave it out of (PLAN 6.1) |
| FR5.21 | Partly | Migration 031: one estimate per transfer is marked as the one that counts (Used, then Resolved once its outcome is recorded), only before the transfer and not changed after it; a second is refused (409), and the database refuses one too; the others stay Exploratory. The prediction page shows each estimate's state and lets the ET team mark it. A transfer cannot be entered with a future date, so in practice the estimate that counts is marked on the day of the transfer. Live monitoring, which will count only these, is PLAN 6.1 |
| FR5.22 | Built | PLAN 2.4: more than 2 of the 5 key inputs (CL size, embryo stage, fresh or frozen, protocol, heat day) missing is refused with 422 naming them; the result lists every input not entered, and the screen shows them and the server's reason. QA on 1 November: CL size and stage alone gave 18.2% with no warning. The threshold is SRS Appendix F's proposed default |
| FR5.23 | Not built | — |
| FR5.24 | Not built | — |
| FR5.25 | Built | QA 1 November: identical inputs gave identical probability and interval |
| FR5.26 | Built | PLAN 2.4: without a model the screen shows "Prediction is not available: no trained model is installed" and disables the button (browser check); with one, it names the model and version serving. The performance endpoint says "no trained model is installed" instead of the loader's exception text. It used to say the backend was not running (audit F-08) |

### 3.6 Module 6 — Embryo grading AI

| ID | Status | Evidence or gap |
|---|---|---|
| FR6.1 | Built | Upload with type and size checks (`api/grading.py`) |
| FR6.2 | Built | — |
| FR6.3 | Partly | No trained grading model is installed (`/grade/model-info` says so). **On hold by the owner (DEC-78).** Evaluated 5 November on the 482 published images: about 60 to 64% on three grades (46 of 72 locked images, range 52.4 to 74.0%) and 77 to 83% on poor against usable, against the owner's target of 75 to 80% (OI-19; §7; [dataset card](dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md)) |
| FR6.4 | Not built | No low-confidence threshold found in the grading code |
| FR6.5 | Built | AI assessments saved to the embryo (migration `018`) |
| FR6.6 | Not checked | — |
| FR6.7 | Partly | Heatmap endpoint exists; needs a model |
| FR6.8 | Built | AI assessments stored apart from the human grade (migration `018`) |
| FR6.9 | Not checked | — |
| FR6.10 | Partly | The grading screen says the grade is decision support from a model trained on a published external dataset, and names Rocha et al. 2017. It does not say the embryos are *Bos indicus*, which matters because 308 of the 385 donors are Holstein Friesian. Corrected from Built on 5 November; the wording changes when the grader resumes (PLAN 6.3) |
| FR6.11 | Not checked | — |
| FR6.12 | Removed | — |
| FR6.13 | Removed | Code removed 5 November (PLAN 0.4): `/grade/similar-cases`, `ml/grading/similarity.py`, `ml/grading/build_index.py` and the screen's tab. "Similar cases" on a case page and in a prediction are a different feature and stay |
| FR6.14 | Built | "No blastocyst could be located in this image" refusal (`api/grading.py`) |
| FR6.15 | Not built | — |
| FR6.16 | Not built | — |
| FR6.17 | Not built | — |
| FR6.18 | Not built | — |
| FR6.19 | Built | The grading screen says the classifier is not trained when the API answers 503. 5 November (PLAN 0.3): model-info says the grader is unavailable and why, with no server path |
| FR6.20 | Not built | Planned for PLAN 6.5, after model training (DEC-77). Today there are no embryo images, AI assessments or saved predictions in the development database. It does not wait for photos: an embryo with no image is described as having no AI grade |

### 3.7 Module 7 — Dashboard, analytics and public results

| ID | Status | Evidence or gap |
|---|---|---|
| FR7.1 | Built | KPI cards from live records. Since 12 November embryo utilization follows BR7.1: embryos transferred over embryos available, from the embryo records (available: Transferable, Frozen, Assigned or Transferred; 931 of 931 on the development data). It used to divide every transfer by the embryos named in transfers, which read 101% on a copy where one transfer had no embryo |
| FR7.2 | Built | Day / Week / Month; Day refused over a year |
| FR7.3 | Built | The dashboard's funnel: live births kept out of the steepest-drop claim. Since 12 November the analytics screen's funnel holds only stages that are part of the one before: transferred, first-check result recorded, pregnant (931, 919 and 263 on the development data); the CL measure and the linked embryo are listed as recorded with the transfers, not as stages. It had put "CL Verified" (885) before "Transferred" (931) and showed 105.2% "of previous stage" |
| FR7.4 | Built | Filters on every panel, click-to-filter, removable chips |
| FR7.5 | Built | Comparisons with counts and intervals; administrators and researchers only |
| FR7.6 | Built | Wilson-interval verdicts (`frontend/src/lib/chartPalette.ts`) |
| FR7.7 | Built | Groups under 20 results faded. Found 12 November that the dashboard's pregnancy card did not follow it (100% from one result); since PLAN 2.3 it shows its sample and "low evidence" under 20 results |
| FR7.8 | Built | Computed takeaways, including the number of chance differences. Since PLAN 2.3 the pregnancy card and "What Changed" compare periods only when both have 20 results, and call a change an improvement or a decline only when a two-proportion test at 5% says it is clear; otherwise "not a clear difference", with a neutral badge. The pregnancy-drop alert needs 20 results a period and a clear drop (it needed 10) |
| FR7.9 | Built | — |
| FR7.10 | Built | A legend on every chart |
| FR7.11 | Built | 18 November (DEC-107 step 12): `GET /dashboard/home` (`app/services/role_home.py`) gives each staff role its own home, computed on the server with the rules the other pages use: the administrator's programme today (sign-ups waiting, review flags open, lab QC alerts open, pregnancy checks overdue, transfers recorded this week, planned transfers listed for action, client orders open); the embryologist's today in the laboratory (OPU sessions recorded today, IVF batches in culture by day, embryos in culture with no grade, Transferable embryos, the bank's free places and storage ending, lab QC alerts); the veterinarian's today in the field (transfers planned for today, checks overdue and due, transfer days, recipients in synchronization, inseminations awaiting a check); the researcher's results (the first-check rate with its counts and 95% interval, transfers awaiting a result, lost to follow-up, the blastocyst rate with its counts and no interval, as embryos of a batch are not independent). A figure that cannot be computed shows N/A with the reason, never 0. It replaces the page's generic picture and the old "Today" tiles; the role-scoped figures under the filters follow it as before. Each role's own screens beyond the home are Phase 4 (FRONTEND_SPEC). Before: PLAN 2.1: each role's dashboard data is decided on the server (`DASHBOARD_SCOPE` in `backend/app/api/dashboard.py`): the lab's KPIs, funnel stages, tiles and trends for embryologists; recipients and transfers for veterinarians; analysis without today's tiles or pipeline for researchers; everything for administrators. Comparisons by donor, sire, protocol or technician, the programme charts and the model's AUC are for administrators and researchers. Viewers have no dashboard. The layout is still one page for every role (each role's own screens: Phase 4) |
| FR7.12 | Built | — |
| FR7.13 | Partly | CL-size bins exist; no P4 (correct while P4 is not recorded) |
| FR7.14 | Partly | Month-stratified protocol comparison with confound flags (`/research/protocols`). No IPW or AIPW steps in this repository |
| FR7.15 | Not built | No technician × protocol analysis |
| FR7.16 | Built | Donor × sire (`/research/donor-sire`) |
| FR7.17 | Not checked | — |
| FR7.18 | Built | Sortable donor table |
| FR7.19 | Partly | "What changed" view (`/research/attribution`) |
| FR7.20 | Built | Analytics computed per organization from the database (`8944563`); voided records left out (migration 026) |
| FR7.21 | Partly | PLAN 2.3: a rate with nothing to count is null in every trend and KPI, and shows "—" with "no data" on the analytics trend, the dashboard trend's tooltip and the KPI cards ("No data for this selection"); browser-checked for an empty period. Cards built on `MetricCard` (the programme records, lists) still say "N/A" with the reason, a deliberate convention (`lib/format.ts`; Settings › Rates); whether they say "—" is a wording decision for PLAN 4.1 |
| FR7.22 | Built | PLAN 2.3. QA 1 November: `/analytics/trends` failed (400) for every role once a month had transfers but no result. Now every trend counts transfers awaiting a result apart and leaves them out of the rate (`/analytics/trends`, `/analytics/donors/trends`, `/dashboard/trends`, `/dashboard/charts`); a period is marked incomplete while a transfer of it from the last 60 days has no result, or a batch from the last 7 days is not counted yet (`app/services/trend_periods.py`), drawn hollow and left out of the takeaways; the gallery's stacked charts show "no result yet" apart from "not pregnant"; a lab count not recorded yet is not a zero (trend, KPIs, sparklines, blastocyst alert). Regression, live and browser checks pass |
| FR7.23 | Partly | PC1 rate named; retained rate in the retention view; no lost-to-follow-up |
| FR7.24 | Not checked | — |
| FR7.25 | Partly | `/dashboard/data-quality` exists; its panel was removed from the homepage |
| FR7.26 | Not built | — |
| FR7.27 | Not built | — |
| FR7.28 | Built | PLAN 2.2, DEC-87: the default dashboard window ends at the latest transfer dated on or before today, so a record dated in the future never moves it. QA on 1 November: one transfer dated 2031-01-01 had moved the window to 2030-10-04 – 2031-01-01, hiding every real record (audit F-03). Regression and live checks pass |
| FR7.29 | Built | 17 November: the Artificial Insemination page's rate is pregnant ÷ inseminations with a result (the first Pregnant or Open check), with the number without one; under 20 results it says there are too few to state a rate. It never enters an ET count or rate |
| FR7.30 | Built | 17 November (DEC-107 steps 3 and 4): `GET /public/results`, without signing in: transfers in total and per month, the first-check rate with its counts, how many await a check and how many were lost to follow-up, the monthly trend with incomplete months marked, fresh against frozen, the farms served, an "as of" time and the date the data runs to; on the real data 931 transfers, 28.6% (263 of 919), 9 farms. The page is `/results`, linked as "Our results" from the landing page: the figures as tiles with their counts, the monthly trend (bars of transfers, a line of the rate where a month has 20 results), fresh against frozen, and what each figure means |
| FR7.31 | Built | 17 November: `GET /viewer/results` adds the retained rate on the same animals (77.7%, 160 of 206, with the 46 not pregnant at the second check that are open questions with the vet team named), recorded losses, whole-month periods, and the figures by breed and by fresh or frozen. The viewer's welcome page shows them with filters for the months, the breed and fresh or frozen, above the consultation request; a group too small to show reads "Not shown" |
| FR7.32 | Built | 17 November: Only totals leave the server, through response models that list every field; a group with fewer than 20 checked transfers keeps its count of transfers but loses its pregnant count and rate, and the next smallest groups are hidden with it until the hidden ones total 20 results, so none can be worked out by subtraction. On the real data Crossbred (6 results) is hidden, and Holstein Friesian (40) with it. Outsiders' filters are the period and, for viewers, breed and fresh or frozen; no lab data, comparison, client, technician, AI output, data issue or export reaches them |
| FR7.33 | Built | 5 November (PLAN 0.4): the landing page shows no invented grades, confidences, scores, counts or rates, and no fabricated testimonials; the walkthrough fails on any percentage there. Since 17 November both results pages show a plain-language definition of every figure and the counts beside every rate, from the same definitions as the staff pages; the walkthrough fails on any rate on `/results` that `/public/results` did not compute, and the landing page still shows none |
| FR7.34 | Not built | New 9 November (DEC-82). Nothing records visits today; PLAN 5.1 |

### 3.8 Module 8 — Quality control and monitoring

| ID | Status | Evidence or gap |
|---|---|---|
| FR8.1 | Built | QC reads the organization's records from the database. Dates are still parsed day-first (`ml/qc/features.py`); this needs a test now that the input is database dates |
| FR8.2 | Partly | Anomaly detection and EWMA/CUSUM charts (`ml/qc/`); no z-score rule and no combination of the three |
| FR8.3 | Not built | No Critical/Warning rule by method agreement |
| FR8.4 | Built | Summary, charts, alerts, technicians (`/qc/*`) |
| FR8.5 | Built | Migration 031: administrators review QC findings on the QC page, acknowledging and resolving each; every action is audited (BR8.5) |
| FR8.6 | Built | Migration 031: Open → Acknowledged (optionally assigned to a member of staff, with a note) → Resolved, with who, when and how; an Open alert is not stored, so a new run replaces only Open alerts, and an acted-on alert stays listed, marked when the run no longer detects it |
| FR8.7 | Built | Only administrators run QC |
| FR8.8 | Partly | Minimums are 5 technician transfers and 3 records a month (`ml/qc/config.py`), not 12 observations |
| FR8.9 | Built | Synthetic anomaly check (`ml/qc/acceptance_demo.py`) |
| FR8.10 | Built | Alerts on the dashboard (`/dashboard/alerts`) |
| FR8.11 | Not built | — |
| FR8.12 | Not built | — |
| FR8.13 | Partly | A minimum of 5 transfers per technician |
| FR8.14 | Not built | — |
| FR8.15 | Not built | — |
| FR8.16 | Not built | — |
| FR8.17 | Not built | No confound check in this repository |

### 3.9 Module 9 — Literature assistant

| ID | Status | Evidence or gap |
|---|---|---|
| FR9.1 | Built | PLAN 2.1: the assistant is for staff; a viewer's query is refused (403) and the screen is not offered to them |
| FR9.2 | Built | Retrieval (`/literature/query`) |
| FR9.3 | Built | Generation with a local model when available |
| FR9.4 | Built | Citations checked against retrieved passages (60% release) |
| FR9.5 | Built | Abstains |
| FR9.6 | Built | — |
| FR9.7 | Built | Licensed corpus with a manifest (`backend/resources/`) |
| FR9.8 | Built | Passages returned when generation is unavailable |
| FR9.9 | Built | No case data sent to the model |
| FR9.10 | Partly | QA 1 November: 0 documents loaded and generation disabled (`/literature/status`); 61 papers sit in the repository |
| FR9.11 | Built | Local model by default |
| FR9.12 | Partly | The system prompt tells the model to answer only from the passages (`backend/app/services/literature_rag.py`); not tested with hostile document text |
| FR9.13 | Not built | No rule declines questions about a specific animal or case |
| FR9.14 | Not checked | — |
| FR9.15 | Not checked | — |
| FR9.16 | Not built | — |
| FR9.17 | Not checked | — |

### 3.10 Module 10 — Reports, audit and export

| ID | Status | Evidence or gap |
|---|---|---|
| FR10.1 | Partly | Three CSV datasets (transfers, embryos, OPU sessions); no other reports |
| FR10.2 | Partly | QA 1 November: viewers are refused (403); a veterinarian exported 934 transfer rows as CSV; no PDF. Since 17 November the client report also comes as PDF (FR10.14); the dataset exports stay CSV |
| FR10.3 | Partly | Audit events for records and sign-ins; organization, membership and invitation changes and refreshes are missing (audit S-14) |
| FR10.4 | Built | Audit page with filters |
| FR10.5 | Not checked | — |
| FR10.6 | Built | The audit routes are read-only |
| FR10.7 | Built | 13 November (PLAN 2.6): every export, from Reports and from any table's Export CSV, opens with lines beginning "#": the dataset, when it was generated (UTC) and by whom, the organization, the filters (or "none: every record"), the number of rows, how values are written. The Reports date range now applies to embryos and OPU sessions too (by OPU date), where it was ignored; the screen gives the file's own row count. Values are exported as stored, apart from the apostrophe of FR10.11 |
| FR10.8 | Not built | — |
| FR10.9 | Not built | — |
| FR10.10 | Removed | Moved to SRS §2.8 |
| FR10.11 | Built | 13 November (PLAN 2.6): the server's CSV exports put an apostrophe before text that begins with =, +, -, @, a tab or a carriage return (`safe_cell()` in `app/api/reports.py`); the tables' own Export CSV already did. Numbers are left alone |
| FR10.12 | Not built | — |
| FR10.13 | Not built | — |
| FR10.14 | Built | 17 November (DEC-107 step 8): an administrator produces the report for a client (its page) or an order (the order's page) as PDF or CSV, from the records (`app/services/client_report.py`; `/reports/client/{id}`, `/reports/order/{id}`): each transfer and insemination with its date, farm, recipient or cow tag, donor, sire, embryo type, first and second check, loss or calving (undated ones with the register's words) and the order line it serves; each order's progress as the orders screens count it ("Not counted" without a definition); the client's frozen embryos with their storage end dates; an "as of" time, who produced it, and the definitions. Only that client's records: its own and those serving its orders; an order's report, those serving that order. The CSV opens with lines beginning `# ` like every export (FR10.7) and writes a formula as text (FR10.11). On the real data the AQ Cattle report holds its 95 transfers over 6 pages |
| FR10.15 | Not built | — |
| FR10.16 | Not built | — |

### 3.11 Module 11 — Embryo–recipient matching

| ID | Status | Evidence or gap |
|---|---|---|
| FR11.1 | Removed | Code removed 5 November (PLAN 0.4): `backend/app/api/autonomous_agent.py`, `backend/app/autonomous_agent/` and `backend/autonomous_agent_requirements.txt` (DEC-07). The floating "Ovulite Assistant" on the prediction page, which assembled canned text in the browser, went too |
| FR11.2 | Removed | As above |
| FR11.3 | Removed | As above |
| FR11.4 | Not built | — |
| FR11.5 | Not built | — |
| FR11.6 | Not built | — |
| FR11.7 | Not built | — |
| FR11.8 | Not built | — |
| FR11.9 | Not built | — |
| FR11.10 | Not built | — |
| FR11.11 | Not built | — |
| FR11.12 | Not built | — |
| FR11.13 | Built | The agent API, with its free-form query, was removed (PLAN 0.4), so no function runs free-form database queries. Matching itself is not built, and must use approved services when it is |

---

## 4. Non-functional requirements

| ID | Status | Evidence or gap |
|---|---|---|
| PER-1 | Not checked | Not measured |
| PER-2 | Not checked | Not measured |
| PER-3 | Not checked | Not measured |
| PER-4 | Not checked | Not measured |
| PER-5 | Partly | QA 1 November: 2.6 s after opening, the dashboard cards and "Today" panel were still loading and the analytics summary cards were empty; the dashboard makes 68 requests on load (audit F-09) |
| PER-6 | Not checked | — |
| PER-7 | Removed | — |
| PER-8 | Not checked | — |
| PER-9 | Partly | 17 November: the outsider results come from a summary kept up to 15 minutes while the records are unchanged. Load time not measured yet |
| REL-1 | Built | Transactions roll back on failure |
| REL-2 | Built | — |
| REL-3 | Partly | Missing models give controlled errors; the prediction message is misleading (F-08) |
| REL-4 | Partly | ET number and embryo identifier are unique; embryo reuse is not prevented (FR4.2) |
| REL-5 | Built | — |
| REL-6 | Not built | No documented backup procedure |
| REL-7 | Not checked | — |
| REL-8 | Partly | Migration 028 (16 November, DEC-100): the 19 kinds of record people edit carry `version`; each update route refuses (409) a save made from an older version, saying who changed the record and when, and two saves at the same moment are refused by the database; the edit screens (transfer, OPU session, IVF batch, site) send the version they read. Checked by `tests/regression/test_record_versions.py` and a live check (AT-38). The screen journey passes (a save over another person's newer save is refused, naming them). Not built: accounts, which every sign-in updates |
| REL-9 | Not checked | — |
| REL-10 | Partly | Transfer lists tolerate old rows; elsewhere not checked |
| REL-11 | Built | 5 November (PLAN 0.3): the backend, Alembic and scripts refuse to run without `DATABASE_URL`, and an unreachable database stops start-up; the SQLite fallback and its file are gone (`tests/regression/test_database_configuration.py`, AT-41 run by hand). The deployment-mode check is built (`e374f2a`) |
| REL-12 | Partly | Health endpoints (`/health`, 5 routes); model status in Settings. Since PLAN 2.1 only `/health` is public; the database, model, readiness and metrics checks are for administrators. Found 10 November: `/health/ml` looks for `ml/artifacts/pregnancy_model_v1.joblib`, which no build writes, so it answers 503 while `/predict/model-info` serves the installed model (200) |
| REL-13 | Not built | — |
| REL-14 | Partly | Migrations run on a fresh PostgreSQL database after the version-column fix; no backup before upgrade |
| USE-1 | Not checked | — |
| USE-2 | Not checked | — |
| USE-3 | Not checked | — |
| USE-4 | Built | AI results labelled as decision support |
| USE-5 | Built | Sidebar on every staff screen |
| USE-6 | Not checked | — |
| USE-7 | Not checked | — |
| USE-8 | Not checked | — |
| USE-9 | Not checked | — |
| USE-10 | Not checked | — |
| USE-11 | Not checked | — |
| USE-12 | Not built | — |
| USE-13 | Partly | 18 November (DEC-107 step 12): the dashboard's picture and its link ("Explore your program") removed, and no role's menu lists a page that is not built or that refuses it (checked for every entry by the walkthrough). 5 November (PLAN 0.4): "Forgot password?", the Terms line, the demo links, about 14 dead footer links, "Learn more", the grading form that saved nothing and the floating assistant removed; planned modules hidden. The walkthrough fails on any floating button. Not audited control by control across every screen (Phase 4) |
| USE-14 | Built | 17 November: both results pages explain every figure in plain words ("What these figures mean"), with no staff terms |
| SEC-1 | Built | 181 of 181 protected routes refuse a request without credentials |
| SEC-2 | Built | — |
| SEC-3 | Built | argon2 |
| SEC-4 | Built | Since 12 November tokens are signed and checked with PyJWT; python-jose, which had unfixed CVEs (algorithm confusion among them), is gone (DEC-89). Only this server's HMAC algorithm is accepted, and a token must carry its expiry and subject; an unsigned token, another key, another algorithm, an expired token and one without expiry are refused (`tests/regression/test_token_library.py`). Revoked sessions and changed passwords: `test_session_revocation.py` |
| SEC-5 | Partly | Several update schemas silently drop unknown fields (`CLAUDE.md`, schema gotchas) |
| SEC-6 | Built | — |
| SEC-7 | Built | 0 leaks by record id; cross-organization writes refused (`76b538c`) |
| SEC-8 | Partly | Image checks exist; upload limits are incomplete (audit S-13) |
| SEC-9 | Not checked | A TLS reverse-proxy file exists for production (`deploy/Caddyfile`) |
| SEC-10 | Built | The agent API was removed (PLAN 0.4). Prediction runs through endpoints limited by role (`PREDICTION_RUN_ROLES`) |
| SEC-11 | Built | The backend refuses to start without a deployment mode, and production refuses placeholder secrets (`e374f2a`) |
| SEC-12 | Built | Sign-in, sign-up, token refresh and invitation links (FR1.22, PLAN 2.5), the four expensive routers, and since 17 November the public and viewer results (120 a minute per address) are limited |
| SEC-13 | Built | No case data leaves the system |
| SEC-14 | Built | 13 November (PLAN 2.6): all 57 request models refuse fields they do not have (422 naming the field, nothing saved), on create and update; a test fails on any new request model that does not. Every partial update goes through `checked_changes()` (`app/services/update_rules.py`): the record as it would stand is checked against its Create schema, and the update is refused when a value it sets breaks a rule or it breaks a rule across fields the record did not break before; problems a record already had in fields the update leaves alone are not blamed on it. Found on the way: `EmbryoUpdate` had none of `EmbryoCreate`'s rules, so a bad stage reached the database's own check and answered 500; and three response models carried creation rules (OPU session, IVF batch, site), so one stored row breaking a rule would have broken its list; none does today. The transfer update already checked the whole record; oocyte grading has no creation rules |
| SEC-15 | Partly | SQL parameters hidden from errors; the browser logs sign-in events (security review P9) |
| SEC-16 | Partly | 13 November (PLAN 2.5): the refresh token is an HttpOnly, SameSite=Strict cookie sent only to `/auth` (Secure in production); the access token is kept in memory; a request that uses the cookie needs the `X-Ovulite-Request` header, which another site cannot add; tokens left in `localStorage` by older versions are deleted unused; nothing about sign-in reaches the browser console. Missing: a Content-Security-Policy that limits script sources. The production proxy sends `frame-ancestors`, `object-src`, `base-uri` and `form-action` rules only, because the frontend is still Vite's development server, whose inline start-up script a script-source rule would block (DEPLOYMENT §4) |
| SEC-17 | Built | PLAN 2.1 (10 November): a viewer reaches only their own account (`/auth/me`, `/auth/logout`, `/organizations/me`); every staff endpoint answers 403 (`test_role_access.py`, and the live checks on 15 staff reads). Since 17 November the public and viewer results are separate endpoints returning totals only (FR7.30–FR7.32); a staff role is refused the viewer one |
| SEC-18 | Built | 13 November (PLAN 2.6): every error answer carries its request id, in the body and the `X-Request-ID` header (a plain id sent by a proxy is kept); an uncaught `ValueError` gives a fixed message, its text going to the log; a 422 lists where and what, never the value sent (`public_errors()`); CORS is now the outermost layer, so a generic 500 and the rate limiter's 429 reach the browser readable instead of as "unreachable"; the literature assistant's own errors have a fixed message (502). Earlier: model, quality control, database-health and Google-token errors (PLAN 0.3, 0.4), `/predict/performance` (2.4) |
| SEC-19 | Built | 2 November: `docker-compose.yml` publishes PostgreSQL on 127.0.0.1 only, with a configurable host port; validated with `docker compose config` (Docker itself does not run on this machine) |
| ACC-1 | Not checked | — |
| ACC-2 | Not checked | — |
| ACC-3 | Partly | AA contrast was verified on the earlier screens; some colour tokens with transparency are still open |
| PORT-1 | Partly | The demo stack (17 November, DEC-107): `scripts/demo.ps1 up` builds and starts the database, the backend (migrations on start, the AI packages pinned) and the frontend with one command, and loads the data. Still: trained model files are not distributed with the code (mounted from `ml/artifacts/`, PLAN 6.1), and the development `docker-compose.yml` still does not migrate on start |
| PORT-2 | Not checked | — |
| PORT-3 | Partly | QA 1 November: five field screens at 390 px wide (new transfer, pregnancy checks, recipients, synchronization, dashboard) did not scroll sideways; forms become one long column. Drafts on a dropped connection are not built (USE-12) |
| MAINT-1 | Not checked | — |
| MAINT-2 | Built | Alembic migrations `001` to `018` |
| MAINT-3 | Not built | No documented process. One critical fix was applied on 12 November: python-jose, with unfixed CVEs, replaced by PyJWT (DEC-89) |
| MAINT-4 | Partly | `CLAUDE.md` and `docs/` |
| MAINT-5 | Partly | 12 November: 656 backend tests and 5 ML tests pass; live checks (DEC-58): `backend/tests/e2e/` (61 API checks for every role, 48 pass and 13 are known gaps naming their PLAN step) and `frontend/e2e/` (every screen for every role). No frontend unit tests. CI runs the backend, ML, frontend and live API checks on GitHub and passed on 12 November (MAINT-7); the screen walkthrough is not in it |
| MAINT-6 | Built | Seeds, configuration and run registry recorded |
| MAINT-7 | Partly | Written 5 November (PLAN 0.6): `.github/workflows/test.yml` runs on every pull request and on pushes to this branch and the default branch. Latest, 17 November, run 43942029108 (commit `d064336`, QC-alert and prediction states): **all three jobs pass**. Backend 838 passed, 143 skipped; ML 5 passed; live API on PostgreSQL 80 passed, 6 skipped, no known gap. Before it, run 43905505288 (commit `15cbaa8`, sign-up reasons and consultations): **all three jobs pass**. Backend 834 passed, 141 skipped; ML 5 passed; live API on PostgreSQL 79 passed, 5 skipped, no known gap. Before it, run 43890460725 (commit `8e037eb`, the frozen embryo bank): **all three jobs pass**. Backend 832 passed, 140 skipped; ML 5 passed; live API on PostgreSQL 78 passed, 5 skipped, no known gap. Before it, run 43864014344 (commit `09d7507`, the browser checks for 027 and 028): **all three jobs pass**. Backend 820 passed, 139 skipped; ML 5 passed; live API on PostgreSQL 77 passed, 5 skipped, no known gap. Before it, run 43860539670 (commit `455d8c0`, CI keeps its frontend build): **all three jobs pass**, the build kept as `frontend-dist` for a week. Before it, run 43855221509 (commit `a0975b2`, record versions): **all three jobs pass**. Backend 820 passed, 139 skipped; ML 5 passed; live API on PostgreSQL 77 passed, 5 skipped, no known gap. Before it, run 43848625879 (commit `06eb372`, corrections): **all three jobs pass**, the frontend build among them. Backend 797 passed, 138 skipped; ML 5 passed; live API on PostgreSQL 76 passed, 5 skipped, no known gap. Before it, run 43744793243 (commit `82d85eb`, void and deactivate): **all three jobs pass**. Backend 779 passed, 137 skipped; ML 5 passed; live API on PostgreSQL 75 passed, 5 skipped, no known gap. Before it, run 43709618837 (commit `6f21382`, client orders): **all three jobs pass**. Backend 762 passed, 136 skipped; ML 5 passed; live API on PostgreSQL 73 passed, 5 skipped, 1 known gap (FR2.13). Before it, run 43703974656 (commit `545ca99`, inseminations): **all three jobs pass**, its PostgreSQL build importing the 38 cycles. Backend 752 passed, 136 skipped; ML 5 passed; live API on PostgreSQL 73 passed, 5 skipped, 1 known gap (FR2.13). Before it, run 43643558101 (commit `80d4b10`, clients): **all three jobs pass**. Backend 744 passed, 136 skipped; ML 5 passed; live API on PostgreSQL 73 passed, 5 skipped, 1 known gap (FR2.13). Before it, run 43636837052 (commit `057dd98`, undated outcomes): **all three jobs pass**. Backend 739 passed, 135 skipped; ML 5 passed; live API on PostgreSQL 72 passed, 5 skipped, 1 known gap (FR2.13). Before it, run 43633108109 (commit `9805b88`, pooled OPU sessions): **all three jobs pass**. Backend 731 passed, 134 skipped; ML 5 passed; live API on PostgreSQL 71 passed, 5 skipped, 1 known gap (FR2.13). Before it, 14 November (run 43503980453, commit `5e76835`, the clean-up): **all three jobs pass**. Backend 714 passed, 131 skipped; ML 5 passed; live API on PostgreSQL 68 passed, 5 skipped, 1 known gap (FR2.13). PLAN 2.6 before it (run 43492905296, `d73c58f`): all three pass; backend 719 passed, 131 skipped; live API 68 passed, 5 skipped, 1 known gap. 12 November (run 43267760112, commit `05d7d29`, PLAN 2.4): **all three jobs pass**. Backend 669 passed, 121 skipped; ML 5 passed; live API on PostgreSQL 57 passed, 5 skipped, 2 known gaps (SEC-14, FR2.13; the prediction checks skip without model files). The funnel fix before it passed too (run 43252739672, `8eb361a`). Before them, 12 November (run 43235846710, commit `e24d7a3`, PLAN 2.3): **all three jobs pass**. Backend 662 passed, 115 skipped; ML 5 passed; live API on PostgreSQL 57 passed, 4 skipped, 2 known gaps (SEC-14, FR2.13; the four prediction checks skip without model files). Before it, 12 November (run 43192519470, commit `4b8c5e3`, PLAN 2.2): **all three jobs pass**. Backend 649 passed, 115 skipped; ML 5 passed; live API on PostgreSQL 56 passed, 4 skipped, 3 known gaps (four prediction checks skip there without model files, among them the other three known gaps, FR5.8, FR5.9 and FR5.22). Before it, `2217ade` passed in run 43103175329, started by hand because its push run (43097848210) stayed queued after a GitHub Actions outage, and still shows as queued. Fourth run, 12 November (run 43087893263, commit `20a7064`), after the importer fix: **all three jobs pass**. Backend 574 passed, 106 skipped; ML 5 passed; live API on PostgreSQL 47 passed, 4 skipped, 10 known gaps. Third run, 11 November (run 43085487950, commit `7df255e`): backend and frontend passed; the live job stopped because the dataset importer named migration 018 as the newest and refused the database at 019. The importer now reads the newest migration from `backend/alembic`; the CI database build was repeated here on an empty PostgreSQL database: migrations to 019, 931 transfers imported, and a database left at 018 still refused. Second run, 11 November (run 42900173575, commit `875764c`), after the three fixes: **all three jobs pass**. Backend 554 passed, 106 skipped (a clean checkout has no model files or images); ML 5 passed; live API on PostgreSQL 45 passed, 4 skipped, 12 known gaps. First run, 10 November (run 42887925352): frontend passed; backend 13 failed, 522 passed; the live job stopped while building its database. Three causes, fixed in `875764c`: a fresh install takes SQLAlchemy 2.1, whose default PostgreSQL driver is psycopg 3, which the requirements lacked; pandas 3.1 keeps the string type when an empty column is mapped, so QC broke on an organization with no transfers; and the role-access test did not allow the controlled 503 of `/predict/model-info` when no model is installed. Formatting is not enforced (DEC-81) |
| MAINT-8 | Not built | — |
| AIG-1 | Built | — |
| AIG-2 | Built | — |
| AIG-3 | Not built | See FR5.8 |
| AIG-4 | Partly | See FR7.33. PLAN 1.1: the dashboard's panel called transfers banded High "high-risk", in red; the band is a high predicted chance of pregnancy (target 1 = Pregnant), and it is now labelled so, with its true count rather than a list capped at 10 |
| AIG-5 | Partly | Model version stored with each prediction. Since PLAN 1.1 (`43335bc`) the model files are checked against the SHA-256 hashes in their manifest, and the dashboard says whether they match; the hash is not stored with each prediction |
| AIG-6 | Built | See FR5.7 |
| AIG-7 | Not checked | — |
| AIG-8 | Partly | The prediction page and, since PLAN 1.1, the dashboard's Intelligence panel say the model is not distinguishable from chance, from its recorded evaluation (`/predict/performance`) |
| AIG-9 | Built | See FR2.24 |
| AIG-10 | Not checked | — |
| AIG-11 | Built | Nothing retrains automatically |

---

## 5. Data in the development database

The development database is the PostgreSQL cluster in `.devdb/` inside this folder (DEC-65; port 15460). It was
rebuilt on 1 November 2026 from this repository alone, and all 20 table counts match the committed import of
30 October 2026, which the figures below come from
(`OVULITE_DATASETS/_audit/import_runs/2026-10-30_postgres_first_import.md`; a second run inserted nothing).

| Imported | Count |
|---|---:|
| Embryo transfers, with their embryos and provenance | 931 |
| Pregnancy checks (dated first and second checks) | 959 |
| Recipients / donors / sires | 629 / 385 / 43 |
| Recipient evaluations | 1,301 |
| Synchronization enrolments / protocol steps | 764 / 2,551 |
| OPU sessions / IVF batches (sessions with a date; 135 of them pooled, since migration 021) | 272 / 161 |
| Farms and the laboratory (as sites) / technicians / protocols | 11 / 7 / 6 |
| Calving or loss records | 1 |

| Held back, because the schema has no place for it | Count | Needs |
|---|---:|---|
| Insemination cycles the owner removed / their treatment steps | 19 / 81 | DEC-96 |
| Client-report lines (differences kept as flags) | 189 | FR2.50, FR2.57 |
| IVF batches of the undated sessions | 2 | — |
| OPU sessions without a date | 2 | — |
| Treatment cycles not linked to a transfer / their steps | 587 / 1,824 | FR4.29 |
| Reported summary figures | 139 | DR-32 |

**Open review flags** (awaiting the vet team): 18 possible duplicate sires, 79 values recorded differently in two
places, 2 donor codes that are not one-to-one, 6 ambiguous clients, 47 client-report differences, 46 transfers
pregnant at PC1 and not at PC2, 32 treatment cycles linked to no transfer or to two, 57 differences between lab
sheets, 2 client-report lines that match no transfer. That is 289 in all, and 136 transfers carry at least one. With 19
questions on inseminations, they are listed for the vet team in [review/VET_QUESTIONS.md](review/VET_QUESTIONS.md).

**Known data problems:** of the 41 inseminations, 22 had no result, and 18 of those named no sire or technician; the
owner removed those 18 on 15 November (DEC-96), so 23 are imported and 4 of them still have no result (OI-4). The 10 CL sizes the database had rounded to 0.1 mm were restored to 0.01 mm by migration 020 on 14 November (DR-1, DEC-94).

**Fixed on 5 November (PLAN 0.5):** the dataset build reads the May 2026 insemination group correctly and links the two
client-view rows to the inseminations they repeat. `ai_records.csv` now has 57 records; of the 41 inseminations, 14 are
pregnant, 5 not pregnant and 22 have no result. The status columns say "No result" instead of "Open" (DEC-80).

**Checked the same day:** a separate database rebuilt from the corrected files matched this one in the row counts of all
37 tables and in every PC1 and PC2 result, and a second import inserted nothing
(`OVULITE_DATASETS/_audit/import_runs/2026-11-05_*`). So this database was left as it is. It still holds 22 old copies of
the word in `case_metadata` (12 `pregnancy_status`, 10 `latest_status`), which nothing reads, until it is next rebuilt.

---

## 6. Findings from the October audit

From [archive/audit-2026-10-31/](archive/audit-2026-10-31/README.md), updated with the work since.

| Finding | Status |
|---|---|
| S-01 to S-06 (the six HIGH findings) | Fixed (Phase 1 and the owner's decisions) |
| S-07 error details | Fixed (`e374f2a`, PLAN 0.3, 0.4), except the remainder under SEC-18 (PLAN 2.6) |
| S-08 sign-in throttling and forwarded headers | Open |
| S-09 two administrator roles | Settled by decision (DEC-25) |
| S-10 credentials in `localStorage` | Open |
| S-11 demonstration login | Fixed (PLAN 0.3): off unless enabled, never in production, no button |
| S-12 account validation | Open |
| S-13 upload limits | Open |
| S-14 audit gaps | Open |
| S-15, S-16 | Open |
| F-01 calving under 150 days breaks the transfer page | Open |
| F-02 embryo reused; future dates | Open |
| F-03 dashboard window follows the latest date | Open |
| F-04 fixed-noise interval; explanations of absent features | Open |
| F-05 analytics overview from a static file | Fixed (`8944563`) |
| F-06 dead "Forgot password?" and terms link | Fixed (PLAN 0.4): both removed until they work |
| F-07 access-denied wording | Fixed for analytics and export by the owner's decisions; since PLAN 2.1 viewers are sent to `/welcome` and a veterinarian's lab link says "Your role does not have access to the laboratory", matching the API's 403. Recheck when each role's own screens are built (Phase 4) |
| F-08 prediction message blames the backend | Open |
| F-09 heavy pages | Open |
| F-10 empty literature collection | Open |
| F-11 no frontend tests | Open |
| Security review P1 to P10 | P1 to P4 and P6 to P9 done (P4, P7 and P9 in PLAN 2.5); P5 done except a script-source Content-Security-Policy, which waits for a built frontend; P10 needs no action ([SECURITY_REVIEW.md](SECURITY_REVIEW.md#where-these-stand-on-13-november-2026)) |
| New, 5 November: the repository is public | Closed 10 November: the repository is private ([SECURITY_REVIEW.md](SECURITY_REVIEW.md#where-these-stand-on-13-november-2026)) |

---

## 7. Tests, CI and build

| Item | Status |
|---|---|
| Backend tests | **910 passed, 24 skipped, 0 failed (5 min 58 s)** on 18 November 2026, after each role's home and menu (DEC-107 step 12): 6 new tests (`tests/regression/test_role_home.py`: each role's own home and none for a viewer; the administrator's, the laboratory's, the field's and the researcher's figures; a figure that cannot be computed is not a zero), 1 operation in the role-access table; nine rules switched off in turn, each caught. Before: **904 passed, 24 skipped, 0 failed (5 min 50 s)** after the field rules (DEC-107 step 11): 8 new tests (`tests/regression/test_field_rules.py`: the override asked for, kept and counted; plans reserve, refuse and are carried out; each cancellation's embryo fate; the plan states; cycle outcomes and no reopening; the importer reads a CASE rule as conditional; the database refuses a finished cycle with no outcome), 4 operations in the role-access table, 2 earlier tests updated (the funnel's coverage lists the overrides; a cycle's outcome and end date are key fields, changed only with a reason); seven rules switched off in turn, each caught. Before: **896 passed, 24 skipped, 0 failed (6 min 12 s)** after the worklist (DEC-107 step 10): 2 new tests (`tests/regression/test_vet_worklist.py`: each transfer check listed by the Appendix F windows, thirteen cases; transfer days, treatments, and inseminations only for their readers), 1 operation in the role-access table; six rules switched off in turn, each caught. Before: **894 passed, 24 skipped, 0 failed (9 min 59 s)** after the client report (DEC-107 step 8): 2 new tests (`tests/regression/test_client_report.py`: a client's report holds its records only, with progress, embryos and definitions, a formula written as text; an order's report as PDF holds that order's records only, says "not counted" without a definition, and is refused to a veterinarian and a viewer), 2 operations in the role-access table; five rules switched off in turn, each caught. Before: **892 passed, 24 skipped, 0 failed (6 min 35 s)** after the orders backend (DEC-107 step 6): 6 new tests (`tests/regression/test_order_progress.py`: administrators record orders and staff read them without the terms; progress from seven linked transfers under two definitions and none; each course of checks takes one state; a record serves one line of its own client and kind; an order completes only on its delivered pregnancies and reopens as a correction; the sheets' figures stay apart and each difference is listed), and 11 operations in the role-access table. Five rules switched off in turn were each caught. Before: **886 passed, 24 skipped, 0 failed (8 min 49 s)** after the case history (DEC-107 step 5): 2 new tests (`tests/regression/test_case_history.py`: a frozen embryo's chain from freezing through two bank moves, the thaw, the transfer and two checks to an undated loss listed last, with the review flags' state; an older record's checks from the transfer's own fields, and lost to follow-up); a first run stopped on the grader test because Windows blocked PyTorch's `shm.dll` (Smart App Control, as with the build tool), and the rerun passed it. Before: **884 passed, 24 skipped, 0 failed (6 min 34 s)**, after the outsider results (DEC-107 step 3): 4 new tests (`tests/regression/test_outsider_results.py`: the public totals with no sign-in and no animal or farm name in them, Recheck awaiting and a transfer lost to follow-up left out; small groups hidden with the group that would give them away by subtraction; the viewer's retained rate on the same animals, with the number under review, and its period, breed and fresh-or-frozen filters; the public page rate-limited), 2 new rows in the role-access table and the public read added to its list of reads without an account. After insemination, **880 passed, 24 skipped, 0 failed (12 min 16 s)**: 4 new tests (`tests/regression/test_insemination_records.py`: a cycle recorded with its decision and refused without one's date or a reason, checked by the transfer rules, on the worklist when due and overdue; a cow that may be pregnant held from a transfer, a protocol and another insemination, and an insemination refused for a cow awaiting a transfer's check, by her record or by her tag; a recipient lost to follow-up released; the rate apart from the ET rate, saying when there are too few results), 5 new rows in the role-access table. After migrations 032 and 033, **876 passed, 24 skipped, 0 failed (9 min 49 s)**: 5 new tests (`tests/regression/test_review_flags_and_follow_up.py`: a flag answered by a veterinarian and closed by an administrator, or closed as not an issue with the reason, never twice, never by another organization, audited, and an import copies none twice; the database refuses a flag answered or closed without words; lost to follow-up recorded with a reason, refused for a transfer with a result, before the transfer, in the future, or as Other without a note, takes no check, and is cleared only by an administrator's correction; the dashboard counts it apart from the rate and from the awaiting; the check's method as the SRS names it), 5 new rows in the role-access table, and 23 rules each switched off in turn, each caught. After migration 031, **871 passed, 24 skipped, 0 failed (23 min 42 s, including a standby)**: 4 new tests (`tests/regression/test_alert_and_prediction_states.py`: an alert acknowledged, assigned, resolved and kept when the next run no longer detects it, audited; another organization cannot resolve it; one estimate per transfer counts, chosen before the transfer, never a retrospective one; the database refuses a second used estimate, a retrospective one and an unlinked one), 2 new rows in the role-access table, and 19 rules each switched off in turn, each caught. After migration 030, **867 passed, 24 skipped, 0 failed (8 min 53 s)**: 2 new tests (`tests/regression/test_signup_and_consultations.py`: a sign-up needs a reason, which the approval queue shows; a viewer's consultation request, seen by the viewer alone, handled by an administrator, audited), 4 new rows in the role-access table, and 8 rules each switched off in turn, each caught; 2 earlier tests sign up with a reason. After migration 029, **865 passed, 24 skipped, 0 failed (12 min 35 s)**: 12 new tests (`tests/regression/test_embryo_bank.py`: the controlled list of places, placements and moves with date and person, one embryo per straw also at the database, the thaw once and out of the bank, a failed thaw discarded, BR3.20, who may thaw, the owner and the storage end date, DR-5, "not recorded" said, the lifecycle's shortcuts refused), 7 new rows in the role-access table, and 20 rules each switched off in turn, each caught; 3 earlier tests follow the new rules (a frozen embryo is thawed before its transfer and goes back to Thawed when the transfer is undone; the storage end date is a key field; veterinarians thaw). After migration 028, **853 passed, 24 skipped, 0 failed (13 min 42 s)**: 23 new tests (`tests/regression/test_record_versions.py`: AT-38 between two people, a stale save refused on each of the 19 update routes, a save with no version, two saves at the same moment, the version checked before a reason is asked for), and 12 rules each switched off in turn, each caught; no earlier test needed a change. After migration 027, **830 passed, 24 skipped, 0 failed (9 min 20 s)**: 18 new tests (`tests/regression/test_corrections.py`: AT-35, every clinical record's update route, blanks, pooled donors, predictions, the cached figures, the case timeline, who reads them), 1 new row in the role-access table, and 17 rules each switched off in turn, each caught; 5 earlier tests now give a reason where they change a recorded value. After migration 026, **812 passed, 24 skipped, 0 failed (41 min, 35 of them one test held while the computer was in standby)** on 15 November 2026: 17 new tests (`tests/regression/test_void_and_deactivate.py`, and one in `test_dataset_import.py`), 1 new row in the role-access table, and 13 rules each switched off in turn, each caught. After migration 025, **795 passed, 24 skipped, 0 failed (7 min 47 s)**: 10 new tests (`tests/regression/test_client_orders.py`, and one in `test_dataset_import.py`), and four rules each switched off in turn, each caught. After migration 024, **785 passed, 24 skipped, 0 failed (5 min 9 s)**: 8 new tests (`tests/regression/test_inseminations.py`, and one in `test_dataset_import.py`), and four rules each switched off in turn, each caught. After migration 023, **777 passed, 24 skipped, 0 failed (14 min 56 s)**: 6 new tests (`tests/regression/test_clients.py`, and one in `test_dataset_import.py`) and 4 new rows in the role-access table; six rules each switched off in turn, each caught. After migration 022, **771 passed, 24 skipped, 1 failed (16 min 4 s), then fixed: an importer test assumed none of the 46 PC1-pregnant, PC2-open transfers had a loss, but ET 278 and 366 have one written in the register; corrected, its file rerun, 19 passed** on 15 November 2026, after migration 022: 8 new tests (`tests/regression/test_undated_outcomes.py`, and one in `test_dataset_import.py`), and six rules each switched off in turn, each caught (the first try missed one: its test had no pregnancy reaching the second check, so no conversion could appear; fixed). After migration 021, **764 passed, 24 skipped, 0 failed (7 min 16 s)**: 6 new tests (`tests/regression/test_pooled_opu_sessions.py`, and one in `test_dataset_import.py`), and seven rules each switched off in turn, each caught. On 14 November 2026, **758 passed, 24 skipped, 0 failed (23 min 15 s, `tests/e2e` left out)**, after migration 020: 11 new tests (`tests/regression/test_cl_precision.py`, and one in `tests/integration/test_dataset_import.py`), and six rules each switched off in turn, each caught. After the clean-up: 747 passed, 98 skipped. **752 passed, 98 skipped, 0 failed (8 min 22 s)** on 14 November 2026, after PLAN 2.6 (17 new tests in `tests/regression/test_integrity_and_errors.py`, each failing with its rule switched off). A run that crossed midnight failed one older test, which worked out "tomorrow" when its file loaded; it now does so when it runs. After PLAN 2.5: 735 passed, 95 skipped (24 new regression tests in `tests/regression/test_sign_in_and_sessions.py`, each seen failing with its rule switched off: 11 rules). On 12 November: 710 passed, 88 skipped (5 min 58 s), after PLAN 2.4 and the change to PyJWT. After PLAN 2.4 alone: 702 passed in 4 min 48 s. After PLAN 2.3: 690 passed in 10 min 4 s. The same suite took 4 min 35 s that morning after PLAN 2.2, and one partial run that day stalled for 10 minutes using almost no CPU and passed in 42 s when repeated; neither cause is known. This machine's venv also sees the global Python's packages; CI, which installs the newest allowed ones, is the stricter check (MAINT-7). 63 of the skips are the live checks, which run only against a running app. On a clean copy of the tracked files, which has no model files or unpacked images, measured on 5 November before step 2.1: **501 passed, 98 skipped, 0 failed**, in about 3.5 minutes. One earlier run of that took 73 minutes; it did not happen again, no test ran longer than 5 seconds on the rerun, and the cause is not known |
| Dataset validation (`OVULITE_DATASETS/_audit/validate_datasets.py`) | **80 checks, all passed** on 5 November 2026. A separate rebuild matched the development database (§5) |
| ML tests | 5 passed on 10 November 2026 |
| Live API checks (`backend/tests/e2e/`) | 18 November 2026, after each role's home and menu (DEC-107 step 12): **94 passed, 0 failed, no known gap** (every read endpoint, the home among them, for every role). After the field rules (DEC-107 step 11): **94 passed, 0 failed, no known gap**, 1 new check (six people planning one embryo at the same moment make one plan; another recipient's transfer cannot take it). After the worklist (DEC-107 step 10): **93 passed, 0 failed, no known gap**. After the client report (DEC-107 step 8): **93 passed, 0 failed, no known gap**, 1 new check (the imported client's report as CSV, its rows as stated, and as PDF; refused to a veterinarian). After the orders backend (DEC-107 step 6): **92 passed, 0 failed, no known gap**, 3 new checks (`test_orders.py`: the 20 imported orders count their 13 linked transfers and claim no delivered figure; terms for administrators only, nothing for viewers; an order recorded, a transfer linked, one line only, not completed with nothing delivered). After the case history (DEC-107 step 5): **89 passed, 0 failed, no known gap**. After the outsider results (DEC-107 step 3): **89 passed, 0 failed, no known gap**, 1 new check (the public results with no sign-in and no animal or farm name from the records; the viewer page for viewers, refused to a veterinarian), and the public read added to the list that needs no sign-in. After migrations 032 and 033: **88 passed, 0 failed, no known gap**, 2 new checks (FR2.48: a real imported question answered by a veterinarian and closed by an administrator; FR4.20: a transfer lost to follow-up takes no check and is cleared only with a reason). After migration 031: **86 passed, 0 failed, no known gap**, 2 new checks (FR8.6: a real Open alert acknowledged and resolved, and the lab sees it Resolved; FR5.20, FR5.21: of two estimates for today's transfer one counts and the second is refused, and an estimate for a transfer with a result is retrospective). After migration 030: **84 passed, 0 failed, no known gap**, 1 new check (FR1.12, FR1.25: a sign-up without a reason refused; a viewer's request reaches the administrators, and its status the viewer). After migration 029: **83 passed, 0 failed, no known gap**, 1 new check (FR3.16 to FR3.20: one embryo per straw, no transfer before the thaw, the thaw frees the straw). After migration 028: **82 passed, 0 failed, no known gap**, 1 new check (REL-8, AT-38: the second of two saves is refused with who changed the record and when, and the first stands). After migration 027: **81 passed, 0 failed, no known gap**, 1 new check (FR2.46: a recorded first-check result is not changed without a reason; with one, the old and new value and the reason are kept). 15 November 2026, after migration 026: **80 passed, 0 failed, no known gap**: FR2.13 is no longer a known gap (a deleted technician is kept, deactivated), and 1 new check (FR2.47: a transfer voided with a reason leaves the lists, keeps its reason for an administrator, and frees its ET number). After migration 025: **78 passed, 1 known gap, 0 failed** (no new check: orders have no API until PLAN 5.2). After migration 024: **78 passed, 1 known gap, 0 failed** (no new check: inseminations have no API until PLAN 5.4). After migration 023: **78 passed, 1 known gap (FR2.13, 3.2), 0 failed**; 1 new check (CL-GHANI is a client record with its transfers and no contacts for a researcher; ET 854 names it). After migration 022: **77 passed, 1 known gap (FR2.13, 3.2), 0 failed**; 1 new check (ET 405's loss kept as "Abort 152 days" with no date; a calving saved without a date). After migration 021: **76 passed, 1 known gap (FR2.13, 3.2), 0 failed**; 2 new checks (`test_lab_records.py`: the imported pooled sessions keep their donors; a pooled session counts for each donor, flagged). 14 November 2026, after migration 020: **74 passed, 1 known gap (FR2.13, 3.2), 0 failed**; 1 new check (`test_dr_1_cl_size_is_stored_to_a_hundredth_of_a_millimetre`: ET 150 reads 10.25, a new transfer keeps 10.25, 10.255 is refused). 13 November 2026, after PLAN 2.6: **73 passed, 1 known gap (FR2.13, 3.2), 0 failed**, twice; SEC-14 closed, and 3 new checks (an update meeting the rules of a new record, an export describing itself and running no formula, a fixed message with its request id). After PLAN 2.5: 69 passed, 2 known gaps; 7 new checks (`test_sessions.py`: the HttpOnly cookie, renewal only with the app's header, the idle lifetime, logout on the server, an invitation accepted, a cancelled one refused, one username throttled from any address). The first run after the change failed: the launcher tested whether each QA account existed by signing in (4 failures on a fresh copy) and the lockout check sent 6 wrong passwords, so this machine reached its 10 a minute and was paused, as designed; both now avoid it. On 12 November, after PLAN 2.4: 62 passed, 2 known gaps. PLAN 2.4 closed FR5.8, FR5.9 and FR5.22 and added a check that an estimate is filled from a transfer's record and stored against it. Known gaps left: SEC-14 (2.6), FR2.13 (3.2). Earlier that day: 58 passed after PLAN 2.3, 57 after PLAN 2.2. Each known gap is a strict xfail naming its requirement and PLAN step, so one that gets fixed fails the run until its marker is removed. The prediction checks skip on a checkout without model files (PLAN 6.1) |
| Screen walkthrough (`frontend/e2e/walkthrough.mjs`) | 18 November 2026, after each role's home and menu (DEC-107 step 12): **300 screen visits as 5 roles and 7 signed out, 0 unexpected failures, no request refused**; new: each staff role's home has its own title, every entry of its menu opens for it where it points, no two roles share a menu, the veterinarian's has no laboratory; the review flags screen visited too. After the field rules (DEC-107 step 11): **295 screen visits as 5 roles and 7 signed out, 0 unexpected failures, no request refused**. After the worklist (DEC-107 step 10): **295 screen visits as 5 roles and 7 signed out, 0 unexpected failures, no request refused**. After the embryo bank's screens (DEC-107 step 9): **295 screen visits as 5 roles and 7 signed out, 0 unexpected failures, no request refused**, `/embryos/bank` visited as every role. After the client report (DEC-107 step 8): **290 screen visits as 5 roles and 7 signed out, 0 unexpected failures, no request refused**. After the orders screens (DEC-107 step 7): **290 screen visits as 5 roles and 7 signed out, 0 unexpected failures, no request refused**, `/orders` and `/orders/1` visited as every role, Client Orders no longer counted as planned. After the case history (DEC-107 step 5): **290 screen visits as 5 roles and 7 signed out, 0 unexpected failures, no request refused**, on the build made in Docker (Windows blocked the build tool here). After the results pages (DEC-107 step 4): **290 screen visits and 7 signed out, 0 unexpected failures, no request refused**, `/results` visited signed out, its rates checked against `/public/results`. After insemination (DEC-107 item 2): **290 screen visits, 0 unexpected failures, no request refused**; `/insemination` and `/insemination/1` are the real page now, and the sidebar check no longer counts it as planned. After migrations 032 and 033: **290 screen visits, 0 unexpected failures, no request refused**. After migration 031: **290 screen visits, 0 unexpected failures, no request refused**. After migration 030: **290 screen visits, 0 unexpected failures, no request refused**. After migration 029: **290 screen visits, 0 unexpected failures, no request refused**, on the dev server (Windows allowed the build tool again by the evening). After migrations 027 and 028: **290 screen visits, 0 unexpected failures, no request refused**, against CI's build of the screens (the `frontend-dist` artifact of run 43860539670) served on port 5174 by `frontend/e2e/serve-dist.mjs`: Windows blocked the build tool's native file on this machine from 2:49 PM (Code Integrity), so neither the build nor the dev server could start here. 15 November 2026, after migration 026: **290 screen visits, 0 unexpected failures, no request refused**, on a warm dev server; the run before it, straight after the dev server started, found the researcher's dashboard not yet drawn at 2.6 s (a white page; no request failed or was refused). After migration 023: **290 screen visits, 0 unexpected failures, no request refused, on a warm backend; two earlier runs each showed one dashboard blank, once beside the 15-minute suite and once straight after a backend restart, when the first model, QC and KPI answers took 6 to 10 s and nothing drew within the walkthrough's 2.6 s**. After migration 022: **290 screen visits, 0 unexpected failures, no request refused**. After migration 021: **290 screen visits, 0 unexpected failures, no request refused**. 14 November 2026, after migration 020, with the browser profile now in `e2e/out/`: **290 screen visits, 0 unexpected failures, no request refused**. 13 November 2026, after PLAN 2.6: **290 screen visits, 0 unexpected failures, no request refused**. After PLAN 2.5 (it now clears the sign-in cookie as well as storage between roles): **290 screen visits, 0 unexpected failures, no request refused**. Before that, 12 November 2026, after PLAN 2.4 and again after the change to PyJWT (also after PLAN 2.3 and 2.2 that day, 11 November with PLAN 1.1, and twice on 10 November after PLAN 2.1): **290 screen visits** (57 screens × 5 roles, plus 6 signed out), **0 unexpected failures**, no known gap left: PLAN 2.3 closed FR7.22, and an error from `/analytics/trends` now fails the run like any other. A first run that day, made while the type check, lint and build ran alongside, caught admin's `/activity` as a white page once (no exception, no failed request); the rerun on its own passed, as had every earlier run. The viewer lands on `/welcome` and every staff screen sends them back; every lab screen refuses the veterinarian; and no screen, for any role, asked the API for something the role is refused. These three are now failures, not known gaps. The landing page is checked for any percentage and for the claims it used to make up. The walkthrough does not cover the forced password change; a separate browser check did, on 11 November: after an administrator's reset the user signed in through the real form, was held on `/change-password` (another URL led back to it), set a new password, reached the home page with no request refused, and then signed in with no further change asked. Another, on 12 November after PLAN 2.2, used the veterinarian's transfer form, 18 of 18: every recipient listed (not the first 100), no embryo inputs and no write to `/embryos`, the ET number required and not removable, a recipient awaiting a check refused with the server's reason, a saved transfer marking its Transferable embryo Transferred, and past the 300 days a saved transfer with its notice. A third, after PLAN 2.3, of the trend screens, 17 of 17 three times running: the analytics trend loads with this month marked incomplete, its awaiting count matching the API and its rate "— no data"; the dashboard trend and the gallery's monthly chart key their hollow points; the gallery shows "no result yet" apart from "not pregnant"; the pregnancy card shows its sample and "low evidence"; "What Changed" makes no claim the sample cannot carry; and for a period with nothing to count every KPI rate shows "—" with "No data for this selection". After PLAN 2.4, the estimate from a transfer, 14 of 14: ET 1's page offers it, the screen opens filled from ET 1's record with the case named "ET 1", the estimate is stored against ET 1, no interval is invented, the inputs not entered are listed, the factors carry this case's values, the method is called approximate, there is no canned recommendation or made-up completeness, and a near-empty form gets the server's reason; and the screen without a model (the response replayed in the browser), 4 of 4: it says no trained model is installed, blames nothing else, disables the button and still loads the protocol list |
| User journeys (`frontend/e2e/journeys.mjs`) | 18 November 2026, after each role's home and menu (DEC-107 step 12): **109 of 109 steps (6 new: each staff role's home and menu; the veterinarian's overdue checks as the server counts them, opening the worklist; the researcher's first-check rate with its counts and interval as the server computed it)**. After the field rules (DEC-107 step 11): **103 of 103 steps (8 new: the veterinarian plans a transfer on Activity & Tasks, the transfer form chooses its embryo and saving carries the plan out; cancels another plan, the fresh embryo back in stock; ends a cycle Not transferred for No CL; is warned about a recipient evaluated Not Recommended, gives the reason when saving, and sees it on the transfer's page)**. After the worklist (DEC-107 step 10): **95 of 95 steps (3 new: the embryologist reads the worklist without inseminations; the veterinarian finds the transfer just found pregnant listed for its second check, to schedule, and the inseminations awaiting a check)**. After the embryo bank's screens (DEC-107 step 9): **92 of 92 steps (5 new: the embryologist adds three straw positions; records a client's frozen embryo, kept 2 years by default; places it and the map shows it; moves it, kept from and to, the first straw free again; brings its storage end forward, asked why, and it is listed among those ending within 60 days)**. After the client report (DEC-107 step 8): **87 of 87 steps (2 new: the administrator downloads the order's client report as CSV, saying when, its progress and the linked transfer, and as PDF, both into the run's own folder)**. After the orders screens (DEC-107 step 7): **85 of 85 steps (4 new: a veterinarian reads an imported order with no delivered count, no terms and no edit; the administrator records an order with its definition, adds a line, links the veterinarian's transfer by ET number and sees it await the check that delivers it, and is refused completion with nothing delivered)**. After the case history (DEC-107 step 5): **81 of 81 steps (3 new: the veterinarian's case history lists the transfer, then the check just recorded; a veterinarian sees ET 405's OPU with no link into the laboratory; the administrator's runs from the OPU, linked to its session, to the undated loss listed last), the idle sign-out not run**. After the results pages (DEC-107 step 4): **78 of 78 steps (3 new: anyone sees the first-check rate with its counts on `/results`; the viewer sees the results with the retained rate; a breed filter narrows them and a group too small reads "Not shown"), the idle sign-out not run**. After insemination (DEC-107 item 2): **75 of 75 steps (2 new: the veterinarian records an insemination, which waits for its check, then records the check, with the separate rate shown), the idle sign-out not run**. After migrations 032 and 033: **73 of 73 steps (3 new: the veterinarian records a recipient sold before her check as lost to follow-up; the administrator records the vet team's answer to a review flag, then closes it), the idle sign-out not run**. After migration 031: **70 of 70 steps (4 new: the veterinarian is told why an estimate cannot count after its transfer, and marks the one for today's transfer; the administrator acknowledges an Open QC alert, assigning it to the lab, and resolves it, saying how), the idle sign-out not run**. After migration 030: **66 of 66 steps (2 new: the viewer sends a consultation request and sees it open; an administrator sees who asked on the Consultations tab and marks it handled, and the viewer sees Handled), the idle sign-out not run**. After migration 029: **64 of 64 steps (3 new: the transfer form offers a frozen embryo for its thaw, not for the transfer; the veterinarian records the thaw and the embryo is chosen; it left its straw, which the thaw names), the idle sign-out not run**, on the dev server. After migrations 027 and 028: **61 of 61 steps (4 new: moving a recorded ET date asks why and saves it with the reason, and the transfer's page lists the correction; while a transfer's edit form is open another person saves it, and the form's save is refused, saying who and when, while the other save stands), the idle sign-out not run**, against CI's build of the screens (the `frontend-dist` artifact of run 43860539670) served on port 5174 by `frontend/e2e/serve-dist.mjs`: Windows blocked the build tool's native file on this machine from 2:49 PM (Code Integrity), so neither the build nor the dev server could start here. 15 November 2026, after migration 026: **57 of 57 steps (2 new: an embryologist voids an OPU session with a reason and it leaves the list; it stays readable by administrators only), the idle sign-out not run**. After migration 023: **55 of 55 steps (1 new: the Clients page lists clients by name), the idle sign-out not run**. After migration 022: **54 of 54 steps (2 new: the funnel's live births say outcomes are recorded only in part; ET 405's loss reads 'date not recorded' with its words), the idle sign-out not run**. After migration 021: **52 of 52 steps (3 new: the pooled sessions listed, a pooled session's page, donor production counting them), the idle sign-out not run**. 14 November 2026, after migration 020: **49 of 49 steps** (2 new: the CL box takes 10.25 and refuses 10.255; ET 150 shows 10.25 mm), the idle sign-out not run (it needs the app started with `-IdleTimeoutMinutes 2`); the browser profile now stays in `e2e/out/`. After PLAN 2.6: **53 of 53 steps** (the administrator now exports the transfers: the screen reports the file's own row count, and the file, saved in the run's own folder `e2e/out/journeys/downloads`, states it). Its first runs saved the file in the owner's Downloads folder; the two files were deleted. After PLAN 2.5: 51 of 51 steps, twice (before and after the increasing delays were added), against the app started with `-IdleTimeoutMinutes 2`. Three new journeys: an invitation (the administrator's link, opened signed out, a short password refused, the account created and signed in, the link refused a second time); the idle sign-out (the warning and its countdown, Stay signed in, the sign-out after the whole period, the sign-in page's reason, the server refusing to renew); throttling (the eleventh wrong password in a minute refused, with the wait shown). On 12 November: 36 of 36 steps, twice in a row, against the app started from cold by `scripts/start-qa-app.ps1` (the database, a fresh QA copy, both servers, a login per role). Six journeys in a real browser: the embryologist; the veterinarian (the transfer form and its rules, the estimate from the transfer, a pregnancy check dated before the transfer refused, a check recorded, then the pregnant recipient refused another embryo); the administrator (dashboard and analytics); the researcher (reads, changes nothing); the viewer (kept out); the estimate screen without a model. The first run failed 5 steps, all in the script (a transfer saved without the estimate's key inputs, a month with no transfer, a page read before its charts loaded) |
| Embryo grader evaluation (not an application test) | 5 November 2026, nothing installed. Locked test, read once: **46 of 72 = 63.9% on three grades** (range 52.4 to 74.0%), against 40.5% for always guessing the commonest grade; 83.3% on poor against usable. Shuffled labels 38.8%. Scripts and results are in [the dataset card's folder](dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md#evaluation-of-5-november-2026) |
| SDS test plan as tests | Brought in PLAN 1.1 (`2217ade`): `backend/tests/acceptance/test_sds_test_plan.py`, every row but U2-2 (TEST_PLAN §6) |
| Frontend unit tests | None. The walkthrough above is the only frontend check |
| Type check, lint and production build | All clean on 18 November 2026, after each role's home and menu (DEC-107 step 12): type check and lint here, the production build in Docker. After the field rules (DEC-107 step 11): type check and lint here, the production build in Docker. After the worklist (DEC-107 step 10): type check and lint here, the production build in Docker. After the embryo bank's screens (DEC-107 step 9): type check and lint here, the production build in Docker. After the client report (DEC-107 step 8): type check and lint here, the production build in Docker. After the orders screens (DEC-107 step 7): type check and lint here, the production build in Docker (Windows blocked the build tool again). After the case history (DEC-107 step 5): type check and lint here; the production build in Docker (`docker compose -f docker-compose.demo.yml build frontend`), because Windows blocked the build tool's native file here again. After migrations 032 and 033: on 16 November after 031, 030 and 029: the build ran here again. After migrations 028 and 027 the type check and lint were clean; the production build could not run on this machine, where Windows blocked the build tool's native file; CI builds it and keeps it for a week (`frontend-dist`), and the browser checks ran against that build (on 15 November, after migration 026, all clean: `tsc -p tsconfig.app.json`, `tsc -p tsconfig.node.json`, `eslint`, `vite build`) |
| CI (`.github/workflows/test.yml`) | Three jobs: backend and ML tests with a Python error check; frontend type check, lint and build; live API checks on PostgreSQL. Tests that need `TEST_DATABASE_URL` stay skipped, and the screen walkthrough is not in it. Latest, 17 November, run 43942029108 (commit `d064336`, QC-alert and prediction states): **all three jobs pass**. Backend 838 passed, 143 skipped; ML 5 passed; live API on PostgreSQL 80 passed, 6 skipped, no known gap. Before it, run 43905505288 (commit `15cbaa8`, sign-up reasons and consultations): **all three jobs pass**. Backend 834 passed, 141 skipped; ML 5 passed; live API on PostgreSQL 79 passed, 5 skipped, no known gap. Before it, run 43890460725 (commit `8e037eb`, the frozen embryo bank): **all three jobs pass**. Backend 832 passed, 140 skipped; ML 5 passed; live API on PostgreSQL 78 passed, 5 skipped, no known gap. Before it, run 43864014344 (commit `09d7507`, the browser checks for 027 and 028): **all three jobs pass**. Backend 820 passed, 139 skipped; ML 5 passed; live API on PostgreSQL 77 passed, 5 skipped, no known gap. Before it, run 43860539670 (commit `455d8c0`, CI keeps its frontend build): **all three jobs pass**, the build kept as `frontend-dist` for a week. Before it, run 43855221509 (commit `a0975b2`, record versions): **all three jobs pass**. Backend 820 passed, 139 skipped; ML 5 passed; live API on PostgreSQL 77 passed, 5 skipped, no known gap. Before it, run 43848625879 (commit `06eb372`, corrections): **all three jobs pass**, the frontend build among them. Backend 797 passed, 138 skipped; ML 5 passed; live API on PostgreSQL 76 passed, 5 skipped, no known gap. Before it, run 43744793243 (commit `82d85eb`, void and deactivate): **all three jobs pass**. Backend 779 passed, 137 skipped; ML 5 passed; live API on PostgreSQL 75 passed, 5 skipped, no known gap. Before it, run 43709618837 (commit `6f21382`, client orders): **all three jobs pass**. Backend 762 passed, 136 skipped; ML 5 passed; live API on PostgreSQL 73 passed, 5 skipped, 1 known gap (FR2.13). Before it, run 43703974656 (commit `545ca99`, inseminations): **all three jobs pass**, its PostgreSQL build importing the 38 cycles. Backend 752 passed, 136 skipped; ML 5 passed; live API on PostgreSQL 73 passed, 5 skipped, 1 known gap (FR2.13). Before it, run 43643558101 (commit `80d4b10`, clients): **all three jobs pass**. Backend 744 passed, 136 skipped; ML 5 passed; live API on PostgreSQL 73 passed, 5 skipped, 1 known gap (FR2.13). Before it, run 43636837052 (commit `057dd98`, undated outcomes): **all three jobs pass**. Backend 739 passed, 135 skipped; ML 5 passed; live API on PostgreSQL 72 passed, 5 skipped, 1 known gap (FR2.13). Before it, run 43633108109 (commit `9805b88`, pooled OPU sessions): **all three jobs pass**. Backend 731 passed, 134 skipped; ML 5 passed; live API on PostgreSQL 71 passed, 5 skipped, 1 known gap (FR2.13). Before it, 14 November (run 43503980453, commit `5e76835`, the clean-up): **all three jobs pass**. Backend 714 passed, 131 skipped; ML 5 passed; live API on PostgreSQL 68 passed, 5 skipped, 1 known gap (FR2.13). PLAN 2.6 (run 43492905296, `d73c58f`): all three pass; backend 719 passed, 131 skipped; live API 68 passed, 5 skipped, 1 known gap. 12 November (run 43267760112, commit `05d7d29`, PLAN 2.4): **all three jobs pass**. Backend 669 passed, 121 skipped; ML 5 passed; live API on PostgreSQL 57 passed, 5 skipped, 2 known gaps (SEC-14, FR2.13; the prediction checks skip without model files). The funnel fix before it passed too (run 43252739672, `8eb361a`). Before them, 12 November (run 43235846710, commit `e24d7a3`, PLAN 2.3): **all three jobs pass**. Backend 662 passed, 115 skipped; ML 5 passed; live API on PostgreSQL 57 passed, 4 skipped, 2 known gaps (SEC-14, FR2.13; the four prediction checks skip without model files). Before it, 12 November (run 43192519470, commit `4b8c5e3`, PLAN 2.2): **all three jobs pass**. Backend 649 passed, 115 skipped; ML 5 passed; live API on PostgreSQL 56 passed, 4 skipped, 3 known gaps (four prediction checks skip there without model files, among them the other three known gaps, FR5.8, FR5.9 and FR5.22). Before it, `2217ade` passed in run 43103175329, started by hand because its push run (43097848210) stayed queued after a GitHub Actions outage, and still shows as queued. Fourth run, 12 November (run 43087893263, commit `20a7064`), after the importer fix: **all three jobs pass**. Backend 574 passed, 106 skipped; ML 5 passed; live API on PostgreSQL 47 passed, 4 skipped, 10 known gaps. Third run, 11 November (run 43085487950, commit `7df255e`): backend and frontend passed; the live job stopped because the dataset importer named migration 018 as the newest and refused the database at 019. The importer now reads the newest migration from `backend/alembic`; the CI database build was repeated here on an empty PostgreSQL database: migrations to 019, 931 transfers imported, and a database left at 018 still refused. Second run, 11 November (run 42900173575, commit `875764c`), after the three fixes: **all three jobs pass**. Backend 554 passed, 106 skipped (a clean checkout has no model files or images); ML 5 passed; live API on PostgreSQL 45 passed, 4 skipped, 12 known gaps. First run, 10 November (run 42887925352): frontend passed; backend 13 failed, 522 passed; the live job stopped while building its database. Three causes, fixed in `875764c`: a fresh install takes SQLAlchemy 2.1, whose default PostgreSQL driver is psycopg 3, which the requirements lacked; pandas 3.1 keeps the string type when an empty column is mapped, so QC broke on an organization with no transfers; and the role-access test did not allow the controlled 503 of `/predict/model-info` when no model is installed (MAINT-7). CI on GitHub for the two pushes of 12 November not yet recorded: run 43272346482 (PyJWT) and run 43278475134 (the checking setup) both pass all three jobs, backend 677 passed and 121 skipped, live API 57 passed, 5 skipped, 2 known gaps. Run 43293892901 for PLAN 2.5 (`9a5bc75`): all three jobs pass, backend 702 passed and 128 skipped, live API 57 passed, 5 skipped, 2 known gaps; but CI runs the live checks with `-m e2e` and the 7 new ones in `test_sessions.py` lacked the mark, so it left them out. The next commit marks them. CI for PLAN 2.5's fix (run 43295234495, `94fa939`): all three jobs pass; backend 702 passed and 128 skipped, live API 64 passed (the 7 sign-in and session checks included), 5 skipped, 2 known gaps |
| Code splitting | Screens load lazily (`frontend/src/App.tsx`) |

---

## 8. Repository clean-up candidates

Inside this repository only. Each item needs approval, and the ones that touch code need the test suite run
afterwards. [PLAN.md](PLAN.md) Phase 0 is finished; what remains is in the table at the end of this section.

**Done on 1 November 2026:**
- the four merged local branches deleted;
- the development database moved into `.devdb/` (ignored by git), and `dev-env.ps1` (ignored by git) pointed at it;
- `CLAUDE.md` updated (the development database, the reserved-port warning, the missing `SETUP.md` reference removed);
- deleted: `load_all_data.py`, `load_csv_files.py`, the six synthetic `docs/dataset/New_Records_*.csv`, the seven
  unused model files in `outputs/pregnancy_prediction/trained_models/` (the run's reports remain;
  `experiment_registry.json` still lists the files as that run's outputs), `eval/pipeline_trigger.txt`, and the two
  folders left empty;
- the two regression tests that loaded the root loaders now check that the files are gone;
- `frontend/README.md` replaced with a short guide;
- the full backend suite passed afterwards (§7).

**Done on 2 November 2026 (PLAN step 0.2):** the stale `qa-inshal` worktree removed (registration and folder); the two
old database folders outside this one deleted (`../ovulite-devdb`, `../pgdata`); the untracked `scripts/smoke_test.py`
deleted and replaced by the live checks in `backend/tests/e2e/` and `frontend/e2e/`; `docs/RUNNING.md` written;
`docker-compose.yml` binds the database to 127.0.0.1, drops a mount of a folder that does not exist and the obsolete
`version` key; a root `.env.example` documents the Docker settings.

**Done on 5 November 2026 (PLAN step 0.3):** the SQLite fallback removed from `backend/app/database.py` and `backend/alembic/env.py`, and `backend/ovulite_local.db` deleted (the test suite itself had been writing to it on every run; it now gives the app a throwaway file); `seed_admin.py` (forced the SQLite file) and `seed_roles_local.py` (failed at once) replaced by `backend/scripts/seed_dev_accounts.py`; `backend/scripts/repair_local_sqlite_schema.py` deleted; the demonstration Google button removed; error responses cleaned (SEC-18).

**Done on 5 November 2026 (PLAN step 0.4):** the landing page's invented figures, mock dashboard, fabricated testimonials, false claims and dead links removed; "Forgot password?" and the sign-up Terms line removed; planned modules hidden from the sidebar and search; the general agent API, its package, its requirements file and the unused `IntelligenceFeed.tsx` deleted; the similar-image search deleted (`/grade/similar-cases`, `ml/grading/similarity.py`, `ml/grading/build_index.py`, `backend/scripts/grading_audit_probe.py`); the grading screen's form that saved nothing removed; the floating "Ovulite Assistant" and `PredictionAssistantChatbox.tsx` deleted.

**Done on 5 November 2026 (documentation update):** the dataset card rewritten, and its stale claims removed; `backend/tests/README.md` (written for a much older test suite) and the pull request template (left over from another project) replaced; the proposals' paths and the security review's states brought up to date. No application code changed.

**Done on 14 November 2026 (clean-up the owner asked for: "delete the stuff that is redundant", and work only inside this folder):** deleted from git, after checking that nothing in the code, tests or current documents uses them: ten scripts in `backend/scripts/` (one-off probes `check_db.py` and `upload_auth_probe.py`; the 31 October audit harness `api_audit_runner.py` and `prediction_audit_probe.py`, replaced by the live checks; old training experiments `analyze_data_quality.py`, `train_enhanced_model.py` and `generate_metrics_and_roc.py`; the demo scripts `seed_demo_data.py` and `generate_predictions.py`; the retired CSV loader `ingest_et_data.py`) with `app/services/real_data_guard.py`, which only they used; `app/validation/`, which nothing in the app called, with its test; five single-sheet CSV exports in `docs/dataset/` (the importer reads the workbook); two frontend files nothing imports (`components/ui/checkbox.tsx`, `lib/responsiveConfig.ts`); `ml/.gitkeep`; and `.github/workflows/deploy-prod.yml`, which ran on a branch that does not exist and deployed nothing. Deleted from disk (ignored by git, rebuilt when needed): browser-test output (`frontend/e2e/out/`, 142 MB), the build (`frontend/dist/`), test caches, a stray test upload, an empty `backend/data/`, the withdrawn `docs/design-references/` (DEC-83), and, on the owner's answer, the 31 October audit's screenshots and tool output (`docs/archive/audit-2026-10-31/evidence/`, `phase1/evidence/`, `phase1/screens_decisions/`: 380 files, 153 MB, never in git; the audit reports stay). The unpacked grading images were deleted too, then restored the same day (RUNNING §9): with them gone, 9 grading tests skipped instead of running. The retired-loader test now checks those scripts stay gone. Temporary work files go in `.work/`, ignored by git through `.git/info/exclude` (DEC-93).

| Item | Why | What removing it involves |
|---|---|---|
| The QA copy of the database (`ovulite_qa` in `.devdb/`) | Rebuilt by `backend/tests/e2e/make_qa_db.py` for every live run | Nothing: it is replaced on each run |
| `docs/Blastocystimages/`, `ml/artifacts/grading/extracted/` (29 MB, ignored by git) | The unpacked images and their measurements | Keep: the grading tests read them. Deleting them makes those tests skip, not fail; RUNNING §9 rebuilds them |
| `frontend/public/images/` (3.8 MB, not in git) | Licensed photos (`CREDITS.md` there). The application does not use them yet, but Vite copies that folder into every build | Keep for the redesign: the owner's answer of 14 November. Decide at PLAN 4.1 which are used, and delete the rest |
| `docs/archive/Ovulite 60% Implementation.docx` (19 MB, not in git) | The 60% report as a Word file | Keep: the owner's answer of 14 November |
| `docs/dataset/external/rocha2017_bovine_blastocyst/evaluation_2026-11-05/` | The evidence behind the grader figures | Keep. The scripts move into `ml/grading/` when the grader resumes (PLAN 6.3) |
