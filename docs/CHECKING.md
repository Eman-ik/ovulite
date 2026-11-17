# Checking Ovulite yourself

| | |
|---|---|
| **Status** | Current. How the owner, or anyone, can start Ovulite and see for themselves that each finished PLAN step works. |
| **Version** | 1.20, 18 November 2026 |
| **Applies to** | Branch `integration/ovulite-complete`, on this machine (Windows, PowerShell). Full setup: [RUNNING.md](RUNNING.md). |
| **Changes** | Updated at the end of every PLAN step, with the step's checks. Follow [Changing the documentation](README.md#changing-the-documentation). |

---

## 1. Start it

From the repository folder, in PowerShell:

```powershell
.\scripts\start-qa-app.ps1
```

It starts the development database if needed, makes a fresh **copy** of it (`ovulite_qa`), and opens the backend and
the frontend in two windows of their own. To see the idle sign-out without waiting 30 minutes, start it with
`.\scripts\start-qa-app.ps1 -IdleTimeoutMinutes 2`. Everything you do while checking happens on the copy; the development data
is not touched. Then open **http://localhost:5174**.

It stops, without touching anything, if a server already uses port 8000 or 5174, or if a backend is connected to the
development database (close that first). To stop the app, close the two windows. The database keeps running; stop it with
`& "C:\Program Files\PostgreSQL\17\bin\pg_ctl.exe" -D .devdb\pgdata stop`.

## 2. Logins on the copy

| Role | Username | Password |
|---|---|---|
| Administrator | `admin` | `ovulite2026` |
| Embryologist | `qa_lab` | `QaStrongPass2026!` |
| Veterinarian | `qa_vet` | `QaStrongPass2026!` |
| Researcher | `qa_research` | `QaStrongPass2026!` |
| Viewer (an outside prospect) | `qa_viewer` | `QaStrongPass2026!` |

The script creates the last four on each new copy.

## 3. What each finished step changed, and how to see it

Each row names who to sign in as, where to go, what to do and what you should see. The full record of each step is in
[PLAN.md §3](PLAN.md#3-progress-log).

| Step | What changed | How to see it |
|---|---|---|
| **2.1** Outsiders closed out | A viewer reaches no staff data; a veterinarian does no lab work | Sign in as `qa_viewer`: you land on **Welcome**. Type `localhost:5174/transfers` in the address bar: you are sent back to Welcome. Sign in as `qa_vet`: the sidebar has no OPU, IVF or quality-control entries, and `/lab/batches` shows no lab data |
| **1.1** Account security | Lockout, password rules, own password change | Sign in as `qa_research` with a wrong password five times: the next attempt says "This account is locked after repeated failed sign-ins", even with the right password. As `admin`, **Settings › Users** › that user › **Unlock sign-in**. Account menu (top right) › **Change password**: a short or common password is refused |
| **2.2** Transfer rules | ET number required; recipient availability; dates; the vet's transfer form | As `qa_vet`, **Embryo Transfers › New transfer**. Save with no ET number: "ET number is required". Save one transfer for a recipient, then start another for the same recipient: it is refused, naming the first transfer's ET number and date, because her first check is still awaited. A date after today is refused. The Embryo list offers only embryos the lab marked Transferable; after saving, that embryo no longer appears |
| **2.3** Trends while results arrive | Months awaiting results are counted apart and marked incomplete | As `admin`, **Dashboard**: under each trend chart, a key explains the hollow points ("Incomplete: …"); the "Pregnant vs not pregnant" chart shows **No result yet** as its own part; the Pregnancy Rate card says how many results are behind it, with "low evidence" under 20. **Analytics**: the monthly table has *With a result* and *Awaiting a result* columns, recent months say "(incomplete)", a month with no result says "— no data". Set the top date range to January 2019 (no records): every rate card shows "—" and "No data for this selection" |
| Funnel fix | No stage above 100% | **Analytics › Transfer Funnel**: Transferred 931 → Outcome Recorded 919 → Pregnant 263 on a fresh copy, each with its share of the stage before; the CL measure is listed underneath as recorded with the transfers |
| **2.4** Prediction honesty | No invented interval; factors only from the case; refusal when key inputs are missing; estimate from the transfer | As `qa_vet`, type `1` in the search box at the top and press Enter on **ET 1**, then click **Estimate pregnancy chance**. The form opens filled from ET 1 ("Estimate for ET 1"). **Generate Prediction**: the result says "Stored against ET 1", Uncertainty "Not quantified" with the reason, lists the inputs not entered, and names factors with this case's values ("Embryo stage: 7"). Open **Pregnancy Prediction** directly, enter only CL size and embryo stage, generate: the screen names the missing key inputs instead of giving a number |
| Token library (PyJWT) | Tokens signed and checked with PyJWT | Nothing to see on screen: signing in and staying signed in work as before. Its tests are `backend/tests/regression/test_token_library.py` |
| Heat rule (DEC-90) | A blank Heat cell is stored as No | As `admin`, open any transfer whose workbook row has no Heat: **Heat observed** says No |
| **2.5** Sign-in and sessions | Throttling, idle sign-out, the refresh cookie, invitations | **Everyone signs in once more** after this step. **Invitation:** as `admin`, **Settings › Users › Invite a member of staff**: an email and a role give a link, shown once. Open it in a private window: it names the role and email; choose a username and a password (a short one is refused), and the new account signs in at once. Open the link again: "already used". **Idle:** start the app with `-IdleTimeoutMinutes 2`, sign in, leave the mouse alone: after a minute a box counts down with **Stay signed in**; click it, then wait 2 minutes more: the sign-in page says you were signed out for inactivity. **Throttling:** type a wrong password 11 times within a minute: the 11th says "Too many attempts. Try again in N seconds" (sign-in from that computer then waits a minute). **Cookie:** browser developer tools › Application › Local Storage holds no token; Cookies for localhost:8000 hold `ovulite_refresh`, marked HttpOnly. **Lockouts:** lock `qa_research` (five wrong passwords), then as `admin` the dashboard's alerts say one account was locked in the last 24 hours |
| **2.6** Integrity and error answers | Unknown fields refused; updates meet the rules of a new record; exports that say what they hold and run no formula; error answers with a request id | As `admin`, **Reports**, Download CSV for Transfers: the screen gives the row count; open the file in a text editor: it starts with lines beginning `#` (what it is, when, by whom, the filters, the rows). Set a date range and export Embryos: the `# Filters:` line names the OPU date range. The file is named with the date (`ovulite-transfers-<date>.csv`). Open it in Excel: text that began with `=` shows as text, with an apostrophe in the cell. Any table's **Export CSV** opens with the same kind of lines. In the browser's developer tools (Network), any refused request's answer has a `request_id`, and the same id is in its `X-Request-ID` header. The other parts have no screen of their own: their checks are `backend/tests/regression/test_integrity_and_errors.py` and the live checks |
| **3.2** CL to 0.01 mm (first of four schema changes) | A CL size keeps its hundredths; a third decimal is refused | As `qa_research`, type `150` in the search box at the top and press Enter on **ET 150**: **CL** says 10.25 mm (it said 10.3 before). As `qa_vet`, **Embryo Transfers › New transfer**: the CL box takes 10.25, and the transfer page then shows 10.25 mm; a size of 18 shows as 18 mm, not 18.00. Type 10.255: the box refuses it. The browser journeys check ET 150 (`npm run e2e:journeys`) |
| **3.2** Pooled OPU sessions (second of four) | A session can have two donors; each donor's figures count it, flagged | As `qa_lab`, **OPU › Sessions**: sessions whose donor reads like "9840 + 9063 (pooled)" are the 135 pooled sessions from the workbook; open one: **Donors (pooled)** names both. **OPU › New session**: choose a donor and a second one under **Pooled with**, save: the session shows both tags. As `qa_research`, **Analytics › Lab**, Donor production: a donor in a pooled session shows e.g. "3 (1 pooled)" sessions. The browser journeys check all three (`npm run e2e:journeys`) |
| **3.2** Losses and calvings without a date (third of four) | The register's 22 undated outcomes are kept, with no invented date | As `qa_vet`, type `405` in the search box and press Enter on **ET 405**: the outcome reads Abortion, "date not recorded", written "Abort 152 days". ET 1 reads Live Birth with no date. As `admin`, **Dashboard**, the funnel: Live Births shows "recorded only" instead of a percentage, and the line under the funnel says how many pregnancies have an outcome recorded |
| **3.2** Clients and their farms (fourth of four) | The register's clients are records, linked from transfers and farms | As `admin`, **Clients**: the clients by name (DayZee Farms, Ghani Dairies, …), not the three customer codes; the Note column says which may be another client. Open **Ghani Dairies**: its transfers, and the customer as recorded in the description. Open **ET 854**: **Client** reads Ghani Dairies, with **Customer (as recorded)** beside it. As `qa_research`, the same client shows no contact details |
| **3.2** Inseminations (tables and import) | The 38 historical insemination cycles are stored; the 19 you removed are not | On screen since DEC-107 item 2 (below). The import report for the development database (`.devdb/reports/2026-11-15_inseminations/`) lists 38 cycles, 120 steps and 19 results imported, and the 19 removed cycles with your reason |
| **3.2** Client orders (tables and import) | The 20 orders and 379 lines are stored, with the sheets' figures kept as reported | On screen since DEC-107 step 7 (below). The import report for the development database (`.devdb/reports/2026-11-15_client_orders/`) lists 20 orders, 379 lines and 13 transfers linked |
| **3.2** Void instead of delete | A record entered in error is voided with a reason, never removed; animals, protocols and technicians are deactivated | As `qa_lab`, **IVF Laboratory** › **Edit OPU & IVF records**: the bin button on a session reads **Void as entered in error** and asks why. Give a reason and the session leaves the list and every count; give none and nothing happens. A session with IVF batches or embryos is refused until they are voided. As `admin`, the voided records, with who voided them and why, are at `/admin/voided` in the API (no screen yet: Phase 4) |
| **3.2** Corrections with a reason | A recorded date, result or animal changes only with a reason, kept with the old and new value | As `qa_vet`, open a transfer, **Edit**, change its ET date and save: a box asks why. Give a reason and it saves; on the transfer's page, **Source and audit trail** lists "Corrected et transfer et date: old → new, because …". Cancel the box and nothing changes. Filling a field that was empty, or changing a CL size, asks nothing |
| **3.2** Two people editing the same record | The second save is refused, saying who changed the record and when; the first save stands | Open the same transfer's **Edit** in two browser windows (for example as `qa_vet` in one and `admin` in the other), change the CL size in each, save in the first, then save in the second: it says "Changed by … at …, after you opened it" and nothing of the second is saved. Open the transfer again to see the first change |
| **3.2** The frozen embryo bank | A frozen embryo's place, owner, moves and thaw are recorded; it is transferred only after its thaw | As `qa_lab`, **IVF Laboratory**: a frozen embryo with no place reads "location not recorded" under Storage, with "Owner: the programme". Placing it in a straw is on the embryo bank since DEC-107 step 9 (below). As `qa_vet`, **New ET Transfer**: a frozen embryo is not in the Embryo list but under **Thaw a frozen embryo**; record its thaw and it is chosen above. A thaw marked as failed discards it |
| **3.2** Sign-up reasons and consultation requests | A prospective client says why they sign up and can ask for a consultation; administrators see both | Signed out, **Sign up**: the form asks for phone, farm or business and "Why are you signing up?", and refuses an empty reason. As `admin`, **Administration** › **Users & Roles**: a pending sign-up shows its reason. As `qa_viewer`, the welcome page: **Request a consultation**, send a message, and it shows as Open. As `admin`, **Administration** › **Consultations**: the request with who asked; **Mark handled**, and the viewer sees Handled |
| **3.2** QC-alert and prediction states | A QC alert is acknowledged and resolved; one estimate per transfer counts | As `admin`, **Quality Control** › **QC Alerts**: an alert reads Open; **Acknowledge**, choose someone under "Assign to", **Confirm**: it reads Acknowledged, assigned to them; **Resolve**, say how, **Mark resolved**: it reads Resolved with your words. As a veterinarian, **Pregnancy Prediction** › **Recent Pregnancy Predictions**: an estimate for an earlier transfer refuses **Count this one** and says why; one for a transfer dated today reads "Counts for this transfer" after it |
| **3.2** Review flags | An open question is answered and closed, never automatically | As a veterinarian, **Data** › **Review Flags**: Open questions, each naming its ET; **Record the answer** and save: it moves to Answered. As `admin`: **Close with the action taken**, or **Close as not an issue**, and say why: it moves to Closed, saying who and what. The transfer list's "Open questions" count goes down by one |
| **3.2** Lost to follow-up; the check's method | A recipient that could not be checked is not Open | As a veterinarian, open a transfer with no check, **Record a check**: the method offers Blood Test (PAG) and (P4); under **Could not be checked**, choose Sold and **Record lost to follow-up**: the page says so, and a check on it is refused. As `admin`, **Undo** asks for a reason |
| **DEC-107 item 2** Artificial insemination | Cycles recorded, checked and counted on their own page, apart from every ET figure | As `qa_vet`, **Artificial Insemination**: the worklist of checks due. **Record a cycle** for a new cow (decision Inseminated, with its date): it then waits for its check. Record the check: the insemination rate at the top changes, with its counts |
| **DEC-107 steps 3 and 4** The programme's results for outsiders | Totals only, small groups hidden | Signed out, the landing page's **Our results**: transfers performed, the first-check pregnancy rate with the counts behind it, the monthly trend; no farm, client or animal is named. As `qa_viewer`, the welcome page shows more, with filters: a breed with fewer than 20 checked transfers reads "Not shown" |
| **DEC-107 step 5** The case history | A transfer's whole history in order, an undated outcome last | As `admin`, type `278` in the search box and open **ET 278**: **Case history** runs from the ovum pickup (Donor 609) through freezing, the transfer and two checks to "Date not recorded", the abortion, last; its two open questions show their state. As `qa_vet`, the same steps show, the ovum pickup as text rather than a link |
| **DEC-107 steps 6 and 7** Client orders | Orders recorded, linked and followed; a pregnancy counts as delivered only under the order's own definition | As `admin`, **Client Orders**: the 20 imported orders, each "Not counted" under Delivered (none records what counts as delivered). Open **ORD-HAMZA**: the warning saying why, "4 pregnant, not counted", the sheet's figures beside the records' (5 against 4 at the first check), the terms marked administrators only. **New order** for a client, counted as delivered at a check 83 days after; **Add a line**, open **Line 1**, link a transfer by its ET number: it awaits the check that delivers it. **Mark completed** is refused ("0 delivered of 1"). As `qa_vet`, the same order shows no terms and no edit control |
| **DEC-107 step 8** The client report | A report for a client or an order, as PDF or CSV, from the records | As `admin`, **Client Orders** › **ORD-HAMZA** › **Client report (PDF)**: the order's progress ("Not counted" without a definition), its transfers with both checks, the client's embryos in storage, the definitions, "As of" on every page. On the client's page (**Clients** › **AQ Cattle**) the same buttons give every record of the client: 95 transfers. **(CSV)** gives the same content, its opening lines beginning `#`. Signed in as `qa_vet`, there are no report buttons |
| **DEC-107 step 9** The embryo bank | Places, frozen embryos, moves, owners and storage ending, on screen | As `qa_lab`, **Embryos › Embryo bank** › **Add storage places**: tank T1, canister 1, cane 1, positions `1-3` ("3 places added"). **Record a frozen embryo** with an owner: its panel opens, storage ending 2 years after the freezing. **Place it** in straw 1: the map shows it there; move it to straw 2: the moves list from and to, and straw 1 is free. Set its storage end 10 days ahead (you are asked why): it appears under **Storage ending**. As `qa_research`, the same page shows everything and offers no button |
| **DEC-107 step 10** The veterinarian's worklist | What is due, from the records, by Appendix F's windows | As `qa_vet`, **Activity & Tasks**: the pregnancy checks first (overdue, then due, then second checks to schedule, each saying why), the transfer days, the treatment steps, and the inseminations awaiting a check, with **Record a check** beside each transfer. Record a check of Pregnant on a transfer about 30 days old: it moves to "Second check, to schedule". As `qa_lab`, the same page has no inseminations part |

## 4. Let the computer check it

With the app running (section 1), each of these takes the same steps a person would, or more:

| Check | Command | What it proves | Time |
|---|---|---|---|
| **User journeys** | `cd frontend; npm run e2e:journeys` | Nine journeys in a real browser: the embryologist, the veterinarian (form, rules, estimate from the transfer, a pregnancy check, the refusal that follows), the administrator (dashboard and analytics), the researcher (reads, changes nothing), the viewer (kept out), the screen without a model, an invitation accepted, the idle sign-out (only when the app was started with `-IdleTimeoutMinutes 2`; otherwise it says it did not run), and throttling, last, after which sign-in from this computer waits a minute. Prints PASS or FAIL per step; report and screenshots in `frontend\e2e\out\journeys\` | about 2 minutes |
| Screen walkthrough | `cd frontend; npm run e2e:walkthrough` | Every one of 57 screens as each of the five roles, plus signed out: no error, no blank page, no refused request, no staff data for the viewer | about 15 minutes |
| Live API checks | `cd backend; $env:OVULITE_E2E_URL = "http://127.0.0.1:8000"; .\venv\Scripts\python.exe -m pytest -p no:langsmith_plugin tests/e2e` | Every rule through the API as each role, on PostgreSQL | under a minute |
| Backend tests | `cd backend; .\venv\Scripts\python.exe -m pytest -p no:langsmith_plugin` | About 800 tests, each naming the rule it checks | 5 to 10 minutes |
| CI on GitHub | `gh run list --branch integration/ovulite-complete` (or the repository's **Actions** tab) | The same tests on a clean machine after every push | — |

The latest results of each are in [STATUS.md §7](STATUS.md#7-tests-ci-and-build) and [TEST_PLAN.md §3](TEST_PLAN.md#3-where-it-stands).

## 5. Where the work is recorded

| Document | What it holds |
|---|---|
| [PLAN.md §3, Progress log](PLAN.md#3-progress-log) | **The implementation record**: every step, newest first, with what was done, what was found on the way, what was left out and why, the test results, and the documents changed |
| [STATUS.md](STATUS.md) | Every requirement of the SRS, one row each: Built, Partly, Not built or Not checked, with the evidence. §1 has the totals per module and the five gaps that matter most |
| [DECISIONS.md](DECISIONS.md) | Every decision, yours included (for example DEC-87 to DEC-89 of 12 November), and what is still waiting for one (§9) |
| [TEST_PLAN.md](TEST_PLAN.md) | How it is tested, today's results, and the known gaps (requirements not built yet, each with the step that builds it) |
| `git log` on `integration/ovulite-complete` | One commit per step, whose message says what changed and why |

## 6. When something looks wrong

Note the role you signed in as, the screen's address, what you did and what you saw (a screenshot helps), and ask. If
it is a fault, it is fixed with a test that fails on it first, so it cannot come back unnoticed.
