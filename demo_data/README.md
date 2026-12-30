# demo_data: the demonstration's database and models, for development

A database made from the code holds only the organisation and `admin`, so every screen shows zeros. This folder
gives a development copy the demonstration's records as they stood on **28 December 2026**, and its models: everything
entered up to then, with the client orders at every step, their hand-offs and handovers, and the messages. First put here on
4 December 2026 (DEC-166), and brought up to date on 20 December (DEC-196) and 31 December (DEC-207) at the owner's word.

| Part | What it is |
|---|---|
| `database/ovulite-demo.dump` | The demonstration's database (PostgreSQL 17, migration `073_pooled_session_lines`): 2,544 transfers (931 from the programme's workbook, 1,584 generated to test the system at scale, and 29 entered since for the demonstration's orders), 1,860 recipients, 3,033 embryos, 687 OPU sessions, 569 IVF batches, 71 client orders, 19 handovers, 86 inseminations, 3,054 recipient evaluations, 366 estimates, 60 literature papers, 13 accounts |
| `database/manifest.json` | Where the dump came from, how it was cleaned, its record counts and SHA-256; the loader checks them |
| `ml_artifacts/` | The served pregnancy model, the embryo grader (option A), QC and analytics files; copied to `ml/artifacts/` |
| `demo_model/ovulite-2026-12-03/` | The demonstration's model (DEC-157, DEC-162): Matching uses it, and every estimate it gives says "Demonstration" |
| `grading_images/` | The graded embryo images the records point to; copied to `uploads/` |
| `load_data.ps1`, `reset_passwords.py` | The loader |
| `cleaning.sql` | How the copy was cleaned (below); run it on a scratch copy of a newer backup, then set the passwords with `reset_passwords.py`, before putting that one here |

**Cleaned for a public repository.**
- Every email address is now a placeholder: an account is `<username>@example.com`, a visitor `visitor<n>@example.com`,
  a client `client<id>@example.com`. Visitors' and clients' phone numbers are placeholders too.
- Three clients and two accounts that were on no file here before have neutral names (Riverbend Farm, Meadow Farms,
  Meadow Dairy; `vet_2`, `vet_3`), in the client reports kept for them too.
- Every account's password is `ovulite2026`.
- Sign-in links, invitations, revoked tokens and stored request answers are removed.
- The audit trail holds the same placeholders and neutral names. Its chain was rebuilt, and
  the app's own check finds it intact.
- Other names are as in `sample_csv/` and `OVULITE_DATASETS/`.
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

The dump is at migration 073, as the code is. After a newer migration is added, the `alembic` line brings the copy forward;
without it the backend refuses to start.

```powershell
cd backend
$env:ENVIRONMENT = "development"
$env:DATABASE_URL = "postgresql://ovulite_copy:choose-one@127.0.0.1:5432/ovulite_demo_copy"
$env:OVULITE_DEMO_MODEL = "<repository>\demo_data\demo_model\ovulite-2026-12-03"
$env:OVULITE_PUBLIC_SIGNUP = "true"   # viewers sign in only with it (DEC-150); the demo leaves it off
.\venv\Scripts\python.exe -m alembic upgrade head   # needed after each new migration; does nothing otherwise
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

The other nine accounts are not active, as on the demo (Settings › Users shows why). A visitor needs no account.

## What differs from the demo

- **Emails** (password reset links) are not sent: no mail server is set, so the screens do not offer them.
- **The literature assistant** answers only with the local language model switched on (`LITERATURE_RAG_ENABLED=true`
  and the model, `docs/RUNNING.md` §7). The development app runs without it.
- **Matching** needs a CL measured within 7 days of the day. The newest evaluations are dated 19 December and counted
  until 26 December; after that, evaluate a recipient (Recipient evaluation, with today's CL) and Matching ranks her.
