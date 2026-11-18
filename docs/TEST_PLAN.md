# Ovulite: test plan

| | |
|---|---|
| **Status** | Current. How Ovulite is tested, what "everything passes" means, where it stands today, and how it gets there. |
| **Version** | 1.34, 18 November 2026 |
| **Commands** | [RUNNING.md](RUNNING.md) §5. Results per requirement are in [STATUS.md](STATUS.md). |
| **Changes** | Updated whenever a test layer, a known gap or a result changes. Follow [Changing the documentation](README.md#changing-the-documentation). |

---

## 1. What "everything passes" means

A green run is not enough on its own: a test can pass because it was skipped, or because it expects the requirement to
fail. Ovulite counts as passing only when all of these hold:

1. **Nothing fails** in any layer below.
2. **No known gaps are left.** A known gap is a requirement not built yet; it passes only by being built.
3. **Every skip has a reason**, and the skipped check runs somewhere else (for example the live checks, which skip in the
   ordinary run and run against a live server).
4. **CI is green on GitHub** for every change, not only on one computer.
5. **Every requirement is traced to at least one test** (§6).
6. **Each test checks what a person needs**, in the SRS's words, not only that code runs. A check that a page "loads" is
   not enough when the requirement says what the page must show.

## 2. Test layers

| Layer | Where | Tests | What it proves |
|---|---|---:|---|
| Unit | `backend/tests/unit/` | 86 | Single functions: passwords, tokens, validation |
| Integration | `backend/tests/integration/` | 179 | The API through a test client, with an in-memory database |
| Regression | `backend/tests/regression/` | 164 | Bugs and rules that must not come back: tenancy, retired features, errors that name no internals, the transfer rules, honest trends and rates, sign-in limits, sessions and invitations |
| Acceptance | `backend/tests/acceptance/` | 91 | SRS acceptance tests AT-1 to AT-10, and the SDS test plan's sections 5.1 to 5.4 (`test_sds_test_plan.py`), each naming its SRS requirement |
| Live API, every role | `backend/tests/e2e/` | 50 (74 cases across roles) | A running backend on a copy of the real data, called as each role |
| Screen walkthrough, every role | `frontend/e2e/walkthrough.mjs` | 290 screen visits | Every screen opened as each role, plus signed out: no crash, no blank page, no forbidden data |
| User journeys, every role | `frontend/e2e/journeys.mjs` | 53 steps in 9 journeys | One person's work from start to finish in a real browser, as each role ([CHECKING.md](CHECKING.md)) |
| ML | `ml/tests/` | 5 | The dataset pipeline and the pregnancy experiment |
| Dataset validation | `OVULITE_DATASETS/_audit/validate_datasets.py` | 80 checks | The datasets match the workbook and keep their rules |
| Frontend unit | none | 0 | **Missing**: added in PLAN step 4.2 |
| Type check, lint, build | `frontend/` | — | TypeScript types, code rules, a production build |
| CI | `.github/workflows/test.yml` | — | All of the above except the walkthrough, on every change. Runs on GitHub since 10 November 2026 |

## 3. Where it stands

| Check | Date | Result |
|---|---|---|
| Backend tests | 18 Nov | **958 passed, 11 skipped, 0 failed (12 min 7 s)**, after the pregnancy model's honesty (DEC-107 step 15): 5 new tests (`tests/regression/test_model_verdict.py`), six rules switched off in turn and each caught. **953 passed, 11 skipped, 0 failed (6 min 0 s)**, after the grader's option A (DEC-107 step 14): 10 new tests (`tests/regression/test_grader_option_a.py`), six rules switched off in turn and each caught; the installed model checked through the serving path on its 72 test images. **930 passed, 24 skipped, 0 failed (6 min 3 s)**, after the literature assistant (DEC-107 step 13): 19 new tests (`tests/regression/test_literature_guard.py`), nine rules switched off in turn and each caught; the real model checked live on the demo stack. **910 passed, 24 skipped, 0 failed (5 min 58 s)**, after each role's home and menu (DEC-107 step 12): 6 new tests (`tests/regression/test_role_home.py`), nine rules switched off in turn and each caught. **904 passed, 24 skipped, 0 failed (5 min 50 s)**, after the field rules (DEC-107 step 11): 8 new tests (`tests/regression/test_field_rules.py`), seven rules switched off in turn and each caught. **896 passed, 24 skipped, 0 failed (6 min 12 s)**, after the worklist (DEC-107 step 10): 2 new tests (`tests/regression/test_vet_worklist.py`), six rules switched off in turn and each caught. **894 passed, 24 skipped, 0 failed (9 min 59 s)**, after the client report (DEC-107 step 8): 2 new tests (`tests/regression/test_client_report.py`), five rules switched off in turn and each caught. **892 passed, 24 skipped, 0 failed (6 min 35 s)**, after the orders backend and migration 034 (DEC-107 step 6): 6 new tests (`tests/regression/test_order_progress.py`), five rules switched off in turn and each caught. **876 passed, 24 skipped, 0 failed (9 min 49 s)**, after migrations 032 and 033: 5 new tests (`tests/regression/test_review_flags_and_follow_up.py`: a flag answered by a veterinarian and closed by an administrator, or closed as not an issue with the reason, never twice, never by another organization, audited, and an import copies none twice; the database refuses a flag answered or closed without words; lost to follow-up recorded with a reason, refused for a transfer with a result, before the transfer, in the future, or as Other without a note, takes no check, and is cleared only by an administrator's correction; the dashboard counts it apart from the rate and from the awaiting; the check's method as the SRS names it), 5 new rows in the role-access table, and 23 rules each switched off in turn, each caught. 16 Nov, after migration 031: **871 passed, 24 skipped, 0 failed (23 min 42 s, including a standby)**, after migration 031 (QC-alert and prediction states): 4 new tests (`tests/regression/test_alert_and_prediction_states.py`: an alert acknowledged, assigned, resolved and kept when the next run no longer detects it, audited; another organization cannot resolve it; one estimate per transfer counts, chosen before the transfer, never a retrospective one; the database refuses a second used estimate, a retrospective one and an unlinked one), 2 new rows in the role-access table, and 19 rules each switched off in turn, each caught. After migration 030: **867 passed, 24 skipped, 0 failed (8 min 53 s)**, after migration 030 (sign-up reasons, consultations): 2 new tests (`tests/regression/test_signup_and_consultations.py`: a sign-up needs a reason, which the approval queue shows; a viewer's consultation request, seen by the viewer alone, handled by an administrator, audited), 4 new rows in the role-access table, and 8 rules each switched off in turn, each caught; 2 earlier tests sign up with a reason. After migration 029: **865 passed, 24 skipped, 0 failed (12 min 35 s)**, after migration 029 (the frozen embryo bank): 12 new tests (`tests/regression/test_embryo_bank.py`: the controlled list of places, placements and moves with date and person, one embryo per straw also at the database, the thaw once and out of the bank, a failed thaw discarded, BR3.20, who may thaw, the owner and the storage end date, DR-5, "not recorded" said, the lifecycle's shortcuts refused), 7 new rows in the role-access table, and 20 rules each switched off in turn, each caught. After migration 028: **853 passed, 24 skipped, 0 failed (13 min 42 s)**, after migration 028 (record versions): 23 new tests (`tests/regression/test_record_versions.py`: AT-38 between two people, a stale save refused on each of the 19 update routes, a save with no version, two saves at the same moment, the version checked before a reason is asked for), and 12 rules each switched off in turn, each caught. After migration 027: **830 passed, 24 skipped, 0 failed (9 min 20 s)**, after migration 027 (corrections with a reason): 18 new tests (`tests/regression/test_corrections.py`: AT-35, every clinical record's update route, blanks, pooled donors, predictions, the cached figures, the case timeline, who reads them), 1 new row in the role-access table, and 17 rules each switched off in turn, each caught. 15 Nov: **812 passed, 24 skipped, 0 failed (41 min, 35 of them one test held while the computer was in standby)**, after migration 026 (void and deactivate): 17 new tests (`tests/regression/test_void_and_deactivate.py`, and one in `test_dataset_import.py`), 1 new row in the role-access table, and 13 rules each switched off in turn, each caught. **795 passed, 24 skipped, 0 failed (7 min 47 s)**, after migration 025 (client orders): 10 new tests, four rules each switched off in turn, each caught. **785 passed, 24 skipped, 0 failed (5 min 9 s)**, after migration 024 (inseminations): 8 new tests, four rules each switched off in turn, each caught. **777 passed, 24 skipped, 0 failed (14 min 56 s)**, after migration 023 (clients): 6 new tests, six rules each switched off in turn, each caught. After migration 022: **771 passed, 24 skipped, 1 failed (16 min 4 s), then fixed: an importer test assumed none of the 46 PC1-pregnant, PC2-open transfers had a loss, but ET 278 and 366 have one written in the register; corrected, its file rerun, 19 passed**, `tests/e2e` left out, after migration 022 (undated losses and calvings): 8 new tests, six rules each switched off in turn, each caught. **764 passed, 24 skipped, 0 failed (7 min 16 s)** after migration 021 (pooled OPU sessions): 6 new tests, seven rules each switched off in turn, each caught. **758 passed, 24 skipped, 0 failed** on 14 Nov, after migration 020 (CL to 0.01 mm): 11 new tests, and six rules each switched off in turn, each caught. After PLAN 2.6: 752 passed, 98 skipped (8 min 22 s); its 17 new tests each fail with their rule switched off |
| ML tests | 11 Nov | 5 passed |
| Frontend type check and lint | 15 Nov | 0 errors, after migration 026 |
| Frontend build | 16 Nov | Passed again on this machine by the evening, after migration 029. Earlier, blocked from 2:49 PM: Windows' Code Integrity refused the build tool's native file (`rolldown-binding.win32-x64-msvc.node`), so neither `vite build` nor the dev server started; its WebAssembly version, tried instead, cannot open Windows paths. CI builds the screens and keeps the build for a week (`frontend-dist`, since `455d8c0`); `frontend/e2e/serve-dist.mjs` serves it on port 5174, and the browser checks for migrations 027 and 028 ran against it. 15 Nov: Passed, after migration 026. On 9 November it first failed because Windows Smart App Control blocked the build tool's native file. Windows' log shows such blocks on 13, 30 and 31 October and twice on 9 November, with successful builds in between: intermittent, and not a code fault. On 10 November the same block stopped pytest at start-up, through `langsmith`'s pytest plugin, which the global Python loads and the project does not use; `-p no:langsmith_plugin` avoids it |
| Live API checks | 17 Nov | **93 passed, 0 failed, no known gap** after the client report (DEC-107 step 8), which added 1 check. **92 passed, 0 failed, no known gap** after the orders backend (DEC-107 step 6), which added 3 checks (`test_orders.py`). **88 passed, 0 failed, no known gap** after migrations 032 and 033, which added 2 checks (FR2.48; FR4.20). **86 passed, 0 failed, no known gap** after migration 031, which added 2 checks (FR8.6; FR5.20, FR5.21). **84 passed, 0 failed, no known gap** after migration 030, which added 1 check (FR1.12, FR1.25). **83 passed, 0 failed, no known gap** after migration 029, which added 1 check (FR3.16 to FR3.20). **82 passed, 0 failed, no known gap** after migration 028, which added 1 check (REL-8, AT-38: the second of two saves is refused with who and when). **81 passed, 0 failed, no known gap** after migration 027, which added 1 check (FR2.46, AT-35: a recorded result changes only with a reason, kept with the old and new value). 15 Nov: **80 passed, 0 failed, no known gap** after migration 026, which closed FR2.13 and added 1 check (FR2.47: a voided transfer is kept, left out of the lists, readable by an administrator). Before it **78 passed, 0 failed**, 1 known gap (migration 023 added 1 check on clients; migration 022 added 1 check on undated outcomes; migration 021 added 2 checks on pooled sessions; migration 020 added 1 check on PostgreSQL: a CL of 10.25 mm kept, 10.255 refused; PLAN 2.6 closed SEC-14 and added 3 checks; PLAN 2.5 added 7; PLAN 2.4 closed FR5.8, FR5.9, FR5.22 and added 1 check; PLAN 2.3 had closed FR7.22, PLAN 2.2 7, PLAN 2.1 17, PLAN 1.1 four) |
| User journeys | 17 Nov | **73 of 73 steps** after migrations 032 and 033 (3 new: lost to follow-up; a review flag answered, then closed). **70 of 70 steps** after migration 031 (4 new: the estimate that counts, refused after the transfer and marked for today's; a QC alert acknowledged, assigned and resolved). **66 of 66 steps** after migration 030 (2 new: a consultation request, sent and handled). **64 of 64 steps** after migration 029 (3 new: a frozen embryo's thaw recorded on the transfer form), the idle sign-out not run, on the dev server. **61 of 61 steps** after migrations 027 and 028 (4 new: moving a recorded ET date asks why and saves it with the reason, and the transfer's page lists the correction; while a transfer's edit form is open another person saves it, and the form's save is refused, saying who and when, while the other save stands), the idle sign-out not run, against CI's build (see Frontend build). 15 Nov: **57 of 57 steps** after migration 026 (2 new: an embryologist voids an OPU session with a reason and it leaves the list; it stays readable by administrators only), the idle sign-out not run; **55 of 55 steps** after migration 023 (STATUS §7 has each run). **49 of 49 steps** after migration 020 (2 new: the CL box, and ET 150's CL of 10.25 mm); the idle sign-out needs the app started with `-IdleTimeoutMinutes 2` and was not run. **53 of 53 steps** after PLAN 2.6, against the app started by `scripts/start-qa-app.ps1 -IdleTimeoutMinutes 2` (2.6 added the transfer export: the screen's row count, and the file itself, saved in the run's own folder; 2.5 the invitation, idle sign-out and throttling journeys) |
| Screen walkthrough | 17 Nov | **290 screen visits, 0 unexpected failures, no request refused** after migrations 032 and 033. **290 screen visits, 0 unexpected failures, no request refused** after migration 031. **290 screen visits, 0 unexpected failures, no request refused** after migration 030. **290 screen visits, 0 unexpected failures, no request refused** after migration 029, on the dev server. **290 screen visits, 0 unexpected failures, no request refused** after migrations 027 and 028, against CI's build (see Frontend build); **290 screen visits, 0 unexpected failures, no request refused** after migration 026; **290 screen visits, 0 unexpected failures, no request refused** after migration 020; **290 screen visits, 0 unexpected failures, no request refused** after PLAN 2.6 (after PLAN 2.5: the same), no known gap; no screen asked for anything its role is refused. Browser checks: the veterinarian's transfer form after PLAN 2.2, 18 of 18; the trend screens after PLAN 2.3, 17 of 17 three times; the pregnancy estimate after PLAN 2.4, 14 of 14 from a transfer and 4 of 4 without a model |
| Dataset validation | 5 Nov | 80 of 80 |
| CI on GitHub | 17 Nov | run 43942029108 (commit `d064336`, QC-alert and prediction states): **all three jobs pass**. Backend 838 passed, 143 skipped; ML 5 passed; live API on PostgreSQL 80 passed, 6 skipped, no known gap. Before it, run 43905505288 (commit `15cbaa8`, sign-up reasons and consultations): **all three jobs pass**. Backend 834 passed, 141 skipped; ML 5 passed; live API on PostgreSQL 79 passed, 5 skipped, no known gap. Before it, run 43890460725 (commit `8e037eb`, the frozen embryo bank): **all three jobs pass**. Backend 832 passed, 140 skipped; ML 5 passed; live API on PostgreSQL 78 passed, 5 skipped, no known gap. Before it, run 43864014344 (commit `09d7507`, the browser checks for 027 and 028): **all three jobs pass**. Backend 820 passed, 139 skipped; ML 5 passed; live API on PostgreSQL 77 passed, 5 skipped, no known gap. Before it, run 43860539670 (commit `455d8c0`, CI keeps its frontend build): **all three jobs pass**, the build kept as `frontend-dist` for a week. Before it, run 43855221509 (commit `a0975b2`, record versions): **all three jobs pass**. Backend 820 passed, 139 skipped; ML 5 passed; live API on PostgreSQL 77 passed, 5 skipped, no known gap. Before it, run 43848625879 (commit `06eb372`, corrections): **all three jobs pass**, the frontend build among them. Backend 797 passed, 138 skipped; ML 5 passed; live API on PostgreSQL 76 passed, 5 skipped, no known gap. Before it, run 43744793243 (commit `82d85eb`, void and deactivate): **all three jobs pass**. Backend 779 passed, 137 skipped; ML 5 passed; live API on PostgreSQL 75 passed, 5 skipped, no known gap. Before it, run 43709618837 (commit `6f21382`, client orders): **all three jobs pass**. Backend 762 passed, 136 skipped; ML 5 passed; live API on PostgreSQL 73 passed, 5 skipped, 1 known gap (FR2.13). On 13 November, **all three jobs pass** (run 43267760112, after PLAN 2.4): backend 669 passed, 121 skipped; ML 5; live API 57 passed, 5 skipped, 2 known gaps. Of the first four runs, the first failed on three faults this machine could not show, and the third on the importer naming an old migration; both are fixed. CI on GitHub for the two pushes of 12 November not yet recorded: run 43272346482 (PyJWT) and run 43278475134 (the checking setup) both pass all three jobs, backend 677 passed and 121 skipped, live API 57 passed, 5 skipped, 2 known gaps. Run 43293892901 for PLAN 2.5 (`9a5bc75`): all three jobs pass, backend 702 passed and 128 skipped, live API 57 passed, 5 skipped, 2 known gaps; but CI runs the live checks with `-m e2e` and the 7 new ones in `test_sessions.py` lacked the mark, so it left them out. The next commit marks them. CI for PLAN 2.5's fix (run 43295234495, `94fa939`): all three jobs pass; backend 702 passed and 128 skipped, live API 64 passed (the 7 sign-in and session checks included), 5 skipped, 2 known gaps |

The 87 skipped backend tests:

| Tests | Reason | Where they run |
|---:|---|---|
| 63 | The live checks need a running backend | The live API run above |
| 13 | No grading model is installed (3 of them rows of the SDS test plan) | On this laptop since 18 November, where option A is installed and the images are unpacked (953 passed, 11 skipped); CI has neither, as model files are not in git (PLAN 6.1) |
| 10 | They need a PostgreSQL test database (`TEST_DATABASE_URL`) | Nowhere yet: to add to CI |
| 1 | No CNN model file | Nowhere yet |

## 4. Known gaps: requirements not built yet

Each is a strict expected failure naming its PLAN step, so the run fails as soon as one is fixed and its marker is not
removed. **The project passes only when this list is empty.**

| PLAN | Requirements |
|---|---|
| — | None for the API: migration 026 closed FR2.13, the last |
| Walkthrough | none |

## 5. Rules for tests

| Rule | Why |
|---|---|
| A new test must be seen to fail on the code before the fix | Otherwise it may test nothing |
| `skip` only for a missing service or file, with the reason; never to hide a failure | A skipped failure is still a failure |
| `xfail` only for a known gap, strict, naming the requirement and the PLAN step | So a fixed gap is noticed |
| A test that passes and fails without a code change is a bug | Flaky tests hide real failures |
| Writing tests run only on a throwaway database or the QA copy, never on `ovulite_dev` | The real data is protected |
| Each test names the requirement it checks, in its name or first line | §6 |
| Expected values come from the SRS or the data, not from what the code returns today | Otherwise the test just repeats the code |

## 6. Traceability

The SRS has 368 tracked requirements ([STATUS.md](STATUS.md)), 57 acceptance tests (AT-1 to AT-57) and 12 integration
scenarios (IT-1 to IT-12).

| | Today |
|---|---|
| Acceptance tests automated | **10 of 57** (AT-1 to AT-10) |
| Integration scenarios automated | 0 of 12 |
| SDS test plan (sections 5.1 to 5.4) automated | **Every row but U2-2**, which checks a required CL measure the SRS does not ask for (DEC-86). 58 pass; 3 grading rows skip without an installed grading model (DEC-78), and the prediction rows skip on a checkout without model files |
| Requirements named by at least one test | **73 of 368** (12 November after PLAN 2.4, counted from the test files; 69 after PLAN 2.3, 44 that morning). Of the 117 that STATUS marks Built, **37** are named by a test; the others rest on code reading, the QA session and tests that do not say which requirement they check |

**How it is closed.** From now on each new test names its requirement. In PLAN step 7.1 a script lists every
requirement with the tests that name it, and this section becomes that table, generated, so it cannot drift. Every
requirement that is Built in STATUS must have a test by then.

## 7. Before any release

1. Backend, ML, frontend checks and dataset validation pass with 0 failures.
2. Live API checks and the walkthrough pass for every role, with no known gaps left for the features being released.
3. CI is green on GitHub for the release commit.
4. STATUS is updated from the results.
5. A restore from backup has been tested ([DEPLOYMENT.md](DEPLOYMENT.md)).
