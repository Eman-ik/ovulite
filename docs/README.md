# Ovulite documentation

This folder is the single source of truth for Ovulite. Each topic has exactly one current document. If two
current documents disagree, raise it and fix one of them. Nothing in [archive/](archive/) overrides a current
document.

**Before changing any document, read [Changing the documentation](#changing-the-documentation).** A change is made
in every document it affects, at the same time, and recorded in the [change log](#change-log).

## Current documents

| Document | What it answers | Status |
|---|---|---|
| [idea.md](idea.md) | What Ovulite is, the problem it solves, who it is for, its scope and principles | Current (v2.5, 9 November 2026) |
| [SRS.md](SRS.md) | What the system must do, requirement by requirement, and how each is verified | Current (v2.8, 12 November 2026). Its open issues are in Appendix G. |
| [ARCHITECTURE.md](ARCHITECTURE.md) | How the system is built: layers, modules, data flow, the 36 tables, security, machine learning, and the full target beyond the 60% report | Current (v1.4, 12 November 2026). Updated at PLAN 3.2 |
| [FRONTEND_SPEC.md](FRONTEND_SPEC.md) | What each role sees and does on screen | Draft (v0.1, 9 November 2026): part 1, the roles. Part 2 after the per-role prototype |
| [DECISIONS.md](DECISIONS.md) | Every decision: what, when, by whom, where it is written, and whether the code follows it yet; plus what is still waiting for a decision | Current (v1.13, 12 November 2026) |
| [STATUS.md](STATUS.md) | What is built, partly built or missing, requirement by requirement, with evidence; the branches of this repository; the data import; open audit findings; tests; clean-up candidates | Current (v1.14, 12 November 2026: code reading plus live checks, against `integration/ovulite-complete`) |
| [PLAN.md](PLAN.md) | The implementation plan: eight phases in order, starting with clean-up, each step with its requirements, approval and "done when"; a progress log | Current (v1.14, 12 November 2026; sequence approved, DEC-57; Phases 0 and 1 and steps 2.1 to 2.3 done; next 2.4) |
| [TEST_PLAN.md](TEST_PLAN.md) | How Ovulite is tested, what "everything passes" means, today's results, the known gaps | Current (v1.6, 12 November 2026) |
| [DEPLOYMENT.md](DEPLOYMENT.md) | How it is packaged and run outside development, every setting, and what is missing before real users | Current (v1.3, 11 November 2026) |
| [DATA_PROTECTION.md](DATA_PROTECTION.md) | What personal and business data is held, where, who may see it, and what is not protected yet | Current (v1.2, 11 November 2026) |
| [models/PREGNANCY_MODEL_CARD.md](models/PREGNANCY_MODEL_CARD.md) | The pregnancy model: training data, results, known problems | Current (9 November 2026) |
| [RUNNING.md](RUNNING.md) | How to set up, run and check Ovulite from this folder: tools, the `.devdb` database (start, stop, build from scratch), backend and frontend, every check including the live checks, Docker, troubleshooting, the grading images | Current (v1.4, 11 November 2026) |
| [CANONICAL_ET_DICTIONARY.md](CANONICAL_ET_DICTIONARY.md) | The standard 58-field embryo-transfer record | Current. Generated from the code by `backend/scripts/export_canonical_dictionary.py`; do not edit by hand. |

## Proposals and working records

Written on the development branch before this structure existed. They are neither current requirements nor archive, and they do not override the documents above.

| Document | What it is | What happens to it |
|---|---|---|
| [SCHEMA_PROPOSAL.md](SCHEMA_PROPOSAL.md) | Proposed schema changes (source SP in the SRS) | Waits for approval at PLAN step 3.2 |
| [SECURITY_REVIEW.md](SECURITY_REVIEW.md) | Security review items P1 to P10 (source SR in the SRS), with where each stands now | P1, P2, P3 and P6 are done; the open ones are in PLAN 2.5 and need approval there |
| [FRONTEND_RESTRUCTURE.md](FRONTEND_RESTRUCTURE.md) | The frontend restructure of 25 October 2026: decisions, route map, feature matrix. It describes that date | Moves to the archive when [FRONTEND_SPEC.md](FRONTEND_SPEC.md) is complete |
| [review/](review/VET_QUESTIONS.md) | Lists for people to answer: the vet team's 308 questions on the records, and the 22 inseminations with no result. Written by `OVULITE_DATASETS/_audit/write_review_lists.py` | Answers are applied by an administrator at PLAN 5.4 and 5.6; nothing changes before that |
| `design-references/` | The owner's two reference images for the frontend, shared on 5 November 2026 and **withdrawn on 9 November** (DEC-83). Not in git | Safe to delete once the owner agrees |

## Data

| Location | What it holds |
|---|---|
| [dataset/ET Summary.ods](dataset/) | The programme's master workbook (38 sheets, 931 transfers to 22 May 2026). The source for everything else. |
| [../OVULITE_DATASETS/](../OVULITE_DATASETS/README.md) | Structured CSVs built from the workbook, with a data dictionary, relationships, KPI rules and a validation report |
| `dataset/*.csv` | Older CSV exports of single sheets. They are stale subsets of the workbook (482 or 488 transfers). `ovulite_cleaned_et_data.csv` is still what model training reads. |
| `dataset/New_Records_*.csv` | **Deleted on 1 November 2026.** They were synthetic (resampled columns, no real animal) and had once been loaded as real data. The import screen still quarantines any file with that name. |
| [dataset/external/](dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md) | The published, public-domain bovine blastocyst image set (Rocha et al., 2017), the only embryo images Ovulite has; its card records the grader evaluation of 5 November 2026. No model is installed (DEC-78) |
| `dataset/Blastocystimages.zip` | Those 482 images. `docs/Blastocystimages/` is the unpacked copy, ignored by git ([RUNNING.md §9](RUNNING.md#9-optional-grading-images-and-measurements)) |

## Background reading

| Document | Note |
|---|---|
| [research/Dataset Analysis for IVF Success.pdf](research/) | A technical assessment of small-data approaches for Ovulite |
| [research/Ovulite Decision Support with Metadata-Only Inputs.pdf](research/) | A survey of decision support without embryo images |

Both quote results from **human** IVF studies (for example about 78% accuracy, or an AUC of 0.999). Those
numbers say nothing about cattle or about Ovulite, and must not be cited as Ovulite's expected performance.

## Archive

Superseded documents, kept so that nothing is lost. Read them for history only. The audit's evidence folders and screenshots
folders and the 60% report are on disk here but not in git (DEC-75), so a fresh clone does not have them.

| Document | What it was | Why it was archived |
|---|---|---|
| [SRS.md](archive/SRS.md) | Consolidated SRS v1.0 (22 October 2026) | Replaced by SRS v2.0. Its access rules and organization model contradict later decisions. |
| [AMENDMENTS_DRAFT.md](archive/AMENDMENTS_DRAFT.md) | 136 proposed changes to the idea and the SRS, with some decisions | Applied: Part A in idea.md, Parts B–D in SRS v2.0. Where each row went is in SRS Appendix E. |
| Ovulite SRS Document (.docx, .pdf) | The original SRS | Replaced by the consolidated SRS |
| Ovulite 60% Implementation.docx | The final-year project's 60% report | Contains statements that do not match the code |
| [RELEASE_60_IMPLEMENTATION.md](archive/RELEASE_60_IMPLEMENTATION.md) | Notes on the 60% release | Historical; uses an old module numbering |
| [DATA_ACQUISITION_60.md](archive/DATA_ACQUISITION_60.md) | Leads for external datasets, and an unsent outreach draft | Historical; still useful when looking for research partners |
| [REQUIREMENTS.md](archive/REQUIREMENTS.md) | Early data audit and requirements | Based on a 488-row export that the workbook superseded |
| Ovulite AI Platform — Modules 2–5 Plan | Early architecture plan | Describes modules that were never built, under another numbering |
| [PROJECT_OVERVIEW.md](archive/PROJECT_OVERVIEW.md) | Project overview (18 October 2026) | Several statements no longer match the code |
| [MODULE_STATUS.md](archive/MODULE_STATUS.md) | Module status against the SDS (15 October 2026) | Out of date |
| [QA_REPORT_MODULES_0_4_5_7.md](archive/QA_REPORT_MODULES_0_4_5_7.md) | QA of one team member's modules (18 October 2026) | Out of date; uses its own module numbering |
| [RUNNING.md](archive/RUNNING.md) | Windows run guide (18 October 2026) | Written for an older branch |
| [audit-2026-10-31/](archive/audit-2026-10-31/README.md) | Security and functional audit, with the Phase 1 report and the Phase 3 theme specification | Point-in-time audit. Phase 1 and the owner's access decisions were implemented after it was written. |

## Module numbering

Archived documents use five different module numberings. From now on, every document uses the numbering of
[SRS.md](SRS.md) §2.2: **eleven modules, and no others.** A new capability joins the module it belongs to:
clients and orders are part of Module 2, artificial insemination of Module 4, and client reports of Module 10.

## Changing the documentation

**The rule: one change, every document.** When something changes (a decision, a requirement, a definition, a
role, a number), every document that mentions it is updated in the same change. A change is not finished while
any document still says the old thing.

1. **Record why.** Add the decision to [DECISIONS.md](DECISIONS.md) with its date and who made it. A decision that
   replaces an earlier one marks the earlier one *Superseded*; nothing is deleted.
2. **Find every place the topic appears.** Start from the [topic map](#topic-map), then search all current
   documents for the topic's key words and requirement IDs. Include `CLAUDE.md` in the repository root and the
   documents in `OVULITE_DATASETS/`, which repeat some of the same rules and definitions.
3. **Update them all together.** A requirement that moves or is removed keeps a traceable ID: IDs are never
   reused, and moved IDs are mapped (SRS §1.5, Appendix E.6).
4. **Raise the version** of each document whose meaning changed (the revision history in SRS.md, the version
   line in idea.md). A wording-only fix does not raise the version.
5. **Log it.** Add one row to the change log: what changed, why, every document changed, and any document that
   still needs changing and why it could not be changed now (for example, it is generated from code).
6. **Never edit [archive/](archive/).** It is history.

### Topic map

Where each topic is written down. When one of these changes, check every place in its row.

| Topic | idea.md | SRS.md | Also in |
|---|---|---|---|
| Decisions and who made them | throughout | source code OD (§1.4) | `DECISIONS.md` (the record) |
| What is built so far | — | every requirement | `STATUS.md` (one row per requirement; update when code or requirements change) |
| What is done next, and in what order | — | — | `PLAN.md` (progress log updated at the end of every step), `DECISIONS.md` DEC-57 |
| Development environment and database | — | §2.4 | `RUNNING.md`, `CLAUDE.md` (Running it), `.devdb/README.md`, `dev-env.ps1`, `.env.example`, `backend/.env.example` and `docker-compose.yml`, `DECISIONS.md` DEC-65, DEC-74, `STATUS.md` §5 |
| Live checks (QA harness) | — | §8 | `backend/tests/e2e/README.md`, `frontend/e2e/README.md`, `RUNNING.md` §5, `DECISIONS.md` DEC-58, `STATUS.md` §7 |
| Continuous integration | — | MAINT-7 | `.github/workflows/test.yml`, `RUNNING.md` §5, `STATUS.md` §7, `DECISIONS.md` DEC-81, `CLAUDE.md` (Verification rules) |
| What Ovulite is; what is in and out of scope | §5, §10 | §1.2, §2.5 | `DECISIONS.md` §1 |
| One organization | §1, §15 | §1.2, FR1.13, CO-12, DR-15 | `CLAUDE.md` (tenancy notes) |
| Users, roles and access | §6 | §2.3, §2.3.1, Module 1 | `CLAUDE.md` (account rules, test logins) |
| Outsiders: public results page and viewers | §6, §8.4 | §2.3.2, FR1.12, FR1.18, FR1.25, FR7.30–FR7.33, SEC-17 | — |
| Laboratory workflow | §4, §5 (C2), §8.1 | §3.3.1 | `CANONICAL_ET_DICTIONARY.md` |
| Frozen embryo bank | §4, §5 (C3) | §3.3.2, §3.12.3 | — |
| Embryo transfer, pregnancy checks, loss and calving | §4, §8.1, §8.2 | §3.4.1, §3.12.6–§3.12.7 | `CANONICAL_ET_DICTIONARY.md` |
| Artificial insemination | §4, §5 (C5), §11 | §3.4.2, FR7.29, §3.12.8, OI-4 | `OVULITE_DATASETS/` (insemination files), `review/insemination_results_needed.csv` |
| Clients, orders and client reports | §3, §5 (C6), §8.3 | §3.2.4, FR10.14–FR10.16, §3.12.9 | `OVULITE_DATASETS/` (order files) |
| Import, review flags and corrections | §5 (C7) | §3.2.2, §3.2.3, §3.12.11, §3.12.13 | `CLAUDE.md` (importer notes), `review/VET_QUESTIONS.md` |
| Rate and outcome definitions (Open, No result, awaiting, lost to follow-up) | §15 | §1.3, FR7.21–FR7.23, DR-33 | `DECISIONS.md` DEC-80, `OVULITE_DATASETS/DASHBOARD_METRICS.md`, `CLAUDE.md` |
| Honesty rules for figures (intervals, groups under 20, legends) | §9 | FR7.6–FR7.10, §4.8 | `CLAUDE.md` (dashboard rules) |
| Pregnancy prediction | §5 (C10), §12 | Module 5, §5.5 | — |
| Embryo grading, its results and its target | §5 (C11), §11 | Module 6, OI-19, OI-20 | `dataset/external/` dataset card (the record of the results), `DECISIONS.md` DEC-77, DEC-78, `PLAN.md` 6.3, 6.5, `STATUS.md` FR6.x, §7, `RUNNING.md` §9, `CLAUDE.md` |
| Frontend direction, theme and photos | — | §6.1 | `FRONTEND_SPEC.md`; `DECISIONS.md` DEC-70 to DEC-73, DEC-76, DEC-83, §9; `PLAN.md` 4.1 to 4.4; `frontend/public/images/CREDITS.md`; `CLAUDE.md` (design system, on hold) |
| How the system is built | — | §2, §5 | `ARCHITECTURE.md` (updated at PLAN 3.2), `CLAUDE.md` |
| Roles: what each one does and sees | §6 | §2.3, §2.3.1, FR1.26, FR7.34 | `FRONTEND_SPEC.md` §2, `DECISIONS.md` DEC-82, `ARCHITECTURE.md` §5.1, `DATA_PROTECTION.md` §3 |
| Testing and what "passing" means | — | §8 | `TEST_PLAN.md`, `RUNNING.md` §5, `STATUS.md` §7, `CONTRIBUTING.md` |
| Deployment, settings, backups | — | REL-13, PER-8, PORT-1 | `DEPLOYMENT.md`, `RUNNING.md` §6, `ARCHITECTURE.md` §10 |
| Personal data and privacy | §9 (principle 7) | FR7.32, FR7.34, FR10.13 | `DATA_PROTECTION.md`, `DECISIONS.md` DEC-16, `SECURITY_REVIEW.md` |
| Model performance | §12 | Module 5, Module 6 | `models/PREGNANCY_MODEL_CARD.md`, the grading dataset card, `ARCHITECTURE.md` §9 |
| Repository front page and working rules | — | — | Root `README.md`, `CONTRIBUTING.md` |
| Lab quality control | §5 (C12) | Module 8 | — |
| Literature assistant | §5 (C13) | Module 9 | — |
| Reports, export and audit | §5 (C14) | Module 10 | — |
| Embryo–recipient matching | §5 (C15), §13 | Module 11 | — |
| Principles | §9 | §2.5, §4.8 | `CLAUDE.md` (house style) |
| The data we start from | §11 | §2.6, §2.7 | `OVULITE_DATASETS/` |
| Configurable values | — | Appendix F | — |
| Open questions | §14 | Appendix G | `DECISIONS.md` §8, §9 |
| Roadmap | §13 | Appendix D.1 | — |
| Terms and glossary | §15 | §1.3 | — |
| Module list | — | §2.2 | This file ([Module numbering](#module-numbering)) |

### Change log

Newest first.

| Date | Change | Why | Documents changed | Still to change |
|---|---|---|---|---|
| 2026-11-12 | Recorded CI's run for PLAN 2.3 (43235846710): all three jobs pass | The test record follows each run | STATUS 1.14 (MAINT-7, §7), TEST_PLAN 1.6 (§3) | — |
| 2026-11-12 | PLAN step 2.3: trends keep working for months awaiting results, count those transfers apart, mark recent periods incomplete, and stop treating an uncounted lab batch as a zero; the dashboard's pregnancy card and "What Changed" no longer claim changes their sample cannot show. Found, not fixed: the analytics funnel's 105.2% stage. The owner confirmed the 300-day hold (DEC-87) | PLAN step 2.3; a browser check; the owner's reply | STATUS 1.14, DECISIONS 1.13, SRS 2.8 (Appendix F), PLAN 1.14, TEST_PLAN 1.6, `CLAUDE.md` | Where to fix the analytics funnel (PLAN §13); the vet team's answer on OI-21 |
| 2026-11-12 | Recorded CI's run for PLAN 2.2 (43192519470): all three jobs pass | The test record follows each run | STATUS 1.13 (MAINT-7, §7), TEST_PLAN 1.5 (§3) | — |
| 2026-11-12 | PLAN step 2.2, the transfer rules: recipient availability with the owner's 300-day hold, the embryo marked Transferred, date limits, the ET number required, the dashboard's default window, calvings checked, and a veterinarian's transfer form that chooses the lab's embryo. The SRS takes the owner's wording for FR4.15 and FR7.28 (DEC-87); the 300-day hold goes to the vet team (OI-21) | Owner's decisions of 12 November; PLAN step 2.2 | STATUS 1.13, DECISIONS 1.12, SRS 2.7, PLAN 1.13, TEST_PLAN 1.5, ARCHITECTURE 1.4 (P5, §11), review/VET_QUESTIONS.md, `CLAUDE.md` | The vet team's answer on OI-21; the owner's confirmation of the ET-number rule (DECISIONS §8) |
| 2026-11-12 | The SDS test plan, sections 5.1 to 5.4, as tests that each name their SRS requirement (`8a28345`, adapted). This finishes step 1.1 and Phase 1. 58 pass, 3 grading rows skip without a grading model, none is a known gap. Requirements named by a test: 66 of 368 (23 of the 107 Built). Backend 656 passed | Owner's go-ahead for `8a28345` | TEST_PLAN.md 1.4 (§2, §3, §6); STATUS.md 1.12 (§7, MAINT-5); PLAN.md 1.12 (§3, 1.1); README.md | The token-library change waits for its own go-ahead (DEC-85) |
| 2026-11-12 | Counted which requirements the tests name: 44 of 368, and 13 of the 107 marked Built (TEST_PLAN §6, which said "about 40" of 366). PLAN 0.6 no longer says CI has not run. The role-access test names FR1.4, which it checks | Owner asked for a full account of what is done, what remains and how it is tested | TEST_PLAN.md §6; PLAN.md 0.6; README.md | Name the requirement in every test (PLAN 7.1) |
| 2026-11-12 | CI's third run stopped building its database: the dataset importer named migration 018 as the newest, so migration 019 made it refuse. It now reads the newest migration from `backend/alembic`; the CI build was repeated locally on an empty database (931 transfers imported; a database at 018 still refused) | CI run 43085487950; the next run (43087893263) passed all three jobs | STATUS.md (MAINT-7, MAINT-5, §7); TEST_PLAN.md §3; README.md | — |
| 2026-11-11 | Account security with migration `019_account_security`, approved by the owner (DEC-86): lockout after five failed sign-ins (FR1.6), a new password after an administrator's reset (FR1.10), every user changing their own password (FR1.21), with a `/change-password` screen and an Unlock action for administrators. The migration was tested up, down and up on a QA copy and applied to the development database after a backup. Results: backend 598 passed; live API 48 passed, 13 known gaps; walkthrough 290 visits, 0 failures; the forced change checked in a browser | Owner approved the migration and the step 1.1 adaptations | STATUS.md 1.11 (FR1.6, FR1.10, FR1.21, §1, MAINT-5, §7); DECISIONS.md 1.11 (DEC-86, §9); PLAN.md 1.11 (§3, 1.1, 1.2, 2.5); TEST_PLAN.md 1.3; ARCHITECTURE.md 1.3 (§8); DEPLOYMENT.md 1.3 (§3, §4); SECURITY_REVIEW.md (P4, P8); `CLAUDE.md`; README.md | — |
| 2026-11-11 | The password rule (FR1.9): 10 characters and no very common password, on sign-up, staff creation and an administrator's reset; the sign-up form says 10. CI's second run on GitHub passed all three jobs. Results: backend 589 passed; live API 47 passed, 14 known gaps | Step 1.1 (port list: account security without the migration) | STATUS.md (FR1.9, FR1.12, §1, MAINT-5, MAINT-7, §7); TEST_PLAN.md (§2, §3, §4); PLAN.md (§3, 1.1); README.md | Lockout and the forced password change wait for the migration's approval |
| 2026-11-11 | PLAN step 1.1, first part (PLAN §3 lists what was brought, adapted and left out), and the three faults CI's first run found: SQLAlchemy 2.1's default PostgreSQL driver (psycopg 3) added to the requirements; pandas 3.1's string type on empty data in QC and analytics; the role-access test allows a missing model's controlled 503. The dashboard panel's "High-risk" label corrected. Results: backend 578 passed; live API 46 passed, 15 known gaps; walkthrough 290 visits, 0 failures | Owner's go-ahead for step 1.1 | STATUS.md 1.10 (FR2.5, FR3.5, FR4.2, FR4.3, FR4.7, AIG-4, AIG-5, AIG-8, MAINT-5, MAINT-7, §7); PLAN.md 1.10 (§3, 1.1); DECISIONS.md 1.10; TEST_PLAN.md 1.2; `CLAUDE.md`; README.md | The account-security migration waits for the owner |
| 2026-11-10 | The repository found private (GitHub's API), so this branch was pushed with the owner's permission, and CI ran on GitHub for the first time. Every document that called the repository public, the branch unpushed or CI never run now says what holds | Eman made the repository private; the owner allowed the push | STATUS.md (§1, §2, §6, MAINT-7, §7); DATA_PROTECTION.md 1.2; SECURITY_REVIEW.md; PLAN.md (§12, §13); DECISIONS.md §9; RUNNING.md 1.4; ARCHITECTURE.md 1.2; DEPLOYMENT.md 1.2; `CLAUDE.md` | — |
| 2026-11-10 | **PLAN step 2.1 done** (not committed): viewers reach no staff endpoint or screen and land on `/welcome`; veterinarians are refused the lab's endpoints and screens, and grading runs only for the lab; analytics and research views for administrators and researchers; each role's dashboard decided on the server; the literature assistant for staff; approval grants the viewer role only. Every one of the 183 operations is pinned with its roles by `test_role_access.py`. Two earlier faults found and recorded, not fixed: a veterinarian cannot save a transfer whose embryo has a stage or grade (FR4.3, with PLAN 2.2), and `/health/ml` checks a model file no build writes (REL-12). Results: backend 561 passed; live API 44 passed, 17 known gaps; walkthrough 290 visits, no refused request | Owner's go-ahead for 2.1 (DEC-85) | STATUS.md 1.9 (§1, FR1.4, FR1.17, FR1.18, FR4.3, FR7.11, FR9.1, SEC-17, REL-12, F-07, §7); DECISIONS.md 1.9 (DEC-21, DEC-24, DEC-82, DEC-85, §9); PLAN.md 1.9 (§3, 2.1, 2.2); TEST_PLAN.md 1.1; ARCHITECTURE.md 1.1 (§8, §11); DATA_PROTECTION.md 1.1 (§5); DEPLOYMENT.md 1.1 (§4); FRONTEND_RESTRUCTURE.md §7; `frontend/e2e/README.md`; `CLAUDE.md`; README.md | SRS unchanged: the step meets requirements it already states |
| 2026-11-09 | PLAN step 2.1 (closing outsiders out) moved ahead of Phase 1, and Phase 1 narrowed to work tied to the owner's decisions (DEC-85). Monitoring moves to 6.1 and `scikit-image` to 6.3; four commits of role work move into 2.1; five commits are not brought. PLAN 1.1 corrected: the per-role dashboards are not built here, and `43335bc` is the dashboard panel, not the agent. A full merge of `integration/inshal` was simulated and refused (29 conflicting files; its migration 021 turns every viewer into a researcher) | Owner: keep private data private, and bring only what serves the owner's decisions | DECISIONS.md 1.8 (DEC-85, §9); PLAN.md 1.8 (§3, 1.1, 1.2, 2.1, 6.1, 6.3, §13); README.md | Not committed yet |
| 2026-11-09 | The documents of 9 November committed, with the owner's permission; not pushed. The frontend build passed again the same day: Smart App Control blocks it only now and then (TEST_PLAN.md §3, `CLAUDE.md`) | Owner asked for the commit | PLAN.md §12; DECISIONS.md (DEC-75); TEST_PLAN.md §3; `CLAUDE.md`; README.md | — |
| 2026-11-09 | Every missing project document written (DEC-84): ARCHITECTURE.md (the 60% report's design chapter as a start, widened to everything decided since, with the code's real state; frontend left out), FRONTEND_SPEC.md part 1, TEST_PLAN.md, DEPLOYMENT.md, DATA_PROTECTION.md, a pregnancy model card, a root README and CONTRIBUTING. The owner's description of the roles applied (DEC-82): veterinarians no longer see lab work; two new requirements, FR1.26 (the administrator views the app as any role) and FR7.34 (public visits counted, names only by consent). The frontend reference images withdrawn (DEC-83, replacing DEC-79). STATUS now counts 101 built, 92 partly, 129 not built, 36 not checked, 10 removed (368) | Owner asked for every missing document and described the roles | ARCHITECTURE.md, FRONTEND_SPEC.md, TEST_PLAN.md, DEPLOYMENT.md, DATA_PROTECTION.md, models/PREGNANCY_MODEL_CARD.md (all new); DECISIONS.md 1.7 (DEC-79, DEC-82 to DEC-84, §9, §10); SRS.md 2.6 (§2.3.1, Module 3 actors, FR1.26, FR7.34); STATUS.md 1.8 (§1, FR1.4, FR1.26, FR7.34, §8); PLAN.md 1.7 (§3, 2.1, 3.1, 4.1, 4.2, 4.4, 5.1, §12, §13); idea.md 2.5 (§6); README.md (tables, topic map); FRONTEND_RESTRUCTURE.md (note); `CLAUDE.md`; root `README.md` and `CONTRIBUTING.md` (new); `frontend/public/images/CREDITS.md` | User guides (after the new screens); a licence (owner and Eman); FRONTEND_SPEC.md part 2 (after the prototype) |
| 2026-11-05 | Found before pushing: `Eman-ik/ovulite` is public and this account can write to it. The earlier statement that the account was read-only was wrong and is corrected. Push held, and step 0.6 committed locally | The push would publish client data; the owner decides first | PLAN.md (§3, §13, §14); DECISIONS.md (§9); SECURITY_REVIEW.md; STATUS.md (§1, §6); `CLAUDE.md`; README.md | The owner's decision on the repository and the push (DECISIONS.md §9) |
| 2026-11-05 | PLAN step 0.6 done, which finishes Phase 0. `.github/workflows/test.yml` rewritten: it runs on this branch, the default branch and every pull request, with backend and ML tests, frontend checks and live API checks on a throwaway PostgreSQL. It has not run on GitHub, because the branch is not pushed; every command was run on a clean copy of the tracked files. STATUS now counts 102 built, 91 partly, 127 not built, 36 not checked, 10 removed (366). Corrected STATUS's "fresh clone" figures: 501 passed and 98 skipped, not 521 and 78 | Owner approved step 0.6 | STATUS.md 1.7 (§1, MAINT-5, MAINT-7, §7, §8); PLAN.md 1.6 (§3, 0.6, §13, §14); DECISIONS.md 1.6 (DEC-57, DEC-81, §9); RUNNING.md 1.3 (§5); README.md (table, topic map); `CLAUDE.md`; `backend/tests/e2e/README.md`, `make_qa_db.py`, `test_endpoints.py` | Running on GitHub needs the branch pushed, which waits for the owner's decision on the public repository. `deploy-prod.yml` is the owner's call |
| 2026-11-05 | PLAN step 0.5 committed, with the owner's permission; not pushed. The reference images, licensed photos, audit evidence and 60% report stayed out | Owner asked for everything up to 0.5 to be committed | STATUS.md (header, §2); PLAN.md (§3, §12); DECISIONS.md (DEC-75); README.md | Whether those four go into git is the owner's decision (DECISIONS.md §9) |
| 2026-11-05 | PLAN step 0.5 done. The dataset build reads the May 2026 insemination group correctly and links the 2 client-view rows, so `ai_records.csv` has 57 records instead of 59; of the 41 inseminations, 14 are pregnant, 5 not pregnant and 22 have no result. A separate rebuild matched `ovulite_dev`, which was left as it is. New `review/` folder: 308 questions for the vet team and the 22 inseminations with no result. The validation grew from 78 to 80 checks | Owner approved the rest of the step | STATUS.md 1.6 (§1, FR4.36, §5, §7, §8); PLAN.md 1.5 (§3, 0.5, 5.4, §13); DECISIONS.md 1.5 (DEC-57, §9); SRS.md 2.5 (OI-4); idea.md 2.4 (§2, §11); README.md (tables, topic map); `CLAUDE.md`; `review/` (new); `OVULITE_DATASETS/` (README, DASHBOARD_METRICS, DATA_DICTIONARY, DATA_VALIDATION_REPORT, WORKBOOK_COVERAGE, `ai_records.csv`, the audit files and reports, the build, validation, documentation and new review-list scripts) | The vet session and the 22 results are with the owner |
| 2026-11-05 | The documentation update and the first part of PLAN step 0.5 committed, with the owner's permission; not pushed. The grader evidence went with them. The reference images, licensed photos, audit evidence and 60% report stayed out | Owner said yes, so that the rest of step 0.5 stays separate | STATUS.md (§2, §8); PLAN.md (§3, §12); DECISIONS.md (DEC-75); dataset card; README.md | — |
| 2026-11-05 | First part of PLAN step 0.5: the datasets' status columns say "No result" instead of "Open" (546 cells in 4 files), so "Open" means not pregnant everywhere. New finding: 18 of the 22 inseminations with no result name no sire or technician (OI-4). PLAN's "136 review flags" corrected: 136 transfers carry flags, and the import report holds 289 questions | Owner chose the wording; the word had two meanings | DECISIONS.md 1.4 (DEC-80, §9); SRS.md 2.4 (DR-33, Appendix C, OI-4); idea.md 2.3 (§15); STATUS.md 1.5 (§5); PLAN.md 1.4 (§3, 0.5); README.md (table, topic map); `CLAUDE.md`; `OVULITE_DATASETS/` (README, DASHBOARD_METRICS, DATA_DICTIONARY, DATA_VALIDATION_REPORT, the build, validation and documentation scripts, 4 CSVs, the validation results and the dry-run report) | The rest of step 0.5. `.devdb`'s 22 old copies in `case_metadata` until its next rebuild |
| 2026-11-05 | Documents brought up to date, with no application code changed. Recorded: the grader evaluation and the owner's target, with the grader on hold (DEC-78, OI-19); the frontend paused, the design board rejected and the owner's references kept (DEC-79); whether the lab photographs embryos (OI-20), correcting the earlier statement that the embryo description needs lab photos. Corrected: the dataset card (stale since September, wrong links, a claim about the herd's breeds), the security review's states (P1, P2, P3 and P6 are done; the open ones are now scheduled in PLAN 2.5), old database paths and a deleted test in the schema proposal, STATUS §2 (branch tip, a worktree already removed), `backend/tests/README.md`, the pull request template. Evidence for the grader figures moved out of a temporary folder into the dataset card's folder. The 2 security items without a step (P7, P9) were added to PLAN 2.5. FR6.10 corrected from Built to Partly: the screen does not state the species. STATUS now counts 102 built, 90 partly, 128 not built, 36 not checked, 10 removed (366) | Owner: finish the documentation first; frontend and grader paused | DECISIONS.md 1.3 (DEC-78, DEC-79, §9); SRS.md 2.3 (OI-19, OI-20); idea.md 2.2 (§11); STATUS.md 1.4 (§1, §2, FR6.3, FR6.10, FR6.20, §6, §7, §8); PLAN.md 1.3 (§3, 2.5, 4.1, 4.4, 6.3, 6.5, §12, §13, §14); RUNNING.md 1.2 (§9); `dataset/external/` dataset card and `evaluation_2026-11-05/`; SCHEMA_PROPOSAL.md; SECURITY_REVIEW.md; FRONTEND_RESTRUCTURE.md (note); README.md (tables, topic map); `design-references/`; `CLAUDE.md`; `frontend/README.md`; `backend/tests/README.md`; `frontend/public/images/CREDITS.md`; `.github/pull_request_template.md` | ARCHITECTURE.md (step 3.1), the frontend specification (step 4.1), TEST_PLAN.md and user guides (Phase 7): not due yet. The 20-screen board is not on disk, so it is described only in DECISIONS §9 and PLAN 4.1 |
| 2026-11-05 | PLAN step 0.4 committed, with the owner's permission; not pushed | Owner said yes; that work was not yet saved in any commit | STATUS.md header; PLAN.md (§3, §12); DECISIONS.md (DEC-75); README.md | — |
| 2026-11-05 | Embryo description planned for after model training (FR6.20, DEC-77): one embryo by its ID, only from its saved records and model results, description only. The floating assistant stays removed. STATUS now counts 103 built, 89 partly, 128 not built, 36 not checked, 10 removed (366) | Owner wants this after training, not the canned chat | DECISIONS.md 1.2 (DEC-77, §9); SRS.md 2.2 (FR6.20, AT-57, UI-6, UC-10, BO-4); idea.md 2.1 (C11); PLAN.md 1.2 (6.5, §13); STATUS.md (FR6.20, §1); README.md | Not built. Needs PLAN 3.2, 6.2, 6.3 and embryo images from the lab |
| 2026-11-05 | PLAN step 0.4 done. Landing page cleared of everything invented or false; dead controls removed; planned modules hidden until built; general agent API, floating "Ovulite Assistant" and similar-image search deleted; the grading form that saved nothing removed. STATUS 1.3 counted 103 built, 89 partly, 127 not built, 36 not checked, 10 removed | Owner approved step 0.4 | DECISIONS.md (DEC-07, DEC-57, DEC-76, §9); STATUS.md 1.3 (§1, FR1.10, FR6.13, FR7.33, FR11.1, FR11.13, SEC-10, SEC-18, USE-13, MAINT-5, §6, §7, §8); PLAN.md (0.4, §3); README.md; `CLAUDE.md` (planned modules, landing page, chart colours, gotchas); `frontend/e2e/README.md`; `backend/Dockerfile` | FR7.33: public and viewer results pages (PLAN 5.1). USE-13: not audited control by control (Phase 4). SEC-18 remainder (PLAN 2.6) |
| 2026-11-05 | Checkpoint commit of PLAN steps 0.1 to 0.3, documents included, before step 0.4 deletes code. The audit evidence and the 60% report stay out of git for now | Owner gave permission; about 169 MB that a rollback point does not need | DECISIONS.md (DEC-75, §9); PLAN.md §12; STATUS.md header; README.md (table, Archive) | Whether those files go into git is the owner's decision (DECISIONS.md §9) |
| 2026-11-05 | PLAN step 0.3 done. No substitute database: the backend, Alembic and scripts refuse to run without `DATABASE_URL` (REL-11); one seed script for the development logins; demonstration Google login off unless enabled, with no button, and the real Google button repaired (FR1.23); exception text removed from model, quality-control, database-health and Google-token errors (SEC-18, FR6.19). STATUS 1.2 now counts 102 built, 89 partly, 128 not built, 36 not checked, 10 removed. New section here listing the three proposals and working records that were in this folder without an index entry | Owner approved step 0.3 and the index fix | DECISIONS.md 1.1 (DEC-57, DEC-74, §9); STATUS.md 1.2 (§1, FR1.23, FR6.19, REL-11, SEC-18, MAINT-5, §6, §7, §8); PLAN.md 1.1 (0.3, 2.6, 5.1, §3); RUNNING.md 1.1 (§4, §5, §8); README.md (table, proposals section, topic map); `CLAUDE.md` (Running it, logins, API gotchas, sign-up note); `backend/.env.example`, `frontend/.env.example`; `frontend/e2e/README.md`; `.github/workflows/test.yml` (seed step) | SEC-18 remainder: agent API (PLAN 0.4); uncaught `ValueError` text, request identifier on fixed messages, CORS on generic 500s (PLAN 2.6). FR1.23 remainder: contact details and reason on a Google sign-up (PLAN 5.1) |
| 2026-11-02 | PLAN step 0.2 done. Live checks split between `backend/tests/e2e/` (API) and `frontend/e2e/` (screens), replacing `scripts/smoke_test.py`; RUNNING.md written; Docker database bound to 127.0.0.1 with a root `.env.example`; the stale `qa-inshal` worktree and the two old database folders removed. Results: live API 15 passed and 35 known gaps, walkthrough 290 visits with 0 unexpected failures and 6 known gaps | Owner approved step 0.2, the QA split and the Docker change | RUNNING.md (new); DECISIONS.md (DEC-57 progress, DEC-58, DEC-65, §9); STATUS.md (MAINT-5, SEC-19, PORT-1, §7, §8); PLAN.md (step 0.2, §3, §12, §13); README.md (table, topic map); `CLAUDE.md` (Running it, Verification rules); `docker-compose.yml`, `docker-compose.prod.yml`, `.env.example`; `backend/pytest.ini`; `frontend/package.json`, `vite.config.ts`, `.gitignore`, `README.md` | — |
| 2026-11-01 | PLAN.md 1.0 written from the approved draft: eight phases, clean-up first, every step with requirements, approval and "done when"; progress log started (step 0.1 done) | Owner approved the sequence | PLAN.md (new); DECISIONS.md (DEC-57, §9); README.md (table, topic map); idea.md (related documents); STATUS.md (§8 points to the plan) | RUNNING.md (PLAN step 0.2) |
| 2026-11-01 | Obsolete files deleted (two retired loaders, six synthetic CSVs, seven unused model files, a stray timestamp file); two regression tests adjusted; `frontend/README.md` replaced. QA session: backend and frontend run against a copy of the development database, every role exercised through the API and every screen. STATUS 1.1 records the results (99 built, 90 partly, 130 not built, 36 not checked, 10 removed) | Owner: clean up first, then QA before planning | STATUS.md (1.1: 56 rows from QA, §7 tests, §8 clean-up); README.md (data table, this table); DECISIONS.md (DEC-31); `frontend/README.md`; two test files | PLAN.md, after the plan draft is approved. The `qa-inshal` worktree registration (needs the owner) |
| 2026-11-01 | Four merged local branches deleted; this folder now has `integration/ovulite-complete` checked out. Development database rebuilt inside the folder (`.devdb/`, port 15460, ignored by git): all 20 table counts match the committed import. Docs to be committed only when finalized and with permission | Owner: clean up, keep the database in this folder, commit nothing without permission | DECISIONS.md (DEC-56, DEC-60, DEC-64 superseded by DEC-65, §9, §10); STATUS.md §2, §5, §8; `CLAUDE.md` (Running it); README.md; `.gitignore` (`.devdb/`); `dev-env.ps1` and `.devdb/README.md` (both outside git) | The clean-up items in STATUS §8 that touch code or tests |
| 2026-11-01 | STATUS.md 1.0: all 365 SRS requirements with status and evidence (97 built, 86 partly, 120 not built, 52 not checked, 10 removed), checked against the development branch at `399bfd6` | Know the gap before planning | STATUS.md (new); SRS.md §1.1, DECISIONS.md header, idea.md related documents and README.md (table, topic map) now point to it | PLAN.md, after the plan draft is approved |
| 2026-11-01 | Work limited to this repository and folder (DEC-55). The SRS source "MS" now cites the archived QA report instead of a file outside the repository | Owner: use only this repo | DECISIONS.md (DEC-55, new open question); SRS.md §1.4; README.md | `CLAUDE.md` still documents the development database outside the folder (`../ovulite-devdb`), pending the open question in DECISIONS.md §9 |
| 2026-11-01 | DECISIONS.md 1.0: 43 decisions with date, author, where written and code status; items adopted without explicit confirmation; items waiting for a decision | Record why each document says what it says | DECISIONS.md (new); SRS.md §1.4 (source OD now points to it); idea.md (related documents, §14 pointer); README.md (table, rule step 1, topic map) | `CLAUDE.md` in this checkout predates DEC-01 (see the row below) |
| 2026-11-01 | Change rule, topic map and change log added; idea.md and SRS.md point to them | Owner: any change must appear in every document | README.md; idea.md and SRS.md (headers only) | — |
| 2026-11-01 | SRS 2.1: no new modules. Proposed Modules 12 and 13 withdrawn; clients and orders moved into Module 2, insemination into Module 4, the insemination rate into FR7.29, client reports into Module 10; state models renumbered §3.12 | Owner: do not add modules | SRS.md (2.1); README.md (module numbering, topic map). idea.md checked: it names no modules, so no change | — |
| 2026-11-01 | SRS 2.0 written from SRS 1.0, idea.md 2.0 and the amendments | Single requirements baseline | SRS.md; idea.md and README.md (links and status) | `CANONICAL_ET_DICTIONARY.md` and the code definition behind it need the changes in SRS Appendix B (generated from code; open issue OI-13) |
| 2026-11-01 | idea.md 2.0: one organization; viewer is an external prospective client with a public results page; insemination, client orders and the frozen embryo bank in scope; competitor section removed | Owner's decisions in review | idea.md | `OVULITE_DATASETS/` still uses "Open" for "no confirmed result" (built by its scripts; needs a data change with approval). This checkout's `CLAUDE.md` predates the one-organization rule; the integration branch's copy already has it, and the two meet when the docs are committed there |
| 2026-11-01 | Documentation restructured: earlier documents moved to archive/, research PDFs to research/, this index created | Single source of truth | README.md, archive/, research/ | — |
