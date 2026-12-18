# Usability test: the script

| | |
|---|---|
| **Status** | Current. The session script for testing Ovulite with the people who will use it (SRS USE-1, USE-2, USE-3, USE-6, USE-9, USE-10, USE-11; since 25 November USE-7, ACC-1 and ACC-2 too; PLAN Phase 5, step 5e). Not run yet. |
| **Version** | 1.2, 19 December 2026 (the five roles; the administrator's tasks follow a client from the visitor's message to the order's tracking ID; run on the demo, backed up first). 1.1, 25 November 2026 |
| **Applies to** | The demo (`scripts\demo.ps1`), which holds client orders at every step and runs the literature assistant; it is backed up before the sessions and restored after them, so nothing the participants do stays. The QA app (`scripts\start-qa-app.ps1`) has neither and serves only the tasks that need no order or literature answer. Sessions not arranged yet. |
| **Changes** | Updated when a screen in a task changes. Follow [Changing the documentation](README.md#changing-the-documentation). |

---

## 1. What the test decides

The machine checks (`npm run check:usability`, Phase 5a) find what code can show: a missing mark, a missing question
before a removal. Only people can show whether they understand the words, notice the warnings and trust the right
things. Each of the seven requirements is marked **Built** in [STATUS.md](STATUS.md) only when the sessions meet its
pass rule in §6; a finding of severity 3 or 4 must be fixed first.

## 2. People and roles

Three to five people, each about 30 minutes, one at a time. Not developers of Ovulite. One person per role where
possible; the first three matter most.

| Participant | Role and login | Who |
|---|---|---|
| P1 | Veterinarian (`demo_vet`) | A vet or ET technician who records transfers in the field |
| P2 | Embryologist (`demo_lab`) | A member of the laboratory |
| P3 | Administrator (`admin`) | Whoever runs the programme's office |
| P4 | Researcher (`demo_research`) | Someone who reads results and compares groups |
| P5 | A visitor, with no login (DEC-150) | A prospective client, outside the programme |

Two people run each session: a **facilitator** who reads the script and never helps unless asked twice, and a
**note-taker** who fills the sheet (§5). Ask each participant's consent to take notes; record their role only, never
their name, and no screen or voice recording unless they agree.

## 3. Before each session

1. Back up the demo: `.\scripts\demo.ps1 backup` (once, before the first session). After the last session put it back with
   `.\scripts\demo.ps1 restore -From backups\demo\<that backup>`. The logins' passwords are in `.env.demo`.
2. Open `http://localhost:5174` in Chrome or Edge, at the screen size the person uses (a laptop; P1 also on a phone
   if one is at hand: open the same address on the laptop's network, or use the browser's phone view).
3. Sign in as the participant's role, then sign out again, so they start at the sign-in page.
4. Have the sheet (§5) ready, one row per task.

## 4. The session

**Read aloud (2 minutes):** "We are testing the system, not you. There are no wrong answers: if something is hard, that
is what we need to find. Please say what you are thinking as you go: what you look for, what you expect, what
surprises you. I will not help unless you ask twice. These are demonstration records; nothing you do here is kept."

Give each task as written, one at a time. After each, ask: **"How easy was that, from 1 (very hard) to 7 (very easy)?"**
Then the task's own question, if it has one.

### P1, veterinarian (USE-1, 2, 3, 10, 11)

| # | Task, as read to the participant | What to watch | Requirement |
|---|---|---|---|
| V1 | "Record today's embryo transfer for any recipient, with an embryo the lab has ready. Leave the BCS empty." | Do they find which fields are required (*)? Do they see the note about the empty BCS before saving? Do they know it saved? | USE-2, USE-3, USE-10 |
| V2 | "Before saving another transfer, see what the system estimates for it." *Then ask: "What does that number tell you?"* | Do they read the "experimental" notice before the figure? Do they say it is uncertain? | USE-9, USE-10 |
| V3 | "Record that this transfer's recipient was checked today and is not pregnant." *Then: "What does Open mean here?"* | Do they find the check? Do they read "Open" as not pregnant? | USE-1, USE-3 |
| V4 | "This recipient was sold this morning. Record it." | Do they find the status? Do they understand what changes? | USE-3, USE-11 |
| V5 | "Find the transfers due for a pregnancy check this week." | Do the menu's words lead them there? | USE-1 |
| V6 | "Find the cow with this tag, and say when her last transfer was and how it ended." | The time from reading the task to the right answer, after the two-minute introduction: **at most 3 minutes** | USE-7 |

### P2, embryologist (USE-2, 3, 6, 9, 10, 11)

| # | Task | What to watch | Requirement |
|---|---|---|---|
| L1 | "Open a recent IVF batch and record two fresh embryos; one has degenerated." | Required stage and grade (*); the reason a discard asks for; confirmation they were recorded | USE-2, USE-3, USE-11 |
| L2 | "Put a frozen embryo into a free straw in the bank." | Where it came from (asked, not assumed); the straw's state shown by words, not colour alone | USE-2, USE-6 |
| L3 | "Grade an embryo image." *Then: "Would you change your own grade because of this answer?"* | Do they read "About this grader" first? Do they treat the answer as advice, not a grade? | USE-9, USE-10 |
| L4 | "Find the IVF batches that need review, and say why each does." | Is "needs review" understood from its words? | USE-1, USE-6 |

### P3, administrator (USE-3, 11)

| # | Task | What to watch | Requirement |
|---|---|---|---|
| A1 | "A farm owner sent a question from the website. Make them a client and open an order for them." | Do they find the message under Messages? Do they read the question before **Make client**, and a possible duplicate if one is named? Do they know the order saved (its CO- code)? | USE-1, USE-3, USE-11 |
| A2 | "A member of staff has left. Stop their account." | Does the question say what happens (no sign-in, records kept)? Is anything done by mistake? | USE-11 |
| A3 | "Run quality control now." *Then: "What did it find, and what does 'too few cases' mean?"* | The question before the run; whether the result is read correctly | USE-1, USE-9, USE-11 |
| A4 | "Export the transfers of this year as a PDF." | Do they know the file was made, and what it holds? | USE-3 |
| A5 | "Start this order, then give the client a way to follow it." | Do they find **Start order** and the tracking ID, and know the client needs no login? | USE-1, USE-3 |

### P4, researcher (USE-1, 6, 9, 10)

| # | Task | What to watch | Requirement |
|---|---|---|---|
| R1 | "What is the programme's pregnancy rate, and what does it count?" | Do they find "PC1 pregnancy rate" and say what it leaves out (recheck, awaiting, lost to follow-up)? | USE-1, USE-9 |
| R2 | "Is one protocol clearly better than the others?" | Do they read "no clear difference" and the small-group flags, not the colours alone? | USE-6, USE-9 |
| R3 | "Ask the literature assistant about progesterone and pregnancy after transfer." | Do they read its limits before asking? Do they check the cited passages? | USE-10 |

### P5, visitor, with no login (USE-1, 3, 9)

| # | Task | What to watch | Requirement |
|---|---|---|---|
| W1 | "Open the page without signing in. What can you see about the programme's results?" *Then: "Why is a figure 'Not shown'?"* | Do they understand a small group is hidden, not zero? | USE-1, USE-9 |
| W2 | "Ask the programme a question." | Do they find the form, correct a refused number, and know it was sent? | USE-2, USE-3 |
| W3 | "Here is your order's tracking ID. Find where your order stands." | Do they find **Track your order**, and read its stages without expecting animals or names? | USE-1, USE-3 |

### P6, with a screen reader (ACC-1, ACC-2)

NVDA (free, Windows) with the screen off and the keyboard only, 30 minutes, someone who uses a screen reader if one can be found.

| # | Task | What to watch | Requirement |
|---|---|---|---|
| S1 | "Sign in, open a transfer from the list and say how it ended." | Every control read with its own name; the table's columns read with each value | ACC-1, ACC-2 |
| S2 | "Record a pregnancy check." | Required fields said as required; a refusal read out; that it was saved read out | ACC-1, ACC-2 |
| S3 | "Open the bell and answer an alert. Sign out." | The menu and dialog can be entered and left; where the focus goes after each | ACC-2 |

**After the tasks (5 minutes), ask all participants:**
1. "Was any word or label unclear? Which?" (USE-1)
2. "Was there a moment you were not sure whether something had saved?" (USE-3)
3. "Did anything happen that you did not mean, or nearly?" (USE-11)
4. "Is there a figure you would not trust, or would trust too much?" (USE-9)
5. "Anything else?"

## 5. The sheet (one row per task)

| Participant | Task | Done (alone / with help / not) | Ease 1–7 | What happened, in their words | Requirement | Severity |
|---|---|---|---|---|---|---|
| | | | | | | |

**Severity:** 1 cosmetic; 2 slowed them; 3 they needed help, or misread something that matters; 4 they could not
finish, did something they did not mean, or trusted a figure wrongly.

## 6. Pass rule for each requirement

| Requirement | Passes when |
|---|---|
| USE-1 Terms and navigation | No participant misreads Open, PC1, recheck, lost to follow-up or a menu item in a way that changes what they do |
| USE-2 Required fields | Everyone finds the required fields and corrects a refused entry without help |
| USE-3 Feedback | After every save, everyone can say whether it worked |
| USE-6 Not by colour alone | No status is read from its colour only, or misread because of it |
| USE-9 Plain, not overstated | No one reads an estimate, a grade or a rate as more certain than the screen says |
| USE-10 Notices before actions | Everyone sees the limitation notice before the action it concerns (V1, V2, L3, R3) |
| USE-11 Confirmation | No record changes by mistake; every question before a change is understood |
| USE-7 Finding an animal | Everyone given V6 answers it within 3 minutes |
| ACC-1, ACC-2 Screen reader and keyboard | S1 to S3 are finished with no help, and no control is read with no name or a wrong one (`npm run e2e:a11y` stays at 0) |

## 7. After the sessions

1. Copy the sheets into `docs/review/usability_<date>.md` (roles only, no names).
2. Fix every severity 3 and 4 finding; list 1 and 2 for later.
3. For each requirement, record the result in its STATUS row; mark it Built only when it passes (§6) and its fixes are
   in. Add the session to the change log in [README.md](README.md).
