# Every screen in use: the browser journeys, 3 December 2026

| | |
|---|---|
| **Tested** | 3 December 2026, on this laptop (Windows 11). First run 18:05 to 18:20, second run 18:23 to 18:36 (Pakistan time; the report's own time is UTC) |
| **Code** | Commit `9594a9e` (branch `integration/ovulite-complete`, Eman's administrator dashboard `2d9eaec` among it) with the journey changes committed together with this folder (`frontend/e2e/journeys.mjs`) |
| **Where** | The QA app: a fresh copy of the development database each run (931 transfers, migration 059), backend on port 8010 with a 2-minute idle timeout, the production build of `9594a9e` (built in Linux, Docker) on 5175 |
| **Why** | The owner asked for tests of the screens the journeys only opened. [SCREEN_GUIDE.md](../../SCREEN_GUIDE.md) had listed 21 such screens; with its parser fixed (a step's name on the next line, and a `?` inside a template part, were missed) 15 remained, and the new journey *Every screen in use* acts on each of them |
| **Evidence** | `report.md` (every step and its result) and `journeys.log` (the run's output) in this folder. The screenshots stay on the laptop (`.work/evidence/screens-2026-12-03/journeys.zip`) |

## 1. Result

| Run | Steps | Failed |
|---|---|---|
| First | **300 of 305** | 5 (§2) |
| Second, on a fresh copy, after the fixes | **305 of 305** | 0 |

The new journey has 21 steps, every one of which checks a figure on the screen against what the server holds:

| Screen | What is checked |
|---|---|
| `/opu/new`, `/opu/:id` | a session recorded through the form is saved as entered and its page opens |
| `/lab/oocytes` | grading more oocytes than were recovered is refused, naming both numbers; grades 5, 4, 2 and 1 are kept as entered |
| `/embryos` | one source alone, as many as its button says |
| `/animals`, `/animals/sire-:id`, `/animals/donor-:id` | the sires as many as the server holds; a sire's transfers as the registry gives them; a donor's OPU sessions as the server counts them, the new one among them |
| `/pregnancy`, `/pregnancy/calendar`, `/pregnancy/:id` | the pregnant transfers alone, kept in the address; a day's checks as many as the day shows; Next month; a transfer's two checks and the server's overall status |
| `/transfers/by-et/:n` | a transfer found by its ET number (not its record's key); a number no transfer has is said so |
| `/farms`, `/farms/site-:id`, `/analytics/farms`, `/analytics/et` | each farm's transfers as the server counts them, on the list, its page and the comparison; fresh and frozen transfers and pregnancies as the server counts them |
| `/quality/issues` | one severity alone, as many as its button says |

No request was refused on these screens.

## 2. What did not pass the first time, and why

| Step | Cause | Done |
|---|---|---|
| Administrator: the pregnancy rate shows its sample (FR7.7) | Eman's dashboard (`2d9eaec`) writes the sample as "263 of 919 resolved" and "… without a result are excluded"; the step looked for the old words "with a result" | The step reads the new words. The requirement holds: the rate is never shown without its sample |
| Administrator: the home counts the viewers' messages (FR1.25, CI-9) | The messages are now a tile under "Pipeline and activity", without the `data-home` mark the step looked for | The step reads the tile "Messages from visitors" and its count |
| Administrator: the funnel's live births are recorded outcomes only (FR4.9) | The funnel now shows the laboratory first; live births are on its **Pregnancy outcomes** tab | The step opens the tab first; the note is there, from the server |
| Viewer: the message reaches the administrator's home (FR1.25, CI-9) | The step looked for the words "Needs attention" on the old card; the new tile shows the count only | The step reads the count before the viewer's message and checks it is one more after it |
| Every screen in use: the oocytes graded on screen | The step read the server with the laboratory account's token, which the 2-minute idle timeout had ended (401) | It reads with the administrator's session, which signs in again |

No change was made to the application: all five were in the journey script.
