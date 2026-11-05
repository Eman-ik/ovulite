## What

<!-- One sentence: what does this PR do? -->

## Why

<!-- One sentence: why is this change needed? Name the requirement or PLAN step. -->

## Checks

<!-- docs/RUNNING.md §5 has the commands. Say which you ran, and paste any failure. -->

- [ ] Backend tests
- [ ] ML tests
- [ ] Frontend type check (`npx tsc -p tsconfig.app.json --noEmit`), lint and `npx vite build`
- [ ] Live API checks and the screen walkthrough, if behaviour changed

## Documents

- [ ] Every document this change affects is updated, with a row in the `docs/README.md` change log
- [ ] `docs/STATUS.md` is updated for the requirements this touches

## Data and models

- [ ] No schema change, retraining or merged record without the owner's approval, or that approval is named here
