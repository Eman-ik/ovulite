# User journeys — 2026-11-21 08:21

167 of 167 steps passed. App http://localhost:5174, API http://127.0.0.1:8000. Screenshots: e2e/out/journeys/.

| Journey | Step | Result |
|---|---|---|
| Embryologist | signs in and lands on the dashboard | pass |
| Embryologist | the home is today in the laboratory, with the lab's own menu and nothing of the field's or the administrator's (FR7.11, FR1.17) | pass |
| Embryologist | before grading, the page says what the grader was trained and tested on, from its own record (FR6.10, AIG-2) | pass |
| Embryologist | while the image is graded the page says so (PER-6) | pass |
| Embryologist | grades the image poor or usable as the server does, and keeps it beside the embryo's own grade (FR6.4, FR6.5) | pass |
| Embryologist | every grading result is kept with its model version, its image, the user and the time (FR6.9) | pass |
| Embryologist | a degenerate embryo is outside what the model can assess: no answer shown, none kept (FR6.16) | pass |
| Embryologist | records the embryo the veterinarian will choose (through the API, set-up) | pass |
| Embryologist | opens the laboratory with no request refused | pass |
| Embryologist | lists the workbook's pooled OPU sessions with both donors (FR3.12) | pass |
| Embryologist | a pooled session's page names each of its donors (FR3.12) | pass |
| Embryologist | voids a session entered in error, giving a reason, and it leaves the list (FR2.47) | pass |
| Embryologist | the voided session is kept, with the reason, for administrators only (FR2.47) | pass |
| Embryologist | adds three straw positions to the bank's list (FR3.16) | pass |
| Embryologist | records a client's frozen embryo, kept 2 years from its freezing unless set otherwise (FR3.17, FR3.18) | pass |
| Embryologist | places it in a straw: the move is recorded and the map shows it there (FR3.16, FR3.19) | pass |
| Embryologist | moves it to another straw, kept as from and to; the first straw is free again (FR3.19) | pass |
| Embryologist | brings its storage end forward (asked why) and it is listed among those ending within 60 days (FR3.21) | pass |
| Embryologist | sets up an OPU session, its IVM batch and an IVF batch (through the API) | pass |
| Embryologist | the batch's page shows the lineage its embryos will take, not a field to type it (FR3.4) | pass |
| Embryologist | the fresh-embryo form starts with no stage and no grade, and is not sent without them (step 20a) | pass |
| Embryologist | an added row starts empty too, not as a copy of the row above (step 20a) | pass |
| Embryologist | a degenerate embryo cannot be chosen as transferable on the form (DEC-113 proposed) | pass |
| Embryologist | records the two embryos from the form (FR3.4) | pass |
| Embryologist | the form sent twice records the embryos once: two requests, the second answered as the first (REL-9) | pass |
| Embryologist | each embryo carries the batch's OPU session, donor, sire and OPU date, fresh, as entered (FR3.4, BR3.4) | pass |
| Embryologist | a look at an embryo starts with no day, stage or grade chosen (step 20a) | pass |
| Embryologist | a look without its day is not recorded, and the form says why (step 20a) | pass |
| Embryologist | a look with its day and stage is recorded, the grade left blank as entered (step 20a) | pass |
| Embryologist | the look's day does not fit the IVF date: kept, and flagged on the timeline (FR3.14) | pass |
| Embryologist | reads the worklist without the inseminations part, which this role does not read (FR4.12) | pass |
| Veterinarian | signs in and lands on the dashboard | pass |
| Veterinarian | the home is today in the field, with no laboratory in the menu (FR7.11, DEC-82) | pass |
| Veterinarian | the home shows the overdue checks as the server counts them, and opens them (FR7.11, FR4.21) | pass |
| Veterinarian | what is typed on a form is kept on this computer before it is saved (USE-12) | pass |
| Veterinarian | leaving the form with changes not saved asks first, and staying keeps what was typed (USE-12) | pass |
| Veterinarian | opened again, the form offers the draft and restores it when asked, never by itself (USE-12) | pass |
| Veterinarian | signing out is not held up by the form, and removes every draft (USE-12) | pass |
| Veterinarian | is told the ET number is required (FR2.3) | pass |
| Veterinarian | finds the lab's Transferable embryo in the list (FR4.3) | pass |
| Veterinarian | the CL box takes 10.25 mm and refuses 10.255 (DR-1) | pass |
| Veterinarian | before saving, the form names BCS and heat day as not recorded (step 20a) | pass |
| Veterinarian | once heat day is entered, the note names BCS only (step 20a) | pass |
| Veterinarian | saves the transfer | pass |
| Veterinarian | a saved form leaves no draft behind and asks nothing on leaving (USE-12) | pass |
| Veterinarian | the embryo is now Transferred (FR4.6) | pass |
| Veterinarian | an imported transfer's BCS of 3.25 is shown as recorded, and the edit form accepts it (step 20a, DR-2) | pass |
| Veterinarian | an imported frozen embryo transferred 9 days after its OPU is flagged on its page, not changed (FR3.14) | pass |
| Veterinarian | the status form chooses nothing in advance (FR2.27) | pass |
| Veterinarian | records her as sold or moved, with the date and reason, and keeps the change (FR2.27) | pass |
| Veterinarian | a transfer to her today is refused, naming her status (FR2.27) | pass |
| Veterinarian | the transfer form does not offer her (FR2.27) | pass |
| Veterinarian | on natural heat the transfer form asks for the observed estrus date (FR4.27) | pass |
| Veterinarian | the cow's protocol step is on the worklist (FR4.33) | pass |
| Veterinarian | the step is recorded on her cycle and shows as done (FR4.33) | pass |
| Veterinarian | the transfers list narrows to implausible timing, each row marked Timing (FR3.14) | pass |
| Veterinarian | the estimate opened from it shows BCS 3.25, the value it would send, not 3.3 (step 20a) | pass |
| Veterinarian | the transfer's page names it by its ET number | pass |
| Veterinarian | the page offers the pregnancy estimate (FR5.6) | pass |
| Veterinarian | the estimate opens filled from the transfer (FR5.6) | pass |
| Veterinarian | before any estimate, the page states the model's own verdict from its record (AIG-8, AIG-2) | pass |
| Veterinarian | while the estimate is worked out the page says so (PER-6) | pass |
| Veterinarian | the estimate is stored against the transfer (FR5.5) | pass |
| Veterinarian | no interval is invented (FR5.8) | pass |
| Veterinarian | the inputs not entered are listed (FR5.22) | pass |
| Veterinarian | the factors name this case's inputs with its values (FR5.9) | pass |
| Veterinarian | the model's limits are stated beside the number | pass |
| Veterinarian | the estimate itself is marked experimental, and its band's thresholds are said to be proposed (AIG-8, OI-7) | pass |
| Veterinarian | an estimate cannot become the one that counts after its transfer, and the screen says why (FR5.21) | pass |
| Veterinarian | marks the estimate for today's transfer as the one that counts (FR5.21) | pass |
| Veterinarian | records a recipient sold before her check as lost to follow-up, not Open (FR4.20) | pass |
| Veterinarian | a check dated before the transfer is refused, with the reason (FR4.13) | pass |
| Veterinarian | records the check, dated today, as Pregnant | pass |
| Veterinarian | the follow-up lists the check once, though the transfer's PC1 field holds it too | pass |
| Veterinarian | the worklist lists the transfer just found pregnant for its second check, with no invented deadline (FR4.12) | pass |
| Veterinarian | and the inseminations awaiting a check, kept apart from the transfers (FR4.12) | pass |
| Veterinarian | moving a recorded ET date asks why, and saves it with the reason (FR2.46) | pass |
| Veterinarian | the transfer's page lists the correction, old and new date, and why (FR2.46) | pass |
| Veterinarian | the transfer's page shows its stored estimate with the model's verdict (AIG-8) | pass |
| Veterinarian | the case history lists the transfer, then the check just recorded (FR2.5) | pass |
| Veterinarian | a veterinarian sees the case's OPU in its history with no link into the lab (FR2.5, DEC-82) | pass |
| Veterinarian | a save over someone else's newer save is refused, saying who changed it and when (REL-8) | pass |
| Veterinarian | the other person's change stands | pass |
| Veterinarian | the transfer form offers the frozen embryo for its thaw, not for the transfer (BR3.20) | pass |
| Veterinarian | records the thaw, and the thawed embryo is chosen for the transfer (FR3.20) | pass |
| Veterinarian | the embryo left its straw, which is free again; the thaw names where it came from (FR3.16) | pass |
| Veterinarian | cannot give the pregnant recipient another embryo, and is told which transfer holds her (FR4.15) | pass |
| Veterinarian | records an insemination, which then waits for its check (FR4.30, FR4.34) | pass |
| Veterinarian | records its check; the insemination rate stands apart, with its counts (FR4.32, FR7.29) | pass |
| Veterinarian | reserves the lab's embryo for a recipient's planned transfer; the embryo is held for her (FR4.19) | pass |
| Veterinarian | the transfer form names her plan and chooses its embryo (FR4.19) | pass |
| Veterinarian | saving her transfer carries the plan out, with the transfer it became (FR4.19) | pass |
| Veterinarian | cancels a plan with its reason; the fresh embryo returns to stock (FR4.19) | pass |
| Veterinarian | ends a treatment cycle as not transferred, with the reason; it is not left open (FR4.29) | pass |
| Veterinarian | the transfer form warns that the recipient was evaluated Not Recommended (FR4.18) | pass |
| Veterinarian | saving asks why the transfer goes ahead, and keeps the reason with the transfer (FR4.18) | pass |
| Veterinarian | the transfer's page shows the override and its reason (FR4.18) | pass |
| Veterinarian | reads an imported order's progress: no delivered count without its definition, no terms, no edit (FR2.56, FR2.58) | pass |
| Veterinarian | no other request was refused | pass |
| Administrator | signs in and lands on the dashboard | pass |
| Administrator | the home is the programme today, and the menu holds every team's work and the administration (FR7.11, FR1.17) | pass |
| Administrator | the pregnancy rate shows its sample, never a bare figure (FR7.7) | pass |
| Administrator | the trends key their incomplete periods (FR7.22) | pass |
| Administrator | the gallery shows 'No result yet' apart from 'Not pregnant' (FR7.22) | pass |
| Administrator | the funnel says live births are recorded outcomes only, with no percentage (FR4.9) | pass |
| Administrator | an undated loss reads 'date not recorded' with the register's words (FR4.9, DR-31) | pass |
| Administrator | the case history runs from the OPU, linked to its session, to the undated loss listed last (FR2.5, BR2.5) | pass |
| Administrator | the funnel never exceeds 100% of the stage before (FR7.3) | pass |
| Administrator | this month, with a transfer awaiting its check, is marked incomplete (FR7.22) | pass |
| Administrator | lists the clients by name, linked from their transfers (FR2.51) | pass |
| Administrator | acknowledges an Open QC alert and assigns it to the lab (FR8.6) | pass |
| Administrator | resolves it, saying how; the alert shows who resolved it and how (FR8.6) | pass |
| Administrator | records the vet team's answer to an open question (FR2.48) | pass |
| Administrator | closes it with the action taken; the flag says who closed it and what was done (FR2.48) | pass |
| Administrator | sees the users, including the QA accounts | pass |
| Administrator | exports the transfers, and the screen gives the file's own row count (FR10.7) | pass |
| Administrator | the file, saved in the run's own folder, says what it holds and how many rows (FR10.7) | pass |
| Administrator | no request was refused | pass |
| Administrator | records an order on screen, with what counts as delivered (FR2.53, DEC-108) | pass |
| Administrator | links the veterinarian's transfer by ET number; pregnant before day 83, it awaits the check that delivers it (FR2.55, FR2.56) | pass |
| Administrator | refuses to complete the order with nothing delivered, and says so (§3.12.9) | pass |
| Administrator | while the client report is built the page says so (PER-6) | pass |
| Administrator | downloads the order's client report as CSV: as of when, its progress, the linked transfer (FR10.14) | pass |
| Administrator | and as a PDF (FR10.14) | pass |
| Administrator | the client's page keeps both reports, as produced, with who and when (FR10.15) | pass |
| Administrator | records that the report was sent, to whom (FR10.15) | pass |
| Administrator | downloads that report again exactly as produced (FR10.15) | pass |
| Administrator | Settings lists every configurable value with its value and who changes it, and the changes recorded (MAINT-8) | pass |
| Administrator | a synthetic import says so on its batch and in the history, and its rows stay in staging (FR7.26) | pass |
| Administrator | the import reads the declared date format, flags the near-duplicate tag, names what it would create, and waits for the tag to be confirmed (FR2.34, FR2.30, FR2.44) | pass |
| Administrator | while the file is checked the page says so (PER-6) | pass |
| Administrator | a file imported before is stopped with the earlier import named, and imported again only once confirmed (FR2.35) | pass |
| Researcher | signs in and lands on the dashboard | pass |
| Researcher | the home gives the first-check rate with its counts and 95% interval, as the server computed it (FR7.11, FR7.7) | pass |
| Researcher | the menu reads records and offers no writing screen (FR1.17) | pass |
| Researcher | the literature assistant declines a question about one animal and points to the pregnancy estimate (FR9.13) | pass |
| Researcher | while the papers are searched the page says so (PER-6) | pass |
| Researcher | a dose question is answered from the 60 papers' passages, with the notice that it is not a prescription (FR9.10, FR9.14) | pass |
| Researcher | reads the analytics | pass |
| Researcher | donor production counts a pooled session for each donor and says so (FR3.9, DEC-94) | pass |
| Researcher | reads the transfer but is offered no edit and no estimate (reads all, changes none) | pass |
| Researcher | reads ET 150's CL size to 0.01 mm, as recorded (DR-1) | pass |
| Researcher | no request was refused | pass |
| Viewer | anyone sees the programme's first-check rate with the counts behind it, on the results page (FR7.30) | pass |
| Viewer | signs in and lands on the welcome page, not the staff screens (SEC-17) | pass |
| Viewer | is sent back from the transfer records | pass |
| Viewer | sees the programme's results, the retained rate included, with their counts (FR7.31) | pass |
| Viewer | narrows them to one breed; a group too small to show says so instead of a number (FR7.31, FR7.32) | pass |
| Viewer | sends a consultation request and sees it open (FR1.25) | pass |
| Viewer | an administrator sees who asked on the Consultations tab and marks it handled; the viewer sees Handled | pass |
| No model installed | the estimate screen says no trained model is installed (FR5.26) | pass |
| No model installed | and offers no estimate | pass |
| Invitation | the administrator gets a link to send, shown once | pass |
| Invitation | the invitation is listed as waiting | pass |
| Invitation | the link, opened signed out, names the role and the email | pass |
| Invitation | a short password is refused (FR1.9) | pass |
| Invitation | the account is created | pass |
| Invitation | the new veterinarian signs in at once | pass |
| Invitation | the link does not work a second time | pass |
| Idle sign-out | a warning comes before the sign-out | pass |
| Idle sign-out | and counts down | pass |
| Idle sign-out | Stay signed in keeps the session | pass |
| Idle sign-out | doing nothing for the whole period ends it | pass |
| Idle sign-out | the sign-in page says why | pass |
| Idle sign-out | and the server refuses to renew the session | pass |
| Sign-in throttling | the eleventh wrong attempt in a minute is refused | pass |
| Sign-in throttling | the screen says how long to wait | pass |
