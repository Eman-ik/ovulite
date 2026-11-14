# Ovulite: decision log

| | |
|---|---|
| **Status** | Current. The record of every decision that shapes Ovulite: what was decided, when, by whom, and where it is written. |
| **Version** | 1.23, 15 November 2026 |
| **Changes** | A new decision is added here first, then written into every document it affects, following [Changing the documentation](README.md#changing-the-documentation). A decision is never deleted: when it is replaced, it is marked *Superseded* and points to the decision that replaced it. |

Decisions are by **Inshal Zafar** unless the row says otherwise. The shared repository is owned by **Eman Malik**;
decisions that change shared code should be confirmed with her before that code is merged.

**How to read the tables.** *Written in* names the document sections that carry the decision. *In code* says
whether the code on `integration/ovulite-complete` follows it yet: **Done**, **Partly**, **Not yet**, **Not
checked**, or **n/a** for decisions about documents or process. [STATUS.md](STATUS.md) tracks the code side
requirement by requirement.

---

## Contents

1. [Product and scope](#1-product-and-scope)
2. [Users, accounts and access](#2-users-accounts-and-access)
3. [Data and the vet team](#3-data-and-the-vet-team)
4. [AI and models](#4-ai-and-models)
5. [Documentation and process](#5-documentation-and-process)
6. [Development, branches and approvals](#6-development-branches-and-approvals)
7. [User interface and design](#7-user-interface-and-design)
8. [Adopted in the documents, awaiting explicit confirmation](#8-adopted-in-the-documents-awaiting-explicit-confirmation)
9. [Waiting for a decision](#9-waiting-for-a-decision)
10. [Superseded decisions](#10-superseded-decisions)

---

## 1. Product and scope

| ID | Date | Decision | Written in | In code |
|---|---|---|---|---|
| DEC-01 | 2026-11-01 | **One organization only.** Ovulite serves the programme itself, and no other organization may exist. Farms and clients are records inside it. The organization columns and tenancy checks stay in the code as a safety net. Multi-organization features are never proposed. | idea §1, §15; SRS §1.2, FR1.13, CO-12, DR-15 | Done: creating an organization is refused for everyone |
| DEC-02 | 2026-10-22 | **Embryos from outside the programme's lab are out of scope** (purchased, imported, or flushed in-vivo embryos). | idea §10; SRS §1.2, DR-7 | Not yet: the record definition still accepts MOET and Other |
| DEC-03 | 2026-10-22 | **Client reporting is in scope**, with a full history for every client. | idea C6, §8.3; SRS FR10.14–FR10.16 | Not yet |
| DEC-04 | 2026-11-01 | **Client orders are records linked to the transfers that serve them**, with progress computed from the records. Billing and payments are out of scope. | idea C6, §10; SRS §3.2.4, CO-13 | Not yet: the Client Orders page is a placeholder |
| DEC-05 | 2026-10-22 | **A frozen embryo bank is in scope**, and the documents explain how freezing, storage and thawing work. | idea §4, C3; SRS §3.3.2 | Partly: only cane number and freezing date are stored |
| DEC-06 | 2026-11-01 | **Artificial insemination is in scope** as part of each cow's breeding history, kept separate from embryo transfer in every count, rate and model. The results missing from the historical records will be supplied by the programme and entered by hand. | idea C5, §11; SRS §3.4.2, FR7.29, FR5.16 | Not yet: the Insemination page is a placeholder |
| DEC-07 | 2026-11-01 | **Decision support is narrowed to embryo–recipient matching** with recommendations, approved by a veterinarian. The general-purpose agent moves to the roadmap. | idea C15, §10, §13; SRS §3.11 | Partly: the general agent API is removed (PLAN 0.4); matching is not built |
| DEC-08 | 2026-11-01 | **Technician comparisons are kept, with fairness rules**: adjusted for case mix, shown only to administrators and researchers, worded as "worth reviewing", never shown outside the programme. | idea §9 (principle 8); SRS FR7.27, FR8.17 | Not checked |
| DEC-09 | 2026-11-01 | **Responsive web pages, no native app.** Field forms work on a phone and keep a draft if the connection drops. | idea §5, §10, §12; SRS PORT-3, USE-12 | Not checked |
| DEC-10 | 2026-11-01 | **No competitor comparison** in the project documents. | idea (section removed) | n/a |
| DEC-11 | 2026-11-01 | **No new modules.** Ovulite has the SRS's eleven modules; a new capability joins the module it belongs to. Clients and orders are in Module 2, insemination in Module 4, client reports in Module 10. | SRS §2.2, revision 2.1; README (module numbering) | n/a |
| DEC-12 | 2026-10-22 | **Success is measured by end-to-end traceability**: every embryo followed through to the transfer and the pregnancy result. No measure promises a higher pregnancy rate. | idea §7 | n/a |
| DEC-13 | 2026-10-22 | **Data must be complete, validated and of the quality the project needs**, so the programme can see which measurements are missing. | idea C7; SRS FR7.25 | Not yet |
| DEC-14 | 2026-10-22 | **Failed journeys are recorded too** (recipient not ready, transfer cancelled, animal lost before the check), because they are valuable data. | idea §8.2; SRS FR4.19, FR4.20, FR4.29 | Not yet |
| DEC-15 | 2026-10-22 | **The documents explain synchrony and the CL side** ("very important"). | idea §4; SRS FR4.16, FR4.17 | Not yet (the warnings) |
| DEC-16 | 2026-10-22 | **Data ownership and consent**: the programme owns its data; client data is used for research only with consent; anything shared outside is anonymized. | idea §9 (principle 7); SRS FR10.13 | Not yet |
| DEC-17 | 2026-10-22 | **Ovulite is tested with real users** in a pilot before wider use. | idea §7, §13 | n/a |
| DEC-87 | 2026-11-12 | **When a recipient can receive another embryo, and where the dashboard's default period ends** (PLAN step 2.2). A recipient recorded pregnant is held until a calving or loss is recorded, or for 300 days after the transfer; after that a transfer is accepted with a notice asking for the outcome, because the imported records hold 206 such recipients and one calving in all, and an unlimited hold would refuse all 206 for good. A recipient awaiting a check is refused until a result is recorded. The vet team is asked whether 300 days suits the programme (OI-21). The default dashboard period ends at the latest transfer dated on or before today, not at today: the imported records end on 22 May 2026, so a period ending today would show an empty dashboard. The owner confirmed the 300 days the same day: a cow carries for about nine months, so 300 days covers a full pregnancy | SRS FR4.15, FR7.28, Appendix F, OI-21; [review/VET_QUESTIONS.md](review/VET_QUESTIONS.md) | Done |
| DEC-88 | 2026-11-12 | **Every new transfer has an ET number, and an edit cannot remove one.** PLAN §13 recommended it, it was built in step 2.2, and the owner confirmed it the same day. Records saved without one stay editable. The owner also had the analytics funnel fixed before step 2.4, as recommended (PLAN §13) | SRS FR2.3, FR2.16 | Done |

## 2. Users, accounts and access

| ID | Date | Decision | Written in | In code |
|---|---|---|---|---|
| DEC-20 | 2026-11-01 | **Self sign-up needs an administrator's approval.** No data is visible until approval. | SRS FR1.12, FR1.18 | Done |
| DEC-21 | 2026-11-01 | **The viewer is an external prospective client**, for example a farm manager deciding whether to work with the programme. Viewers are not trusted with the programme's data. They see a limited set of outcome totals only: no lab data, no individual records, no identities, and not every dashboard. | idea §6, §8.4; SRS §2.3.2, FR7.31–FR7.33, SEC-17 | Partly (PLAN 2.1, 10 November 2026): every staff endpoint refuses a viewer (403), every staff screen sends them to `/welcome`, and approval grants only the viewer role. The results page they will read (FR7.30–FR7.32) is PLAN 5.1 |
| DEC-22 | 2026-11-01 | **A public results page needs no login.** It shows limited totals and never leaks private data. To see more, a person signs up. | idea §6, C9; SRS FR7.30, UI-13 | Not yet |
| DEC-23 | 2026-11-01 | **Sign-up asks for the reason** the person is signing up. An administrator reads it and approves or rejects the request. | idea §6, §8.4; SRS FR1.12, FR1.18 | Not yet: approval exists, the reason field does not |
| DEC-24 | 2026-11-01 | **No exports or analytics for viewers.** Programme analytics are also closed to embryologists and veterinarians for now. | SRS §2.3.1, FR7.5, FR10.2 | Done: analytics, research views and the dashboard's charts, data-quality and AI-summary endpoints for administrators and researchers (research views since PLAN 2.1); exports for all staff |
| DEC-25 | 2026-11-01 | **`admin` and `organization_admin` are the same role.** | SRS FR1.3 | Done |
| DEC-82 | 2026-11-09 | **Each role is defined by its work and gets its own screens.** The administrator controls everything and can open the application as any staff role or as a viewer, read-only (FR1.26); the administrator sees public visits as counts, and a visitor's name only with their consent (FR7.34). The **embryologist is the central role**: records OPU, maturation, fertilization, culture (choosing the media) and freezing, grades embryos and asks for the pregnancy estimate. The **veterinarian** has everything about transfers, including all transfer reports, and **no lab work**. The **researcher** reads all of the project's records and changes none. | idea §6; SRS §2.3.1 (footnote 4), FR1.26, FR7.34; [FRONTEND_SPEC.md](FRONTEND_SPEC.md) §2 | Partly (PLAN 2.1): veterinarians are refused the lab's screens and endpoints, grading runs only for the lab, and each role's dashboard is decided on the server. A veterinarian still reads embryos, to choose one for a transfer and see its grade. Each role's own screens wait for the frontend (Phase 4); FR1.26 and FR7.34 are not built |
| DEC-91 | 2026-11-12 | **Sign-in and sessions (PLAN step 2.5), on the owner's go-ahead** ("go ahead on this", 12 November). A session ends after **30 minutes** without activity, with a warning 2 minutes before (OI-2 closed). Failed sign-ins: **10 a minute** per address and per username; an address that reaches it again within 15 minutes waits twice as long, up to 15 minutes, while a username never waits more than a minute (FR1.22: failures from elsewhere must not keep a real user out). The refresh token moves to an HttpOnly cookie and the access token into memory, so **everyone signs in once more** after the change. Staff are invited by a **link the administrator copies** (no email service), valid 7 days, for the four staff roles. Not done: a script-source Content-Security-Policy, which waits for a built frontend | SRS FR1.7, FR1.19, FR1.22, Appendix F, OI-2; STATUS; DEPLOYMENT §2, §4 | Done, except the script-source policy |

## 3. Data and the vet team

| ID | Date | Decision | By | Written in | In code |
|---|---|---|---|---|---|
| DEC-30 | 2026-10-22 | **Consolidating the data loses nothing.** Two records are duplicates only when every comparable clinical field matches; if one field differs, both are kept. | Inshal Zafar | `OVULITE_DATASETS/DATA_VALIDATION_REPORT.md` §2; SRS FR2.21 | Done (dataset build) |
| DEC-31 | 2026-10-22; updated 2026-11-01 | **The `New_Records_*` files are synthetic** (resampled columns, no real row) and are never loaded as data. They were deleted on 1 November with the owner's approval, along with the retired loaders that had loaded them. | Team, from the data audit | README (data table); SRS FR2.24, FR2.45 | Done: the old loaders are retired |
| DEC-32 | 2026-10-28 | **The 46 transfers pregnant at the first check and not at the second are not counted as losses** until the vet team confirms what happened. | Inshal Zafar | SRS FR4.24, Appendix G OI-5; `CLAUDE.md` | Done: imported as review flags |
| DEC-33 | 2026-10-30 | **Open questions in the data are imported as review flags, not resolved**: possible duplicate sires, ambiguous clients, PC1-pregnant/PC2-open transfers, client reports that differ. Nothing is merged or reclassified without the vet team. | Inshal Zafar | SRS FR2.48; `CLAUDE.md` | Done (importer); the resolution workflow is not built |
| DEC-80 | 2026-11-05 | **In the structured datasets, a missing result reads "No result".** Their status columns used "Open" for this (546 cells), while the workbook, the database and the application use "Open" for not pregnant. The status columns now say Pregnant, Not Pregnant or No result, and the workbook's own word stays in the `*_result_recorded` columns. "No result" rather than "awaiting check", because old records are not waiting for anything. The workbook, the database's result columns and the screens do not change. | Inshal Zafar | SRS DR-33, Appendix C; idea §15; `OVULITE_DATASETS/` README, DASHBOARD_METRICS, DATA_DICTIONARY, DATA_VALIDATION_REPORT; `CLAUDE.md` | Done in the dataset files. `.devdb` still holds 22 old copies in `case_metadata`, which nothing reads, until it is next rebuilt |
| DEC-90 | 2026-11-12 | **A blank Heat cell means No.** In the ET Summary workbook, observed heat is marked "Yes" and the cell is otherwise left empty; the owner ruled that empty means heat was not observed. The importer stores No; the 584 blank transfers in the development and QA databases were set to No on 13 November (their ids are kept in `.devdb/backups/`). Measured the same day: neither this rule nor the 931 transfers in place of the 488-row CSV makes the pregnancy model better than chance (donor-grouped cross-validation, ROC-AUC 0.51 to 0.57 with intervals reaching 0.5, and 0.42 to 0.50 on the later months it had not seen); the model is not retrained | Owner | `OVULITE_DATASETS/DATA_DICTIONARY.md`; PLAN §3 | Done |

## 4. AI and models

| ID | Date | Decision | Written in | In code |
|---|---|---|---|---|
| DEC-40 | 2026-10-30 | **No model is retrained without approval.** | SRS FR5.15, AIG-11 | n/a: respected so far |
| DEC-41 | Standing rule | **House style: never show more certainty than the data supports.** A number that cannot be computed honestly is replaced by a statement that it cannot. | idea §9 (principle 2); SRS §4.8; `CLAUDE.md` (house style) | Partly: the prediction screen still shows a fixed-noise "interval" |
| DEC-77 | 2026-11-05 | **Embryo description after model training; the floating assistant stays removed.** The removed "Ovulite Assistant" assembled canned text in the browser. After training, staff can instead ask for a description of one embryo by its ID, written only from its saved records and installed model results. Description only, no follow-up questions; a fixed format first, and a language model may later reword the same facts. It stays in Module 6, and the literature assistant still declines case questions. | SRS FR6.20, AT-57, UI-6; idea C11; PLAN 6.5 | Not yet |
| DEC-78 | 2026-11-05 | **The embryo grader is on hold, with nothing installed.** The owner asked for grading from the 482 existing images with a target of 75 to 80% accuracy. Tested with a locked set: about 60 to 64% on three grades (46 of 72, range 52.4 to 74.0%) and 77 to 83% on poor against usable. The target is not met on three grades, and it is not to be met by flattering the test (DEC-41). The owner will give further details later; until then no model is installed and no grading code changes. | Dataset card; SRS OI-19; idea §11; PLAN 6.3; STATUS FR6.3 | Not yet: no model installed. The "ceiling" wording in the code is wrong and waits for this work |

## 5. Documentation and process

| ID | Date | Decision | Written in | In code |
|---|---|---|---|---|
| DEC-50 | 2026-11-01 | **`docs/` is the single source of truth**, starting with the idea, and holds only one `idea.md`. | README | n/a |
| DEC-51 | 2026-11-01 | **All earlier documentation goes to `docs/archive/`**, and the new structure is followed. | README (archive table) | n/a |
| DEC-52 | 2026-11-01 | **The amendments are adopted** into the SRS, except where a decision in this log overrides one. | SRS revision 2.0, Appendix E | n/a |
| DEC-53 | 2026-11-01 | **One change, every document.** A change is made in every document it affects, at the same time, and logged. | README ([Changing the documentation](README.md#changing-the-documentation)) | n/a |
| DEC-54 | 2026-11-01 | **Nothing is committed until the owner asks.** | — | n/a |
| DEC-55 | 2026-11-01 | **Work happens only in this repository and this folder** (`Eman-ik/ovulite` and its branches). Other repositories (`ovulite-inshal`, the `ovulite-private` copies) and folders outside this one are not used as sources or as code to port. Work that exists only there is rebuilt here from the SRS. | README; SRS §1.4 (source MS now cites an archived document in this repository) | n/a |
| DEC-56 | 2026-11-01 | **The documents are committed only once documentation is finalized**, and only with the owner's permission. Nothing else is committed without it either. | — | n/a |
| DEC-57 | 2026-11-01 | **Implementation follows PLAN.md**: Phase 0 clean slate first, then consolidation, safety and correctness, architecture and schema, frontend revamp, new capabilities, AI and models, and verification and pilot. Each step starts only after the owner has read its description and approved it. | PLAN.md | In progress: Phase 0 finished; Phase 1 needs its port list approved |
| DEC-58 | 2026-11-02 | **The QA harness is split between backend and frontend**: live API checks for every role in `backend/tests/e2e/` (pytest, skipped unless a running backend is given), the screen walkthrough for every role in `frontend/e2e/`. Both run only against the QA copy of the database. Requirements not built yet are listed as known gaps with their PLAN step. | RUNNING.md §5; the two README files | Done |
| DEC-84 | 2026-11-09 | **The missing project documents are written now**, not at their PLAN steps: [ARCHITECTURE.md](ARCHITECTURE.md) (the 60% report's design chapter as a starting point, widened to everything decided since; the frontend left out; updated at step 3.2), [FRONTEND_SPEC.md](FRONTEND_SPEC.md) part 1, [TEST_PLAN.md](TEST_PLAN.md), [DEPLOYMENT.md](DEPLOYMENT.md), [DATA_PROTECTION.md](DATA_PROTECTION.md), a [pregnancy model card](models/PREGNANCY_MODEL_CARD.md), and a root README and CONTRIBUTING guide. User guides wait for the new screens; a licence waits for the owner and Eman. | README; PLAN §12 | n/a |

## 6. Development, branches and approvals

| ID | Date | Decision | Written in | In code |
|---|---|---|---|---|
| DEC-60 | 2026-10-30; updated 2026-11-01 | **Development continues only on `integration/ovulite-complete`**, now the branch checked out in this folder. The four local branches already merged into it (`data/et-summary-datasets`, `fix/transfer-list-and-pregnancy-results`, `feat/transfer-open-questions`, `refactor/frontend-restructure`) were deleted on 1 November with the owner's approval. `feat/admin-laboratory-ordinal-grading` is never touched. | STATUS §2 | n/a |
| DEC-61 | 2026-10-30 | **No branch is merged and no database schema is changed without approval.** The schema proposal's four changes waited for it until 14 November (DEC-94). | SRS Appendix C (pooled sessions, undated outcomes) | n/a |
| DEC-62 | 2026-11-01 | **Work follows the master implementation plan's approval gates.** Gate 0 and Phase 1 (the high-priority security repairs) are done. Phase 2 (account lifecycle) and Phase 3 (redesign) need approval. | [archive/audit-2026-10-31/phase1/01_PHASE1_REPORT.md](archive/audit-2026-10-31/phase1/01_PHASE1_REPORT.md) | Phase 1 done |
| DEC-63 | 2026-11-01 | **No action on Jenkins for now.** Once the integration branch is merged, Jenkins' backend will refuse to start until its environment sets the deployment mode. | Phase 1 report | n/a |
| DEC-64 | 2026-10-30 | *Superseded by DEC-65.* A separate development database outside the repository (`../ovulite-devdb`, port 55460) held the imported data. | — | — |
| DEC-65 | 2026-11-01 | **The development database lives inside this folder**, in `.devdb/` (PostgreSQL 17, port 15460, 127.0.0.1 only), ignored by git so its data and passwords are never committed. It was rebuilt from this repository alone (migrations, then the dataset importer), and all 20 table counts match the committed import report. Tests run on scratch copies, never on it. The two older database folders outside this one (`../ovulite-devdb`, `../pgdata`) were deleted on 2 November with the owner's approval. | `CLAUDE.md` (Running it); RUNNING.md §3; `.devdb/README.md`; STATUS §5 | Done |
| DEC-74 | 2026-11-05 | **No substitute database, and one way to add development logins** (PLAN step 0.3). The backend, Alembic and the scripts that use the app's engine refuse to run without `DATABASE_URL`. The test suite gives the app a throwaway file of its own, whatever the shell says, so it can never write to the development database. `backend/scripts/seed_dev_accounts.py` replaces `seed_admin.py` and `seed_roles_local.py`. The demonstration Google login stays in the API for development, off unless `OVULITE_ENABLE_DEMO_GOOGLE=true`, with no button. | RUNNING.md §4, §8; `CLAUDE.md`; `backend/.env.example` | Done |
| DEC-75 | 2026-11-05 | **One checkpoint commit of PLAN steps 0.1 to 0.3**, with the owner's permission, before step 0.4 deletes code. Local only, not pushed. It includes the documents, which DEC-56 had held until they were final; they keep changing in later commits. Left out of git for now, and still on disk: the audit's evidence folders and the 60% report (about 169 MB, never in git). Adding them later is easy; removing them from history is not. Step 0.4 was committed the same way, with permission, the same day, and so were the documentation update, steps 0.5 and 0.6, and the documents of 9 November. The owner's reference images and the licensed photos stay out of git too. | PLAN.md §12; README.md (Archive) | Done |
| DEC-76 | 2026-11-05 | **Until a feature works, it is not offered** (PLAN step 0.4). Planned modules are hidden from the sidebar and search, and their URLs still say they are planned. "Forgot password?" and the Terms line return only with a working reset and real terms. The landing page shows no figure the system did not compute, and "Request access" replaces "Request Demo". | `CLAUDE.md`; STATUS.md USE-13, FR7.33 | Done |
| DEC-81 | 2026-11-05 | **CI checks for Python errors, not for formatting.** Made while carrying out PLAN step 0.6; the owner can reverse it. The old workflow ran `black` and `isort`. `black` would reformat 130 backend files, and every other job waited for that one, so no test would have run. Only `flake8`'s error checks stay. Reformatting the code is a separate change, if the owner wants it. | `.github/workflows/test.yml`; STATUS.md MAINT-7 | Done |
| DEC-85 | 2026-11-09 | **Outsiders are closed out first, and only work tied to the owner's decisions is brought over.** PLAN step 2.1 runs before Phase 1, because keeping private data private is the owner's first concern. Until it ships, no viewer is approved. Step 2.1 also takes the role work found on `integration/inshal`, adapted to five roles: analytics on the server (`a91d1c1`), grading for the lab only (the grading part of `fe295ce`), and each role's dashboard data (`3482983`, `1d7ef9e`). Phase 1 then brings only what serves a requirement or decision: the IVM stage on the timeline (`53a68ae`), the data rules (`19ac319`, `4093507`) except a required CL on new transfers, which the SRS does not ask for, the embryo's lineage (`32b1c5f`), account security (`5f175c8`, `307d1ee`, `1ed34e5` and the change-password screen of `47966c9`, rewritten on this branch's sessions), the panel's honesty checks (`43335bc`), the risk-band docstring (`7b83524`), and the SDS tests that match SRS requirements (`8a28345`). Monitoring (`8fc632d`, `9f70b77`, `36a9237`, `a4c8907`) moves to PLAN 6.1, since no prediction is linked to an outcome yet, and `scikit-image` (`597bb3d`) to 6.3, since the grader is on hold. Not brought: four roles (`4ec2758`, `fe05368`), invitation-only sign-up (`690ff15`), import for veterinarians (`83e490c`), the old route guard (`51c2de4`); `5fb67c1` is checked in Phase 4. A full merge was simulated and refused: 29 files conflict, and its migration 021 would turn every viewer into a researcher. | PLAN §3, 1.1, 1.2, 2.1, 6.1, 6.3, §13 | Step 2.1 done 10 November 2026; Phase 1 is next |
| DEC-86 | 2026-11-11 | **The account-security migration is approved, with the step 1.1 adaptations.** Three columns on `users` (`failed_login_count`, `locked_until`, `must_change_password`) for the sign-in lockout (FR1.6) and the new password after an administrator's reset (FR1.10). Upstream's other columns are not brought: this branch approves sign-ups through memberships (DEC-20) and ends sessions through the password fingerprint, and a reset link needs an email service. The owner also confirmed how step 1.1 was adapted: no required CL measure, an edit that keeps its own embryo is allowed, and the transfer-form part of `32b1c5f` is left out (DEC-82) | PLAN §3, 1.1, 1.2 | Done: migration `019_account_security`, applied to the development database after a backup |
| DEC-89 | 2026-11-12 | **Tokens are signed and checked with PyJWT, not python-jose.** Set apart as its own step in DEC-85; the owner gave the go-ahead on 12 November ("do every stuff"). python-jose has unfixed CVEs, among them algorithm confusion in its verification. Same HS256 tokens and claims; the ALGORITHM setting now accepts only HS256, HS384 or HS512 | PLAN §3; DEPLOYMENT §3; ARCHITECTURE §3 | Done |
| DEC-92 | 2026-11-13 | **How PLAN step 2.6 was built**, on the owner's go-ahead ("now go ahead with next"). Every request refuses unknown fields, on create as well as update. An update is checked against the rules of a new record, judged before and after, so older records that break a later rule stay editable in other fields. Exports open with lines beginning "#" saying what they hold (read with `comment="#"`), and formula-like text gets a leading apostrophe; the Reports date range applies to embryos and OPU sessions by OPU date. Error answers carry a request id, and a plain id sent by a proxy is kept | PLAN §3; STATUS SEC-14, SEC-18, FR10.7, FR10.11 | Done |
| DEC-93 | 2026-11-14 | **Clean the repository, and work only inside it.** The owner asked to delete what is redundant, old or unused, and warned that work happens only in the `ovulite` folder, not even `abc` (a browser test had saved two exports in the owner's Downloads folder). Done after checking each file's use (STATUS §8); `deploy-prod.yml` is deleted, settling its §9 question; `Jenkinsfile` stays (DEC-63). Temporary files go in `.work/` (ignored); test browsers save inside `frontend/e2e/out/`. The owner's answers on the files that exist only on this computer: the 31 October audit's screenshots deleted; the 60% report's Word file and the licensed photos kept | STATUS §8; `CLAUDE.md` | Done |
| DEC-94 | 2026-11-14 | **The schema proposal's four changes are approved, and built one at a time, smallest first** (PLAN step 3.2; the owner: "do what u can recommend"): CL size to 0.01 mm, then several donors per OPU session, then undated losses and calvings, then clients and their farms. **A pooled session counts for each of its donors, flagged** (OI-6): the owner chose option (b) over the recommended (a), which would have left them out of per-donor figures and shown them apart; a donor's figures include the session and say it was pooled, and a session's totals are never split. **The CL change is built** (migration `020_cl_measure_precision`): the column is NUMERIC(5,2); the ten sizes the database had rounded are restored from the value the importer kept in `case_metadata`, only where the stored value is still that value rounded, each with an audit row; the view `vw_et_features` is dropped and recreated around the change. The API refuses a third decimal rather than let the database round it, and sends a size without the zeros the column adds (18, not 18.00); both CL boxes take 0.01 mm steps; the models declare every NUMERIC column's precision. Two changes from the proposal: the backfill reads `case_metadata`, because the import report is not in the database, and writes its audit rows itself, because a migration has no signed-in session | SCHEMA_PROPOSAL; SRS FR3.9, DR-1, OI-6; PLAN §3; `CLAUDE.md` | All four done: CL to 0.01 mm (migration 020), pooled OPU sessions (021), undated losses and calvings (022), clients and their farms (023) |

## 7. User interface and design

| ID | Date | Decision | Written in | In code |
|---|---|---|---|---|
| DEC-70 | 2026-10-15 | **Blue-grey palette** ("Sebum to Antibiotics") for the whole website, replacing Minimal Green. Teal and lime removed from the chart colours. | `CLAUDE.md` (design system) | Done. To be replaced by DEC-73 when Phase 3 is approved |
| DEC-71 | 2026-10-15 | **The companion character is removed** from app and sign-in pages. The landing page keeps its own scroll character. | `CLAUDE.md` | Done |
| DEC-72 | 2026-10-25 | **Frontend restructure:** keep the blue-grey palette (not the specification's green), use the specification's top-level routes with redirects from the old `/app/*` paths, one commit per phase. | — | Done |
| DEC-73 | 2026-11-01 | **Phase 3 theme: brown, bronze and gold** (espresso sidebar, bronze actions, champagne gold on dark surfaces only, warm ivory workspace, serif headings). It will replace the blue-grey rules rather than mix with them. A page-by-page specification is still to come. | [archive/audit-2026-10-31/phase3/00_THEME_SPEC.md](archive/audit-2026-10-31/phase3/00_THEME_SPEC.md) | Not yet: waiting for Phase 3 approval |
| DEC-79 | 2026-11-05 | *Superseded by DEC-83.* Frontend work was to follow the owner's two reference images (a landing page and breed cards). | — | — |
| DEC-83 | 2026-11-09 | **The owner's frontend references are withdrawn**, and the frontend is designed per role (DEC-82). The look is settled after a prototype of each role's home in the real application, with the owner's approval. The reference images stay on disk, unused. | [FRONTEND_SPEC.md](FRONTEND_SPEC.md); PLAN 4.1, 4.4; `CLAUDE.md` | Not yet |
| DEC-95 | 2026-11-14 | **No new look is chosen, and the design work is set aside.** On 14 November the owner asked for frontend proposals with a full colour scheme: minimal but good-looking, warm, light and dark with a switch, brown allowed, no blue or green. Four rounds were shown, the last "Walnut & Clay" (walnut, terracotta, plum); the owner turned each down and asked to go back to the plan. The frontend stays on hold (DEC-82, DEC-83) and the look stays open (§9) | §9 | n/a |

## 8. Adopted in the documents, awaiting explicit confirmation

These were written into idea.md or the SRS during review. Nobody objected, but no explicit decision was given.
Confirm or change each one; a confirmed item moves to the tables above.

| Item | Where |
|---|---|
| Approving a sign-up grants only the viewer role. A staff role is a separate, audited change by an administrator | SRS FR1.18, FR1.19 |
| Viewers have a "Request a consultation" button | idea §6, §8.4; SRS FR1.25 |
| Groups with fewer than 20 transfers with a result are hidden from outsiders | idea §6; SRS FR7.32 |
| Passwords need at least 10 characters everywhere (built in PLAN 1.1, on every path that sets one) | SRS FR1.9 |
| A "Challenges and risks" section in the idea (amendment A-09, left pending) | idea §12 |
| Viability scoring and biomarker re-scoring on the roadmap (A-14) | idea §13; SRS Appendix D.1 |
| New glossary terms (A-15) | idea §15; SRS §1.3 |
| Module names: Module 2 "Core case, animal and client data"; Module 4 "Veterinary workflow: embryo transfer and insemination" | SRS §2.2 |
| Default values marked *proposed* (for example the 60-day insemination block and the 2-year storage period) | SRS Appendix F |

## 9. Waiting for a decision

Each item is described in full in [SRS Appendix G](SRS.md#appendix-g-open-issues), with the value assumed until it is decided.

| Who decides | Items |
|---|---|
| **Inshal Zafar** | Literature assistant for viewers (OI-1) · whether the researcher role can go to outsiders (OI-3) · likelihood-band thresholds (OI-7) · when training moves to the database (OI-8) · who grades embryos (OI-10) · who imports data (OI-11) · exact content of the viewer page (OI-12) · export formats (OI-16) · capacity and backup targets (OI-17) · whether and when the lab photographs embryos (OI-20) |
| **With the vet team** | Losses between checks (OI-5) · "Abort 152 days" (OI-9) · storage and insemination-block periods (OI-14) · routine P4 collection (OI-15) · six possibly duplicated clients (OI-18) · whether the 18 inseminations that name no sire or technician took place (OI-4) · what a grader must answer and reach before it is installed, and whether grades 1 and 2 both count as usable (OI-19) · how long a recipient recorded pregnant with no outcome stays unavailable: 300 days for now (OI-21, DEC-87) |
| **Inshal Zafar (plan)** | Go-ahead for each next PLAN step (now step 3.2: the schema proposal's four changes are built, migrations 020 to 023; the rest of its list, from client orders to concurrency versions, needs a go-ahead per migration; Phases 0, 1 and 2 are done) · a licence for the code and documents, with Eman · arranging the vet team's session on [review/VET_QUESTIONS.md](review/VET_QUESTIONS.md) · supplying the [22 insemination results](review/insemination_results_needed.csv) (OI-4) · the details on the grader that the owner will give (DEC-78) · whether the documentation is declared final, and its commit (DEC-56) · whether the audit evidence, the 60% report, the reference images and the licensed photos go into git (DEC-75) · embryo status words: keep the code's or the SRS's (PLAN 3.2) |
| **Inshal Zafar, before PLAN 4.1** | The roles and menus in [FRONTEND_SPEC.md](FRONTEND_SPEC.md) §2 and §3, and its open questions (§6) · the look: today's blue-grey, DEC-73's brown and gold, or something new (four proposals turned down on 14 November, DEC-95) · whether any of the licensed photos in `frontend/public/images/` are used · photos of the programme's own animals |
| **Approvals pending** | Each later migration of PLAN step 3.2 (client orders, inseminations, embryo storage and the rest of its list). The schema proposal's four changes were approved on 14 November (DEC-94) |

## 10. Superseded decisions

| Decision | Date | Replaced by |
|---|---|---|
| Only administrators of the main organization may create organizations | 2026-11-01 | DEC-01: no other organization may exist |
| Research views stay open to viewers | 2026-11-01 | DEC-21: viewers see outcome totals only |
| Self-registration is optional and creates an inactive lowest-privilege account (SRS 1.0) | 2026-10-22 | DEC-20, DEC-23 |
| Modules 12 and 13 for client orders and insemination (SRS 2.0) | 2026-11-01 | DEC-11 |
| Amendments A-05, A-07 and A-11 left pending | 2026-10-22 | DEC-09, DEC-08, DEC-10 |
| DEC-64: development database outside the repository | 2026-10-30 | DEC-65: database inside this folder |
| DEC-79: the frontend follows the owner's reference images | 2026-11-05 | DEC-83: the frontend is designed per role; the references are withdrawn |
