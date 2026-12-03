# User journeys — 2026-12-03 13:35

305 of 305 steps passed. App http://localhost:5175, API http://127.0.0.1:8010. Screenshots: e2e/out/journeys/.

| Journey | Step | Result |
|---|---|---|
| Embryologist | signs in and lands on the dashboard | pass |
| Embryologist | the home is today in the laboratory, with the lab's own menu and nothing of the field's or the administrator's (FR7.11, FR1.17) | pass |
| Embryologist | reads quality control without any comparison of people (FR7.27, FR8.4) | pass |
| Embryologist | before grading, the page says what the grader was trained and tested on, from its own record (FR6.10, AIG-2) | pass |
| Embryologist | while the image is graded the page says so (PER-6) | pass |
| Embryologist | grades the image poor or usable as the server does, and keeps it beside the embryo's own grade (FR6.4, FR6.5) | pass |
| Embryologist | every grading result is kept with its model version, its image, the user and the time (FR6.9) | pass |
| Embryologist | the page confirms the image was uploaded and kept (FR6.11) | pass |
| Embryologist | shows the regions behind the answer, from the model that gave it (FR6.7) | pass |
| Embryologist | and hides them again (FR6.7) | pass |
| Embryologist | the same image file for another embryo is warned about, naming the first (FR6.17) | pass |
| Embryologist | the details entered with the image are sent and the answer is kept on that embryo (FR6.6) | pass |
| Embryologist | the page says how often the grader and the embryologist agree (FR6.18) | pass |
| Embryologist | a degenerated embryo is outside what the model can assess: no answer shown, none kept (FR6.16) | pass |
| Embryologist | describes the embryo from its records, the AI part labelled and what is missing said (FR6.20) | pass |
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
| Embryologist | the batch's page names its semen and the sex it was sorted to (FR3.3) | pass |
| Embryologist | the batch's page shows the lineage its embryos will take, not a field to type it (FR3.4) | pass |
| Embryologist | the fresh-embryo form starts with no stage and no grade, and is not sent without them (step 20a) | pass |
| Embryologist | an added row starts empty too, not as a copy of the row above (step 20a) | pass |
| Embryologist | quality is graded 1 to 3 on the form; a degenerated embryo is not graded (FR3.4, DEC-155) | pass |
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
| Veterinarian | a heat day of 99 is refused, and the form says which field and why (SEC-14) | pass |
| Veterinarian | saves the transfer | pass |
| Veterinarian | a saved form leaves no draft behind and asks nothing on leaving (USE-12) | pass |
| Veterinarian | keeps the side, location, difficulty and notes of the transfer (FR4.3) | pass |
| Veterinarian | the new transfer form offers the estimate before saving, filled from what it held and not linked (FR5.6) | pass |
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
| Veterinarian | the result shows the rate the model was trained on beside the programme's since (FR5.24) | pass |
| Veterinarian | the result is still there after opening another page and coming back (FR5.11) | pass |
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
| Veterinarian | names the sex its sexed semen was sorted to (FR4.31) | pass |
| Veterinarian | records its check; the insemination rate stands apart, with its counts (FR4.32, FR7.29) | pass |
| Veterinarian | records an insemination's calving with its days from the insemination, never estimated (FR4.32) | pass |
| Veterinarian | the calving frees the cow for a transfer (FR4.35) | pass |
| Veterinarian | warns that the embryo went to the side opposite the CL, and saves it (FR4.17) | pass |
| Veterinarian | records twins at calving, each calf as recorded, and a difficult birth (FR4.26) | pass |
| Veterinarian | offers fetal sex beside a Pregnant first check, as recorded (FR4.25) | pass |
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
| Administrator | the dashboard is the day's work and the counts: no chart gallery, and no model figure (DEC-146) | pass |
| Administrator | the home counts the viewers' messages and the menu opens them (FR1.25, CI-9) | pass |
| Administrator | the funnel says live births are recorded outcomes only, with no percentage (FR4.9) | pass |
| Administrator | an undated loss reads 'date not recorded' with the register's words (FR4.9, DR-31) | pass |
| Administrator | the case history runs from the OPU, linked to its session, to the undated loss listed last (FR2.5, BR2.5) | pass |
| Administrator | the trends key their incomplete periods (FR7.22) | pass |
| Administrator | the gallery shows 'No result yet' apart from 'Not pregnant' (FR7.22) | pass |
| Administrator | the funnel never exceeds 100% of the stage before (FR7.3) | pass |
| Administrator | this month, with a transfer awaiting its check, is marked incomplete (FR7.22) | pass |
| Administrator | lists the clients by name, linked from their transfers (FR2.51) | pass |
| Administrator | with too few operator months the run stops, saying why (FR8.8) | pass |
| Administrator | the page says what the figures are measured against, with every threshold (FR8.2, FR8.15) | pass |
| Administrator | the administrator runs quality control, and the run is kept with its settings (FR8.2, FR8.7) | pass |
| Administrator | the month is Critical: value, expected range, the methods that agree, and no cause (FR8.3) | pass |
| Administrator | the alert says the difference may be timing, not the person (FR8.17) | pass |
| Administrator | the run is listed with who made it (FR8.7) | pass |
| Administrator | downloads the quality control audit report (FR8.12) | pass |
| Administrator | the administrator takes a new quality alert and gives it to the lab (FR8.6) | pass |
| Administrator | closes it, saying what was done; the alert shows who closed it and how (FR8.6) | pass |
| Administrator | the page answers in words: the four numbers, how sure and where to look (DEC-149) | pass |
| Administrator | the bell lists the quality alerts and takes an answer there (FR8.6, DEC-149) | pass |
| Administrator | and Enter in the bell keeps it as being looked at (DEC-149) | pass |
| Administrator | the same finding is not raised again by the next run (FR8.14) | pass |
| Administrator | counts a person recorded twice as one history, with the reason (FR8.16) | pass |
| Administrator | records the vet team's answer to an open question (FR2.48) | pass |
| Administrator | closes it with the action taken; the flag says who closed it and what was done (FR2.48) | pass |
| Administrator | sees the users, including the QA accounts | pass |
| Administrator | exports the transfers, and the screen gives the file's own row count (FR10.7) | pass |
| Administrator | the file, saved in the run's own folder, says what it holds and how many rows (FR10.7) | pass |
| Administrator | no request was refused | pass |
| Administrator | runs a predefined report, and the history keeps it with its template and filters (FR10.8, FR10.9) | pass |
| Administrator | records a client's research consent with its date (FR10.13) | pass |
| Administrator | downloads the anonymised research export (FR10.13) | pass |
| Administrator | the public pages' visits are counted by page, naming nobody (FR7.34) | pass |
| Administrator | the audit trail's hash chain is checked, entry by entry, and is intact (FR10.12) | pass |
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
| Administrator | a file that is not UTF-8 is asked about, its text shown under the likely encoding, and read once chosen (FR2.42) | pass |
| Administrator | a CL column whose unit is not declared holds the preview; declared cm, it is converted to mm (FR2.41) | pass |
| Administrator | asked to import nothing unless every row is valid, the import waits while a row is refused (FR2.37) | pass |
| Administrator | a recipient is recorded as a donor too, one animal with one history (FR2.28) | pass |
| Administrator | an embryo released to a client leaves the inventory, final and not discarded (FR3.15) | pass |
| Administrator | the bank is summarised, and a stock count is kept beside the records with its difference (FR3.22) | pass |
| Researcher | signs in and lands on the dashboard | pass |
| Researcher | the home gives the first-check rate with its counts and 95% interval, as the server computed it (FR7.11, FR7.7) | pass |
| Researcher | the menu holds analyses only: no record, no estimate, no client and no writing screen (FR1.17, DEC-146) | pass |
| Researcher | the researcher's dashboard is the programme's charts, with no farm filter (FR7.11, DEC-146) | pass |
| Researcher | a record, an estimate or a client opened by its address is refused (FR1.4, FR1.17, DEC-146) | pass |
| Researcher | the server refuses the researcher the same records (FR1.4, SEC-17) | pass |
| Researcher | the literature assistant declines a question about one animal and points to the pregnancy estimate (FR9.13) | pass |
| Researcher | while the papers are searched the page says so (PER-6) | pass |
| Researcher | a dose question is answered from the 60 papers' passages, with the notice that it is not a prescription (FR9.10, FR9.14) | pass |
| Researcher | papers that differ are shown on both sides, each with its year (FR9.15, FR9.16) | pass |
| Researcher | a retracted paper is marked on the list and answers nothing (FR9.16) | pass |
| Researcher | the page says when the collection was last checked for retractions (FR9.16) | pass |
| Researcher | the model versions are listed with their evaluation and the one that serves (FR5.23) | pass |
| Researcher | monitoring shows its outcomes, or that there are none yet, and never a figure from too few (FR5.14) | pass |
| Researcher | the retrain requests are listed, and a researcher is offered no action on them (FR5.15) | pass |
| Researcher | reads the analytics | pass |
| Researcher | the researcher sees technicians as codes, never by name (DEC-146) | pass |
| Researcher | technicians stand beside what their own cases predict, never ranked, and the few-results ones are not shown (FR7.27) | pass |
| Researcher | technician and protocol together say when they cannot be estimated (FR7.15) | pass |
| Researcher | the protocol ladder names the confounding and gives no number where the records cannot support one (FR7.14) | pass |
| Researcher | the CL-size bands are shown with intervals, and no empty P4 chart (FR7.13) | pass |
| Researcher | what is missing is counted over time, by farm and by technician, as codes for a researcher (FR7.25, DEC-146) | pass |
| Researcher | donor production counts a pooled session for each donor and says so (FR3.9, DEC-94) | pass |
| Researcher | no request was refused | pass |
| Viewer | anyone sees the programme's first-check rate with the counts behind it, on the results page (FR7.30) | pass |
| Viewer | signs in and lands on the welcome page, not the staff screens (SEC-17) | pass |
| Viewer | is sent back from the transfer records | pass |
| Viewer | sees the programme's results, the retained rate included, with their counts (FR7.31) | pass |
| Viewer | narrows them to one breed; a group too small to show says so instead of a number (FR7.31, FR7.32) | pass |
| Viewer | sends a consultation request and sees it open (FR1.25) | pass |
| Viewer | a viewer's message reaches the administrator's home (FR1.25, CI-9) | pass |
| Viewer | and the bell names it, with a link that opens Messages (CI-9) | pass |
| Viewer | ET 150's CL size is read to 0.01 mm, as recorded (DR-1) | pass |
| Viewer | an administrator sees who asked and marks it handled; the viewer sees Handled | pass |
| A visitor with no account | reads the programme's success with no sign-in, the rate the server computed (FR7.30, FR7.33) | pass |
| A visitor with no account | a number that cannot be reached is refused, and the page says which to give | pass |
| A visitor with no account | sends the question with a name, an email and a number (FR1.25) | pass |
| A visitor with no account | it reaches the administrator once, with WhatsApp and email to answer (FR1.25, REL-9) | pass |
| A visitor with no account | and the administrator marks it handled | pass |
| A visitor with no account | no request was refused | pass |
| Matching | while the model does no better than chance, the page says ranking is not offered and why (FR11.12) | pass |
| Matching | and offers no ranking button then | pass |
| Matching | lists the eligible recipients with what is recorded, and everyone left out with the reason (FR11.8, FR4.15) | pass |
| Matching | no request was refused | pass |
| Corrections on screen | nothing is chosen in advance, and an evaluation cannot be saved without its date and decision (FR4.1, USE-2) | pass |
| Corrections on screen | the veterinarian records a recipient's evaluation, its progesterone and a quarter-point body condition kept as written (FR4.1) | pass |
| Corrections on screen | and the list shows it with no reload | pass |
| Corrections on screen | corrects it where it is shown (FR2.46) | pass |
| Corrections on screen | completes the recipient's own details (FR2.2) | pass |
| Corrections on screen | corrects a pregnancy check, giving the reason the server asks for (FR2.46) | pass |
| Corrections on screen | and voids one entered in error, with the reason (FR2.47) | pass |
| Corrections on screen | voids a transfer entered in error; it leaves the list and stays for administrators (FR2.47) | pass |
| Corrections on screen | the veterinarian adds a protocol (FR4.10) | pass |
| Corrections on screen | and retires it: it stays on record (FR2.13) | pass |
| Corrections on screen | a retired protocol is offered on no form | pass |
| Corrections on screen | no request was refused, but the correction that asked for its reason | pass |
| Corrections on screen | the administrator adds a technician (FR2.12) | pass |
| Corrections on screen | and retires them (FR2.13) | pass |
| Corrections on screen | the embryologist voids an embryo recorded twice (FR2.47) | pass |
| Corrections on screen | no request was refused | pass |
| Viewing as a role | an administrator opens the application as a veterinarian, and every screen says so (FR1.26) | pass |
| Viewing as a role | what the role may not open is refused as it is to the role | pass |
| Viewing as a role | and nothing can be changed | pass |
| Viewing as a role | stopping brings the administrator back | pass |
| Viewing as a role | no request was refused | pass |
| Entering results | each transfer is listed with its checks as recorded, and nothing is chosen in advance (FR4.13) | pass |
| Entering results | Enter saves, with no mouse, and says the old value is kept (FR2.46) | pass |
| Entering results | the case holds the new result and the correction keeps the old one with the reason (FR2.46) | pass |
| Entering results | no request was refused | pass |
| Accounts and data entry | a sign-up with an address already used, in other capitals, is refused and says why (FR1.11) | pass |
| Accounts and data entry | an administrator approves a sign-up with a note, and the account shows it (FR1.18) | pass |
| Accounts and data entry | the embryologist adds a semen supplier to its list in Settings (FR2.12) | pass |
| Accounts and data entry | the sire form offers it and saves the sire with it (FR2.12) | pass |
| Accounts and data entry | retired, it is no longer offered; the sire saved with it keeps it; a value off the list is refused (FR2.12) | pass |
| Accounts and data entry | the same donor tag at two farms is two donors (FR2.1) | pass |
| Accounts and data entry | the same tag at the same farm again is refused, and the form says why (FR2.1) | pass |
| Accounts and data entry | a case is found by the recipient's earlier tag on the case list (FR2.7) | pass |
| Accounts and data entry | and by the client's name (FR2.7) | pass |
| Accounts and data entry | the client filter leaves that client's cases only (FR2.8) | pass |
| Accounts and data entry | client, protocol and result combine: the case stays under its protocol and No result yet, not under Pregnant (FR2.8) | pass |
| Accounts and data entry | farm and dates combine on the ET team's list: the case is in its farm, out after its date, in its range (FR2.8) | pass |
| Accounts and data entry | heat observed starts Unknown, is saved as Yes, and an edit sets it back to Unknown (FR2.16) | pass |
| Import and safeguards | an embryologist who is not a data manager cannot open the import screen, and has no Imports in the menu (FR2.26) | pass |
| Import and safeguards | made a data manager in Settings, the embryologist opens the import screen and sees Imports (FR2.26) | pass |
| Import and safeguards | the recipient form offers the farms register, nothing typed, and the cow is saved on the farm chosen (FR2.33) | pass |
| Import and safeguards | a transfer's page shows the client's report as written, and where it differs from the register (FR2.50) | pass |
| Import and safeguards | the review queue lists questions on sires and recipients, each linking to its record (FR2.48) | pass |
| Import and safeguards | the review queue chooses its questions by category, each with its count (owner, 3 December 2026) | pass |
| Import and safeguards | Settings lists the voided records for the administrator (FR2.47) | pass |
| Import and safeguards | the IVF batches that break a rule are listed, marked Needs review with the rule (FR2.49, REL-10) | pass |
| Every screen in use | records an OPU session through the form: it is saved as entered and its page opens | pass |
| Every screen in use | the oocyte screen opens the new session with its oocytes recovered | pass |
| Every screen in use | grading more oocytes than were recovered is refused, saying both numbers | pass |
| Every screen in use | the session's oocytes are graded on screen and kept as entered (5, 4, 2 and 1 degenerate) | pass |
| Every screen in use | the embryo list shows one source alone when asked, as many as its button says | pass |
| Every screen in use | the animal registry lists the sires alone, as many as the server holds | pass |
| Every screen in use | a sire's page counts the transfers the registry gives him, and lists each of them | pass |
| Every screen in use | a donor's page counts her OPU sessions as the server does, the one just recorded among them | pass |
| Every screen in use | the pregnancy worklist shows the pregnant transfers alone, as many as the button says, and keeps the choice in the address | pass |
| Every screen in use | the check calendar lists a day's checks when the day is chosen, as many as the day shows | pass |
| Every screen in use | Next month moves the calendar one month on | pass |
| Every screen in use | a transfer's follow-up lists both checks, pregnant then not pregnant, and the server's overall status | pass |
| Every screen in use | and offers to record a check on this transfer | pass |
| Every screen in use | a transfer is found by its ET number, a different number from its record's key, and its page opens | pass |
| Every screen in use | an ET number no transfer has is said so, and nothing is opened | pass |
| Every screen in use | the farm list counts each farm's transfers as the server does (the busiest farm) | pass |
| Every screen in use | a registered site's page counts the transfers the farm list gives it | pass |
| Every screen in use | the farm comparison counts the busiest farm's transfers as the farm list and the server do | pass |
| Every screen in use | transfer analysis gives fresh and frozen embryos the transfers and pregnancies the server counts | pass |
| Every screen in use | the issue queue shows one severity alone, as many as its button says | pass |
| Every screen in use | no request was refused on these screens | pass |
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
