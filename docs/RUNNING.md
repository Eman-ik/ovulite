# Running Ovulite

| | |
|---|---|
| **Status** | Current. How to set up, run and check Ovulite from this folder alone (DEC-55). |
| **Version** | 1.27, 31 December 2026 (`demo_data/` brought up to 28 December, DEC-207). 1.26, 20 December 2026 (`demo_data/` brought up to date, DEC-196). 1.25, 20 December 2026 (the format check, Docker migrating on start, the latest import report, the demo's release). 1.24, 4 December 2026 |
| **Applies to** | Branch `integration/ovulite-complete`. Commands are for **Git Bash** on Windows, run from the repository root unless a step says otherwise; PowerShell equivalents are noted where they differ. |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation). |

---

## Contents

1. [What you need](#1-what-you-need)
2. [First-time setup](#2-first-time-setup)
3. [The development database](#3-the-development-database)
4. [Run the backend and frontend](#4-run-the-backend-and-frontend)
5. [Check your work](#5-check-your-work)
6. [Docker (alternative)](#6-docker-alternative)
7. [Optional: literature assistant](#7-optional-literature-assistant)
8. [Troubleshooting](#8-troubleshooting)
9. [Optional: grading images and measurements](#9-optional-grading-images-and-measurements)

---

## 1. What you need

| Tool | Version used | Notes |
|---|---|---|
| Python | 3.14 (Docker image: 3.11) | For the backend and ML |
| Node.js | 24 (22 or later) | For the frontend and the screen walkthrough |
| PostgreSQL | 17, installed at `C:/Program Files/PostgreSQL/17/bin` | Only its programs are used; the project's database lives in `.devdb/` |
| Chrome or Edge | Any current version | For the screen walkthrough (`frontend/e2e/`) |
| Git Bash | — | For the commands below |

Docker is optional (§6); Docker Desktop does not start in every environment.

## 2. First-time setup

```bash
git checkout integration/ovulite-complete

# Backend and ML
cd backend
python -m venv venv
./venv/Scripts/pip install -r requirements.txt -r ../ml/requirements.txt
cd ..

# Frontend
cd frontend && npm install && cd ..
```

## 3. The development database

The development database is a PostgreSQL 17 cluster inside this folder, in **`.devdb/`** (port **15460**,
127.0.0.1 only). The whole folder is ignored by git, so its data and passwords are never committed. It holds the
import of the programme's workbook (931 transfers). After pulling a new migration, back the database up and run
`./venv/Scripts/python.exe -m alembic upgrade head` from `backend/` (§4's two variables set): the app refuses to start on a
database whose migration it does not expect. `.devdb/README.md`, written when the cluster is built, repeats the
details for that machine.

**The demonstration's records instead.** `demo_data/load_data.ps1` puts the demonstration's database of 28 December (2,544 transfers and 71 client orders, cleaned of email addresses, phones and passwords), its models and its graded images into a new, empty database of any PostgreSQL 17 server; if the code has a newer migration, upgrade it before starting on it: [demo_data/README.md](../demo_data/README.md) (DEC-166, DEC-196, DEC-207).

### Start and stop an existing cluster

```bash
PG="/c/Program Files/PostgreSQL/17/bin"; D="$(pwd)/.devdb"
"$PG/pg_ctl.exe" -D "$D/pgdata" -l "$D/server.log" -o "-p 15460 -c listen_addresses=127.0.0.1" -w start > "$D/pg_ctl.log" 2>&1
"$PG/pg_isready.exe" -h 127.0.0.1 -p 15460
"$PG/pg_ctl.exe" -D "$D/pgdata" stop
```

Never pipe the `start` command into another program (§8).

### Build it from scratch

Only this repository is needed. Passwords are generated into `.devdb/admin.pw` and `.devdb/app.pw`; keep them out of
chat and out of git.

```bash
PG="/c/Program Files/PostgreSQL/17/bin"; D="$(pwd)/.devdb"; mkdir -p "$D/reports"
for f in admin.pw app.pw; do backend/venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(24), end='')" > "$D/$f"; done

# 1. Cluster, started on 15460
"$PG/initdb.exe" -D "$D/pgdata" -U ovulite_admin -A scram-sha-256 -E UTF8 --no-locale --pwfile="$D/admin.pw"
"$PG/pg_ctl.exe" -D "$D/pgdata" -l "$D/server.log" -o "-p 15460 -c listen_addresses=127.0.0.1" -w start > "$D/pg_ctl.log" 2>&1

# 2. Role and database
PGPASSWORD="$(cat "$D/admin.pw")" "$PG/psql.exe" -h 127.0.0.1 -p 15460 -U ovulite_admin -d postgres \
  -c "CREATE ROLE ovulite_dev LOGIN PASSWORD '$(cat "$D/app.pw")';" -c "CREATE DATABASE ovulite_dev OWNER ovulite_dev;"

# 3. Schema, the organization and the first administrator, then the import (run it twice: the second inserts nothing)
cd backend
export ENVIRONMENT=development DATABASE_URL="postgresql://ovulite_dev:$(cat ../.devdb/app.pw)@127.0.0.1:15460/ovulite_dev"
./venv/Scripts/python.exe -m alembic upgrade head
./venv/Scripts/python.exe -c "from app.database import SessionLocal; from app.api.auth import ensure_default_organization, ensure_default_admin; db = SessionLocal(); ensure_default_organization(db); ensure_default_admin(db); db.commit()"
./venv/Scripts/python.exe scripts/import_ovulite_datasets.py --database-url "$DATABASE_URL" --commit --report-dir ../.devdb/reports
./venv/Scripts/python.exe scripts/import_ovulite_datasets.py --database-url "$DATABASE_URL" --commit --report-dir ../.devdb/reports/second_run
cd ..
```

Check the table counts in `.devdb/reports/` against the latest report in `OVULITE_DATASETS/_audit/import_runs/`.

## 4. Run the backend and frontend

```bash
# Terminal 1: backend on 8000. Both variables are required (§8).
cd backend
ENVIRONMENT=development DATABASE_URL="postgresql://ovulite_dev:$(cat ../.devdb/app.pw)@127.0.0.1:15460/ovulite_dev" \
  ./venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2: frontend on 5174
cd frontend && npm run dev
```

PowerShell: `. .\dev-env.ps1` in the repository root sets `DATABASE_URL`, `SECRET_KEY` and `ENVIRONMENT` for the
session (the file is ignored by git).

Open http://localhost:5174 and sign in as **admin / ovulite2026** (the development administrator). `/auth/login` takes
form-encoded fields, not JSON. The other development logins (`lab_tech`, `et_tech`, `test_vet`, `researcher`,
`test_viewer`, same password) are added by `scripts/seed_dev_accounts.py`, run from `backend/` with the same two
variables. Re-running it adds only what is missing, and it refuses `ENVIRONMENT=production`. The e2e checks create
their own accounts in the QA database (§5).

**Sessions (PLAN 2.5).** Open the app at **http://localhost:5174**, not 127.0.0.1: the sign-in cookie belongs to the
API's address, `localhost:8000`, and a page on another site cannot use it. A session ends after 30 minutes without
activity (`OVULITE_IDLE_TIMEOUT_MINUTES`; `scripts/start-qa-app.ps1 -IdleTimeoutMinutes 2` to watch it), and ten failed
sign-ins in a minute from this computer pause sign-in here for a minute. The scripts in `backend/scripts` that open a
database take it from `DATABASE_URL` (or `--database-url`); the API audit scripts from `OVULITE_AUDIT_DATABASE_URL`.

## 5. Check your work

To see the app as a user does, on a copy of the data with a login per role, run `.\scripts\start-qa-app.ps1` and follow [CHECKING.md](CHECKING.md). Today's results of every check are in [TEST_PLAN.md §3](TEST_PLAN.md#3-where-it-stands).

| Check | Command | Notes |
|---|---|---|
| Backend tests | `cd backend && ./venv/Scripts/python.exe -m pytest tests` | In memory (SQLite), with a throwaway file for the app's own engine, whatever `DATABASE_URL` your shell has; every temporary file the suite makes, pytest's `tmp_path` included, goes in `backend/.test-tmp/` (ignored), never the system temp folder (DEC-93), so run one suite at a time; about 10 minutes; the live e2e checks are skipped |
| ML tests | `backend/venv/Scripts/python.exe -m pytest ml/tests` | |
| Python format and unused code | `backend/venv/Scripts/python.exe -m pip install flake8`, then `backend/venv/Scripts/python.exe -m flake8` | From the repository root; the settings are in `.flake8` (DEC-195) |
| Frontend type check | `cd frontend && npx tsc -p tsconfig.app.json --noEmit` | Plain `npx tsc --noEmit` checks nothing in this repository |
| Frontend lint | `cd frontend && npm run lint` | |
| Dead controls, usability | `cd frontend && npm run check:controls && npm run check:usability` | A button that does nothing, a required field with no mark, a screen that hides its failure |
| Frontend build | `cd frontend && npx vite build` | Catches JSX structure errors the type check misses |
| Live API checks, every role | `backend/tests/e2e/README.md` | Need the QA copy of the database and a running backend |
| Screen walkthrough, every screen and role | `frontend/e2e/README.md` | Run after the live API checks |
| User journeys, every role | `cd frontend && npm run e2e:journeys` | One person's work from start to finish in a real browser; creates the QA logins it needs ([CHECKING.md §4](CHECKING.md#4-let-the-computer-check-it)). The idle sign-out journey runs when the app was started with `-IdleTimeoutMinutes 2`; the throttling journey runs last and pauses sign-in from this computer for a minute |
| User journeys with no internet | `cd frontend && OVULITE_E2E_OFFLINE=1 npm run e2e:journeys` | The same journeys with the browser reaching no site but this machine (DEC-159): the app must need none |
| Performance, PER-1 to PER-4 | `backend/venv/Scripts/python.exe scripts/measure_performance.py --url http://127.0.0.1:8000 --seconds 300` | Against the QA app only (it writes estimates and grading results, and refuses any other database); PER-8's workload; prints the table and keeps every request's time in `.work/` |
| Browser checks without building here | `gh run download <run id> -n frontend-dist -D .work/frontend-dist`, then `node frontend/e2e/serve-dist.mjs .work/frontend-dist` | When this machine cannot build the frontend (Windows blocked the build tool's native file on 16 November): CI keeps each build for a week; serve it on port 5174 in place of the dev server, then run the walkthrough and journeys as usual |
| Browser checks beside the demo stack | Build with `VITE_API_URL=http://localhost:8010 npx vite build --outDir ../.work/dist-qa`, serve it with `OVULITE_DIST_PORT=5175 node frontend/e2e/serve-dist.mjs .work/dist-qa`, run the backend on the QA copy on port 8010, then `OVULITE_E2E_APP=http://localhost:5175 OVULITE_E2E_API_PORT=8010 node e2e/journeys.mjs` | The demo stack holds 5174 and 8000 and stays up (Phase 4a, 21 November); the API's CORS allows 5175 and 5176 |

The live checks write records, so they run only against **`ovulite_qa`**, a copy made by
`backend/tests/e2e/make_qa_db.py`; they refuse to run against `ovulite_dev`. A check of something not built yet is
listed as a **known gap** with the PLAN step that fixes it.

**CI.** `.github/workflows/test.yml` runs these checks, except the browser ones, on every pull request and on every push to
this branch and the default branch; [STATUS.md §7](STATUS.md#7-tests-ci-and-build) has its results. A clean copy has no
trained models or unpacked images, so it skips the tests that need them.

## 6. Docker (alternative)

```bash
cp .env.example .env        # then change the passwords; .env is ignored by git
docker compose up --build   # the backend brings its database to the code's migration when it starts
```

| Service | Address |
|---|---|
| Frontend | http://localhost:5174 |
| Backend | http://localhost:8000 |
| PostgreSQL | 127.0.0.1 on `POSTGRES_HOST_PORT` (default 5432; this machine's own PostgreSQL service also uses 5432, so set another port here) |

The Docker database starts empty: import the workbook with `scripts/import_ovulite_datasets.py` inside the backend
container. `docker-compose.prod.yml` adds a TLS front end (Caddy); `docker-compose.literature.yml` adds the local
language model (§7).

### The demo stack

For the demo (DEC-107), one command runs everything in Docker on this laptop, with real data and a login per role. Stop the development servers first (ports 8000 and 5174).

```powershell
scripts\demo.ps1 start    # the demo as built: its containers, nothing rebuilt or migrated (release 0.11.0)
scripts\demo.ps1 up -Build     # build from the code checked out now, start, import the datasets once, add logins
scripts\demo.ps1 reset -Build  # back to a clean demo, built again (the literature model stays downloaded)
scripts\demo.ps1 down     # stop; the data stays
scripts\demo.ps1 status
scripts\demo.ps1 backup   # the database, its uploads folder and a manifest, into backups\demo\<time>\
scripts\demo.ps1 restore -From backups\demo\<time>   # put that backup back exactly
```

A restore refuses a dump whose SHA-256 differs from its manifest and fails if any counted table differs afterwards. The rehearsal is a backup, `backend\venv\Scripts\python.exe scripts\demo_rehearsal.py` (the demo as each role, pass or FAIL per step), then a restore; the demo itself is [DEMO_SCRIPT.md](DEMO_SCRIPT.md). The backend runs with this laptop's UTC offset (`TZ`, set by the script), so its "today" is the browser's.

**Without the internet** (DEC-159): the demo needs none. Screens, server, database, the models and the literature model are on the laptop, and the fonts are in the app. Only the WhatsApp link, email and Google sign-in need it.

The app is at http://localhost:5174. The logins are `admin`, `demo_lab`, `demo_vet`, `demo_research` and `demo_viewer`; their passwords are generated into `.env.demo` (git-ignored) on the first `up`: the administrator's is `DEMO_ADMIN_PASSWORD`, the viewer's `DEMO_VIEWER_PASSWORD`, the staff's `DEMO_STAFF_PASSWORD`. The stack runs in production mode and does not touch `.devdb`.

## 7. Optional: literature assistant

The assistant answers from openly licensed papers; 60 are in `backend/resources/literature_seed/`. `backend/scripts/seed_literature.py` loads them (only what is missing; `scripts/demo.ps1` runs it, and the `.devdb`
database holds them since 18 November), as does **Load 60-paper licensed starter corpus** on the page. Answers are generated only when a local model runtime is available
(Ollama with `qwen2.5:1.5b`; `docker-compose.literature.yml` runs one). Without it the assistant returns the retrieved
passages.

Docker runs on this machine since 17 November (the demo stack above runs the model in Docker). Without Docker, the local runtime is the way to try it. Everything stays inside the
project, in `.runtime/literature/` (ignored by git):

```powershell
cd backend
.\venv\Scripts\python.exe scripts\bootstrap_literature_runtime.py   # fetches llama.cpp and a public Qwen model, recording hashes
.\scripts\start_literature_runtime.ps1                                 # serves it on 127.0.0.1:8012
```

Then start the backend with `LITERATURE_RAG_ENABLED=true` and `LITERATURE_GENERATION_PROVIDER=llama_cpp`.
`scripts/smoke_literature_rag.py` asks it a few questions on a throwaway database and saves what it answered in
`outputs/`. `scripts/build_literature_corpus.py` rebuilds the bundled papers from Europe PMC.

## 8. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| The backend refuses to start: "DATABASE_URL is not set" | Set `DATABASE_URL` as in §4. There is no fallback database. |
| Start-up fails: `could not translate host name "db"` | The address names the Docker host outside Docker. Use the address in §4. |
| Start-up fails: `connection refused` on port 15460 | The development database is not running. Start it (§3). |
| The backend refuses to start: "ENVIRONMENT must be one of …" | Set `ENVIRONMENT=development`. |
| PostgreSQL: `could not bind IPv4 address "127.0.0.1": Permission denied` | The port is in a range Windows reserves (they change after a reboot). Check `netsh interface ipv4 show excludedportrange protocol=tcp` and use a port below 49152; the project uses 15460. |
| A shell hangs after `pg_ctl … start` | Its output was piped into another program; on Windows the pipe stays open. Redirect to a file instead (§3). Stopping that shell also stops the server. |
| git: `Filename too long` | Paths over 260 characters (often under `node_modules`). Use `git -c core.longpaths=true …`. |
| An API list returns 422 | `page_size` is capped at 100; the frontend uses `fetchAllPages()` in `src/lib/api.ts`. |
| `localhost` does not answer but `127.0.0.1` does | `localhost` resolved to IPv6 while the server listens on IPv4; browsers usually cope, command-line tools may not. |

## 9. Optional: grading images and measurements

Since 18 November the grader answers poor or usable (option A, DEC-107 step 14). Its model lives in
`ml/artifacts/grading/option_a_v1/`, which git ignores: it was trained once by `python -m ml.grading.train_option_a`
(which refuses a second run) in the demo stack's Linux image, with this folder mounted, because Smart App Control
blocked scikit-image here at the time. Grading an image needs the images only to test; serving needs scikit-image.
The commands below are for repeating the evaluation in the
[dataset card](dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md).

```bash
# The 482 images, unpacked from the tracked archive. The folder is ignored by git.
backend/venv/Scripts/python.exe -c "import zipfile; zipfile.ZipFile('docs/dataset/Blastocystimages.zip').extractall('docs/Blastocystimages')"

# This project's 36 measurements of each image, into ml/artifacts/grading/extracted/ (also ignored by git)
backend/venv/Scripts/python.exe -m ml.grading.extract_all_features
```
