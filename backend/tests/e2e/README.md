# Live end-to-end checks (backend)

These checks call a **running** backend over HTTP, as each role would: administrator, embryologist, veterinarian,
researcher and viewer (a visitor's account, kept out of all staff data). They complement the unit and integration tests, which run in memory. The screen-by-screen
walkthrough is in `frontend/e2e/`.

They write records (test accounts, transfers, embryos), so they run only against **`ovulite_qa`**, a copy of the
development database. Before writing anything they look for the marker account `qa_e2e_marker`, which only
`make_qa_db.py` creates; without it they stop.

## Run

From the repository root, with the development database started (`.devdb/README.md`):

```bash
backend/venv/Scripts/python.exe backend/tests/e2e/make_qa_db.py      # fresh copy of ovulite_dev, with the marker

cd backend
export ENVIRONMENT=development OVULITE_PUBLIC_SIGNUP=true OVULITE_TRUSTED_PROXIES=127.0.0.1
export DATABASE_URL="postgresql://ovulite_dev:$(cat ../.devdb/app.pw)@127.0.0.1:15460/ovulite_qa"
./venv/Scripts/python.exe -m alembic upgrade head      # the copy is at ovulite_dev's migration; the app needs the code's
./venv/Scripts/python.exe -m uvicorn app.main:app --port 8000 &

OVULITE_E2E_URL=http://127.0.0.1:8000 ./venv/Scripts/python.exe -m pytest tests/e2e -m e2e
```

Without `OVULITE_E2E_URL` the checks are skipped, so the ordinary `pytest tests` run is unaffected.

`make_qa_db.py` uses the `.devdb` cluster unless the `OVULITE_QA_HOST`, `OVULITE_QA_PORT`, `OVULITE_QA_ADMIN_USER`,
`OVULITE_QA_ADMIN_PASSWORD` and `OVULITE_QA_APP_PASSWORD` variables name another. CI sets them for its throwaway
PostgreSQL service (`.github/workflows/test.yml`). With no model files, as in CI, the prediction checks are skipped.

## Reading the result

| Outcome | Meaning |
|---|---|
| passed | The SRS requirement named in the test holds |
| xfailed | A **known gap**: the requirement is not built yet. The reason names it and the PLAN step that fixes it |
| XPASS (reported as a failure) | A known gap has been closed: remove its `known_gap` marker and update docs/STATUS.md |
| failed | A regression, or a new gap: investigate before going on |

Each test's name starts with the requirement it checks (for example `test_fr4_2_…` checks SRS FR4.2).

| File | Covers |
|---|---|
| `test_access.py` | Sign-in, sign-up and approval, one organization, lockout, role limits, viewers and staff data |
| `test_endpoints.py` | Every read endpoint, as every role: no server errors |
| `test_transfers.py` | Transfer rules, calving, the dashboard window, monthly trends |
| `test_prediction.py` | Determinism, honest intervals and explanations, missing inputs, server paths in errors |
| `test_integrity.py` | Unknown fields on update, delete versus void, who may run QC |
| `test_lab_records.py` | The laboratory's records, from OPU to embryo |
| `test_orders.py` | Client orders |
| `test_sessions.py` | Sessions, the refresh cookie, invitations |
| `test_double_submission.py` | The same submission sent many times at once saves one record |
| `test_configuration.py` | The start record and the configuration list |

## Sign-in limits (PLAN 2.5)

Ten failed sign-ins a minute from one address pause sign-in from it (FR1.22). The checks that send wrong
passwords on purpose send them as another address through `X-Forwarded-For`, which the backend believes only from
`OVULITE_TRUSTED_PROXIES`; `scripts/start-qa-app.ps1` sets it to 127.0.0.1. Against a backend started without it,
those attempts count against this machine, and its sign-ins can wait up to a minute.
