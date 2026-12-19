# Developing Ovulite: adding a feature, fixing a defect

| | |
|---|---|
| **Status** | Current. How to change the code safely: where each kind of change goes, what must change with it, and how to prove it works (SRS MAINT-4). |
| **Version** | 1.4, 20 December 2026 (the format check; unused code leaves with the change). 1.3, 25 November 2026 |
| **Applies to** | Branch `integration/ovulite-complete`. Setup and every check: [RUNNING.md](RUNNING.md); how the parts fit: [ARCHITECTURE.md](ARCHITECTURE.md); the project's rules in detail: `CLAUDE.md` at the root. |
| **Changes** | Updated when the way changes are made changes. Follow [Changing the documentation](README.md#changing-the-documentation). |

---

## 1. Before you start

1. Find the requirement in [SRS.md](SRS.md) and its row in [STATUS.md](STATUS.md). A change with no requirement is
   asked about first; a new module is never added (the eleven areas are fixed).
2. Read the rules for the area in `CLAUDE.md` (for example "Transfer rules", "Record versions", "Corrections"). Most
   defects in this code came from a rule applied in one place and missed in another.
3. Start the development database (`.devdb`, [RUNNING.md](RUNNING.md) §2) and back it up before any migration
   (`.devdb/backups/`).
4. Work only inside this folder. Temporary files go in `.work/`, never in the user's Downloads or `%TEMP%`.

## 2. Adding a feature

Work from the database outwards. Each step names what fails if it is skipped.

| Step | Where | Must also change | Fails without it |
|---|---|---|---|
| 1. The data | `backend/app/models/`, then a migration in `backend/alembic/versions/` (next number, `down_revision` the head) with `upgrade` and `downgrade` | The model and the migration say the same: column types, NUMERIC precision, CHECK constraints (a conditional rule as a CASE; a CHECK passes on NULL) | `test_cl_precision.py`; a fresh database built by Alembic differs from the one the tests build from the models |
| 2. The rules | A service in `backend/app/services/` (one place for each rule, called from every route that needs it) | Every route that writes the record: create, edit, import | The rule holds on one screen and not on another |
| 3. The API | A router in `backend/app/api/`; request models with `extra="forbid"`, whose texts, dates and numbers take their limits from `app/schemas/rules.py` (`tests/regression/test_input_rules.py` fails without one); answers through response models with no validators (`*Fields`) | `tests/regression/test_role_access.py`: the route and the roles that may call it. An edit route takes `version` and calls `check_version()`; a clinical edit calls `note_corrections()` | The role-access test fails on an unlisted route; a stale save overwrites silently |
| 4. Organization scope | Every query filters `organization_id`, joins included | Writes are checked centrally (`app/services/tenancy.py`) | Another organization's records leak |
| 5. The audit trail | A new table people change goes into `AUDITED_TABLES` (`app/services/audit.py`); an action that writes no record calls `record()` | — | FR10.3: the change has no who, when or values |
| 6. Tests | `backend/tests/regression/`: the rule refused and accepted, by the API, and by the database where it holds the rule | A multi-record write goes into `test_transaction_failures.py` | — |
| 7. The screen | A write operation has a screen, or a reason in `test_every_write_has_a_screen.py`; a saved record is corrected or voided with `CorrectRecord` where it is shown; `frontend/src/features/<module>/`; reads with `useApiQuery()`; a data-entry form uses `useUnsavedWork`; a slow operation shows `Working` | `src/app/navigation.ts` and `App.tsx` for a new screen, the roles' menus (`ROLE_MENUS`), `RequirePermission` | The walkthrough fails a screen a role cannot open; `check:controls` fails a button that does nothing |
| 8. The journey | `frontend/e2e/journeys.mjs`: the steps a person takes, with a check that the record holds what they did | `docs/CHECKING.md`: what to try by hand | — |
| 9. The documents | STATUS row, and every document the change touches, at once, with the change log in [README.md](README.md) | A configurable value goes into SRS Appendix F and `app/services/configuration.py` together | `test_configuration.py`; the docs checker |

Things that are easy to get wrong here:

- **Never show more certainty than the data supports.** A figure that cannot be computed honestly says so on the
  screen ("— (no data)", "too few results"); a rate names its outcome ("PC1 pregnancy rate") and its count.
- **Pregnancy results** are read with `normalize_pregnancy_result()` (backend) and `readPregnancy()` (frontend), never
  by looking for the word "pregnant".
- **Clinical records are voided, never deleted** (`app/services/voiding.py`).
- **Exception text never reaches an answer** (SEC-18) and **no password, token or whole record reaches a log**
  (SEC-15; paths go through `loggable_path()`).
- **A PDF, ZIP or image download** is asked for as JSON (`delivery=json`) and saved by the page: the download manager
  on the demo laptop takes the file away otherwise.
- **Type-check with** `npx tsc -p tsconfig.app.json --noEmit`; the root `tsconfig.json` checks nothing. Finish with
  `npx vite build`: the type check does not see broken JSX.

## 3. Fixing a defect

1. **Reproduce it in a test first**, the smallest one that fails for the reason the defect happens (a regression test
   in `backend/tests/regression/`, or a journey step). A fix without a failing test first is not accepted.
2. **Find every place the same rule lives.** Search for the rule's words and its fields; if it is written twice, move it
   into one service and call that.
3. **Fix, then run the related suites before pushing**, not only the new test: CI has failed on a fix that broke a
   test elsewhere (STATUS §7).
4. **Check stored data.** If old records break the corrected rule, count them on `.devdb` before deciding: a rule that
   refuses existing rows makes them uneditable. Old rows are listed with `data_issues`, never hidden.
5. **Say what was wrong** in the commit message and the STATUS row: what a user saw before, and what they see now.

## 4. Proving it works

Run these before a change is called done (commands in [RUNNING.md](RUNNING.md)):

| Check | Command | What it proves |
|---|---|---|
| Backend tests | `backend\venv\Scripts\python.exe -m pytest -p no:langsmith_plugin -q --ignore=tests/e2e` | The rules, permissions, states and failures |
| ML tests | `backend\venv\Scripts\python.exe -m pytest ml/tests` (from the root) | Training inputs and the models' contracts |
| Python format | `backend\venv\Scripts\python.exe -m flake8` (from the root) | The layout of `.flake8`, and no unused import or variable (DEC-195) |
| A migration | Up, down and up again on a copy of `.devdb`, and on an empty database | It can be applied and undone |
| Frontend | `npx tsc -p tsconfig.app.json --noEmit`, `npx eslint src e2e`, `npm run check:controls`, `npm run check:usability`, `npx vite build` | Types, lint, no dead controls, no hidden failure, the build |
| Live API | `backend/tests/e2e` against a running QA copy | Every role, on PostgreSQL |
| Journeys | `npm run e2e:journeys` against the QA app | A person's steps, in a browser |
| Walkthrough | `npm run e2e:walkthrough` | Every screen, every role, at 1440, 1280 and phone and tablet widths, with no error and no sideways scroll |
| CI | `gh run list --branch integration/ovulite-complete` | The same on GitHub's machines, with the newest allowed packages |

Code that a change leaves unused is removed in the same commit, with its package if nothing else imports it.

A check that is skipped or expected to fail is not a pass. A requirement is marked Built in STATUS only when it is
built and one of these tests it.

## 5. Keeping dependencies up to date

SRS MAINT-3. `.github/dependabot.yml` proposes new versions each week as pull requests (it runs from the default branch).

1. **A security fix first.** `npm audit` in `frontend/`, and the advisories GitHub shows for `backend/requirements.txt`. A critical or high one is
   applied before the next release.
2. **See what would change** before installing: `npm audit fix --package-lock-only`, then the difference in versions. A native package
   (Rolldown) may be blocked by Windows when it is freshly downloaded: leave it out of a fix on this laptop, CI builds it.
3. **Install, then run section 4 whole.** A dependency change is released only with every check passing.
4. **A major version** is a change of its own: its release notes are read, and it goes in its own commit.
5. A new Python package goes into `backend/requirements.txt` and `backend/requirements-demo.txt` together.

Left on 25 November: React Router 6 to 7 (two moderate warnings), a major change.
