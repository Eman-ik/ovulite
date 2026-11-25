# What is in this folder

| | |
|---|---|
| **Status** | Current. A short guide to every folder of the project, for someone opening it for the first time. |
| **Version** | 1.0, 25 November 2026 |
| **Owner** | Inshal Zafar |

Ovulite is a web application for a cattle IVF and embryo-transfer programme: a React screen, a FastAPI server, a
PostgreSQL database and a Python machine-learning part. How it is built is in [ARCHITECTURE.md](ARCHITECTURE.md); how to
run it is in [RUNNING.md](RUNNING.md).

## The folders

| Folder | What it holds |
|---|---|
| `backend/` | The server (FastAPI, SQLAlchemy, PostgreSQL) and its tests |
| `frontend/` | The screens (React 19, TypeScript, Vite, Tailwind) and the checks run in a browser |
| `ml/` | The pregnancy model, the embryo grader, quality control and the analytics calculations |
| `docs/` | Every document: requirements, design, decisions, tests, running and deployment |
| `OVULITE_DATASETS/` | The programme's records as CSV files, built from its workbook, with their dictionary and checks |
| `scripts/` | Starting and backing up the demonstration, starting a test copy, measuring speed |
| `outputs/` | The reports of two experiments: the pregnancy models and the literature assistant |
| `deploy/` | The web server's settings for a real installation |
| `.github/` | The checks that run on GitHub on every push |
| `docker-compose*.yml`, `Jenkinsfile` | How the parts are run together in containers |

## Inside `backend/`

| Folder | What it holds |
|---|---|
| `app/api/` | The web addresses the screens call, one file per subject (transfers, embryos, quality control, ...) |
| `app/services/` | The rules: what may be saved, what is refused, how each figure is counted |
| `app/models/`, `app/schemas/` | The 63 database tables, and the shape of each request and answer |
| `app/auth/`, `app/middleware/` | Sign-in, roles and passwords; errors, rate limits and double-submission |
| `alembic/versions/` | The 54 steps that build the database, in order |
| `tests/` | `unit`, `integration`, `regression`, `acceptance` and `e2e` (against a running copy) |
| `scripts/` | The import of the records, the demonstration's accounts, the papers |
| `resources/literature_seed/` | The 60 open-licence papers of the literature assistant |

## Inside `frontend/src/`

`features/` holds the screens, one folder per subject: dashboard, animals, opu, lab, embryos, transfers, pregnancy,
insemination, orders, farms, quality, ai, analytics, assistant, reports, data-import, settings, auth and landing.
`components/` holds the pieces they share, `lib/` the small helpers, `app/` the menu and the routes.
`frontend/e2e/` opens every screen as every role and checks it.

## Inside `ml/`

| Folder | What it holds |
|---|---|
| `pregnancy_prediction/`, `train_pipeline.py`, `predict.py` | Training, testing and using the pregnancy model |
| `grading/` | The embryo grader: 36 measurements of the picture and an SVM, poor or usable |
| `qc/` | Quality control: robust z-score, EWMA and CUSUM, Isolation Forest |
| `analytics/` | The calculations behind the analysis pages |

## Documents to read first

| Question | Document |
|---|---|
| What is it, and for whom? | [idea.md](idea.md) |
| What must it do? | [SRS.md](SRS.md) |
| What is built, and what is not? | [STATUS.md](STATUS.md) |
| Why was each thing decided? | [DECISIONS.md](DECISIONS.md) |
| How was it tested? | [TEST_PLAN.md](TEST_PLAN.md), [CHECKING.md](CHECKING.md) |
| How good are the models? | [models/PREGNANCY_MODEL_CARD.md](models/PREGNANCY_MODEL_CARD.md), [the grader's card](dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md) |

## On the developer's computer only, not part of the project

| Folder | Why it is left out |
|---|---|
| `.work/` | Temporary files of the development: logs, trial scripts, screenshots |
| `.devdb/`, `backups/`, `uploads/` | The database, its backups and uploaded pictures |
| `.env.demo`, `.devdb/*.pw` | Passwords |
| `frontend/node_modules/`, `backend/venv/` | Installed packages; they are installed again from the lists in the project |
| `docs/Blastocystimages/` | The published embryo pictures, unpacked from the archive in `docs/dataset/` |

## About the records shown in the demonstration

The demonstration holds the programme's 931 transfers and, beside them, sample records made for showing the whole
system ([DECISIONS.md](DECISIONS.md), DEC-147): transfers with an ET number of 2001 or more. A rate shown there is not the
programme's result. No model in use or proposed was trained on the sample records
(DEC-148 says what was measured with them).
