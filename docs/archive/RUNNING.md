# Running Ovulite locally (Windows)

This guide follows the sequence that was used on 2026-10-18 to run the `integration/inshal` branch end to end:
Postgres → migrations → backend → data → model → frontend.
It also works on `feat/admin-laboratory-ordinal-grading`. Differences are noted where they matter.

Commands are for **PowerShell**, run from the repository root (`ovulite\`) unless a step says otherwise.

---

## 0. What you need

| Tool | Version | Notes |
|---|---|---|
| Python | 3.11 or 3.12 recommended (CI uses 3.11) | 3.14 also ran this project on this machine |
| Node.js | 20+ | 24 works |
| PostgreSQL | 15+ | Runs on your machine (not in Docker). 17 is installed here. |
| Git | any | |

You also need the password of your Postgres superuser (`postgres`) for the one-time database setup.

---

## 1. Get the code and pick a branch

```powershell
git fetch origin
git checkout integration/inshal   # Inshal's Module 0/7 work (auth hardening, monitoring)
# or stay on feat/admin-laboratory-ordinal-grading for the earlier code
```

---

## 2. Create the database (one time)

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE ROLE ovulite LOGIN PASSWORD 'ovulite_dev_password' CREATEDB;"
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -h 127.0.0.1 -c "CREATE DATABASE ovulite OWNER ovulite;"
```

**Brand-new database only.** Create Alembic's version table with a wider column first. Without this, migrations stop at
`002` with *"value too long for type character varying(32)"*. This is a known repo bug: the revision id is 34 characters.

```powershell
$env:PGPASSWORD = "ovulite_dev_password"
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U ovulite -h 127.0.0.1 -d ovulite -c "CREATE TABLE alembic_version (version_num VARCHAR(64) NOT NULL PRIMARY KEY);"
```

If the `ovulite` database already exists with data, skip this step and go straight to step 4.

---

## 3. Python environment (one time)

```powershell
cd backend
python -m venv venv
.\venv\Scripts\python.exe -m pip install --upgrade pip
.\venv\Scripts\python.exe -m pip install -r requirements.txt -r ..\ml\requirements.txt pytest httpx
cd ..
```

- **ML packages are a separate install.** `backend/requirements.txt` has them commented out, so `ml/requirements.txt` is
  required for prediction, grading, QC, analytics and monitoring.
- **`torch` is the big download.** It's only needed for embryo grading. Remove the `torch`/`torchvision` lines from your
  install if you don't need grading.
- **Activation may be blocked.** If PowerShell refuses `Activate.ps1`, you don't need it: call
  `.\venv\Scripts\python.exe` directly, as this guide does.

---

## 4. Environment variables (every new terminal)

The backend does **not** read any `.env` file, so set these in each PowerShell window before running backend or ML commands.

```powershell
$env:DATABASE_URL = "postgresql://ovulite:ovulite_dev_password@127.0.0.1:5432/ovulite"
$env:SECRET_KEY   = "paste-a-64-char-hex-key-here"   # python -c "import secrets; print(secrets.token_hex(32))"
$env:ENVIRONMENT  = "development"
```

- **`DATABASE_URL` is not optional.** If it's unset, or points at `@db:5432`, the backend silently uses an **empty
  SQLite file** (`backend/ovulite_local.db`). The app then starts fine but shows no data.
- **Keep `SECRET_KEY` the same between restarts.** If it changes, everyone has to log in again. If it's unset, a
  development placeholder is used and a warning is logged.
- **Save typing:** put these three lines in a file such as `dev-env.ps1` (it's not loaded automatically) and run
  `. .\dev-env.ps1` in each new terminal.

---

## 5. Create the tables (one time, and after pulling new migrations)

```powershell
cd backend
.\venv\Scripts\python.exe -m alembic upgrade head
.\venv\Scripts\python.exe -m alembic current        # should end in "(head)": 021_four_roles on integration/inshal
cd ..
```

---

## 6. Start the backend

**Terminal 1** (with step 4's variables set):

```powershell
cd backend
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- **First start on an empty database** creates the default organization and the user **`admin` / `ovulite2026`**.
- **Check it's up:** http://localhost:8000/health should return `"healthy"`. The API docs are at
  http://localhost:8000/docs.

---

## 7. Load the dataset (one time)

**Terminal 2.** Set step 4's variables first. **The backend must have started at least once**, because the loader writes into
organization 1, which the backend creates on its first start.

```powershell
.\backend\venv\Scripts\python.exe load_all_data.py
```

Expected summary: about 49 donors, 19 sires, 892 recipients, 5 technicians, 5 protocols and 1,682 transfers.

---

## 8. Train the models (one time)

Trained models are not in git (`ml/artifacts/` is ignored). Without them, the prediction and grading screens return
**503 "No trained model found"**.

```powershell
# Pregnancy prediction: about a minute; writes ml/artifacts/v<timestamp>/
.\backend\venv\Scripts\python.exe -m ml.run_training
```

**Embryo grading (optional).** These steps were not part of the 2026-10-18 run.

```powershell
# 1. Extract the images so this path exists: docs\Blastocystimages\Blastocyst images\*.jpg
Expand-Archive docs\dataset\Blastocystimages.zip -DestinationPath docs\Blastocystimages

# 2. The grader served by POST /grade/embryo. Note --features extracted: the default writes a folder the API doesn't read.
.\backend\venv\Scripts\python.exe -m ml.grading.train_tabular_grading --features extracted

# 3. Heatmap model and similar-case search, if you use those screens
.\backend\venv\Scripts\python.exe -m ml.grading.train_real_grading
.\backend\venv\Scripts\python.exe -m ml.grading.build_index
```

**Lab QC and Analytics** need no training step. Log in as admin and press **Run** on the Lab QC or Analytics page,
or call `POST /qc/run` and `POST /analytics/run`. Analytics also generates itself on first view.

---

## 9. Start the frontend

**Terminal 3:**

```powershell
cd frontend
npm ci          # first time, or after package-lock.json changes
npm run dev     # http://localhost:5174
```

- The app is at **http://localhost:5174**, not 5173.
- **No frontend `.env` is needed** for local use: the API address defaults to `http://localhost:8000`. To change it,
  copy `frontend/.env.example` to `frontend/.env`.

---

## 10. First login and users

1. Open http://localhost:5174 and log in as **`admin` / `ovulite2026`**.
2. A fresh database has **only this one user**. The other logins listed in `CLAUDE.md` (`lab_tech`, `et_tech`,
   `test_vet`, `researcher`, `test_viewer`) exist only on databases where they were created by hand.
   Create them in **Admin → Users**:

| Branch | Roles available | Password rule for new users |
|---|---|---|
| `integration/inshal` | admin, embryologist, veterinarian, researcher | 8+ characters with upper case, lower case, a digit and a symbol, e.g. `Str0ng!Pass` |
| `feat/admin-laboratory-ordinal-grading` | admin, organization_admin, embryologist, veterinarian, et team, researcher, viewer | length only |

3. On `integration/inshal`, **Sign up** creates a *researcher* account that waits for approval. In **Admin → Users**
   it shows a **Pending approval** badge. Press **Approve**.

---

## 11. Day-to-day: starting it again

After the one-time setup, only three things are needed:

```powershell
# Terminal 1 — backend
. .\dev-env.ps1; cd backend; .\venv\Scripts\python.exe -m uvicorn app.main:app --port 8000 --reload

# Terminal 2 — frontend
cd frontend; npm run dev
```

**After pulling new code:**
- run `alembic upgrade head` (step 5) if anything changed under `backend/alembic/versions/`;
- run `npm ci` if `package-lock.json` changed.

---

## 12. Checking your changes

```powershell
# Backend tests. These use an in-memory SQLite database, so DATABASE_URL doesn't matter.
cd backend; .\venv\Scripts\python.exe -m pytest -q; cd ..

# Frontend. Use exactly these commands: plain `npx tsc --noEmit` checks nothing in this repo.
cd frontend; npx tsc -p tsconfig.app.json --noEmit; npx vite build; cd ..
```

**Expected results on 2026-10-18:** 489 passed, 5 failed.
- 4 of the failures need the trained models from step 8.
- 1 is an outdated import test (expects 200, gets 410 by design).

---

## 13. Optional: literature assistant with a local LLM

The Literature page works without this: it shows retrieved passages. For cited, generated answers, follow
**"Start the local CPU literature service on Windows"** in `docs/RELEASE_60_IMPLEMENTATION.md`. In short:
1. Run `backend/scripts/bootstrap_literature_runtime.py`.
2. Run `backend/scripts/start_literature_runtime.ps1`.
3. Set the `LITERATURE_*` environment variables listed there.
4. Restart the backend.
5. On the Literature page, press **Load 60-paper licensed starter corpus**.

---

## 14. Docker (alternative, with limits)

`docker compose up --build` starts Postgres, the backend and the frontend, but:

- **Docker Desktop must be running.** It wasn't on 2026-10-18.
- **A root `.env` file is required**, for example:
  ```
  POSTGRES_USER=ovulite
  POSTGRES_PASSWORD=ovulite_dev_password
  POSTGRES_DB=ovulite
  DATABASE_URL=postgresql://ovulite:ovulite_dev_password@db:5432/ovulite
  SECRET_KEY=<64-char hex>
  ENVIRONMENT=development
  ```
- **The backend image doesn't install the ML packages.** Prediction, grading, QC, analytics and monitoring return 503 in
  Docker. Use the local setup above if you need those.

---

## 15. Troubleshooting

| What you see | Cause | Fix |
|---|---|---|
| The app loads but every list is empty | The backend fell back to SQLite | Set `DATABASE_URL` (step 4) in *that* terminal and restart the backend |
| `password authentication failed for user "ovulite"` | Role missing, or a different password | Redo step 2, or put your real password in `DATABASE_URL` |
| `value too long for type character varying(32)` during `alembic upgrade` | Fresh database without the wider version table | Drop and recreate the database, then do the extra command in step 2 |
| `503 No trained model found` on Prediction or Grading | No models in `ml/artifacts/` | Step 8 |
| `ModuleNotFoundError: pandas` / `sklearn` / `skimage` | Only `backend/requirements.txt` was installed | Step 3 with `-r ..\ml\requirements.txt` |
| `load_all_data.py` fails with a foreign-key error on `organization_id` | The backend never started on this database | Start the backend once (step 6), then reload |
| Login returns 422 from a script or Postman | `/auth/login` takes **form fields**, not JSON | Send `username` / `password` as `application/x-www-form-urlencoded` |
| `403 password_change_required` | An admin set this user's password | Log in through the UI; it opens **Change password** |
| `403` "waiting for an administrator to approve it" | Self-signup on `integration/inshal` | Admin → Users → **Approve** on that user |
| `403` "Account temporarily locked" | 5 wrong passwords | Wait 15 minutes, or Admin → Users → **Unlock** on that user |
| Browser shows a CORS error | Frontend running on a port other than 5173–5176 | Use `npm run dev` (port 5174) |
| A list shows at most 100 rows | API page size is capped at 100 | Expected. The frontend uses `fetchAllPages()` where it needs everything. |
