# The demo, role by role

| | |
|---|---|
| **Status** | Current. What to show in the final demo, in what order, what to say, and what not to claim; how to prepare and rehearse it. |
| **Version** | 1.22, 20 December 2026 (the model's scores are in the (i), DEC-197). 1.21, 20 December 2026 (the demo of 20 December; an order from the client's message to its handover; tracking; Analytics redrawn). 1.20, 4 December 2026 |
| **Applies to** | The demo stack (`scripts/demo.ps1`, `docker-compose.demo.yml`) on this laptop, release 0.11.0, with the code of 20 December (`d85d14a`, migration 072, DEC-193). Setup: [RUNNING.md](RUNNING.md); per-step checks: [CHECKING.md](CHECKING.md). |
| **Changes** | Updated when a screen in it changes. Follow [Changing the documentation](README.md#changing-the-documentation). |

---

## 1. Before the day

1. **Close the development servers** (ports 8000 and 5174) and start Docker Desktop, then `scripts\demo.ps1 start`.
   It starts the demo's containers as they were built (release 0.11.0 with the code of 20 December, migration 072) and says the release; it
   refuses while another program holds either port. **Never `up` or `reset` before the demo:** both build the images
   from the code checked out now and migrate the demo database to it, so they refuse unless given `-Build`.
2. **Look at what the demo holds.** It is staged for the demonstration: two orders at every step, a new lead, and 30
   recipient evaluations dated 19 December, which Matching accepts until 26 December (§7, step 9). To go back to
   how it stood before the update of 20 December: `scripts\demo.ps1 restore -From backups\demo\2026-12-20_013113`. An older
   backup brings back the demo of its own day; the backend migrates it forward when it starts.
3. **Take a backup:** `scripts\demo.ps1 backup`. It writes `backups\demo\<time>\`: the database dump, the uploads
   folder (the graded images, kept since Phase 2 step 28) and a manifest (when, which commit, the migration, the dump's
   SHA-256, the rows in 18 tables).
4. **Rehearse:** `backend\venv\Scripts\python.exe scripts\demo_rehearsal.py` does, as each role, what sections 3 to 8
   show and says pass or FAIL for each step. It writes records (a session, a batch, two embryos, a recipient, a
   transfer, an estimate, a check), so then:
5. **Restore:** `scripts\demo.ps1 restore -From backups\demo\<time>`. It refuses a dump whose SHA-256 differs from its
   manifest and fails if any counted table differs afterwards. The demo then holds exactly what the backup held.
6. **Passwords** are in `.env.demo` (git-ignored): `DEMO_ADMIN_PASSWORD` for `admin`, `DEMO_STAFF_PASSWORD` for the
   others (a visitor has no login, DEC-150). Type them; never show the file on the projector.
7. **On the laptop:** the projector at 1280 × 720 or more (every page was checked at that size); Internet Download
   Manager may stay installed (the report button does not depend on it); open `http://localhost:5174`, not
   127.0.0.1. The demo needs no internet (DEC-159): Wi-Fi may be off. Then the WhatsApp link and email do not work; do not show them.

## 2. Order and timing

About 27 minutes. Each role signs in from the same browser window: sign out, then sign in as the next one.

| # | Who | Login | Shows | Minutes |
|---|---|---|---|---|
| 1 | Anyone, signed out | — | The programme's results, computed from the records | 2 |
| 2 | A visitor | — | Asks a question; it reaches the administrator | 1 |
| 3 | The administrator | `admin` | The programme today, a message that becomes a client and an order, its steps to the handover, a client's report kept on its history, the audit trail, a file imported twice | 5 |
| 4 | The embryologist | `demo_lab` | OPU to IVF to fresh embryos with their lineage, saved once though pressed twice; the grader; the frozen bank | 6 |
| 5 | The veterinarian | `demo_vet` | The worklist, a transfer, the estimate that says what it is worth, a check, the safety rule, a recipient sold | 8 |
| 6 | The researcher | `demo_research` | Rates with their intervals; the literature assistant | 4 |
| 7 | Close | — | What is not built, and what comes next | 1 |

## 3. Signed out: our results

Open `http://localhost:5174`, then **Our results**.

- Show: transfers, farms and the first-check pregnancy rate, each with its count; fresh against frozen; the months.
- Say: every figure on this page is computed by the server from the transfer records at the moment it is opened.
  A group with fewer than 20 results is hidden, and the page says so.
- Do not say: that the rate is good or bad compared with anyone else; nothing here compares with other programmes.

## 4. A visitor's message and a client's tracking (no login)

- **Track your order** on the landing page: type the tracking ID of an order (administrators read it on the order's page).
  The client sees the stages and counts only, never an animal, a name or a term (DEC-191).
- At the foot of the results page, **Ask us**: a name, an email, a number and a question, then **Send**.
- Say: a visitor needs no account and sees totals only; staff data is refused by the server. The question reaches the
  administrator: in the next part, **Messages** lists it with **Answer on WhatsApp** and **Answer by email**.

## 5. The administrator (`admin`)

1. **The programme today:** what waits for an administrator across every team (sign-ups, review flags, quality alerts,
   overdue checks, this week's transfers, plans to act on, open orders). Each figure links to the records it counts;
   a figure that cannot be computed says why instead of showing 0.
2. **Users & approvals:** a pending sign-up is approved as a viewer; a staff role is a separate, audited change.
3. **From a message to a handover** (DEC-171 to DEC-192): **Messages** › **Make client**, then **New order**: the form
   opens filled from the message. Breeds, the number of pregnancies and the storage months are asked; the order gets its code
   and tracking ID. **Start order** sets the day of the first OPU and who does it, and that person's bell rings. Then open one
   of the staged orders at each stage: **Where each line stands** names each step, its day and who recorded it. The last
   step is **Record the handover**, of pregnancies confirmed at the second check.
4. **Client orders:** open one order. Its progress is counted from the linked transfers and inseminations, never from
   the totals the sheets wrote. **Client report** saves a PDF of that client's records only. Open the client's page:
   **Client history and reports** keeps that PDF exactly as it was produced, with who and when; **Mark sent** records
   the sending once (FR10.15).
5. **Audit trail:** each change with who, when, and the value before and after (never a password).
6. **Data import:** choose `docs/demo/import-twice.csv`, type a source ("Demo: a file sent twice"), **Validate and
   save preview**, then **Import 1 accepted rows**. Choose the same file again and validate: the app says it was
   imported before, naming the file, the date and who, and asks. OK: the review says it repeats that import, and its
   row is listed as a matching record, not imported twice (FR2.35). While each step runs, a line says what it is
   doing (PER-6).
- Do not say: that "delivered" is settled for the imported orders (a new order counts a pregnancy confirmed at the second check, DEC-175). It is counted only under a definition the order
  records, and none is assumed for them (DEC-108, awaiting the owner).

## 6. The embryologist (`demo_lab`)

1. **Today in the lab:** sessions, batches in culture, embryos to grade, freeze or send to transfer.
2. **OPU sessions:** a pooled session lists each donor, and its embryos have mixed lineage.
3. **IVF laboratory › IVF batches**, open a recent batch: **Record fresh embryos** names the donor, sire and OPU date
   the embryos will take. Enter two rows; choose *Not graded* and Discarded for one (a degenerated embryo, DEC-155,
   proposed); mark it Discarded with a reason; double-click **Record 2 embryos**: they are recorded once. A second
   request, sent while the first is saving or after a timeout, gets the first one's answer and saves nothing
   (REL-9). Open one: it carries the batch's lineage.
4. **Grading:** "About this grader" first: it answers poor or usable, never a grade; trained on public *Bos indicus*
   images (Rocha 2017), 61 of 72 right on images it had never seen (85%, 95% range 74.7 to 91.2%), against 59.7% for
   always answering "usable". Upload an image; the answer sits beside the embryologist's own grade, which it never
   changes.
5. **Embryos › Embryo bank** (no longer in the sidebar, DEC-164): tanks, canisters and straws; one embryo per straw; a thaw is recorded once. **Record a frozen
   embryo** asks where it came from: made here (IVF, from its batch), MOET, or brought in; nothing is assumed, and
   one made here without its batch is refused (stages are not skipped).
6. **IVF batches › New:** the semen type, then **Sorted to**: Female or Male for sexed semen, Not sorted for
   conventional; the batch's page names it.
- Do not say: that the grader grades embryos 1 to 3, or that it was tested on Ovulite's own images. Whether grades 1
  and 2 are both "usable" is the owner's answer, confirmed by the vet team on 2 December (DEC-156).

## 7. The veterinarian (`demo_vet`)

1. **Today in the field** and **Worklist:** checks due and overdue (first check 25 to 60 days after the transfer),
   transfers planned, recipients in synchronization; each item says why it is listed.
2. **Embryo transfers › New ET transfer:** a recipient, a Transferable embryo, today. Saved, the embryo becomes
   Transferred; the transfer page shows its case history from OPU to transfer.
3. **Estimate pregnancy chance** from the transfer page: on the demo the estimate is made by the labelled demonstration
   model (DEC-157; trained on every row since 3 December, DEC-162). The page says **Experimental**, and its (i) gives the scores:
   0.61 on records it had not seen and 0.52 on the programme's later months, where 0.50 is a coin toss (since DEC-177 the screen
   no longer says what it was trained on: 1,417 sample transfers and 929 of the programme's, DEC-163, said aloud); elsewhere the served model's ROC-AUC 0.49
   on 165 later transfers. Grade 3 gives a lower estimate than grades 1 and 2. The estimate is marked
   experimental, with its band's thresholds said to be proposed. Inputs outside the training cases are named in words.
4. **Pregnancy checks:** record the first check. The follow-up table lists it once.
5. **The safety rule:** try another transfer to the same recipient: refused, because she is recorded pregnant.
   A transfer dated before its embryo's OPU, IVF, freezing or thaw is refused too, naming both dates.
6. **A recipient sold:** on another recipient's page, the **Status** panel: Sold or moved, today, the reason,
   **Record status**. The transfer form no longer offers her, and the server refuses a transfer to her from that day
   (FR2.27); her history keeps the change.
7. **The transfer form** also keeps the side transferred to, location, difficulty and notes, and **Estimate
   pregnancy chance (new tab)** before saving says that estimate is not linked and does not count.
8. **Artificial Insemination:** a cycle's semen and **Sorted to**; on an inseminated cow, **Record the calving or
   loss**: its days from the insemination are worked out, an undated one kept as written, and the cow is free for
   a transfer again. A transfer checked Pregnant and then Open says **Pregnancy lost between checks**; the first
   result stays.
9. **Matching:** an embryo, the day and how many to recommend (5 to 10, DEC-164), then **Rank them**. Each recipient shows **Match: n%**: the
   demonstration model's estimated chance of pregnancy with this embryo, beside what is recorded about her and why.
   A recipient is estimated only with a CL measured at most 7 days before the day: the demo holds 30 evaluations dated
   19 December, enough until 26 December; for a demo on a later day, take a backup and run
   `.work/matching/add_evaluations.py --day <that day>`. Choosing one plans nothing and records no transfer.
- Do not say: that the estimate helps decide a transfer. It does not, and every screen that shows it says so.

## 8. The researcher (`demo_research`)

The demo holds sample records beside the programme's own since 25 November (DEC-147), rebuilt on 3 December like the
programme's at about 55% pregnant, grades 1, 2 and 3 (ET 2001 to 3584, DEC-163): say so to the panel. ET 2001 and above are sample;
a rate shown there is not the programme's result.

1. **The programme's results:** each rate with its count and 95% interval; a group is coloured only when its whole
   interval sits above or below the programme's rate, and groups under 20 results are flagged.
2. **Analytics** (redrawn on 19 December, DEC-193): eight pages under one row of filters (dates, farm, breed, fresh or frozen,
   protocol, technician). Each chart's (i) says how it is counted; a colour means the whole interval sits off the programme's
   rate. The researcher reads names on screen; the files carry codes. **Model performance** shows the recorded test, and that
   the model is experimental.
3. **Literature:** ask "What evidence links progesterone to pregnancy after bovine embryo transfer?". The local model
   answers in about a minute on this laptop, each claim citing the papers' passages. The server, not the model, checks
   that each claim's words come from the passages it cites (FR9.12): when they do not, it shows the passages and says
   why, which is what "What factors affect pregnancy rates after bovine embryo transfer?" gets from this small model,
   and the progesterone question can get too on another run (it did on 2 December): say that the server refused a
   claim its sources do not carry.
   Then ask "Will cow 57 get pregnant?": declined before any search, with a link to the pregnancy estimate.
- Do not say: that the assistant gives treatment advice. A dose answer carries the notice that it is not a
  prescription.

## 9. Close: what is not built

Say plainly: the screens keep today's look, one layout with each role's own menu and home (a look of its own per role is
the next step, [FRONTEND_BRIEF.md](FRONTEND_BRIEF.md)); the pregnancy model needs new data before it can help, and the grader
was trained on public images, not the programme's own. [STATUS.md](STATUS.md) lists every requirement.

## 10. If something goes wrong

| What you see | What to do |
|---|---|
| `demo.ps1 start` says a port is in use | Close the development servers (port 8000 or 5174), then run it again |
| "Network Error" on every page | The backend is starting or stopped: `scripts\demo.ps1 status`, then `start` |
| A literature answer takes long | The local model needs about a minute on this laptop; it stops at 120 seconds and says so |
| A record from the rehearsal is still there (ET 900000 or above, `REHEARSAL-…`, `DEMO-IMPORT-1`) | `scripts\demo.ps1 restore -From backups\demo\<time>` |
| Anything else | `scripts\demo.ps1 restore` from the morning's backup, or the one before the update of 20 December (`backups\demo\2026-12-20_013113`). Older: `backups\demo\2026-12-04_002848` (DEC-164; before the owner's entries `backups\demo\2026-12-03_231452`; the one before the sample was rebuilt is `backups\demo\2026-12-02_022252`); never `reset` before the demo (it builds today's code). Earlier demos are kept: 0.10.0 as `backups\demo\2026-11-24_204803` (048; its images are kept as `ovulite-demo-backend:0.10.0` and `ovulite-demo-frontend:0.10.0`), 0.9.0 as `backups\demo\2026-11-23_003340` (048), 0.8.0 as `backups\demo\2026-11-22_183806` (047) and 0.7.0 as `backups\demo\2026-11-22_135045` (044); each needs its own release's images |

## 11. After the demo

`scripts\demo.ps1 down` stops it and keeps the data. A backup taken after the demo keeps what was entered during it.
