# Backend tests

How to run every check is in [`docs/RUNNING.md`](../../docs/RUNNING.md) §5. Current results are in
[`docs/STATUS.md`](../../docs/STATUS.md) §7.

```bash
cd backend
./venv/Scripts/python.exe -m pytest tests                     # everything; 10 to 30 minutes
./venv/Scripts/python.exe -m pytest tests/regression -q       # one folder
./venv/Scripts/python.exe -m pytest tests -m "not slow"       # by marker
```

## Which database the tests use

`conftest.py` gives the app a throwaway SQLite file of its own, whatever `DATABASE_URL` your shell has, so the suite can
never write to `.devdb`. It runs as `ENVIRONMENT=test` unless your shell sets another value. One test database serves the
whole run, and the `db_session` fixture rolls back after each test.

SQLite has no column lengths or numeric scale, so a test can pass here and the code still fail on PostgreSQL. CL 10.25 mm
stays 10.25 here and is rounded to 10.3 there, for example (see "Schema and API gotchas" in `CLAUDE.md`). The live checks
run on PostgreSQL.

## Folders

| Folder | Holds |
|---|---|
| `unit/` | Fast, isolated tests of single functions |
| `integration/` | API tests through the test client |
| `regression/` | One test for each bug or rule that must not come back, such as cross-organization references, retired features and errors that name no internals |
| `acceptance/` | Acceptance cases AT-1 to AT-10, the SDS test plan, and the report's Chapter 5 cases (`test_chapter5.py`) |
| `cases/` | The Chapter 5 cases themselves, one input and one expected answer each, which `acceptance/test_chapter5.py` runs; `run.py` writes their result table |
| `e2e/` | Live checks against a running backend on the QA database copy. Skipped unless `OVULITE_E2E_URL` is set. See [`e2e/README.md`](e2e/README.md) |
| `performance/` | Empty. Performance is measured against a running app by `scripts/measure_performance.py` (`docs/RUNNING.md` §5) |

Markers are defined in `backend/pytest.ini`: `unit`, `integration`, `regression`, `performance`, `acceptance`, `slow`
and `e2e`. Markers are strict, so a new one must be added there.

## Fixtures

All are in `conftest.py`.

| Fixture | Gives |
|---|---|
| `db_engine`, `db_session` | The test database, and a session for each test that rolls back afterwards |
| `client` | The FastAPI test client, using that session |
| `admin_user`, `admin_token`, `auth_headers` | A signed-in administrator |
| `admin_org_id` | That administrator's organization |
| `sample_donor_data`, `sample_sire_data`, `sample_recipient_data`, `sample_transfer_data`, `sample_prediction_input` | Valid request bodies |
| `analytics_records` | 24 synthetic transfers to compute analytics from |

## Rules for new tests

- Check that a new test can fail: run it against the code before the fix, or break the code on purpose.
- Tests that share one session across requests must discard changes the tenancy guard refused. See
  `regression/test_cross_organization_references.py`.
- A requirement not built yet belongs in `e2e/` as a known gap naming its PLAN step, not as a skipped test here.
