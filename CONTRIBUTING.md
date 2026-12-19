# Contributing to Ovulite

These are the working rules of the project. Each one is a decision in [docs/DECISIONS.md](docs/DECISIONS.md); where a
rule and that log disagree, the log wins and this file is corrected.

## Branches

| Branch | Rule |
|---|---|
| `integration/ovulite-complete` | The development branch. All work happens here (DEC-60) |
| `feat/admin-laboratory-ordinal-grading` | The old shared base, still GitHub's default branch until its owner changes that ([docs/HANDOVER.md](docs/HANDOVER.md) item 6). **Never changed directly** |
| `integration/inshal` | Older work, brought over item by item in PLAN Phase 1; kept for its history |

Changes reach the default branch only through a reviewed pull request.

## Before you start a change

1. It belongs to an approved PLAN step ([docs/PLAN.md](docs/PLAN.md)), or the owner asked for it.
2. You know which requirement it serves ([docs/SRS.md](docs/SRS.md)).

## While you work

| Rule | Decision |
|---|---|
| No schema change, branch merge or model retraining without the owner's approval | DEC-40, DEC-61 |
| Nothing in the data is merged, reclassified or resolved without the vet team | DEC-33 |
| No figure shows more certainty than the data supports | DEC-41 |
| A feature that does not work is not offered on a screen | DEC-76 |
| One organization only; never propose multi-organization features | DEC-01 |
| Every endpoint filters by organization itself; there is no automatic filter | `CLAUDE.md` |
| Secrets, `.env` files, `dev-env.ps1` and `.devdb/` never enter git | Security review F5 |

## Format

| Files | Rule |
|---|---|
| Python | PEP 8. `python -m flake8` from the repository root finds nothing; `.flake8` says what it leaves out and why (DEC-195) |
| TypeScript | `npm run lint`, `npm run check:controls` and `npm run check:usability` from `frontend/` find nothing |
| Everything | `.editorconfig`: UTF-8, no spaces at the end of a line, a newline at the end of a file |

No unused function, import, file or package stays: git keeps the old version.

## Tests

Run the checks in [docs/RUNNING.md](docs/RUNNING.md) §5 before you ask for a commit. A change is done only when nothing
fails, no known gap it should close is left open, and new behaviour has a test that names its requirement. The rules
are in [docs/TEST_PLAN.md](docs/TEST_PLAN.md).

## Documents

One change, every document: when something changes, every document that mentions it changes with it, and the change
is logged in [docs/README.md](docs/README.md#changing-the-documentation) (DEC-53). Never edit `docs/archive/`.

## Commits and pushes

- Nothing is committed or pushed without the owner's permission (DEC-54, DEC-56).
- One step, one commit. The message says what changed and why, and what was checked.
- Commits written with an AI assistant end with its `Co-Authored-By` line.
- Pull requests use `.github/pull_request_template.md`.

## Windows notes

- Use ports below 49152; Windows reserves ranges above.
- Never pipe `pg_ctl start` into another command.
- Run `git -c core.longpaths=true` if a path is too long.
