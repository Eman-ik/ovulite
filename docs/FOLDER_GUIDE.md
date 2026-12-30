# What is in this folder

| | |
|---|---|
| **Status** | Current. A short guide to every folder of the project, for someone opening it for the first time. |
| **Version** | 1.7, 31 December 2026 (`demo_data/` holds the demonstration's records of 28 December, DEC-207). 1.6, 20 December 2026 (`demo_data/` holds the demonstration's records of 20 December, DEC-196). 1.5, 20 December 2026 (`complete_dataset/`, the branch's lead, 68 tables and 72 migrations, the order flow, what is on the developer's computer). 1.4, 4 December 2026 (`demo_data/`: the demonstration's database and models, cleaned, DEC-166). 1.3, 3 December 2026 (`sample_csv/` holds the sample rebuilt that night, DEC-163). 1.2, 3 December 2026 (`sample_csv/` on GitHub; the demonstration's model of DEC-162). 1.1, 3 December 2026 (the handover: the branch to use, Matching, the screen guide and brief, the evidence, what stays off GitHub). 1.0, 25 November 2026 |
| **Owner** | Inshal Zafar |

Ovulite is a web application for a cattle IVF and embryo-transfer programme: a React screen, a FastAPI server, a
PostgreSQL database and a Python machine-learning part. How it is built is in [ARCHITECTURE.md](ARCHITECTURE.md); how to
run it is in [RUNNING.md](RUNNING.md); what is handed over is in [HANDOVER.md](HANDOVER.md).

## Before you start: the branch

The project is on GitHub as `Eman-ik/ovulite`, branch **`integration/ovulite-complete`**. GitHub still opens another
branch first (`feat/admin-laboratory-ordinal-grading`, last changed 15 October 2026): it is more than 200 commits behind
and lacks most of what is described here. Check out `integration/ovulite-complete`. Every push to it runs the checks in
`.github/` on GitHub.

The repository is **public**, by the team's choice: anyone can read it. Nothing with a real email address, phone number or
password goes on it.

## The folders

| Folder or file | What it holds |
|---|---|
| `backend/` | The server (FastAPI, SQLAlchemy, PostgreSQL) and its tests |
| `frontend/` | The screens (React 19, TypeScript, Vite, Tailwind) and the checks run in a browser |
| `ml/` | The pregnancy model, the embryo grader, quality control and the analytics calculations |
| `docs/` | Every document: requirements, design, decisions, tests, running, deployment and the evidence of each test run |
| `OVULITE_DATASETS/` | The programme's records as CSV files, built from its workbook, with their dictionary and checks |
| `complete_dataset/` | Every record as 25 CSV files: 2,515 transfers and everything joined to them ([its README](../complete_dataset/README.md), DEC-194). To read, not to load |
| `demo_data/` | The demonstration's database of 28 December, cleaned (placeholder email addresses and phones, a few neutral names, every password `ovulite2026`), its models and its graded images, with a loader that puts them into an empty database: a development copy then shows what the demo shows ([its README](../demo_data/README.md), DEC-166, DEC-196, DEC-207) |
| `sample_csv/` | The demonstration's records of 3 December as 27 CSV files, to read: 2,515 transfers (the programme's 931 and 1,584 samples, ET 2001 to 3584, rebuilt on 3 December at about 55% pregnant, DEC-163), as the demonstration holds them. Nothing loads them: every screen reads the database |
| `scripts/` | Starting, backing up and restoring the demonstration, its rehearsal and its labelled model (`train_demo_model.py`), starting a test copy, measuring speed |
| `outputs/` | The reports of two experiments: the pregnancy models and the literature assistant |
| `deploy/` | The web server's settings for a real installation (Caddy, with the security headers the browser checks use) |
| `.github/` | The checks that run on GitHub on every push |
| `docker-compose.yml`, `docker-compose.demo.yml`, `docker-compose.prod.yml`, `docker-compose.literature.yml` | How the parts run together in containers: development, the demonstration, a real installation, the literature model |
| `Jenkinsfile` | Eman's Selenium pipeline (DEC-63); kept as it is |
| `CLAUDE.md` | Working notes for whoever changes the code: the rules each part keeps and the mistakes already made once |
| `README.md`, `CONTRIBUTING.md`, `.env.example` | The project's front page, how to contribute, and the settings a server needs (no real values) |
| `.claude/` | One file: how the code editor's preview starts the app |

## Inside `backend/`

| Folder | What it holds |
|---|---|
| `app/api/` | The web addresses the screens call, one file per subject (transfers, embryos, quality control, matching, ...) |
| `app/services/` | The rules: what may be saved, what is refused, how each figure is counted. A client's order is followed by the files named `order_*` ([ARCHITECTURE.md](ARCHITECTURE.md) §4) |
| `app/models/`, `app/schemas/` | The 68 database tables, and the shape of each request and answer |
| `app/auth/`, `app/middleware/` | Sign-in, roles and passwords; errors, rate limits and double-submission |
| `alembic/versions/` | The 72 steps that build the database, in order (the last: `072_order_tracking`) |
| `tests/` | `unit`, `integration`, `regression`, `acceptance` and `e2e` (against a running copy) |
| `scripts/` | The import of the records, the development accounts, the papers |
| `resources/literature_seed/` | The 60 open-licence papers of the literature assistant |

## Inside `frontend/`

`src/features/` holds the screens, one folder per subject: dashboard, activity, animals, recipients, farms, orders,
opu, lab, embryos, treatments, transfers, pregnancy, insemination, matching, quality, ai (pregnancy estimate, embryo
grading, model performance), analytics, assistant, reports, data-import, settings, auth and landing.
`src/components/` holds the pieces they share, `src/lib/` the small helpers, `src/app/` the menu and the routes.

`e2e/` holds the checks run in a real browser: `walkthrough.mjs` opens every screen as every role, `journeys.mjs` does
each role's work from start to finish, `a11y.mjs` and `contrast.mjs` check accessibility, `load.mjs` the time each home
takes, and `usability-checks.mjs` and `dead-controls.mjs` read the screens' source. What every screen does, who opens it
and how it is tested: [SCREEN_GUIDE.md](SCREEN_GUIDE.md).

## Inside `ml/`

| Folder | What it holds |
|---|---|
| `pregnancy_prediction/`, `train_pipeline.py`, `predict.py` | Training, testing and using the pregnancy model |
| `grading/` | The embryo grader: 36 measurements of the picture and an SVM, poor (grade 3) or usable (grades 1 and 2) |
| `qc/` | Quality control: robust z-score, EWMA and CUSUM, Isolation Forest |
| `analytics/` | The calculations behind the analysis pages |
| `tests/` | The checks of the machine-learning part |

## Inside `docs/`

| Folder | What it holds |
|---|---|
| `evidence/` | Each test run's logs and reports, and every screen as each role saw it (`full-check-2026-12-02/SCREENS.md`) |
| `dataset/` | The programme's workbook (`ET Summary.ods`), the cleaned CSV the model is trained from, the embryo pictures' archive, and the cards of two published image sets |
| `models/` | The pregnancy model's card |
| `review/` | The vet team's questions on the records, and what is still to be recorded |
| `research/` | Two background papers (PDF) |
| `demo/` | A file the demonstration imports twice, to show a repeated file is noticed |
| `archive/` | Earlier documents, kept for their history only |

## Documents to read first

| Question | Document |
|---|---|
| What is it, and for whom? | [idea.md](idea.md) |
| What must it do? | [SRS.md](SRS.md) |
| What is built, and what is not? | [STATUS.md](STATUS.md) |
| What is handed over, and what is left? | [HANDOVER.md](HANDOVER.md) |
| What does each screen do, and who sees it? | [SCREEN_GUIDE.md](SCREEN_GUIDE.md); for a new frontend, [FRONTEND_BRIEF.md](FRONTEND_BRIEF.md) |
| Why was each thing decided? | [DECISIONS.md](DECISIONS.md) |
| How was it tested? | [TEST_PLAN.md](TEST_PLAN.md), [CHECKING.md](CHECKING.md), the last runs: [evidence/handover-2026-12-02](evidence/handover-2026-12-02/EVIDENCE.md) and [screens-2026-12-03](evidence/screens-2026-12-03/EVIDENCE.md) |
| How is the demonstration given? | [DEMO_SCRIPT.md](DEMO_SCRIPT.md) |
| How good are the models? | [models/PREGNANCY_MODEL_CARD.md](models/PREGNANCY_MODEL_CARD.md), [the grader's card](dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md) |

## On the developer's computer only, not on GitHub

| Folder | Why it is left out |
|---|---|
| `.work/` | Temporary files of the development: logs, trial scripts, screenshots |
| `.devdb/`, `backups/`, `uploads/` | The development database, the demonstration's backups and uploaded pictures |
| `.env.demo`, `.devdb/*.pw`, `dev-env.ps1` | Passwords, and the script that reads them into a PowerShell window |
| `ml/artifacts/` | The trained models: the pregnancy model in use and the embryo grader. A new copy of the project has none: `demo_data/load_data.ps1` copies the demonstration's (DEC-166); the grader cannot be trained again ([RUNNING.md](RUNNING.md) §9), and no model is retrained without the owner |
| `frontend/node_modules/`, `backend/venv/` | Installed packages; they are installed again from the lists in the project |
| `docs/Blastocystimages/` | The published embryo pictures, unpacked from the archive in `docs/dataset/` |

## About the records shown in the demonstration

The demonstration holds the programme's 931 transfers and, beside them, sample records made for showing the whole
system ([DECISIONS.md](DECISIONS.md), DEC-147): transfers with an ET number of 2001 or more (2,515 transfers in all in
its clean backup of 3 December: 1,584 samples rebuilt like the programme's at about 55% pregnant, grades 1, 2 and 3, DEC-163), and 30
sample evaluations of 3 December for Matching. A rate shown
there is not the programme's result.

The pregnancy model in use was not trained on the sample records (DEC-148 says what was measured with them). The
demonstration alone estimates and ranks with a model trained on sample and real records together (DEC-157; since 3 December
on every row, DEC-162): every estimate it gives says so and is experimental, it is never the model in use, and it is kept outside `ml/artifacts/`.
