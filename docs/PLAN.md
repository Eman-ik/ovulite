# Ovulite: implementation plan

| | |
|---|---|
| **Status** | Current. The order in which Ovulite is cleaned up, repaired and completed. |
| **Version** | 1.18, 12 November 2026 |
| **Based on** | [STATUS.md](STATUS.md) 1.18 (code reading, the QA session of 1 November 2026 and later live checks), [SRS.md](SRS.md) 2.8, [DECISIONS.md](DECISIONS.md) |
| **Approved** | Sequence approved by the owner on 1 November 2026 (DEC-57). Each step still needs the owner's go-ahead before it starts. |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation). The progress log (§3) is updated at the end of every step. |

---

## Contents

1. [How this plan works](#1-how-this-plan-works)
2. [Phases at a glance](#2-phases-at-a-glance)
3. [Progress log](#3-progress-log)
4. [Phase 0 — Clean slate](#4-phase-0--clean-slate)
5. [Phase 1 — Consolidate the other branch](#5-phase-1--consolidate-the-other-branch)
6. [Phase 2 — Safety and correctness](#6-phase-2--safety-and-correctness)
7. [Phase 3 — Architecture and schema](#7-phase-3--architecture-and-schema)
8. [Phase 4 — Frontend revamp](#8-phase-4--frontend-revamp)
9. [Phase 5 — New capabilities](#9-phase-5--new-capabilities)
10. [Phase 6 — AI and models](#10-phase-6--ai-and-models)
11. [Phase 7 — Verify, pilot, deliver](#11-phase-7--verify-pilot-deliver)
12. [Documentation milestones](#12-documentation-milestones)
13. [Decisions needed along the way](#13-decisions-needed-along-the-way)
14. [Risks](#14-risks)

---

## 1. How this plan works

| Rule | Detail |
|---|---|
| **One step at a time** | Steps run in the order below. Before a step starts, its description is given to the owner; work begins only after the owner approves it. |
| **Clean-up first** | Phase 0 removes stale files, stale setup and misleading screens before anything is built (owner, 1 November 2026). |
| **Nothing committed without permission** | Work stays uncommitted until the owner says otherwise (DEC-56). |
| **This repository only** | No other repository or folder is used as a source or as code to port (DEC-55). |
| **Every step is verified** | The backend and ML test suites, the frontend type check, lint and build, and the QA harness (API sweep and browser walkthrough of every screen as every role) are run at the end of each step that changes code. |
| **Documents stay in step** | At the end of each step, STATUS.md is updated for the requirements it touched, this plan's progress log gets a row, and every other affected document follows the change rule. |
| **Real data is protected** | Code that writes is tested against a copy of the development database (`ovulite_qa` in `.devdb/`), never against `ovulite_dev`. Nothing retrains, merges records or resolves a review flag on its own. |

## 2. Phases at a glance

| Phase | Goal | Main requirements | Approval |
|---|---|---|---|
| **0 Clean slate** | No stale files, branches or setup; no misleading screen or dead code; a repeatable QA harness | REL-11, FR7.33, USE-13, DEC-07, FR6.13, MAINT-5, MAINT-7 | Each step |
| **1 Consolidate** | No work exists only on `integration/inshal` | FR1.6–1.10, FR5.14–5.15, FR3.5, FR2.5 | The port list |
| **2 Safety and correctness** | No private data reaches outsiders; no impossible record is accepted; no figure overstates | SEC-17, FR4.2–4.28, FR7.22, FR7.28, FR5.5–5.22, SEC-14 | Each step |
| **3 Architecture and schema** | The schema can hold all of the programme's data | §5.1, Appendix B, FR2.51–59, FR3.16–23, FR4.30–36 | ARCHITECTURE.md and every migration |
| **4 Frontend revamp** | A structure that follows the programme's work, in the approved theme | §6.1, FR7.11, USE-1, PORT-3, ACC-3 | The structure and design specification |
| **5 New capabilities** | The features the SRS adds | Modules 1–10 (new requirements) | Each feature |
| **6 AI and models** | Honest, monitored models | Modules 5, 6, 11 | Each step (no retraining without approval) |
| **7 Verify, pilot, deliver** | Proven against the SRS and used by the programme | §8, idea §7 | Each step |

## 3. Progress log

**Where things stand (12 November 2026).** Phases 0 and 1 and steps 2.1 to 2.4 are done, committed and pushed
(the repository is private), and CI passes on GitHub. The change of token library from `python-jose` to PyJWT, set apart
as its own step (DEC-85), was made on 12 November with the owner's go-ahead (DEC-89). **On hold by the owner:**
the frontend (Phase 4, DEC-83) and the embryo grader (step 6.3, DEC-78). **With the owner:** arranging the vet team's
session and supplying the insemination results (`review/`), and the vet team's answer on the 300-day hold (OI-21).
**Next:** step 2.5, accounts.

| Date | Step | Result | STATUS / documents |
|---|---|---|---|
| 2026-11-12 | Checking setup (not a PLAN step) | The owner asked for a way to check the work in person. `scripts/start-qa-app.ps1` starts the database, makes a fresh QA copy, opens the backend and frontend in their own windows and creates a login per role; run from cold, it first misread a successful database start (PowerShell gave no exit code), fixed by asking `pg_ctl status`. `docs/CHECKING.md` says what to try for each finished step and what to see. `frontend/e2e/journeys.mjs` runs six user journeys in a real browser: 36 of 36 steps, twice in a row, after its first run caught 5 faults in the script itself, none in the app | CHECKING.md 1.0; RUNNING.md 1.5; STATUS 1.18 (§7); TEST_PLAN 1.10; `frontend/e2e/README.md`; `CLAUDE.md`; README change log |
| 2026-11-12 | Token library (DEC-85's own step) | Done, with the owner's go-ahead (DEC-89). Tokens are signed and checked with PyJWT instead of python-jose, which has unfixed CVEs, among them algorithm confusion in its verification. Same HS256 tokens and claims, so sessions open at the change stay valid. A token must now carry its expiry and subject, and only this server's algorithm is accepted; the ALGORITHM setting, which was passed through as given, accepts only HS256, HS384 or HS512, and anything else stops the server at start. New regression tests send what an attacker would try: an unsigned token ("alg": "none"), another key, another algorithm, an expired token and one without expiry; each is refused, and each rule was seen to fail its test when switched off. Two tests that read token claims through python-jose now use PyJWT. Results: backend 710 passed, 88 skipped, 0 failed; live API 62 passed, 2 known gaps | STATUS 1.17 (SEC-4, MAINT-3, §7); DECISIONS 1.16 (DEC-89, §9); ARCHITECTURE 1.5 (§3); DEPLOYMENT 1.4 (§3); TEST_PLAN 1.9; `CLAUDE.md`; README change log |
| 2026-11-12 | 2.4 Prediction honesty | Done. **Interval (FR5.8):** the estimate no longer comes with the fixed-noise band (the estimate plus or minus about 0.09 for every case); no valid interval exists for one case with this model, so the result says its uncertainty cannot be quantified. A valid one needs a model change, which waits for approval (Phase 6). **Explanation (FR5.9):** factors are summed per input the case has and shown with this case's value ("Fresh or frozen: Fresh"); inputs not entered are left out; the method is named and called approximate. It had named `fresh_or_frozen__Frozen`, the right CL side, a technician and the client "DZF" for a case with none of them. **Missing inputs (FR5.22):** more than 2 of the 5 key inputs missing is refused (422) with the missing ones named; the result lists every input not entered. **From the transfer (FR5.5, FR5.6):** `GET /predict/transfer-inputs/{id}` reads the inputs from the transfer, its embryo, donor, sire and batch; the transfer's page and edit form offer "Estimate pregnancy chance", which opens the screen filled in and stores the estimate against that transfer. **No model (FR5.26):** the screen gives the server's reason and disables the button; the performance endpoint no longer returns the loader's exception text (SEC-18). **The screen:** it invented values (client "DZF", "Fresh", a case number, the signed-in user as technician, the recipient's breed as the donor's); showed an "Input completeness" that started at 40% with nothing entered; gave an "AI-Assisted Recommendation" chosen by the probability beside a model not distinguishable from chance; and showed "status code 422" instead of the server's reason. All removed or fixed. **Found in the browser check and fixed:** a CL side not entered was flagged "Unseen cl_side category: None"; similar cases read "Transfer 1.0"; the page's observed rate showed 100% without its sample. Results: backend 702 passed, 88 skipped, 0 failed; live API 62 passed, 2 known gaps of later steps (FR5.8, FR5.9 and FR5.22 closed, one check added); browser checks of the estimate from a transfer (14 of 14) and of the screen without a model (4 of 4); type check, lint and build clean. The new tests fail on the code before this step, but for one that the tenancy guard already met | STATUS 1.16 (§1, FR5.4 to FR5.9, FR5.22, FR5.26, SEC-18, §7); DECISIONS 1.15 (§9); TEST_PLAN 1.8; `CLAUDE.md`; README change log |
| 2026-11-12 | After 2.3: the analytics funnel and embryo utilization (§13) | Done, as the owner decided. The analytics screen's funnel now holds only stages that are part of the one before (transferred 931, result recorded 919, pregnant 263 on the development data); the CL measure (885 of 931) and the linked embryo are shown as recorded with the transfers. Embryo utilization follows SRS BR7.1, embryos transferred over embryos available, from the embryo records (931 of 931). The owner also confirmed the ET-number rule (DEC-88). Two regression tests, both failing on the code before; analytics tests 31 passed; live API 58 passed, 5 known gaps; a browser check of the analytics screen | STATUS 1.15 (§1, FR7.1, FR7.3, FR2.3); DECISIONS 1.14 (DEC-88, §8, §9); TEST_PLAN 1.7; `CLAUDE.md`; README change log |
| 2026-11-12 | 2.3 Analytics | Done. **Trends (FR7.22, FR7.21):** `/analytics/trends` and `/analytics/donors/trends` no longer fail (400) for a month with transfers and no result: such a month has no rate (null, shown "— no data"), and every month counts its transfers, those with a result, the pregnant ones and those awaiting a result, which are left out of the rate. A period is **incomplete** while a transfer of it from the last 60 days has no result (the first-check window, SRS Appendix F), or for lab rates while a batch from the last 7 days is not counted yet (the dashboard's in-culture estimate). Incomplete periods are drawn as hollow points, keyed under each chart and left out of the computed takeaways, on the analytics screen, the dashboard trend and the gallery's monthly chart. **Awaiting shown apart:** the gallery's two stacked charts split "no result yet" from "not pregnant"; they used to add them together. **Lab rates:** a batch whose next count is not recorded yet no longer counts as zero, in the trend, the KPIs, their sparklines and the blastocyst alert; 17 imported batches have oocytes used and no mature count, and each lowered April's maturation rate. **Found in the browser check and fixed (FR7.7, FR7.8):** with one transfer with a result the pregnancy card read 100% and "What Changed" said the rate "improved by 69.2 percentage points"; the card now shows its sample and "low evidence" under 20 results, the previous period is compared only when both have 20 results, and a change is called an improvement or a decline only when a two-proportion test at 5% says it is clear. The pregnancy-drop alert needed 10 results a period and fired on a 10-point drop; it now needs 20 and a clear drop. **Found, not fixed:** the analytics screen's funnel puts "CL Verified" (885) before "Transferred" (931), so it shows 105.2% "of previous stage" on the development data (FR7.3, §13). Results: backend 690 passed, 87 skipped, 0 failed; live API 58 passed, 5 known gaps of later steps (FR7.22 closed); walkthrough 290 visits, 0 unexpected failures, no known gap left; a browser check of the trend screens, 17 of 17 three times running; type check, lint and build clean. The new tests fail on the code before this step | STATUS 1.14 (§1, FR7.3, FR7.7, FR7.8, FR7.21, FR7.22, §7); DECISIONS 1.13 (DEC-87, §9); SRS 2.8 (Appendix F); TEST_PLAN 1.6; `CLAUDE.md`; README change log |
| 2026-11-12 | 2.2 Transfer rules | Done. **Recipients (FR4.15, DEC-87):** a new transfer, a transfer moved to another recipient and a protocol enrolment are refused (409) for a recipient awaiting a check or recorded pregnant within 300 days of that transfer; the refusal names the transfer and its date. Past 300 days with no calving or loss, the transfer is accepted with a notice asking for the outcome; the vet team is asked whether 300 days is right (OI-21). On the development database this refuses 111 recipients as pregnant and 10 awaiting a check, and gives 95 a notice. **Embryos (FR4.6):** saving a transfer marks its embryo Transferred; moving or deleting the transfer frees it (frozen back to Frozen). **Dates (FR4.28, FR4.9, FR4.13):** transfer, check and calving dates in the future or before 2000 are refused; a check, a loss or a calving cannot precede its transfer; a calving, new or edited, outside 150 to 330 days of gestation is refused with a pointer to recording a loss, where it gave 500 and broke the outcome page (audit F-01); stored calvings are read back as recorded. **ET number (FR2.3):** required on a new transfer and cannot be removed by an edit, as PLAN §13 recommended; the owner said "continue" without answering it separately, so DECISIONS §8 lists it for confirmation. **Dashboard (FR7.28, DEC-87):** the default window ends at the latest transfer on or before today. **The veterinarian's form (FR4.3):** it chooses an embryo the lab recorded as Transferable and never writes `/embryos`; its recipient, donor, sire, technician and protocol lists read every page, where they stopped at 100 (629 recipients). **Found and fixed on the way:** a check dated before its transfer was saved and copied onto the transfer's first check; editing a calving checked nothing; two saves at the same moment could take one embryo or one recipient if the organization lock were removed (live check: six simultaneous saves, one accepted; without the lock four to six). **Tests that passed for the wrong reason:** `test_validation_api.py` and others sent bodies refused for a missing recipient or ET number whatever the rule under test did; each now starts from an accepted transfer and checks the field named in the refusal. Results: backend 677 passed, 87 skipped, 0 failed; live API 57 passed, 6 known gaps of later steps (the 7 of step 2.2 closed); walkthrough 290 visits, 0 unexpected failures; a browser check of the form as `qa_vet`, 18 of 18; type check, lint and build clean. Each rule was switched off in turn, and a test failed every time | STATUS 1.13 (§1, FR2.3, FR2.16, FR4.2, FR4.3, FR4.6, FR4.9, FR4.13, FR4.15, FR4.28, FR7.28, §7); DECISIONS 1.12 (DEC-87, §8, §9); SRS 2.7 (FR4.15, FR7.28, Appendix F, OI-21); TEST_PLAN 1.5; ARCHITECTURE 1.4 (P5, §11); review/VET_QUESTIONS.md; `CLAUDE.md`; README change log |
| 2026-11-12 | 1.1 The SDS test plan | Done, which finishes step 1.1 and Phase 1. `8a28345`'s plan, sections 5.1 to 5.4, is `backend/tests/acceptance/test_sds_test_plan.py`: each test is named for its plan row and names the SRS requirement it checks. Adapted to five roles, sign-up approval and one organization. Not brought: U2-2 (a required CL measure, which the SRS does not ask for), the two rows that only repeated F6-2 and F6-3, and the upstream fix for a login after revocation with its tests (tokens here end through a session id and the password's fingerprint, so that defect cannot occur; resets and changes are tested in `test_account_security.py`). Result: 58 pass, 3 grading rows skip without a grading model (DEC-78), and no row is a known gap, because step 1.1's rules already cover them. One row first marked a gap (F4-2) passed: the API already refuses a prediction without a CL measure, which is FR5.1, not FR5.22. Requirements named by a test: 66 of 368 (44 before). Backend 656 passed | TEST_PLAN 1.4; STATUS 1.12; README change log |
| 2026-11-11 | 1.1 Account security, 1.2 Migration | Done, with the owner's approval (DEC-86). Migration `019_account_security` adds three columns to `users`; tested up, down and up again on a QA copy, then applied to the development database after a backup (`.devdb/backups/`, not in git). Five failed sign-ins lock an account for 15 minutes (`OVULITE_LOCKOUT_MINUTES`), checked before the password so a lock reveals nothing; an administrator unlocks it from Settings › Users. After an administrator's reset the account can only set a new password, and every screen leads to `/change-password`. Every role, viewers included, can change their own password; other sessions end. Adapted from `5f175c8`, `307d1ee`, `1ed34e5` and the screen of `47966c9`: not brought are their approval and session columns, the reset link (no email service) and the PyJWT change (its own step). Results: backend 598 passed; live API 48 passed, 13 known gaps (FR1.6 closed); walkthrough 290 visits, 0 failures; a browser check of the forced change, from sign-in to the home page, passed all 7 steps. A test proves the lock holds even for the right password, and fails when the check is removed | STATUS 1.11; DECISIONS 1.11 (DEC-86); TEST_PLAN 1.3; ARCHITECTURE 1.3; DEPLOYMENT 1.3; SECURITY_REVIEW; `CLAUDE.md`; README change log |
| 2026-11-11 | 1.1 Port list, first part | Done. Brought, adapted: the risk-band docstring (`7b83524`, checked against the saved model's thresholds); the IVM stage in the case timeline (`53a68ae`); the Intelligence panel's checks (`43335bc`): model files compared with their manifest's SHA-256, the true count of transfers banded High, a message when the summary fails; the data rules (`19ac319`, `4093507`): a new transfer needs a recipient, an embryo already Transferred or already in a transfer is refused, an IVF batch needs an IVM batch of its own OPU session, and the IVF form has the IVM selector; the embryo's lab links checked (`32b1c5f`, its API part). **Adapted:** no required CL measure (the SRS does not ask for it); only a change of embryo is checked on edit, so existing transfers stay editable (a test proves it, and fails when the commit's version is put back); the API's wording for another organization's record; the panel's "High-risk" label in red was wrong (the band is a high predicted chance of pregnancy) and is relabelled, with the model's recorded "not better than chance" warning. **Not brought:** `32b1c5f`'s transfer-form part, which made the veterinarian's form record lab lineage (DEC-82; the form should choose an existing embryo, PLAN 2.2). Results: backend 578 passed; live API 46 passed, 15 known gaps (FR4.2 and FR4.7 closed); walkthrough 290 visits, 0 failures. CI's first run on GitHub (10 November) failed on three faults this machine could not show; all fixed here | STATUS 1.10; DECISIONS 1.10; TEST_PLAN 1.2; README change log |
| 2026-11-10 | 2.1 Outsiders, first | Done, **not committed** (waits for the owner, DEC-56). The API: staff, lab and analyst routers guarded by role group in `app/main.py`; a viewer reaches only their own account; veterinarians are refused OPU, IVF, the lab board, quality control and running the grader, and still read embryos to choose one and see its grade; research views for administrators and researchers; the dashboard's data decided per role on the server (`DASHBOARD_SCOPE`), with comparisons, the programme charts and the model's AUC for administrators and researchers; the database, model, readiness and metrics health checks for administrators; approval grants only the viewer role (422 otherwise). `tests/regression/test_role_access.py` lists all 183 operations with their roles and checks the owner's rules against it; breaking two rules on purpose made it fail, and it passed again once they were restored. The screens: viewers land on `/welcome`, which reads nothing; lab screens need `canViewLab`; no screen asks for what its role is refused. Results: backend 561 passed, 82 skipped; ML 5; type check, lint and build clean; live API 44 passed, 17 known gaps (17 closed); walkthrough 290 visits, 0 failures, run twice. Found and recorded, not fixed: a veterinarian cannot save a transfer whose embryo has a stage or grade (FR4.3, with 2.2); `/health/ml` checks a model file no build writes (REL-12). pytest needs `-p no:langsmith_plugin` while Smart App Control blocks `xxhash` | STATUS 1.9; DECISIONS 1.9; TEST_PLAN 1.1; ARCHITECTURE 1.1; DATA_PROTECTION 1.1; DEPLOYMENT 1.1; README change log |
| 2026-11-09 | Documentation (not a PLAN step) | The owner asked for every missing document. Written: ARCHITECTURE.md (from the 60% report's design chapter, widened to everything decided since; frontend excluded), FRONTEND_SPEC.md part 1 (the roles as the owner described them), TEST_PLAN.md, DEPLOYMENT.md, DATA_PROTECTION.md, a pregnancy model card, and a root README and CONTRIBUTING guide. The owner's role decisions applied: veterinarians do not see lab work; the administrator can view the application as any role (FR1.26); public visits are counted, with names only by consent (FR7.34). The frontend references are withdrawn (DEC-83). No application code changed | STATUS 1.8 (§1, FR1.4, FR1.26, FR7.34); SRS 2.6; DECISIONS 1.7 (DEC-79, DEC-82 to DEC-84, §9, §10); idea 2.5 (§6); README; `CLAUDE.md` |
| 2026-11-05 | 0.6 Continuous integration and baseline | Done, but **not yet run on GitHub**: this branch is not pushed, because the shared repository is public and the push needs a decision first (§13). The old workflow could never have worked: it ran on `main` and `develop`, which do not exist; `black` would have failed on 130 files and held back every other job (DEC-81); its end-to-end job needed Playwright, which the project does not have. `.github/workflows/test.yml` is rewritten with three jobs: backend and ML tests with a Python error check; frontend type check, lint and build; live API checks on a throwaway PostgreSQL. `make_qa_db.py` takes its cluster from the environment, keeping `.devdb` as the default. Every command was run on a clean copy of the tracked files, which caught one real difference: with no model in git, `/predict/model-info` answers its controlled 503, which the check now accepts as it already did for `/health/ml`. Clean copy: frontend all pass; backend 501 passed, 98 skipped; ML 5 passed; live API 19 passed, 4 skipped, 31 known gaps. On `.devdb`: live API 20 passed, 34 known gaps. Linux, Python 3.11, PostgreSQL 15 and the install steps stay unproven; Python syntax was checked on 3.10 and 3.12. The screen walkthrough was not rerun: no application code changed since step 0.4 | STATUS 1.7 (§1, MAINT-5, MAINT-7, §7, §8); DECISIONS 1.6 (DEC-57, DEC-81, §9); RUNNING 1.3 (§5); `CLAUDE.md`; `backend/tests/e2e/README.md`; README |
| 2026-11-05 | 0.5 Data hygiene, the rest | Done. The dataset build reads the May 2026 insemination group correctly (6 rows recover technician, check date, follicle side and size, sire and result) and links the 2 client-view rows to the inseminations they repeat, keeping what they add. `ai_records.csv` goes from 59 rows to 57 records; of the 41 inseminations, 14 are pregnant, 5 not pregnant and 22 have no result. A cell-by-cell comparison shows only the 8 expected records changed and the other 19 CSVs identical. Two new validation checks catch these faults and were shown to fail on the old data; all 80 pass. A separate database rebuilt from the corrected files matched `ovulite_dev` in the row counts of all 37 tables and in every PC1 and PC2 result, and a second import inserted nothing, so `ovulite_dev` was left as it is. Lists written for people to answer: 308 questions for the vet team and the 22 inseminations with no result. Backend 524 passed, 75 skipped (the same 599 tests; 3 grading tests run now that the images are unpacked); ML 5 passed. The frontend and live checks were not rerun: no application code or database changed. The vet session is for the owner to arrange | STATUS 1.6 (§1, FR4.36, §5, §7, §8); DECISIONS 1.5 (DEC-57, §9); SRS 2.5 (OI-4); idea 2.4 (§2, §11); `CLAUDE.md`; `OVULITE_DATASETS/` documents and scripts; `review/`; README |
| 2026-11-05 | 0.5 Data hygiene, first part: the word "Open" | The datasets' status columns now say "No result" instead of "Open" (DEC-80). The unchanged build first reproduced every file exactly, so any later difference comes from this change. A cell-by-cell comparison with the committed files found 546 cells changed, in 5 columns of 4 files, and nothing else. All validation checks pass; PC1 stays 263 ÷ 919 = 28.6%; the offline dry run gives the same table counts, flags and held-back records; 57 dataset and acceptance tests pass. The full suite was not rerun, because no application code changed | STATUS 1.5 (§5); DECISIONS 1.4 (DEC-80, §9); SRS 2.4 (DR-33, Appendix C, OI-4); idea 2.3 (§15); `CLAUDE.md`; `OVULITE_DATASETS/` documents and scripts; README |
| 2026-11-05 | Documentation update (not a PLAN step) | The owner paused the frontend and the grader and asked for the documentation to be finished first. Recorded the grader evaluation, the owner's target and the frontend direction. Corrected what the check found out of date: the dataset card (removed features, wrong links, and a claim about the herd's breeds that the workbook does not support), the security review's states, old database paths in the proposals, the tests README, the pull request template, and this plan's overstatement that the embryo description needs lab photos. No application code changed | STATUS 1.4; DECISIONS 1.3 (DEC-78, DEC-79, §9); SRS 2.3 (OI-19, OI-20); idea 2.2 (§11); RUNNING 1.2 (§9); dataset card; SCHEMA_PROPOSAL; SECURITY_REVIEW; FRONTEND_RESTRUCTURE; `CLAUDE.md`; `frontend/README.md`; `backend/tests/README.md`; `frontend/public/images/CREDITS.md`; pull request template; README |
| 2026-11-05 | 0.4 Misleading screens and dead code | Done, and wider than the step listed: reading the whole landing page found false record counts and success rates, testimonials from invented people, wrong model names, a retraining claim and about 14 dead footer links, all removed. It keeps its design and now offers "Request access" and "Sign in". The agent API, its package and its Docker requirements file deleted (the Docker image was not rebuilt here: Docker does not start in this environment). The floating "Ovulite Assistant" on the prediction page removed: it looked like an AI chat but assembled canned text in the browser. A first pass missed it, because its position was set in the page's own stylesheet, so the walkthrough now fails on any floating button. Similar-image search deleted; "similar cases" on a case page and in a prediction are a different feature and stay. The grading screen's fields that saved nothing removed, and its "not trained" message moved into view. The walkthrough now fails on any percentage on the landing page. Backend 521 passed, 78 skipped; ML 5 passed; live API 20 passed, 34 known gaps; walkthrough 290 visits, 0 unexpected failures, 2 known gaps; type check, lint and build clean. Committed with the owner's permission, not pushed | STATUS 1.3 (§1, FR1.10, FR6.13, FR7.33, FR11.1, FR11.13, SEC-10, SEC-18, USE-13, MAINT-5, §6, §7, §8); DECISIONS (DEC-07, DEC-57, DEC-76, §9); `CLAUDE.md`; `frontend/e2e/README.md`; README |
| 2026-11-05 | 0.3 Configuration that misleads | Done: the backend, Alembic and scripts refuse to run without `DATABASE_URL`, and an unreachable database stops start-up (checked on real `uvicorn` starts); the SQLite file and its fallback removed; the test suite, which had been writing to that file on every run, uses a throwaway file; `scripts/seed_dev_accounts.py` replaces two seed scripts that never reached the configured database (run on PostgreSQL, all six logins signed in); demonstration Google login off unless enabled, its button removed; the real Google button repaired (it blanked the sign-up page); exception text removed from model, quality-control, database-health and Google-token errors. The new tests fail on the previous commit (21 of 23; the other 2 guard behaviour that already held). Backend 524 passed, 78 skipped; ML 5 passed; live API 17 passed, 34 known gaps; walkthrough 290 visits, 0 unexpected failures, 5 known gaps; type check, lint and build clean. SEC-18 stays Partly: the remainder is in PLAN 0.4 and 2.6 | STATUS 1.2 (§1, FR1.23, FR6.19, REL-11, SEC-18, MAINT-5, §6, §7, §8); DECISIONS 1.1 (DEC-57, DEC-74, §9); PLAN 1.1 (0.3, 2.6, 5.1); RUNNING 1.1; `CLAUDE.md`; README |
| 2026-11-02 | 0.2 Development setup and repository leftovers | Done: live checks in the repository, split between `backend/tests/e2e/` (API, every role; known gaps as strict xfail) and `frontend/e2e/walkthrough.mjs` (every screen, every role), on a QA copy made by `make_qa_db.py`; `scripts/smoke_test.py` deleted; `RUNNING.md` written; Docker database bound to 127.0.0.1, dead mount and `version` key removed, `.env.example` added; the `qa-inshal` worktree and the two old database folders removed. Backend 491 passed, 77 skipped; ML 5 passed; live API 15 passed, 35 known gaps; walkthrough 290 visits, 0 unexpected failures, 6 known gaps; type check, lint and build clean | STATUS 1.1 §7, §8, MAINT-5, SEC-19; DECISIONS DEC-58, DEC-65, §9; RUNNING.md (new); `CLAUDE.md`; README change log |
| 2026-11-01 | 0.1 Stale branches, database and files | Done: four merged local branches deleted; development database rebuilt inside the folder (`.devdb/`, all 20 table counts match the import report); obsolete files deleted; two tests adjusted. Backend 491 passed, 27 skipped, 0 failed; ML 5 passed; frontend type check, lint and build clean | STATUS 1.1 §8; DECISIONS DEC-31, DEC-60, DEC-65; README change log |
| 2026-11-01 | QA session (input to this plan) | Backend and frontend run on a copy of the development database; 5 roles; every read endpoint and every screen | STATUS 1.1 (56 rows observed live) |

---

## 4. Phase 0 — Clean slate

**Goal:** a repository and setup with nothing stale, nothing misleading on screen, and a repeatable way to check
the whole application. **Done when:** every item below is done or explicitly left with the owner; tests, build and
the QA harness pass; STATUS is refreshed.

| Step | What | Details | SRS / decision |
|---|---|---|---|
| **0.1** | Stale branches, database and files | ✅ Done 1 November 2026 (§3) | DEC-60, DEC-65, DEC-31 |
| **0.2** | Development setup and repository leftovers | ✅ Done 2 November 2026 (§3): live checks split between `backend/tests/e2e/` and `frontend/e2e/` (DEC-58), replacing `scripts/smoke_test.py`; `RUNNING.md`; Docker database bound to 127.0.0.1, with a root `.env.example`; the stale worktree and the two old database folders removed (owner's request) | MAINT-5, SEC-19, DEC-55, DEC-58 |
| **0.3** | Configuration that misleads | ✅ Done 5 November 2026 (§3): the SQLite fallback removed, so the backend refuses to start without a reachable database; one working script for the development logins; demonstration Google login off unless explicitly enabled, and its button removed from the public sign-up page; no server paths or exception text in model, quality-control, database-health and Google-token errors | REL-11, FR1.23, SEC-18, FR6.19 |
| **0.4** | Misleading screens and dead code | ✅ Done 5 November 2026 (§3): landing page cleared of invented figures, the mock dashboard, fabricated testimonials, false claims and dead links; "Forgot password?" and the Terms line removed; Client Orders, Artificial Insemination and Decision Support hidden until built; general agent API and the floating "Ovulite Assistant" retired; similar-image search removed; the grading screen's form that saved nothing removed | FR7.33, USE-13, DEC-07, FR6.13, FR11.13 |
| **0.5** | Data hygiene | ✅ Done 5 November 2026 (§3): the meaning of "Open" in `OVULITE_DATASETS` aligned (DEC-80); the May 2026 insemination group and the repeated client-view rows fixed in the build; a rebuild in a separate database matched `ovulite_dev`, which was left as it is; [the 22 inseminations with no result](review/insemination_results_needed.csv) and [the vet team's 308 questions](review/VET_QUESTIONS.md) listed (136 transfers carry review flags). The session itself is for the owner to arrange | OI-4, DR-33, FR2.48 |
| **0.6** | Continuous integration and baseline | ✅ Done 5 November 2026 (§3); runs on GitHub since 10 November, after the repository became private (STATUS MAINT-7): CI triggers on the branch actually used and on every pull request; it runs the backend and ML tests, the frontend type check, lint and build, and the QA harness's API sweep; STATUS refreshed | MAINT-7, DEC-81 |

## 5. Phase 1 — Consolidate the other branch

**Goal:** no work exists only on `origin/integration/inshal` (26 commits; a plain merge would conflict in 28 files and
bring in decisions the owner has since reversed). **Done when:** the approved commits are ported, migrations follow
018, and the suite and QA harness pass on a fresh database copy.

| Step | What | Details |
|---|---|---|
| **1.1** | Port list | ✅ Done 12 November 2026 (§3): `7b83524`, `53a68ae`, `43335bc`, `19ac319`, `4093507`, the API part of `32b1c5f`, account security (`5f175c8`, `307d1ee`, `1ed34e5`, the screen of `47966c9`; DEC-86) and the SDS test plan (`8a28345`), each adapted to this branch. The change of token library waits as its own step (DEC-85). Runs after step 2.1 (DEC-85). |
| **1.2** | Migrations and verification | ✅ Done 11 November 2026 (§3): `019_account_security` follows `018`; the suite and the QA harness passed on a fresh copy of the development database |

## 6. Phase 2 — Safety and correctness

**Goal:** fix what QA showed is unsafe or wrong, without adding features. **Done when:** the QA harness shows each
item fixed, and the matching acceptance tests (AT-17 to AT-45) pass.

| Step | What | SRS |
|---|---|---|
| **2.1** | ✅ Done 10 November 2026 (§3). **Outsiders, first (DEC-85):** close every staff endpoint and staff screen to viewers; keep veterinarians out of lab work (DEC-82); embryo grading for the lab only; analytics and research for administrators and researchers on the server (DEC-24); each role's dashboard data decided on the server; literature assistant for staff only; approving a sign-up grants the viewer role only; a test of every endpoint against every role | SEC-17, FR1.4, FR1.17, FR1.18, FR7.11, FR9.1 |
| **2.2** | ✅ Done 12 November 2026 (§3). **Transfer rules:** saving a transfer marks the embryo Transferred; refuse reuse of an embryo and exact duplicates; refuse a recipient who is pregnant or awaiting a check; require the ET number; refuse future dates and dates before 2000; anchor the dashboard window to today; validate calvings and keep the outcome page working with stored data; the transfer form chooses an existing embryo instead of writing the embryo record, which only the lab may change (found in 2.1) | FR4.6, FR4.2, FR4.7, FR4.15, FR2.3, FR4.28, FR7.28, FR4.9, FR4.3 |
| **2.3** | ✅ Done 12 November 2026 (§3). **Analytics:** trends keep working for months with no result yet, and mark incomplete periods | FR7.22, FR7.21 |
| **2.4** | ✅ Done 12 November 2026 (§3). **Prediction honesty:** no fixed-noise interval; explanations name only the features the case has; refuse when key inputs are missing; request the estimate from the transfer and link it; clear message when no model is installed | FR5.8, FR5.9, FR5.22, FR5.5, FR5.6, FR5.26 |
| **2.5** | **Accounts:** throttling sign-in per address and username; inactivity timeout; invitation acceptance; credentials kept out of page scripts; the documented development password out of the five scripts that still hold it; sign-in details logged in the browser only in development. Lockout, the 10-character rule and changing one's own password were done in step 1.1 | FR1.22, FR1.7, FR1.19, SEC-16; security review P4 (throttling), P5, P7, P9 |
| **2.6** | **Integrity:** updates reject unknown fields; exports escape formula-like cells and carry their metadata; **error responses:** no text from an uncaught `ValueError`, a request identifier on fixed messages, and CORS headers on generic 500s so the browser does not report them as unreachable | SEC-14, FR10.11, FR10.7, SEC-18 |

## 7. Phase 3 — Architecture and schema

**Goal:** a schema that holds everything the programme records. **Done when:** a fresh import holds every record
type in the workbook, and nothing is held back except by an owner's decision.

| Step | What | Approval |
|---|---|---|
| **3.1** | ✅ Written 9 November 2026, before Phase 3 (DEC-84): [ARCHITECTURE.md](ARCHITECTURE.md), from the 60% report's design chapter and every decision since. Updated when step 3.2 changes the schema | Owner |
| **3.2** | Migrations: the schema proposal's four changes (pooled OPU sessions, undated losses and calvings, CL to 0.01 mm, clients and farms); client orders and order lines; inseminations; embryo storage locations, moves, thaws and owners; sign-up reason and consultation requests; review-flag, QC-alert and prediction states; lost to follow-up and check method; void instead of delete, with correction reasons; concurrency versions | Owner, each migration |
| **3.3** | Update the canonical record definition (SRS Appendix B) and regenerate the dictionary; extend the importer to orders, inseminations, pooled sessions and undated outcomes; rebuild `.devdb` and reconcile with the workbook | Owner |

## 8. Phase 4 — Frontend revamp

**Goal:** replace the generic farm-management structure with one that follows the programme's work. **Done when:**
every existing feature works in the new structure; the QA walkthrough passes for every role; AA contrast holds;
phone width works.

| Step | What |
|---|---|
| **4.1** | **Structure and design specification** (owner's approval), per role: [FRONTEND_SPEC.md](FRONTEND_SPEC.md). Part 1, the roles, is written (DEC-82); the owner confirms its menus and open questions; then each role's home and one key screen are built in the real application on real data, shown on a laptop and a phone, and approved before the rest. The look is settled last, as theme tokens (DEC-83) |
| **4.2** | **Shell:** a menu and a "Today" home for each role (FRONTEND_SPEC.md §3); the administrator's "view as a role", read-only and audited (FR1.26); theme tokens; redirects from old routes; frontend tests built from the QA walkthrough |
| **4.3** | **Move the screens:** one record in one place (no separate "Edit records" screens); one row of tabs; AI tools inside the workflow (the estimate on the transfer, the grade on the embryo); no marketing banners on working pages. Keep what QA found good: the lab board, the pregnancy worklist, the approval banner, the interval-based colours, the filter chips |
| **4.4** | **Outside site:** a landing page and public results page that offer only what works (FR7.33, DEC-76), designed with the rest of the frontend (DEC-83); sign-up with a reason; shells for the public and viewer results pages |

QA evidence for the revamp (1 November 2026): every role sees the same "Performance Overview" behind an "Explore your
program" banner; analytics and the laboratory show two rows of tabs; OPU and IVF records are edited from two places;
AI tools sit in their own section; the dashboard was still loading after 2.6 s; decorative bubbles overlap content at
phone width.

## 9. Phase 5 — New capabilities

Built into the new frontend, one feature at a time.

| Step | Capability | SRS |
|---|---|---|
| **5.1** | Public and viewer results pages, and consultation requests; public page visits counted, with a name only by consent | FR7.30–FR7.34, FR1.12, FR1.18, FR1.23, FR1.25 |
| **5.2** | Clients, orders and order progress; client reports with their history | FR2.51–FR2.59, FR10.14–FR10.16 |
| **5.3** | Frozen embryo bank | FR3.16–FR3.23 |
| **5.4** | Artificial insemination, including the [22 results the programme supplies](review/insemination_results_needed.csv) | FR4.30–FR4.36, FR7.29 |
| **5.5** | Field workflow: synchrony and CL-side warnings, overrides, cancelled transfers, lost to follow-up, check method, overdue lists, treatment-cycle outcome | FR4.16–FR4.29 |
| **5.6** | Data quality: review-flag resolution, corrections and void, import improvements, the completeness view | FR2.27–FR2.50, FR7.25 |
| **5.7** | Quality control: alert lifecycle, 2-of-3 triangulation, confound check; protocol comparison ladder with IPW and AIPW (built here, DEC-55) | FR8.2–FR8.17, FR7.14 |
| **5.8** | Literature assistant: load the collection; decline case questions; dosage notice; time limit | FR9.10–FR9.17 |
| **5.9** | Reports: PDF, anonymized research export | FR10.2, FR10.13 |

## 10. Phase 6 — AI and models

No step retrains, promotes or replaces a model without the owner's approval (DEC-40, AIG-11).

| Step | What | SRS |
|---|---|---|
| **6.1** | Decide how trained model files reach a deployment; model registry; monitoring live, brought from `integration/inshal` (`8fc632d`, `9f70b77`, `36a9237`, `a4c8907`, with its migration; DEC-85) | PORT-1, FR5.14, FR5.15, FR5.23 |
| **6.2** | Retrain the pregnancy model from the database's records, with the shuffled-label check | DR-24, OI-8 |
| **6.3** | **On hold until the owner gives details (DEC-78).** Train and install the grading model. Evaluated on 5 November 2026, with nothing installed: about 60 to 64% on three grades and 77 to 83% on poor against usable, against the owner's target of 75 to 80% ([dataset card](dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md)). When it resumes: settle OI-19 (the question and the required level); move the evaluation scripts into `ml/grading/`; correct the wrong "ceiling" wording in the code; state both figures on the screen, and that the training embryos are *Bos indicus* (FR6.10); add `scikit-image` to the ML requirements (`597bb3d` on `integration/inshal`, DEC-85) | FR6.3–FR6.19, OI-19 |
| **6.4** | Embryo–recipient matching, only if the pregnancy model clearly beats chance | FR11.4–FR11.13 |
| **6.5** | **Embryo description:** describe one embryo, chosen by its ID, from its saved records and installed model results. Description only, no follow-up questions. A fixed format first; a language model may later reword the same facts. Needs steps 3.2, 6.2 and 6.3. It does not wait for lab photos: an embryo with no image is described as having no AI grade | FR6.20, DEC-77 |

## 11. Phase 7 — Verify, pilot, deliver

| Step | What |
|---|---|
| **7.1** | `TEST_PLAN.md`; acceptance tests AT-1 to AT-56 and integration scenarios IT-1 to IT-12 automated; CI green; STATUS final |
| **7.2** | User guides per role |
| **7.3** | Pilot with the programme's staff, measuring the success measures in idea.md §7 |
| **7.4** | Final project report written from `docs/`; pull request to the shared repository through Eman |

## 12. Documentation milestones

| Document | When | State |
|---|---|---|
| idea.md, SRS.md, DECISIONS.md, STATUS.md, PLAN.md, README.md | 1 November 2026 | Written |
| RUNNING.md | Step 0.2 | Written (2 November 2026) |
| ARCHITECTURE.md | Step 3.1 | Written 9 November 2026, earlier than planned (DEC-84); updated at step 3.2 |
| FRONTEND_SPEC.md | Step 4.1 | Part 1, the roles, written 9 November 2026 (DEC-82, DEC-83); part 2, screens and look, after the per-role prototype |
| TEST_PLAN.md, DEPLOYMENT.md, DATA_PROTECTION.md, pregnancy model card, root README and CONTRIBUTING | — | Written 9 November 2026 (DEC-84) |
| User guides, one per role | Phase 7 | To write. They describe the finished screens, so they follow Phases 4 and 5. TEST_PLAN.md is kept current from now on |
| A licence for the code and documents | — | The owner and Eman decide; the repository has none |
| **Commit of the documentation** | Only with permission (DEC-56). A checkpoint of steps 0.1 to 0.3 included the documents (DEC-75) | Checkpoints of steps 0.1 to 0.3, of step 0.4, of the documentation update with the first part of step 0.5, of the rest of step 0.5 and of step 0.6 made 5 and 6 November 2026, and of the documents written on 9 November; none pushed. Final commit waits until the owner declares the documentation final |

## 13. Decisions needed along the way

| Before | Decision | Recommendation |
|---|---|---|
| Each step | Go-ahead for that step, after reading its description | — |
| Step 0.2 | The `qa-inshal` worktree registration and the old database folders outside this one | Decided 2 November 2026: removed at the owner's request |
| Before any push | Done 10 November 2026: Eman made `Eman-ik/ovulite` private, and the owner allowed pushing this branch | Each push still follows the owner's permission |
| Phase 1 | The port list in step 1.1 | Decided 11 November 2026: as listed, with the adaptations in DEC-86 |
| Step 2.2 | Make the ET number required | Decided 12 November 2026 (DEC-88): yes, as recommended; four QA transfers had been saved without one |
| After step 2.3 | Where to fix the analytics screen's funnel: it put "CL Verified" (885) before "Transferred" (931) and showed 105.2% "of previous stage" (FR7.3) | Decided 12 November 2026: fixed before step 2.4, as recommended; done (§3) |
| Step 2.2 | How long a recipient recorded pregnant stays unavailable; where the dashboard's default period ends | Decided 12 November 2026 (DEC-87): 300 days, then a notice; the latest record on or before today. The vet team is asked about the 300 days (OI-21) |
| Step 3.2 | Embryo status words: the code uses In Culture, Transferable, Assigned, Transferred, Discarded; the SRS says Available, Reserved | Keep the code's words and update the SRS |
| Step 3.2 | The schema proposal's four changes and every new table | — |
| Steps 5.4, 5.6 | The vet team's answers ([review/VET_QUESTIONS.md](review/VET_QUESTIONS.md)) and the 22 insemination results | The owner arranges the session and supplies the results. Nothing waits for them before those steps |
| Step 4.1 | Restarting the frontend; confirming the roles and menus in FRONTEND_SPEC.md §2 and §3 and its open questions (§6); the look | Owner |
| Step 4.1 | Structure, theme and page specification | — |
| Phase 6 | Every retraining or model change | — |
| Step 6.3 | The owner's details on the grader; what it must answer and reach before it is installed (OI-19) | — |
| Phase 6 | Whether and when the lab photographs embryos (OI-20). None exist today. Only an AI grade needs a photo; records, pregnancy estimates and the embryo description work without one | Optional, where the lab can. Not yet confirmed by the owner |
| Throughout | The open issues in SRS Appendix G and DECISIONS.md §9 | — |

## 14. Risks

| Risk | How the plan handles it |
|---|---|
| Porting from `integration/inshal` reintroduces reversed decisions | Commit-by-commit port list (1.1); four-role and invitation-only work excluded |
| Schema changes break existing data | Every migration tested on a copy, reversible, reconciled against the import reports |
| The frontend revamp hides a regression | The QA walkthrough of every screen as every role becomes the frontend test suite before screens move (4.2) |
| Vet-team answers arrive late | Review flags stay open and visible; nothing is resolved on assumption |
| Model work tempts over-claiming | AIG rules; the house style; no retraining without approval |
| The owner's 75 to 80% target for the grader cannot be reached on three grades with the images available | Measured with a locked test and recorded (DEC-78, OI-19); the options are in the dataset card; the screen never shows a flattered figure |
| A grader that works on the published images may not work on this programme's embryos: they are *Bos indicus*, and 308 of the 385 donors are Holstein Friesian | Stated in the dataset card. FR6.10 requires the screen to state it too; today's screen names the study but not the species, which step 6.3 fixes. No claim about the programme's embryos until the lab has graded images of its own |
| The shared repository was public with the programme's client data in it | Closed 10 November: it is private, and this branch is pushed, so CI runs and this computer no longer holds the only copy. What was public before may have been copied |
