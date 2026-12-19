# Frontend brief: what each role sees, and how

| | |
|---|---|
| **Status** | Current. A brief for whoever builds or redesigns the frontend (first: Eman). It says what each role's screens must show and how, so that a new frontend keeps what the current one does right. |
| **Version** | 1.1, 20 December 2026 (the researcher sees names, Analytics redrawn, the vet records the OPU, the order flow and tracking). 1.0, 2 December 2026 |
| **Read with** | [FRONTEND_SPEC.md](FRONTEND_SPEC.md) (the roles, the menus and the rules for every screen: not repeated here), [SCREENS.md](evidence/full-check-2026-12-02/SCREENS.md) (every screen today, as each role sees it), [RUNNING.md](RUNNING.md) (how to run and check) |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation). |

---

## 1. Where the frontend stands

The screens work: on 2 December every screen was opened as every role at laptop, tablet and phone sizes (519 visits, 0 unexpected
failures), every role's work was done start to finish in a real browser (283 of 283 steps), and 61 screens had 0 accessibility
violations ([evidence](evidence/full-check-2026-12-02/EVIDENCE.md)). What is missing is a look of its own for each role (DEC-82): today
every role shares one layout with its own menu and home. A redesign changes the look, never what is shown or refused.

## 2. Never break these

The server decides what each role may read and do; the screen only follows it. These are what the current screens do and the
checks hold them to (`npm run check:usability`, `npm run check:controls`, the walkthrough and the journeys).

| Rule | How |
|---|---|
| A role sees only what the server lets it read | The menu is `ROLE_MENUS` in `src/app/navigation.ts`, filtered by `menuFor()`; a part the role may not read is left out, never shown as 0 (`enabled = false` on the query) |
| A figure says how sure it is | Rates with counts and a 95% interval; colour only when the whole interval is above or below the programme rate (`verdict()` in `lib/chartPalette.ts`); groups under 20 results flagged; every chart has a legend |
| An estimate says what it is worth before the number | The model's own verdict (experimental, its tested ROC-AUC) sits above the figure; no interval is shown ("Not quantified"); nothing is chosen for the user on the form |
| Words mean one thing | "Open" is not pregnant; a missing result is "No result yet"; a transfer is named by its ET number (`etLabel()`), never its database id |
| Every save is safe | The API client sends an `Idempotency-Key` (a double click saves once); a refusal is shown with `apiErrorDetail()`, naming the field; a removal or approval asks first (`confirmAction`); a form keeps an unsaved draft (`useUnsavedWork`) |
| A saved record is corrected where it is shown | `components/common/CorrectRecord.tsx`, with the record's `version`; a key field (a date, an animal, a result) asks for a reason |
| Slow work says what it is doing | `components/common/Working.tsx` while a request runs a second or more |
| Nothing pretends | A feature not built is hidden; no button without an action, no "coming soon" |
| It needs no internet | Fonts are in `src/assets/fonts/`; the production CSP allows scripts, styles and fonts from the site only, so no CDN |
| Anyone can use it | AA contrast (never fade text with opacity), every control reachable by Tab with its focus shown, forms usable on a phone |

## 3. Each role

### Administrator: "The programme today"

| On the home | Each figure links to the records it counts; a figure that cannot be computed says why, never 0 |
|---|---|
| Figures | Messages from visitors · Sign-ups waiting for approval · Review flags open · Pregnancy checks overdue · Transfers recorded this week · Planned transfers listed for action · Client orders open |
| Menu | Today · Animals · Laboratory · Transfers and pregnancy · Clients and orders · Results · Data · Administration |
| Must have | Farms & clients and the farm comparison (theirs alone, DEC-161); Users & approvals (approve a sign-up, choose a role, unlock, reset a password); Messages (answer a visitor by WhatsApp or email, mark handled); Audit trail; Settings (what is working, configurable values, lists); **view the app as any role, read-only** |
| Asked for, not built | On the Worklist, a **"Recent sign-ins"** panel (sign-ins, sign-outs, failed attempts, locks) in place of today's "Recent record changes", which shows every record created (owner, 2 December) |

### Embryologist: "Today in the laboratory" (the central role)

| | |
|---|---|
| Figures | OPU sessions recorded today · IVF batches in culture · Embryos in culture with no grade · Transferable embryos · Free places in the bank |
| Menu | Today · Laboratory (donors and sires, OPU, IVF laboratory) · Embryos (embryos, grading, frozen bank) · Decisions and quality (pregnancy estimate, matching, lab quality) · More |
| Must have | OPU → IVM → IVF → fresh embryos with their lineage filled from the batch; grades 1 to 3 only (a degenerated embryo is Discarded, no grade); the frozen bank (one embryo per straw, a thaw recorded once); nothing chosen in advance on a lab form |
| Never | Writing transfers, recipients or the field's work; the farms' and clients' pages (a farm or client is named as plain text, DEC-161) |

### Veterinarian (and "ET team", the same role): "Today in the field"

| | |
|---|---|
| Figures | Transfers planned for today · Pregnancy checks overdue · Pregnancy checks due · Transfer days due · Recipients in synchronization · Inseminations awaiting a check |
| Menu | Today · Recipients (recipients, synchronization, animals) · Transfers (transfers, checks, enter results, insemination, estimate, matching) · More (transfer reports, review flags, literature) |
| Must have | The transfer form offers only Transferable embryos and available recipients; a blank BCS or heat day is named before saving; the worklist says why each item is listed; a recipient's status (sold, died, culled) ends her availability |
| Never | Laboratory work (IVF, grading, quality control; the OPU is theirs since DEC-178); the farms' and clients' pages (named as plain text, DEC-161) |

### Researcher: "The programme's results"

| | |
|---|---|
| Figures | Pregnant at the first check · Transfers awaiting a result · Lost to follow-up · Blastocysts from cleaved embryos, each with its count and 95% interval |
| Menu | Results · Comparisons · Research analyses · Model performance · Files without names · Literature |
| Never | A single record or an estimate; a name in a downloaded file (files carry codes; names show on screen since DEC-193); filtering by a person |

### Viewer (an approved outsider) and the public

| | |
|---|---|
| Viewer | `/welcome`: totals only (`/viewer/results`) and a consultation request; no record, name or lab figure |
| Public | The landing page (no figure the system did not compute), **Our results** (`/results`, computed from the records; groups under 20 hidden) and **Ask us** (a question that reaches the administrator's Messages) |

## 4. The four screens that need the most care

| Screen | What it must show | Today (checked 2 December) |
|---|---|---|
| **Embryo grading** | "About this grader" before any answer: it answers **poor (grade 3) or usable (grades 1 and 2)**, never a grade; trained on public *Bos indicus* images; **61 of 72 right (84.7%, 95% range 74.7 to 91.2%)** against 59.7% for always answering "usable"; poor found 23 of 29, usable 38 of 43. An unusable image is refused with its reason (blurred, too dark, wrong size, no embryo found); an answer under 0.6 is marked low confidence; the embryologist's own grade is never changed | The server's figures equal the recorded evaluation exactly. It cannot tell an embryo from another round object: a grey ball on white got "usable, low confidence" |
| **Pregnancy estimate** | The model's verdict first; the form pre-chooses nothing; more than 2 of the 5 key inputs missing is refused and named; inputs unlike the training cases named in words; opened from a transfer it fills the inputs from that transfer | The served model's test: ROC-AUC 0.49 on 165 later transfers, and at its threshold it calls no one pregnant (confusion matrix: 93 open right, 72 pregnant missed, 0 pregnant found). The demo uses its labelled model (0.65 on sample records, 0.48 on the programme's) |
| **Matching** | The eligible recipients with what is recorded and everyone left out with the reason; a ranking only where a model may rank; each ranked recipient's **Match: n%** (the estimated chance of pregnancy with that embryo), what is recorded, the uncertainty and the reasons; another than the first needs a reason; nothing is planned or recorded | Shown 87% to 82% for five sample recipients on the demo, 1 December |
| **Review flags** | The questions the import could not settle, by kind; a veterinarian or an administrator records the vet team's answer; **only an administrator closes a flag**; nothing in the record changes until then | 155 open and 37 answered on the demo; the vet team's 308 questions are also a spreadsheet (`review/vet_questions.csv`) |

## 5. How a change is checked

| Check | Command (from `frontend/`) |
|---|---|
| Types | `npx tsc -p tsconfig.app.json --noEmit` (plain `npx tsc --noEmit` checks nothing here) |
| Lint, usability rules, dead controls | `npm run lint`, `npm run check:usability`, `npm run check:controls` |
| Build | `npx vite build`; on this laptop Smart App Control may block it, then build in Docker as the demo image does |
| Every screen as every role | `npm run e2e:walkthrough` against the QA app ([RUNNING.md](RUNNING.md) §5) |
| Each role's work, start to finish | `npm run e2e:journeys` |
| Accessibility and contrast | `npm run e2e:a11y`; `node e2e/contrast.mjs` |

A new screen goes into `src/app/navigation.ts` and `App.tsx`, into the menus of the roles that use it, and into the walkthrough.
Open questions on the look and the roles: [FRONTEND_SPEC.md](FRONTEND_SPEC.md) §6.
