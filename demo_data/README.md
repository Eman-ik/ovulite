# demo_data: the demonstration's database and models, for development

A database made from the code holds only the organisation and `admin`, so every screen shows zeros. This folder
gives a development copy the demonstration's records as they stood on **4 December 2026, 00:28**, and its models. The demo
has been staged further since (orders at every step, newer evaluations), so some screens show less than it does. Put here at the owner's word on 4 December 2026 (DEC-166).

| Part | What it is |
|---|---|
| `database/ovulite-demo.dump` | The demonstration's database (PostgreSQL 17, migration `059_grade_1_to_3`): 2,515 transfers (the programme's 931 and 1,584 samples, about 55% pregnant at the first check), 1,819 recipients, 2,984 embryos, 657 OPU sessions, 544 IVF batches, 36 client orders, 78 inseminations, 354 estimates, 60 literature papers, 11 accounts |
| `database/manifest.json` | Where the dump came from, how it was cleaned, its record counts and SHA-256; the loader checks them |
| `ml_artifacts/` | The served pregnancy model, the embryo grader (option A), QC and analytics files; copied to `ml/artifacts/` |
| `demo_model/sample55-2026-12-03/` | The demonstration's model (DEC-157, DEC-162): Matching uses it, and every estimate it gives says "Demonstration" |
| `grading_images/` | The two graded embryo images the records point to; copied to `uploads/` |
| `load_data.ps1`, `reset_passwords.py` | The loader |
| `cleaning.sql` | How the copy was cleaned (below); run it on a scratch copy of a newer backup, then set the passwords with `reset_passwords.py`, before putting that one here |

**Cleaned for a public repository.**
- Every email address is now a placeholder: an account is `<username>@example.com`, a visitor `visitor<n>@example.com`.
  The visitor's phone number is a placeholder too.
- Every account's password is `ovulite2026`.
- Sign-in links, revoked tokens and stored request answers are removed.
- The audit trail's four entries that held addresses now say `address-removed@example.com`. Its chain was rebuilt, and
  the app's own check finds it intact.
- Names are as in `sample_csv/` and `OVULITE_DATASETS/`.
- `.env.demo` (the demo's secrets) is not here and never goes on GitHub.

## Load it (about 2 minutes)

You need PostgreSQL **17 or newer** and the backend venv (`docs/RUNNING.md` §2).

1. Install the backend's packages, including those the models need, from the repository root:
   `backend\venv\Scripts\python.exe -m pip install -r backend\requirements-demo.txt`
2. Make an empty database. For example, in `psql` as the `postgres` user:
   ```sql
   CREATE ROLE ovulite_copy LOGIN PASSWORD 'choose-one';
   CREATE DATABASE ovulite_demo_copy OWNER ovulite_copy;
   ```
   Your existing development database is just as good if you drop it and create it again under the same name. Then
   `DATABASE_URL` stays as it is.
3. From the repository root, in PowerShell:
   ```powershell
   .\demo_data\load_data.ps1 -DatabaseUrl "postgresql://ovulite_copy:choose-one@127.0.0.1:5432/ovulite_demo_copy"
   ```
   If PostgreSQL is not in `C:\Program Files\PostgreSQL\17\bin`, add `-PgBin "<its bin folder>"`.

What the loader does:
1. Refuses a database that already has tables.
2. Checks the dump's SHA-256, then restores it.
3. Checks the migration and the counts against the manifest.
4. Copies the models and the images.
5. Sets every account's password to `ovulite2026` again.

At the end it prints the commands to start the backend.

## Start the app

The dump is at migration 059 and the code is at 072, so the first line after the settings brings the copy forward. Without it
the backend refuses to start.

```powershell
cd backend
$env:ENVIRONMENT = "development"
$env:DATABASE_URL = "postgresql://ovulite_copy:choose-one@127.0.0.1:5432/ovulite_demo_copy"
$env:OVULITE_DEMO_MODEL = "<repository>\demo_data\demo_model\sample55-2026-12-03"
$env:OVULITE_PUBLIC_SIGNUP = "true"   # viewers sign in only with it (DEC-150); the demo leaves it off
.\venv\Scripts\python.exe -m alembic upgrade head   # needed once, and again after each new migration
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Then run `npm run dev` in `frontend\` and open **http://localhost:5174**. Do not use 127.0.0.1: the sign-in cookie
belongs to `localhost`.

## Logins (password `ovulite2026`)

| Role | Username |
|---|---|
| Administrator | `admin` |
| Embryologist | `demo_lab` |
| Veterinarian | `demo_vet` |
| Researcher | `demo_research` |
| Viewer | `demo_viewer`, `viewer_amina`, `viewer_hassan` (only with `OVULITE_PUBLIC_SIGNUP=true`) |

`gen_lab`, `gen_vet`, `nida_khan` and `omar_farooq` are not active, as on the demo (Settings › Users shows why).

## What differs from the demo

- **Emails** (password reset links) are not sent: no mail server is set, so the screens do not offer them.
- **The literature assistant** answers only with the local language model switched on (`LITERATURE_RAG_ENABLED=true`
  and the model, `docs/RUNNING.md` §7). The development app runs without it.
- **Matching** needs a CL measured within 7 days of the day. The 30 evaluations are dated 3 December and stopped counting
  on 10 December: evaluate a recipient (Recipient evaluation, with today's CL) and Matching ranks her.
