# Every screen: what it does, who opens it, how it is tested

| | |
|---|---|
| **Status** | Current. One entry per screen of the walkthrough, built from the app's navigation (`src/app/navigation.ts`), a run in a real browser and the browser journeys (`frontend/e2e/`). Regenerate it with `.work/fullcheck/screen_guide.py` after a run. |
| **Version** | 1.3, 20 December 2026 (the issue queue is the administrator's and the laboratory's, DEC-199). 1.2, 20 December 2026 (made again from the runs of 19 December on the code of `d85d14a`: Analytics redrawn, Messages' leads). 1.1, 3 December 2026. 1.0, 3 December 2026 |
| **Read with** | [FRONTEND_BRIEF.md](FRONTEND_BRIEF.md) (the rules), [CHECKING.md](CHECKING.md) (checking by hand), [SCREENS.md](evidence/full-check-2026-12-02/SCREENS.md) (every screen as each role saw it on 2 December; Analytics, Messages and the orders have changed since) |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation). |

**Who opens it:** ✅ opens · ⛔ refused (the screen says so) · ↪ sent elsewhere · Lab is the embryologist; the ET team is the veterinarian.

**In short:** 62 screens; every one opened as each of the five roles in a real browser; 62 of them are also acted on by journey steps (306 step uses); 0 are opened only.

## What is missing

- **Screens opened but not acted on by a journey:** none
- **Screens in the navigation the walkthrough never opens:** `/farms/sites`

## 1 Accounts and access

### `/settings`: Settings

- **What it does:** Your account and organisation; the lists and technicians for the roles that keep them; for administrators, page visits and viewing the app as a role.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/settings.webp)
- **Tested in the browser** (8 steps; the first 3):
  - Administrator: counts a person recorded twice as one history, with the reason (FR8.16) — **pass**
  - Administrator: the public pages' visits are counted by page, naming nobody (FR7.34) — **pass**
  - Administrator: Settings shows none of the six panels the owner removed, and no background switch (DEC-165) — **pass**

### `/settings/users`: Users & Roles

- **What it does:** User accounts and roles.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/settings_users.webp)
- **Tested in the browser** (17 steps; the first 3):
  - Administrator: sees the users, including the QA accounts — **pass**
  - Accounts and data entry: an administrator approves a sign-up with a note, and the account shows it (FR1.18) — **pass**
  - Invitation: the administrator gets a link to send, shown once — **pass**

### `/messages`: Messages

- **What it does:** Visitors' messages: answer each, make it a client, or decline it.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/messages.webp)
- **Tested in the browser** (4 steps; the first 3):
  - A visitor with no account: it reaches the administrator once, with WhatsApp and email to answer (FR1.25, REL-9) — **pass**
  - A visitor with no account: the table shows the farm, the animals, the breed, the service and the pregnancies (DEC-171) — **pass**
  - A visitor with no account: the client form opens filled from the lead — **pass**

### `/audit`: Audit Logs

- **What it does:** Who changed which record, and when.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/audit.webp)
- **Tested in the browser** (1 step; the first 1):
  - Administrator: the audit trail's hash chain is checked, entry by entry, and is intact (FR10.12) — **pass**

## 2 Case, animal and client data

### `/farms`: Farms & Clients

- **What it does:** Registered sites and recorded farm locations, with the records linked to each.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/farms.webp)
- **Tested in the browser** (3 steps; the first 3):
  - A visitor with no account: the new client's farm is listed under Farms, registered, with no records yet — **pass**
  - A visitor with no account: no request was refused — **pass**
  - Every screen in use: the farm list counts each farm's transfers as the server does (the busiest farm) — **pass**

### `/farms/site-1`: One farm's page

- **What it does:** One farm's page: its records
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/farms_site-1.webp)
- **Tested in the browser** (1 step; the first 1):
  - Every screen in use: a registered site's page counts the transfers the farm list gives it — **pass**

### `/clients`: Clients

- **What it does:** Clients (a tab of Farms & Clients)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/clients.webp)
- **Tested in the browser** (1 step; the first 1):
  - Administrator: lists the clients by name, linked from their transfers (FR2.51) — **pass**

### `/clients/DZF`: One client's page

- **What it does:** One client's page: orders, transfers, reports kept
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/clients_DZF.webp)
- **Tested in the browser** (4 steps; the first 3):
  - Administrator: records a client's research consent with its date (FR10.13) — **pass**
  - Administrator: the client's page keeps both reports, as produced, with who and when (FR10.15) — **pass**
  - Administrator: records that the report was sent, to whom (FR10.15) — **pass**

### `/animals`: Animal Registry

- **What it does:** Donors, sires and recipients, each with their reproductive history.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/animals.webp)
- **Tested in the browser** (1 step; the first 1):
  - Every screen in use: the animal registry lists the sires alone, as many as the server holds — **pass**

### `/animals/new`: Register animal

- **What it does:** Register animal (a tab of Animal Registry)
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/animals_new.webp)
- **Tested in the browser** (4 steps; the first 3):
  - Accounts and data entry: the sire form offers it and saves the sire with it (FR2.12) — **pass**
  - Accounts and data entry: the same donor tag at two farms is two donors (FR2.1) — **pass**
  - Accounts and data entry: the same tag at the same farm again is refused, and the form says why (FR2.1) — **pass**

### `/animals/donor-1`: One donor's page

- **What it does:** One donor's page: sessions, embryos, history
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/animals_donor-1.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Every screen in use: a sire's page counts the transfers the registry gives him, and lists each of them — **pass**
  - Every screen in use: a donor's page counts her OPU sessions as the server does, the one just recorded among them — **pass**

### `/animals/sire-1`: One sire's page

- **What it does:** One sire's page: batches and embryos
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/animals_sire-1.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Every screen in use: a sire's page counts the transfers the registry gives him, and lists each of them — **pass**
  - Every screen in use: a donor's page counts her OPU sessions as the server does, the one just recorded among them — **pass**

### `/recipients`: Recipients & Treatments

- **What it does:** Recipient roster, evaluations, synchronisation enrolments and protocol schedules.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/recipients.webp)
- **Tested in the browser** (3 steps; the first 3):
  - Viewing as a role: and nothing can be changed — **pass**
  - Viewing as a role: stopping brings the administrator back — **pass**
  - Viewing as a role: no request was refused — **pass**

### `/recipients/1`: One recipient's page

- **What it does:** One recipient's page: evaluations, status, history
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/recipients_1.webp)
- **Tested in the browser** (9 steps; the first 3):
  - Veterinarian: the status form chooses nothing in advance (FR2.27) — **pass**
  - Veterinarian: records her as sold or moved, with the date and reason, and keeps the change (FR2.27) — **pass**
  - Veterinarian: a transfer to her today is refused, naming her status (FR2.27) — **pass**

### `/data/import`: Data Import

- **What it does:** Check, preview and import a CSV, Excel or OpenDocument file.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/data_import.webp)
- **Tested in the browser** (9 steps; the first 3):
  - Administrator: a synthetic import says so on its batch and in the history, and its rows stay in staging (FR7.26) — **pass**
  - Administrator: the import reads the declared date format, flags the near-duplicate tag, names what it would create, and waits for the tag to be confirmed (FR2.34, FR2.30, FR2.44) — **pass**
  - Administrator: while the file is checked the page says so (PER-6) — **pass**

### `/data/review-flags`: Review Flags

- **What it does:** Open questions in the data: record the vet team's answer, then close each.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/data_review-flags.webp)
- **Tested in the browser** (6 steps; the first 3):
  - Administrator: the queue's tabs are Open, Answered and Closed, with no list of every flag (DEC-170) — **pass**
  - Administrator: the administrator's answer takes the flag out of the open list (DEC-170) — **pass**
  - Administrator: the flag is closed by that answer and says who answered and closed it, and what they said (FR2.48, DEC-170) — **pass**

## 3 Laboratory and embryo bank

### `/opu`: OPU Sessions

- **What it does:** Ovum pick-up sessions at the farm: follicles, oocytes recovered and linked IVF batches.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/opu.webp)
- **Tested in the browser** (1 step; the first 1):
  - Embryologist: lists the workbook's pooled OPU sessions with both donors (FR3.12) — **pass**

### `/opu/new`: New session

- **What it does:** New session (a tab of OPU Sessions)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/opu_new.webp)
- **Tested in the browser** (1 step; the first 1):
  - Every screen in use: records an OPU session through the form: it is saved as entered and its page opens — **pass**

### `/opu/1`: One OPU session

- **What it does:** One OPU session: donors, oocytes, batches
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/opu_1.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Embryologist: a pooled session's page names each of its donors (FR3.12) — **pass**
  - Corrections on screen: voids an OPU session entered in error on its page, with the reason; the laboratory reads it no more and administrators keep it (FR2.47) — **pass**

### `/lab`: IVF Laboratory

- **What it does:** Lab board, IVF batches, oocyte assessment and IVM.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/lab.webp)
- **Tested in the browser** (5 steps; the first 3):
  - Embryologist: opens the laboratory with no request refused — **pass**
  - Embryologist: a look at an embryo starts with no day, stage or grade chosen (step 20a) — **pass**
  - Embryologist: a look without its day is not recorded, and the form says why (step 20a) — **pass**

### `/lab/batches`: IVF batches

- **What it does:** IVF batches (a tab of IVF Laboratory)
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/lab_batches.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Viewing as a role: what the role may not open is refused as it is to the role — **pass**
  - Import and safeguards: the IVF batches that break a rule are listed, marked Needs review with the rule (FR2.49, REL-10) — **pass**

### `/lab/batches/1`: One IVF batch

- **What it does:** One IVF batch: embryos made from it, record fresh embryos
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/lab_batches_1.webp)
- **Tested in the browser** (8 steps; the first 3):
  - Embryologist: the batch's page names its semen and the sex it was sorted to (FR3.3) — **pass**
  - Embryologist: the batch's page shows the lineage its embryos will take, not a field to type it (FR3.4) — **pass**
  - Embryologist: the fresh-embryo form starts with no stage and no grade, and is not sent without them (step 20a) — **pass**

### `/lab/oocytes`: Oocytes & IVM

- **What it does:** Oocytes & IVM (a tab of IVF Laboratory)
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/lab_oocytes.webp)
- **Tested in the browser** (3 steps; the first 3):
  - Every screen in use: the oocyte screen opens the new session with its oocytes recovered — **pass**
  - Every screen in use: grading more oocytes than were recovered is refused, saying both numbers — **pass**
  - Every screen in use: the session's oocytes are graded on screen and kept as entered (5, 4, 2 and 1 degenerate) — **pass**

### `/lab/manage`: Record & correct IVF batches

- **What it does:** Record & correct IVF batches (a tab of IVF Laboratory)
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/lab_manage.webp)
- **Tested in the browser** (1 step; the first 1):
  - Embryologist: the laboratory's record page holds IVF batches only, and sends OPU sessions to their own page (DEC-187, DEC-178) — **pass**

### `/embryos`: Embryos

- **What it does:** Individually recorded embryos: origin, stage, grade, freezing and transfer, and the frozen embryo bank.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/embryos.webp)
- **Tested in the browser** (1 step; the first 1):
  - Every screen in use: the embryo list shows one source alone when asked, as many as its button says — **pass**

### `/embryos/1`: One embryo's page

- **What it does:** One embryo's page: lineage, looks, bank, transfer
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/embryos_1.webp)
- **Tested in the browser** (5 steps; the first 3):
  - Embryologist: describes the embryo from its records, the AI part labelled and what is missing said (FR6.20) — **pass**
  - Embryologist: records the embryo the veterinarian will choose (through the API, set-up) — **pass**
  - Administrator: an embryo released to a client leaves the inventory, final and not discarded (FR3.15) — **pass**

### `/embryos/bank`: Embryo bank

- **What it does:** Embryo bank (a tab of Embryos)
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/embryos_bank.webp)
- **Tested in the browser** (8 steps; the first 3):
  - Embryologist: adds three straw positions to the bank's list (FR3.16) — **pass**
  - Embryologist: records a client's frozen embryo, kept 2 years from its freezing unless set otherwise (FR3.17, FR3.18) — **pass**
  - Embryologist: places it in a straw: the move is recorded and the map shows it there (FR3.16, FR3.19) — **pass**

## 4 Veterinary: transfer and insemination

### `/activity`: Activity & Tasks

- **What it does:** Due and overdue treatment steps, pending pregnancy checks and recent record changes.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/activity.webp)
- **Tested in the browser** (8 steps; the first 3):
  - Embryologist: reads the worklist without the inseminations part, which this role does not read (FR4.12) — **pass**
  - Embryologist: keeps the worklist card's line in its (i): not on the page, shown when the (i) is pressed (DEC-168) — **pass**
  - Veterinarian: signs in and lands on the dashboard — **pass**

### `/insemination`: Artificial Insemination

- **What it does:** Insemination cycles, their checks and the insemination rate, kept apart from embryo transfer.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/insemination.webp)
- **Tested in the browser** (3 steps; the first 3):
  - Veterinarian: records an insemination, which then waits for its check (FR4.30, FR4.34) — **pass**
  - Veterinarian: names the sex its sexed semen was sorted to (FR4.31) — **pass**
  - Veterinarian: records its check; the insemination rate stands apart, with its counts (FR4.32, FR7.29) — **pass**

### `/insemination/1`: One insemination cycle

- **What it does:** One insemination cycle: steps, checks, calving
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/insemination_1.webp)
- **Tested in the browser** (3 steps; the first 3):
  - Veterinarian: the step is recorded on her cycle and shows as done (FR4.33) — **pass**
  - Veterinarian: records an insemination's calving with its days from the insemination, never estimated (FR4.32) — **pass**
  - Veterinarian: the calving frees the cow for a transfer (FR4.35) — **pass**

### `/treatments`: Synchronisation

- **What it does:** Synchronisation (a tab of Recipients & Treatments)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/treatments.webp)
- **Tested in the browser** (1 step; the first 1):
  - Veterinarian: ends a treatment cycle as not transferred, with the reason; it is not left open (FR4.29) — **pass**

### `/treatments/protocols`: Protocol schedules

- **What it does:** Protocol schedules (a tab of Recipients & Treatments)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/treatments_protocols.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Corrections on screen: the veterinarian adds a protocol (FR4.10) — **pass**
  - Corrections on screen: and retires it: it stays on record (FR2.13) — **pass**

### `/transfers`: Embryo Transfers

- **What it does:** Every embryo transfer with its embryo, recipient, staff and latest pregnancy result.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/transfers.webp)
- **Tested in the browser** (6 steps; the first 3):
  - Veterinarian: the transfers list narrows to implausible timing, each row marked Timing (FR3.14) — **pass**
  - Viewer: is sent back from the transfer records — **pass**
  - Accounts and data entry: a case is found by the recipient's earlier tag on the case list (FR2.7) — **pass**

### `/transfers/manage`: Edit records

- **What it does:** Edit records (a tab of Embryo Transfers)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/transfers_manage.webp)
- **Tested in the browser** (1 step; the first 1):
  - Accounts and data entry: farm and dates combine on the ET team's list: the case is in its farm, out after its date, in its range (FR2.8) — **pass**

### `/transfers/new`: New transfer

- **What it does:** New transfer (a tab of Embryo Transfers)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/transfers_new.webp)
- **Tested in the browser** (27 steps; the first 3):
  - Veterinarian: what is typed on a form is kept on this computer before it is saved (USE-12) — **pass**
  - Veterinarian: leaving the form with changes not saved asks first, and staying keeps what was typed (USE-12) — **pass**
  - Veterinarian: opened again, the form offers the draft and restores it when asked, never by itself (USE-12) — **pass**

### `/transfers/by-et/1`: Find a transfer by its ET number (opens its page)

- **What it does:** Find a transfer by its ET number (opens its page)
- **Who opens it:** Admin ↪ /transfers/1 · Lab ↪ /transfers/1 · Vet ↪ /transfers/1 · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/transfers_by-et_1.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Every screen in use: a transfer is found by its ET number, a different number from its record's key, and its page opens — **pass**
  - Every screen in use: an ET number no transfer has is said so, and nothing is opened — **pass**

### `/transfers/1`: One transfer's page

- **What it does:** One transfer's page: case history, checks, estimate
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/transfers_1.webp)
- **Tested in the browser** (31 steps; the first 3):
  - Veterinarian: an imported frozen embryo transferred 9 days after its OPU is flagged on its page, not changed (FR3.14) — **pass**
  - Veterinarian: the transfer's page names it by its ET number — **pass**
  - Veterinarian: the page offers the pregnancy estimate (FR5.6) — **pass**

### `/transfers/1/edit`: Correct a saved transfer (with a reason for key fields)

- **What it does:** Correct a saved transfer (with a reason for key fields)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/transfers_1_edit.webp)
- **Tested in the browser** (6 steps; the first 3):
  - Veterinarian: an imported transfer's BCS of 3.25 is shown as recorded, and the edit form accepts it (step 20a, DR-2) — **pass**
  - Veterinarian: moving a recorded ET date asks why, and saves it with the reason (FR2.46) — **pass**
  - Veterinarian: a save over someone else's newer save is refused, saying who changed it and when (REL-8) — **pass**

### `/pregnancy`: Pregnancy Monitoring

- **What it does:** Pregnancy-check worklist, calendar and per-transfer outcome history.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/pregnancy.webp)
- **Tested in the browser** (1 step; the first 1):
  - Every screen in use: the pregnancy worklist shows the pregnant transfers alone, as many as the button says, and keeps the choice in the address — **pass**

### `/pregnancy/calendar`: Calendar

- **What it does:** Calendar (a tab of Pregnancy Monitoring)
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/pregnancy_calendar.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Every screen in use: the check calendar lists a day's checks when the day is chosen, as many as the day shows — **pass**
  - Every screen in use: Next month moves the calendar one month on — **pass**

### `/pregnancy/diagnosis`: Record checks

- **What it does:** Record checks (a tab of Pregnancy Monitoring)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/pregnancy_diagnosis.webp)
- **Tested in the browser** (4 steps; the first 3):
  - Veterinarian: records a recipient sold before her check as lost to follow-up, not Open (FR4.20) — **pass**
  - Veterinarian: without a model the screen says so (FR5.26) — **not run this time (a step for another case, in a branch the run did not take)**
  - Veterinarian: a check dated before the transfer is refused, with the reason (FR4.13) — **pass**

### `/pregnancy/results`: Enter results

- **What it does:** Enter results (a tab of Pregnancy Monitoring)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/pregnancy_results.webp)
- **Tested in the browser** (4 steps; the first 3):
  - Entering results: each transfer is listed with its checks as recorded, and nothing is chosen in advance (FR4.13) — **pass**
  - Entering results: Enter saves, with no mouse, and says the old value is kept (FR2.46) — **pass**
  - Entering results: the case holds the new result and the correction keeps the old one with the reason (FR2.46) — **pass**

### `/pregnancy/1`: One transfer's pregnancy follow-up

- **What it does:** One transfer's pregnancy follow-up
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/pregnancy_1.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Every screen in use: a transfer's follow-up lists both checks, pregnant then not pregnant, and the server's overall status — **pass**
  - Every screen in use: and offers to record a check on this transfer — **pass**

## 5 Pregnancy prediction

### `/ai/pregnancy-prediction`: Pregnancy Prediction

- **What it does:** Pregnancy probability from pre-transfer features, with SHAP factors.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/ai_pregnancy-prediction.webp)
- **Tested in the browser** (3 steps; the first 3):
  - Veterinarian: the estimate opened from it shows BCS 3.25, the value it would send, not 3.3 (step 20a) — **pass**
  - No model installed: the estimate screen says no trained model is installed (FR5.26) — **pass**
  - No model installed: and offers no estimate — **pass**

## 6 Embryo grading

### `/ai/embryo-grading`: Embryo Image Grading

- **What it does:** Poor or usable from a blastocyst image, with the regions behind the answer, when a trained model is installed; Settings shows whether one is.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/ai_embryo-grading.webp)
- **Tested in the browser** (11 steps; the first 3):
  - Embryologist: before grading, the page says what the grader was trained and tested on, from its own record (FR6.10, AIG-2) — **pass**
  - Embryologist: while the image is graded the page says so (PER-6) — **pass**
  - Embryologist: grades the image poor or usable as the server does, and keeps it beside the embryo's own grade (FR6.4, FR6.5) — **pass**

## 7 Dashboard, analytics and public results

### `/dashboard`: Dashboard

- **What it does:** Your role's home; for administrators and researchers, the programme's figures and trends under the filters.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/dashboard.webp)
- **Tested in the browser** (15 steps; the first 3):
  - Embryologist: the home is today in the laboratory, with the lab's own menu, client orders to read and nothing of the field's or the administrator's (FR7.11, FR1.17, FR2.58) — **pass**
  - Veterinarian: the home is today in the field, with no laboratory in the menu (FR7.11, DEC-82) — **pass**
  - Veterinarian: the home shows the overdue checks as the server counts them, and opens them (FR7.11, FR4.21) — **pass**

### `/ai/model-performance`: Model Performance

- **What it does:** How the pregnancy model scored on cases it never saw, its versions and its monitoring.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/ai_model-performance.webp)
- **Tested in the browser** (3 steps; the first 3):
  - Researcher: the model versions are listed with their evaluation and the one that serves (FR5.23) — **pass**
  - Researcher: monitoring shows its outcomes, or that there are none yet, and never a figure from too few (FR5.14) — **pass**
  - Researcher: the retrain requests are listed, and a researcher is offered no action on them (FR5.15) — **pass**

### `/analytics`: Analytics

- **What it does:** Eight analysis pages under the dashboard's filters, each rate with its counts and 95% interval.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/analytics.webp)
- **Tested in the browser** (3 steps; the first 3):
  - Administrator: no stage of the transfers' journey exceeds 100% of the one before (FR7.3) — **pass**
  - Administrator: a transfer awaiting its check is counted as awaiting, not as a result (FR7.22) — **pass**
  - Researcher: reads the analytics — **pass**

### `/analytics/charts`: Charts

- **What it does:** Charts (a tab of Analytics)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/analytics_charts.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Administrator: the trend says which of its points still wait for checks (FR7.22) — **pass**
  - Administrator: the results chart shows those awaiting a result apart from those not pregnant (FR7.22) — **pass**

### `/analytics/research`: Research

- **What it does:** Research (a tab of Analytics)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/analytics_research.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Researcher: the protocol ladder names the confounding and gives no number where the records cannot support one (FR7.14) — **pass**
  - Researcher: what is missing is counted over time, by farm and by technician, by name for a researcher too (FR7.25, DEC-193) — **pass**

### `/analytics/lab`: Lab

- **What it does:** Lab (a tab of Analytics)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/analytics_lab.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Researcher: donor production counts a pooled session for each donor and says so (FR3.9, DEC-94) — **pass**
  - Researcher: no request was refused — **pass**

### `/analytics/et`: Transfers

- **What it does:** Transfers (a tab of Analytics)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/analytics_et.webp)
- **Tested in the browser** (1 step; the first 1):
  - Every screen in use: transfer analysis gives fresh and frozen embryos the transfers and pregnancies the server counts — **pass**

### `/analytics/pregnancy`: Pregnancy

- **What it does:** Pregnancy (a tab of Analytics)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/analytics_pregnancy.webp)
- **Tested in the browser** (1 step; the first 1):
  - Researcher: CL size and body condition are shown with their counts, and the two checks apart (FR7.13) — **pass**

### `/analytics/farms`: Farms

- **What it does:** Farms (a tab of Analytics)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/analytics_farms.webp)
- **Tested in the browser** (1 step; the first 1):
  - Every screen in use: the farm comparison counts the busiest farm's transfers as the farm list and the server do — **pass**

### `/analytics/technicians`: Technicians

- **What it does:** Technicians (a tab of Analytics)
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/analytics_technicians.webp)
- **Tested in the browser** (3 steps; the first 3):
  - Researcher: the researcher reads technicians by name on screen (DEC-193) — **pass**
  - Researcher: technicians stand beside what their own cases predict, never ranked, and the few-results ones are left out (FR7.27) — **pass**
  - Researcher: technician and protocol together give an answer, or the reason there is none (FR7.15) — **pass**

## 8 Quality control

### `/quality`: Quality Control

- **What it does:** Lab QC charts, anomalies and the data-issue review queue.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/quality.webp)
- **Tested in the browser** (14 steps; the first 3):
  - Embryologist: reads quality control without any comparison of people (FR7.27, FR8.4) — **pass**
  - Administrator: with too few operator months the run stops, saying why (FR8.8) — **pass**
  - Administrator: the page says what the figures are measured against, with every threshold (FR8.2, FR8.15) — **pass**

### `/quality/issues`: Issue queue

- **What it does:** Issue queue (a tab of Quality Control)
- **Who opens it:** Admin ✅ · Lab ✅ (IVF batches only) · Vet ⛔ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/quality_issues.webp)
- **Tested in the browser** (2 steps; the first 2):
  - Every screen in use: the issue queue shows one severity alone, as many as its button says — **pass**
  - Every screen in use: no request was refused on these screens — **pass**

## 9 Literature assistant

### `/assistant`: Research Assistant

- **What it does:** Search the literature library; each passage names its paper.
- **Who opens it:** Admin ✅ · Lab ⛔ · Vet ⛔ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/assistant.webp)
- **Tested in the browser** (6 steps; the first 3):
  - Researcher: the literature assistant declines a question about one animal and points to the pregnancy estimate (FR9.13) — **pass**
  - Researcher: while the papers are searched the page says so (PER-6) — **pass**
  - Researcher: a dose question is answered from the 60 papers' passages, with the notice that it is not a prescription (FR9.10, FR9.14) — **pass**

## 10 Reports, audit and export

### `/orders`: Client Orders

- **What it does:** What each client ordered and how far each order has got, counted from the linked transfers and inseminations.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/orders.webp)
- **Tested in the browser** (10 steps; the first 3):
  - Administrator: the order's code is the server's: the form shows none to type (DEC-172) — **pass**
  - Administrator: a new order's embryos are stored 6 months unless changed (DEC-172) — **pass**
  - Administrator: the form refuses 5 months of storage before saving (0 or 6 to 36, DEC-172) — **pass**

### `/orders/1`: One client order

- **What it does:** One client order: lines, progress counted from linked records
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/orders_1.webp)
- **Tested in the browser** (3 steps; the first 3):
  - Veterinarian: reads an imported order's progress: no delivered count without its definition, no terms, no edit (FR2.56, FR2.58) — **pass**
  - Veterinarian: no other request was refused — **pass**
  - Administrator: signs in and lands on the dashboard — **pass**

### `/reports`: Reports

- **What it does:** Export the records as CSV, PDF or JSON; monthly and client reports.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ✅ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/reports.webp)
- **Tested in the browser** (5 steps; the first 3):
  - Administrator: exports the transfers, and the screen gives the file's own row count (FR10.7) — **pass**
  - Administrator: the file, saved in the run's own folder, says what it holds and how many rows (FR10.7) — **pass**
  - Administrator: no request was refused — **pass**

## 11 Matching

### `/matching`: Matching

- **What it does:** The recipients who may receive an embryo on a day; ranked only when the model clearly beats chance.
- **Who opens it:** Admin ✅ · Lab ✅ · Vet ✅ · Researcher ⛔ · Viewer ↪ /welcome
- **Picture:** [Admin's view](evidence/full-check-2026-12-02/screens/admin/matching.webp)
- **Tested in the browser** (4 steps; the first 3):
  - Matching: while the model does no better than chance, the page says ranking is not offered and why (FR11.12) — **pass**
  - Matching: and offers no ranking button then — **pass**
  - Matching: lists the eligible recipients with what is recorded, and everyone left out with the reason (FR11.8, FR4.15) — **pass**
