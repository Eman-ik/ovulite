# Ovulite: frontend specification

| | |
|---|---|
| **Status** | Draft. **Part 1 (roles)** follows the owner's description of 9 November 2026 (DEC-82). **Part 2 (screens and look)** is written after the per-role prototype in PLAN step 4.1, and only with the owner's approval. |
| **Version** | 0.5, 20 December 2026 (the OPU is the veterinarian's, DEC-178; the researcher sees names, DEC-193; what has been built since). 0.4, 2 December 2026 |
| **Replaces** | When complete, [FRONTEND_RESTRUCTURE.md](FRONTEND_RESTRUCTURE.md), which then moves to the archive. The owner's earlier reference images are withdrawn (DEC-83). |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation). The server enforces what each role may do ([SRS.md](SRS.md) §2.3.1); this document must never let a screen show more than the server allows. |

---

## 1. The principle

**Every role gets its own application.** Each has its own home, its own menu and its own words, built around the work
that role does. No role sees a screen it cannot use, and the screens never show more than the server allows.

When this was written, every staff role had the same overview and nearly the same menu, and a viewer landed on staff data
(SEC-17). Since 18 November each role has its own home and menu (DEC-110) and a viewer reaches no staff data; a look of its own
per role is what is left.

## 2. The roles, as the owner described them

| Role | Who they are | What they do in Ovulite | What they never see |
|---|---|---|---|
| **Administrator** | Has control over everything | Everything any role can do. **Can open the application as any staff role or as a viewer**, read-only, to see what each one sees (FR1.26). Manages users, sign-up approvals, imports, clients, orders and client reports, review flags with the vet team, lab quality-control runs, the audit trail and model versions. Sees how the public page is used, **in counts only; a visitor is named only if they agree to be** (FR7.34) | A public visitor's identity without their consent |
| **Embryologist** | **The central role.** Knows the animals, the embryos and the IVF work | Reads the OPU sessions (DEC-178) and records maturation, fertilization, culture and freezing, and **chooses the culture media**. **Grades embryos.** **Asks for the pregnancy estimate.** Keeps the frozen bank. Watches lab quality | Users, approvals, audit, client terms; the farms' and clients' pages and the farm comparison (DEC-161) |
| **Veterinarian** | The field and transfer team | **Everything about transfers:** synchronization, recipient assessment, the transfer, pregnancy checks, losses and calvings, insemination, and **all transfer reports**. Sees the pregnancy estimate for a transfer | **Lab work** (culture, freezing, grading, lab quality): that belongs to the lab (DEC-82), but for the OPU, which the veterinarian does and records at the farm (DEC-178); the farms' and clients' pages and the farm comparison (DEC-161) |
| **Researcher** | Internal analyst | Studies results and comparisons, data completeness and model performance from totals, takes files with codes, uses the literature assistant (DEC-146) | Reads no single record; never changes one |
| **Viewer** | An approved prospective client from outside | A limited set of totals, and a request for a consultation (FR7.31, FR1.25) | Any record, name or lab figure |
| **Public** | Anyone, no account | The landing page and the public results page (FR7.30) | Everything inside |

## 3. Menus, proposed

Proposed from the roles above and the SRS access matrix. Confirmed or changed in PLAN step 4.1.

**For the demo (18 November, DEC-107 step 12, DEC-110)** the existing frontend uses these homes and menus, mapped onto today's pages: each home is computed on the server (`app/services/role_home.py`), each menu is `ROLE_MENUS` in `frontend/src/app/navigation.ts`. Where today's pages differ from the table: the administrator's quality control sits under Laboratory and reports under Clients and orders; every role also has its worklist and Settings; the veterinarian has the animal registry and review flags; the researcher's "Data completeness" is the data-issue queue; the administrator's "orders behind schedule" is open orders, since no order records a due date. The look is today's.

| Role | Home | Menu |
|---|---|---|
| **Administrator** | The programme today: sign-ups waiting, review flags open, lab alerts, transfers and checks this week, orders behind schedule | Today · Animals · Laboratory · Transfers and pregnancy · Insemination · Clients and orders · Results · Quality control · Data (imports, review flags, corrections) · Reports · Administration (users, approvals, audit, models, **view as a role**) |
| **Embryologist** | Today's lab: sessions to record, batches in culture by day, embryos ready to grade, freeze or send to transfer, bank space | Today · Donors and sires · Laboratory (OPU, maturation, fertilization, culture) · Embryos and grading · Frozen bank · Pregnancy estimate · Lab quality · Literature · Reports |
| **Veterinarian** | Today in the field: transfers planned, pregnancy checks due and overdue, recipients in synchronization | Today · Recipients · Synchronization · Transfers · Pregnancy checks · Insemination · Pregnancy estimate · Transfer reports · Literature |
| **Researcher** | Results: the programme's rates with their counts and intervals, and the charts | Results · Comparisons · Research analyses (with what is missing) · Model performance · Files without names · Literature |
| **Viewer** | Results for outsiders | Results · Request a consultation |
| **Public** | Landing page | Public results · Request access · Sign in |

## 4. Rules for every screen

| Rule | Why |
|---|---|
| **One record, one page.** Every animal, embryo and transfer has a single page with its full history, and is edited there | QA found records edited from two places |
| **Decision support sits in the work.** The pregnancy estimate appears on the transfer, the grade on the embryo, each labelled as decision support | QA found the AI tools in a section of their own |
| **Honest figures.** Every rate shows its counts and its 95% interval, groups under 20 results are marked, and colour means a clear difference only | DEC-41, CLAUDE.md |
| **Transfers are named by ET number**, never by database id | CLAUDE.md |
| **Results words.** "Open" means not pregnant; a missing result shows "No result yet" | DEC-80 |
| **Field forms work on a phone**, with large controls, and keep a draft if the connection drops | DEC-09, PORT-3 |
| **Accessible.** Text meets AA contrast; every control works from the keyboard | ACC-3 |
| **Fast.** The home of each role shows within 2 seconds on the development data | QA measured 2.6 s for the dashboard |
| **Nothing pretends.** A feature that is not built is not offered | DEC-76 |

## 5. How the frontend is built

1. The owner confirms §2 and §3.
2. For each role, the three most important jobs are written from the SRS use cases.
3. Each role's home and one key screen are built in the real application, on real data, and shown on a laptop and a phone.
4. The owner approves them, or asks for changes, before the rest is built.
5. The look (colours, type, photos) is settled last, as theme tokens, so it can change without touching the screens.
6. Every screen joins the screen walkthrough for its role, and the frontend gets its own unit tests (none exist today).

## 6. Open questions

| Question | Assumed until decided |
|---|---|
| May a veterinarian record a thaw, which the SRS allows, or is that lab work? | Yes, because the thaw happens at the transfer |
| Does the embryologist see programme analytics? The SRS says no | No; lab results only |
| Does the researcher see client prices and storage terms? | No, nor any order or record (DEC-146); a client's name shows in an analysis (DEC-193) |
| The look: today's blue-grey, the brown and gold theme (DEC-73), or something new | Decided after the prototype |
| Does "view as a role" let the administrator change anything? | No, read-only |
