# Ovulite — Software Requirements Specification

| | |
|---|---|
| **Product** | Ovulite: AI-Driven Embryo Success Prediction and Reproductive Intelligence System for Cattle |
| **Document** | Software Requirements Specification (SRS) |
| **Version** | 2.41 |
| **Date** | 28 December 2026 |
| **Status** | Current. The single requirements baseline for Ovulite. |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation): a change is made in every document it affects, at the same time, and logged there. |
| **Project team** | Eman Malik (CIIT/SP23-BDS-012), Inshal Zafar (CIIT/SP23-BDS-021) |
| **Supervisor** | Dr. Nusrat Shaheen, COMSATS University Islamabad |
| **Programme** | BS Data Science (2023–2027) |

### Revision history

| Version | Date | Change |
|---|---|---|
| Original SRS | File dated 31 March 2026 | Seven modules, requirements derived from screen mock-ups ([archive](archive/Ovulite%20SRS%20Document.pdf)) |
| SDS / 60% report | File dated 18 October 2026 | Requirements chapter of the 60% Implementation report, eleven modules ([archive](archive/)) |
| 1.0 | 22 October 2026 | Consolidated SRS: merged both, added data, intake, literature and AI-governance requirements ([archive/SRS.md](archive/SRS.md)) |
| **2.0** | **1 November 2026** | This edition. It applies the project idea v2.0 ([idea.md](idea.md)), the owner's decisions of 1 November 2026, and the 136 recommendations in the amendments draft ([archive/AMENDMENTS_DRAFT.md](archive/AMENDMENTS_DRAFT.md)), except where a decision overrode one. Main changes: one organization only; the viewer becomes an external prospective client with a public results page; new modules for client orders and reports (12) and artificial insemination (13); a frozen embryo bank; Module 11 narrowed to embryo–recipient matching; state models, an error catalogue and a configuration catalogue; about 140 new requirements for edge cases. Every amendment's outcome is in [Appendix E](#appendix-e-disposition-of-the-amendments). |
| **2.1** | **1 November 2026** | No new modules (owner's decision). The proposed Modules 12 and 13 are withdrawn and their requirements moved into existing modules: clients and orders into Module 2 (FR2.51–FR2.59), insemination into Module 4 (FR4.30–FR4.36), the insemination rate into FR7.29, client reports into Module 10 (FR10.14–FR10.16). State models renumbered from §3.14 to §3.12. The old-to-new ID map is in [Appendix E.6](#e6-requirements-moved-in-version-21). |
| **2.2** | **5 November 2026** | Adds FR6.20 (embryo description after model training, DEC-77), with AT-57 and a line in UI-6. It stays inside Module 6: no new module. |
| **2.3** | **5 November 2026** | Adds two open issues in Appendix G: OI-19 (what a grading model must answer and reach before it is installed, with the owner's target and the measured results, DEC-78) and OI-20 (whether and when the lab photographs embryos). No requirement changes. |
| **2.4** | **5 November 2026** | DR-33 and Appendix C: the structured datasets now write a missing result as "No result", not "Open" (DEC-80). OI-4 records that 18 of the 22 inseminations with no result name no sire or technician. |
| **2.5** | **5 November 2026** | OI-4: the dataset build no longer misreads the May 2026 insemination group or counts two client-view rows twice, so that part is closed. The results and the 18 unconfirmed inseminations stay open. No requirement changes. |
| **2.6** | **9 November 2026** | The owner's description of the roles (DEC-82): veterinarians no longer see lab work (§2.3.1, footnote 4); two new requirements, FR1.26 (the administrator views the application as any role) and FR7.34 (public page visits, with names only by consent). No module added. |
| **2.7** | **12 November 2026** | The owner's decisions for PLAN step 2.2 (DEC-87). FR4.15: a recipient recorded pregnant is held until a calving or loss is recorded, or for 300 days after the transfer; after that a transfer is accepted with a notice asking for the outcome. FR7.28: the default dashboard period ends at the latest record dated on or before today, not at today. The 300-day hold is added to Appendix F, and whether it suits the programme is OI-21 for the vet team. No module added. |
| **2.8** | **12 November 2026** | PLAN step 2.3: Appendix F states when a trend period counts as incomplete (FR7.22): 60 days after a transfer for the first check, 7 days after IVF for lab counts. No requirement changes. |
| **2.9** | **13 November 2026** | PLAN step 2.5 (DEC-91): Appendix F's sign-in throttle is decided (10 failed attempts a minute per address and per username, longer waits for an address that returns) and no longer proposed; the inactivity timeout carries its warning; OI-2 is closed at 30 minutes |
| **2.10** | **14 November 2026** | PLAN step 3.2 (DEC-94): OI-6 is decided by the owner: a pooled OPU session counts for each of its donors, flagged, and its totals are never split (FR3.9). DR-1's 0.01 mm is what the database stores since migration 020 (Appendix C). |
| **2.11** | **15 November 2026** | OI-4 is decided by the owner (DEC-96): the 18 inseminations that name no sire, technician or result are removed, with the result that names no insemination; 4 results are still to be supplied. No requirement changes. |
| **2.12** | **20 November 2026** | FR3.14 is built (DEC-119): Appendix F gains its three proposed thresholds (a look's day equal to the days since the IVF date; a frozen embryo transferred at least 10 days after OPU; IVM 18 to 30 hours), and Appendix G gains OI-22 (30 imported transfers of frozen embryos 9 days after OPU). No requirement changes. |
| **2.13** | **20 November 2026** | MAINT-8 is built (DEC-124): Appendix F says who changes each value (a release, a deployment setting, or not used yet), and its opening no longer says an administrator changes values on screen, which nothing offers. No requirement changes. |
| **2.14** | **21 November 2026** | Phase 4b (DEC-131): Appendix F's import file limits are used (20 MB and 20,000 rows, changed by a release), and Appendix F gains the image archive limit (250 MB as uploaded and 1 GB expanded, each image within the image upload limit; proposed) for SEC-8. |
| **2.15** | **22 November 2026** | Phase 4c to 4e (DEC-132): Appendix F gains "Prediction model served" (FR5.3: the latest complete model artifact unless a deployment setting names the approved version), and the grading low-confidence threshold becomes a deployment setting (FR6.4; the installed two-answer grader keeps 0.60 from its own test). No requirement's wording changes |
| **2.16** | **23 November 2026** | Phase 7a (DEC-138): Appendix F's synchrony margin (1 day, FR4.16) is used, changed by a release |
| **2.17** | **24 November 2026** | Phase 7f (DEC-144): Appendix F names quality control's baseline period and known seasons (FR8.15, deployment settings), and the monitoring windows, the minimum outcomes and the drift thresholds are in use (FR8.11, FR5.14). No requirement changes. |
| **2.18** | **24 November 2026** | Phase 7g (DEC-145): Appendix F: the prediction model served is the registry's serving version unless the deployment pins one (FR5.23), and the outcomes between retrain requests are in use (FR5.15). No requirement changes. |
| **2.19** | **25 November 2026** | The owner's feedback (DEC-146): the researcher reads analyses and no record (§2.3, the access matrix, BR8.4, FR7.27); the dashboards' own contents (FR7.11); what waits for an administrator is on their home and bell (CI-9, FR1.25). |
| **2.20** | **25 November 2026** | A visitor needs no account (DEC-150): the public page takes a question, answered by WhatsApp or email (FR1.25, UC-26, UI-13, CI-9); sign-up and a viewer's sign-in are closed unless the deployment opens them (FR1.12, FR1.18, FR7.31, §2.3.2). |
| **2.21** | **25 November 2026** | Every written field keeps a limit and a value the database cannot hold is refused in words (SEC-14, FR4.28; DEC-151). |
| **2.22** | **25 November 2026** | Appendix F: the matching shortlist and the evaluation a match uses (FR11.8, DEC-152); the password-reset link is used where an email service is configured (FR1.10, DEC-153). |
| **2.23** | **25 November 2026** | Embryo quality is graded 1 to 3; a degenerated embryo is Discarded with no grade (FR3.4, FR6.16, DR-3, DEC-155). The grader answers what its model was tested for: poor or usable (FR6.3, OI-19, DEC-156). A server may show a demonstration of ranking, labelled (FR11.12, DEC-157). The reference workload (PER-8, DEC-158). |
| **2.24** | **2 December 2026** | OI-19: the vet team confirms that grades 1 and 2 are both usable (DEC-156). |
| **2.25** | **12 December 2026** | A client order that cannot reach its number is Closed, partly delivered, with its reason; an order that ends (Cancelled or Closed) decides each of its embryos still in the programme; a new order orders at least one pregnancy (§3.12.9, FR2.53; DEC-182). |
| **2.26** | **12 December 2026** | A visitor's question is a lead with a state (New, Contacted, Client, Declined with its reason) and says when it may be a known client or another lead (FR1.25; DEC-183). |
| **2.36** | **19 December 2026** | The researcher reads names on screen (technicians, farms, donors, sires, clients) and takes files with codes; filtering by a person stays the administrators' (§2.1, FR7.27; DEC-193). |
| **2.37** | **20 December 2026** | The bell tells each person only of work they can do, and an administrator through the client's order (FR4.12, CI-9); "needs review" is marked for those who can correct the record (FR2.49); a demonstration's scores are in the (i) beside Experimental (FR11.12; DEC-197); a form opened for an order offers only the order's breed (FR2.54; DEC-198); the embryologist's issue queue holds the laboratory's records (FR2.49), and the heat day and estrus date set each other (FR4.27; DEC-199). |
| **2.38** | **20 December 2026** | The bell empties as the work is done or opened, says how many days late a step is, and names work opened but not done again each week (FR4.12, CI-9; DEC-200); a client's own frozen embryos held by no order can make up its order's shortfall (FR2.56; DEC-201). |
| **2.39** | **20 December 2026** | What the end-to-end review found (DEC-202): an embryo planned for a recipient counts toward its order, and an insemination order is made up by another insemination (FR2.56); the worklist and the bell name planned transfers, embryos in culture, spare embryos to freeze, recipients to prepare, orders not started and messages waiting too long, and the work of a closed account is the team's (FR4.12, CI-9); a fresh embryo past day 9 is transferred only when confirmed (FR4.13, Appendix F). |
| **2.40** | **20 December 2026** | The orders list names each order's next step and how many days late it is (FR2.56); the page where results are entered opens on the checks that are due (FR4.12); every candidate is estimated and the shortlist explained (FR11.8) (DEC-203). |
| **2.41** | **28 December 2026** | A check dated early is asked about, a second check from day 55 (FR4.22, Appendix F); a laboratory record that does not fit its order is asked about (FR3.13); an order names confirmed pregnancies beyond its number and handovers no longer confirmed (FR2.56); a lead is linked to an existing client (FR2.54); one pooled OPU serves two orders (FR2.55); old overdue steps are closed together (FR4.21) (DEC-206). |
| **2.35** | **13 December 2026** | Only a fresh embryo is frozen (by day 9 after its IVF, recorded within 7 days, both proposed), and an order's embryo only while the order is In progress and stores embryos; an order is completed only when none of its embryos is left in the laboratory (FR3.17, §3.12.9, Appendix F; DEC-192). |
| **2.34** | **13 December 2026** | Every client order has a tracking ID that only administrators see and send; with it the client follows the order on the public page, stage by stage, without signing in and without any name, animal or laboratory figure (FR2.60; DEC-191). |
| **2.33** | **13 December 2026** | The bell groups a client order's steps on one card, folds steps overdue for more than 14 days, and keeps what each person cleared or marked seen on the server, for every computer (FR4.12; DEC-190). |
| **2.32** | **13 December 2026** | An order's page shows where each of its lines stands, step by step from the order to the handover, worked out from the records (FR2.56; DEC-189). |
| **2.31** | **12 December 2026** | Every embryo has a readable code, EM-<year>-<nnnn>, given by the system; people name embryos by it and a frozen straw is labelled with it unless written otherwise (FR3.4; DEC-188). |
| **2.30** | **12 December 2026** | The review's P2, phase 2: client orders in the veterinarians' and the laboratory's menus; the words sent to a client about left-over embryos kept, with how; OPU sessions recorded and corrected on their own screens only (FR2.58, FR3.1; DEC-187). |
| **2.29** | **12 December 2026** | Edge cases (the review's P2, phase 1): production's clock is the organization's; a plan whose recipient is gone says so at once; a failed transfer (embryo not deposited); an order's breed does not change against its work (FR2.27, FR2.55, FR4.19, FR4.20; DEC-186). |
| **2.28** | **12 December 2026** | Speed and long lists: a list's pages are read together, the orders' next steps (bell and worklist) are kept until a record changes, and a form's list of hundreds of animals has a finder (PER-2, PER-5, USE-7; DEC-185). |
| **2.27** | **12 December 2026** | Recipients are prepared for a client order: an evaluation may name the order, a planned transfer of an order's embryo is the order's, both take only the order's recipient breed; the order lists its recipients, and Matching opens on the order (FR2.55, FR4.1, FR11.8; DEC-184). |

---

## Contents

1. [Introduction](#1-introduction)
2. [Overall description](#2-overall-description)
3. [Functional requirements](#3-functional-requirements)
   - [3.1 Module 1 — Authentication, accounts and access](#31-module-1--authentication-accounts-and-access)
   - [3.2 Module 2 — Core case, animal and client data](#32-module-2--core-case-animal-and-client-data)
   - [3.3 Module 3 — Laboratory workflow and frozen embryo bank](#33-module-3--laboratory-workflow-and-frozen-embryo-bank)
   - [3.4 Module 4 — Veterinary workflow: embryo transfer and insemination](#34-module-4--veterinary-workflow-embryo-transfer-and-insemination)
   - [3.5 Module 5 — Pregnancy prediction AI](#35-module-5--pregnancy-prediction-ai)
   - [3.6 Module 6 — Embryo grading AI](#36-module-6--embryo-grading-ai)
   - [3.7 Module 7 — Dashboard, analytics and public results](#37-module-7--dashboard-analytics-and-public-results)
   - [3.8 Module 8 — Quality control and monitoring](#38-module-8--quality-control-and-monitoring)
   - [3.9 Module 9 — Literature assistant](#39-module-9--literature-assistant)
   - [3.10 Module 10 — Reports, audit and export](#310-module-10--reports-audit-and-export)
   - [3.11 Module 11 — Embryo–recipient matching](#311-module-11--embryorecipient-matching)
   - [3.12 State models](#312-state-models)
4. [Non-functional requirements](#4-non-functional-requirements)
5. [Data requirements](#5-data-requirements)
6. [External interface requirements](#6-external-interface-requirements)
7. [Use cases](#7-use-cases)
8. [Verification and acceptance](#8-verification-and-acceptance)
- [Appendix A: Traceability from objectives to requirements](#appendix-a-traceability-from-objectives-to-requirements)
- [Appendix B: Canonical embryo-transfer record](#appendix-b-canonical-embryo-transfer-record)
- [Appendix C: Conflicts resolved between sources](#appendix-c-conflicts-resolved-between-sources)
- [Appendix D: Requirements not carried forward](#appendix-d-requirements-not-carried-forward)
- [Appendix E: Disposition of the amendments](#appendix-e-disposition-of-the-amendments)
- [Appendix F: Configuration parameters](#appendix-f-configuration-parameters)
- [Appendix G: Open issues](#appendix-g-open-issues)

---

## 1. Introduction

### 1.1 Purpose

This document specifies what Ovulite must do, the qualities it must have, the data it must handle, and how
each requirement will be verified. It is the single requirements baseline for the project, and it replaces
every earlier requirements document, all of which are now in [archive/](archive/).

It is written for the project team, the supervisor and examiners, and anyone who builds or tests the system.
It states requirements, not implementation status: a requirement here may not be built yet. Whether each one is
built is in [STATUS.md](STATUS.md). Why the system exists and who it is for is in [idea.md](idea.md). Where the
documents disagree, raise it and fix one of them.

### 1.2 Product scope

Ovulite is a web platform for one cattle IVF and embryo-transfer programme. It:

- keeps one connected, traceable record of every case, from oocyte pick-up (OPU) through in-vitro maturation
  (IVM), IVF, culture, freezing and storage, transfer, pregnancy checks, and loss or calving;
- supports the laboratory and veterinary workflows that produce those records, including a frozen embryo bank
  and artificial-insemination records;
- tracks client orders and produces client reports from the records;
- validates and imports historical records, keeping the source of every record and flagging open questions
  for the vet team instead of guessing;
- provides dashboards and research analytics for staff that report only what the data supports;
- shows people outside the programme its real results, as totals only, without exposing any private record;
- provides experimental AI decision support for pregnancy likelihood and embryo grading, and statistical lab
  quality monitoring;
- answers research questions from a collection of openly licensed papers, with citations;
- secures all data with authentication, role-based access, approval of outside accounts and an audit trail;
- later, recommends embryo–recipient matches for a veterinarian to accept or reject.

Ovulite runs as **one organization**: the programme itself. Farms and clients are records inside it. It does
not perform or control physical procedures, connect to lab or ultrasound equipment, do genomics, handle
billing or payments, manage general herd, milk or feedlot operations, or handle embryos produced outside the
programme's own laboratory. It is designed for cattle only.

#### Business objectives

| ID | Objective |
|---|---|
| BO-1 | Centralized reproductive data management with consistent identifiers and relationships |
| BO-2 | Laboratory workflow traceability across OPU, IVM, IVF, embryo development and frozen storage |
| BO-3 | AI-assisted estimation of pregnancy-success probability, as experimental decision support |
| BO-4 | AI-assisted embryo grading from microscopy images |
| BO-5 | Veterinary decision support: recipient evaluation, embryo selection, transfer documentation, outcome tracking |
| BO-6 | Reproductive performance analytics that do not overstate differences |
| BO-7 | Quality monitoring that detects unusual laboratory and operator performance |
| BO-8 | Research-supported decision-making through access to relevant literature |
| BO-9 | Secure information management: authentication, roles, approval of outside accounts, audit |
| BO-10 | Reporting and documentation, including exportable reports |
| BO-11 | Embryo–recipient matching under professional approval |
| BO-12 | A continuous learning loop: compare AI outputs with recorded outcomes, and retrain when evidence supports it and the owner approves |
| BO-13 | Client service: track client orders to delivery and produce client reports from the records |
| BO-14 | Transparent results: show prospective clients the programme's real performance without exposing private data |
| BO-15 | Complete breeding history: record artificial inseminations alongside embryo transfers |

BO-1 to BO-10 and BO-12 come from earlier editions. BO-11 was narrowed in this edition. BO-13 to BO-15 are new,
from the project idea v2.0.

### 1.3 Definitions and abbreviations

| Term | Meaning |
|---|---|
| AI | Artificial intelligence. Artificial insemination is always written out in full, or as "insemination" |
| AI grade | An embryo grade suggested by the grading model, stored separately from the embryologist's grade |
| Awaiting check | A transfer or insemination whose pregnancy check is not yet recorded. It is not a failure |
| BCS | Body condition score, 1–5 |
| Blastocyst | An embryo at about day 7, the stage at which embryos are usually transferred or frozen |
| Case | One embryo-transfer record and everything linked to it (embryo lineage, assessments, checks, predictions) |
| CI | Confidence interval |
| CL | Corpus luteum: ovarian structure whose presence, side and diameter (mm) indicate recipient readiness |
| Client | A customer who orders pregnancies from the programme |
| Client order | A client's order for a number of confirmed pregnancies, with its donor and sire pairings and terms |
| CSV | Comma-separated values file |
| CUSUM / EWMA | Statistical control-chart methods for detecting small sustained shifts and gradual drift |
| Donor / Sire / Recipient | The cow supplying oocytes / the bull supplying semen / the cow carrying the embryo |
| ET | Embryo transfer |
| Farm | A site where recipients live and transfers or inseminations happen. Each farm belongs to a client where known |
| Fresh / Frozen | Embryo transferred directly from culture, or cryopreserved and thawed |
| Grad-CAM | A heatmap showing which image regions influenced an image model's output |
| IETS | International Embryo Technology Society; defines embryo stage codes (1–9) and quality grades; the programme grades 1 (good), 2 (fair) and 3 (poor) |
| Insemination | Artificial insemination: placing a bull's semen in a cow's uterus |
| IPW / AIPW | Inverse probability weighting / augmented (doubly robust) IPW: methods that adjust a comparison for differences between the groups compared |
| IVF / IVM | In-vitro fertilization / in-vitro maturation |
| JWT | JSON Web Token, used to authenticate API requests |
| LLM | Large language model |
| Lost to follow-up | A recipient or inseminated cow that could not be checked (sold, died, moved). Not Open, and outside every rate |
| OOD | Out of distribution: an input outside the range or categories the model was trained on |
| Open | Pregnancy-check result meaning **not pregnant** |
| OPU | Ovum pick-up: collection of oocytes from a donor's ovaries |
| Organization | The programme itself. Ovulite has exactly one. A farm or a client is not an organization |
| Outsider | A public visitor or a viewer: anyone outside the programme |
| P4 | Progesterone (ng/mL) |
| PC1 / PC2 | First / second pregnancy check after a transfer or insemination |
| PC1 pregnancy rate | Pregnant at PC1 ÷ transfers with a PC1 result (Pregnant or Open), under the current filters. Also called the programme rate |
| Pooled session | An OPU session whose oocytes came from more than one donor |
| Recheck | Inconclusive pregnancy-check result that requires a later check. Not a result |
| Retained rate | Pregnant at the last recorded check ÷ transfers with a result at that check (the PC2 rate when PC2 is the last check) |
| Review flag | An open question in the data, kept for the vet team to resolve instead of being guessed |
| SHAP | SHapley Additive exPlanations, a feature-attribution method |
| Staff | Users inside the programme: administrator, embryologist, veterinarian, researcher |
| Synchronization protocol | Hormone schedule (for example CIDR, GnRH, PGF2α) that brings a recipient to the right point of her cycle |
| Viewer | An approved prospective client outside the programme. Sees totals only |
| Wilson interval | A confidence interval for a proportion that behaves well at small counts |

### 1.4 References and source key

Each requirement names its source with one of these codes. Archived documents are in [archive/](archive/).

| Code | Source |
|---|---|
| **ID** | [idea.md](idea.md), the project idea v2.0 |
| **OD** | The owner's decisions, logged with their dates and IDs in [DECISIONS.md](DECISIONS.md) |
| **AM** | [archive/AMENDMENTS_DRAFT.md](archive/AMENDMENTS_DRAFT.md); "AM B3-01" means its row B3-01 |
| **SRS** | Original SRS, [archive/Ovulite SRS Document.pdf](archive/Ovulite%20SRS%20Document.pdf) |
| **SDS** | *Ovulite 60% Implementation* report (eleven modules; Chapter 2 requirements, Chapter 3 design, Chapter 5 tests), in [archive/](archive/) |
| **V1** | SRS v1.0, [archive/SRS.md](archive/SRS.md) |
| **RQ** | [archive/REQUIREMENTS.md](archive/REQUIREMENTS.md): data audit, leakage-safe split plan, acceptance tests AT-1 to AT-10 |
| **CD** | [CANONICAL_ET_DICTIONARY.md](CANONICAL_ET_DICTIONARY.md): the canonical embryo-transfer record |
| **R60** | [archive/RELEASE_60_IMPLEMENTATION.md](archive/RELEASE_60_IMPLEMENTATION.md): intake governance, traceability, literature |
| **DA** | [archive/DATA_ACQUISITION_60.md](archive/DATA_ACQUISITION_60.md): data acquisition |
| **AP** | *Ovulite AI Platform — Modules 2–5: Architecture & Implementation Plan*, in [archive/](archive/) |
| **DS** | The dataset documents in [OVULITE_DATASETS](../OVULITE_DATASETS/README.md), especially `DASHBOARD_METRICS.md` and `DATA_VALIDATION_REPORT.md` |
| **SP** | Schema proposal (`docs/SCHEMA_PROPOSAL.md` on the integration branch): pooled OPU sessions, undated outcomes, CL precision, clients and farms |
| **SR** | Security review (`docs/SECURITY_REVIEW.md` on the integration branch), items P1–P10 |
| **AU** | Audit of 31 October 2026, [archive/audit-2026-10-31/](archive/audit-2026-10-31/README.md): security findings S-xx, frontend findings F-xx |
| **MS** | The lab QC, protocol-effectiveness and model-monitoring specification as recorded in [archive/QA_REPORT_MODULES_0_4_5_7.md](archive/QA_REPORT_MODULES_0_4_5_7.md) §2, and the monitoring code on the `integration/inshal` branch of this repository |
| **HS** | Project rules recorded in the repository's `CLAUDE.md`: the house style on certainty, and the dashboard statistics rules |
| **CUR** | Behaviour of the system as built that no document describes. Included so the specification covers the product; the team should confirm these |

A source like "SDS FR4.2" means requirement FR4.2 in that document.

### 1.5 Conventions

- **Shall** marks a mandatory requirement, **should** a recommended one, and **may** an optional one.
- **IDs.** Requirement IDs from v1.0 are kept, so earlier tests and documents still trace. Requirements added in
  v2.0 continue each module's numbering. A removed requirement keeps its row, marked *Removed*, and its ID is
  never reused. Functional requirements are FR*m.n* (business rule BR*m.n*), where *m* is the module number.
  Non-functional requirements use PER, REL, USE, SEC, ACC, PORT, MAINT and AIG. Data requirements are DR-*n*.
- **Priority** (column P): **M** = Must, required for the core release; **S** = Should, required for the complete
  product; **C** = Could, desirable or future. Each module states its default.
- **Business rule / acceptance** gives the rule the requirement enforces, or the condition a test checks.
- **Configurable** values are listed in [Appendix F](#appendix-f-configuration-parameters) with their defaults and
  who may change them. A default marked *proposed* still needs confirmation.
- **Flagged** means: a warning is shown on entry, the record is saved with the flag, and the flag appears in the
  data-completeness view (FR7.25) and the review queue (FR2.48). **Refused** means nothing is saved.

---

## 2. Overall description

### 2.1 Product perspective

Ovulite is a new, self-contained web application. It replaces the programme's workbook, lab sheets, order
sheets and hand-made client reports as the system of record. It does not depend on other farm systems.

```
                 INSIDE THE PROGRAMME (staff)                          OUTSIDE THE PROGRAMME
                 ────────────────────────────                          ─────────────────────
  Embryologist ─────►┌──────────────────────────────────────┐◄──────── Public visitor (no account)
  (lab, embryo bank,  │                                      │          public results page: totals only
   grading, QC)       │                                      │
                      │               OVULITE                │◄──────── Viewer (approved prospective client)
  Veterinarian ──────►│                                      │          a few more totals; request a
  (recipients, ET,    │  records · workflow · orders ·       │          consultation; never a private record
   insemination,      │  analytics · AI support · literature │
   pregnancy checks)  │  · reports · audit                   │─────────► Client farms (not users)
                      │                                      │          receive order progress and reports
  Administrator ─────►│                                      │
  (users, approvals,  └──────┬────────────────────┬──────────┘
   orders, imports,          │                    │
   data issues, audit)       ▼                    ▼
                    Historical workbook /     Local language model (optional):
  Researcher ──────► CSV, XLSX, ODS           literature answers only;
  (analysis, models,  (one-way import)        never receives case data
   literature; reads only)
```

### 2.2 Product functions

| # | Module | Summary | Default P |
|---|---|---|---|
| 1 | Authentication, accounts and access | Sign-in, sessions, staff accounts and invitations, prospective-client sign-up with approval, roles, permission checks | M |
| 2 | Core case, animal and client data | Animals, farms, clients, cases, history, provenance, data entry and import, corrections, review flags; client orders and their progress | M |
| 3 | Laboratory workflow and frozen embryo bank | OPU → IVM → IVF → embryo with count checks and lineage; freezing, storage, ownership and thawing | M |
| 4 | Veterinary workflow: embryo transfer and insemination | Synchronization, recipient assessment and availability, embryo selection, transfers, artificial inseminations, pregnancy checks, loss and calving | M |
| 5 | Pregnancy prediction AI | Experimental probability estimate linked to the transfer, honest uncertainty, explanations, model monitoring and lifecycle | M |
| 6 | Embryo grading AI | Image-based grade suggestion for specialist review, kept alongside the human grade | M |
| 7 | Dashboard, analytics and public results | Staff KPIs, funnel, trends and statistically careful comparisons; insemination figures kept separate; totals-only results for outsiders | M |
| 8 | Quality control and monitoring | Triangulated anomaly detection and control charts on lab and operator performance, with an alert lifecycle | S |
| 9 | Literature assistant | Cited answers from an openly licensed literature collection, with abstention | S |
| 10 | Reports, audit and export | Reports, client reports, exports, anonymized research exports and an append-only audit trail | S (audit and client reports M) |
| 11 | Embryo–recipient matching | Ranked recipients for an embryo, with reasons and uncertainty, approved by a veterinarian | S |

Ovulite has these eleven modules and no others. New capabilities are added to the module they belong to, not as
new modules (owner's decision, 1 November 2026).

### 2.3 User classes and characteristics

**Inside the programme (staff)**

| User class | Role | Responsibilities | Technical expertise |
|---|---|---|---|
| **Embryologist / laboratory team** | `embryologist` | Records OPU, IVM, IVF, embryos, freezing and thawing; grades embryos; watches lab quality | Domain expert; moderate computer use |
| **Veterinarian / ET team** (including ET technicians) | `veterinarian` | Runs synchronization, assesses recipients, records transfers and inseminations, records pregnancy checks, losses and calvings | Domain expert; moderate computer use, often on a phone at the farm |
| **Administrator** | `admin` | Manages staff accounts, approves outside accounts, manages clients and orders, imports data, resolves data issues with the vet team, reviews the audit trail | High |
| **Researcher / analyst** (internal staff only) | `researcher` | Analyses outcomes, protocols, donors and sires from totals and comparisons; evaluates the AI; uses the literature assistant; reads names on screen and takes files with codes instead of names (DEC-193). Reads no single record and changes nothing (DEC-146) | High analytical skill |

The stored role names `organization_admin` and `et team` are synonyms of `admin` and `veterinarian` (OD).

**Outside the programme (outsiders)**

| User class | Role | What they do | Technical expertise |
|---|---|---|---|
| **Public visitor** | none | Reads the public results page | Any |
| **Prospective client (viewer)** | `viewer`, after approval | Applies with a reason; once approved, reads a few more results and can request a consultation | Low to moderate |

**People who rely on Ovulite without using it:** client farms (order progress and reports), the programme's owner
and management, the vet team as the authority on open questions in the data, the supervisor and examiners, and
research partners (anonymized data only).

#### 2.3.1 Access matrix

● = full access · ○ = read only · — = no access. The server enforces this matrix (FR1.4); the interface mirrors
it (FR1.17).

| Capability | Admin | Embryologist | Veterinarian | Researcher | Viewer | Public |
|---|---|---|---|---|---|---|
| Manage staff accounts, roles and invitations | ● | — | — | — | — | — |
| Approve or reject sign-up requests; handle consultation requests | ● | — | — | — | — | — |
| Animal, farm and case records | ● | ● | ● | — | — | — |
| Laboratory workflow (OPU → embryo) | ● | ● | —⁴ | — | — | — |
| Frozen embryo bank: freeze, move, discard | ● | ● | —⁴ | — | — | — |
| Record a thaw | ● | ● | ● | — | — | — |
| Veterinary / ET workflow (synchronization, assessment, transfer, checks, loss, calving) | ● | ○ | ● | — | — | — |
| Artificial insemination records | ● | ○ | ● | — | — | — |
| Manual ET data entry | ● | — | ● | — | — | — |
| Bulk import of historical data | ●¹ | — | — | — | — | — |
| Resolve review flags (with the vet team's answer) | ● | — | ●² | — | — | — |
| Run a pregnancy prediction | ● | ● | ● | — | — | — |
| Mark the prediction used for a transfer; record an outcome against it | ● | — | ● | — | — | — |
| Model performance, monitoring and retrain requests | ● | — | — | ○ | — | — |
| Embryo grading | ● | ● | —⁴ | — | — | — |
| Role dashboard (own module's work and counts) | ● | ● | ● | ● | — | — |
| Programme analytics and comparisons, data-completeness view | ● | — | — | ● | — | — |
| Lab QC: view | ● | ● | — | — | — | — |
| Lab QC: run, acknowledge, resolve alerts | ● | — | — | — | — | — |
| Literature assistant | ● | ● | ● | ● | —³ | — |
| Manage the literature collection | ● | — | — | — | — | — |
| Clients and farms | ● | ○ | ○ | — | — | — |
| Client orders: progress and pairings | ● | ○ | ○ | — | — | — |
| Client orders: terms (prices, storage terms) | ● | — | — | — | — | — |
| Client reports: produce and send | ● | — | — | — | — | — |
| Reports and export | ● | ● | ● | ●⁵ | — | — |
| Anonymized research export | ● | — | — | — | — | — |
| Audit history | ● | — | — | — | — | — |
| View the application as another role, read-only | ● | — | — | — | — | — |
| Public page visits: counts, and a visitor's name only with their consent | ● | — | — | — | — | — |
| Embryo–recipient matching | ● | ● | ● | — | — | — |
| Viewer results page and consultation request | ○ | ○ | ○ | ○ | ● | — |
| Public results page | ○ | ○ | ○ | ○ | ○ | ○ |

¹ Or staff an administrator authorizes as data managers (FR2.26). ² A veterinarian records the vet team's answer;
an administrator closes the flag. ³ Not offered until the owner decides (Appendix G, OI-1). ⁴ Lab work belongs to
the lab (DEC-82): a veterinarian sees the chosen embryo and its grade on the transfer, not the lab or grading screens. ⁵ The monthly rates and
the transfers with codes instead of names only (DEC-146).

#### 2.3.2 Rules for outsiders

Outsiders are not trusted with the programme's data (ID §6). They see **only programme-wide totals** computed on
the server (FR7.30–FR7.33). They never see an individual record, any lab data, any client, farm, donor, sire or
staff identity, any per-client or per-technician figure, protocol comparisons, AI tools, data issues, the audit
trail or exports. They need no account: sign-up and a viewer's sign-in are closed unless the deployment opens them
(DEC-150). A group with fewer than 20 transfers with a result is hidden from them, together with any
figure from which a hidden group could be worked out by subtraction.

### 2.4 Operating environment

- **Client:** a current web browser (Chrome, Edge, Firefox or Safari) on a desktop, laptop, tablet or phone.
  Field forms are designed for phone use (PORT-3).
- **Server:** Windows or Linux, running the application, a PostgreSQL 15+ database and the AI components. AI
  inference runs on CPU; a GPU is optional.
- **Optional:** a locally hosted language-model runtime for the literature assistant; an email service for
  password reset and email verification (FR1.10, FR1.24).
- **Network:** any deployment beyond a trusted development network uses encrypted transport (SEC-9). The public
  results page is reachable without signing in.
- **Time:** dates are calendar dates in the organization's time zone, Pakistan Standard Time by default (DR-30).

### 2.5 Design and implementation constraints

| ID | Constraint | Source |
|---|---|---|
| CO-1 | **Clinical supervision:** AI predictions, grades and recommendations are reviewed by qualified veterinary or laboratory professionals before they are acted on | SDS CO-1 |
| CO-2 | **Technology:** React with TypeScript (frontend); Python 3.11+ with FastAPI (backend); PostgreSQL 15+ (database); Python-native ML libraries, so the models and explanation tools integrate with the backend | SDS 1.9; SRS CO-4 |
| CO-3 | **Deployment:** the system is deliverable as containers (Docker Compose) so its Python AI dependencies are reproducible across environments | SRS CO-1; SDS 3.1 |
| CO-4 | **Security:** records are protected by role-based access, approval of outside accounts and the outsider rules in §2.3.2 | SDS CO-5; SRS CO-2; ID |
| CO-5 | **Integration boundaries:** direct integration with lab instruments, ultrasound devices or third-party livestock systems is outside scope and needs its own interface specification | SDS CO-4, HI-6 |
| CO-6 | **Automation boundaries:** automated functions act only within authorized limits and never execute a clinical action, retrain a model, merge records or resolve a data question on their own | SDS CO-6; ID; HS |
| CO-7 | **Computational resources:** training and image inference may need substantial CPU time; the system must remain usable on documented modest hardware | SDS CO-2 |
| CO-8 | **Project resources:** time, data, hardware and access to veterinary expertise limit implementation, testing and real-world validation | SDS CO-7 |
| CO-9 | **Data privacy:** the system follows general data-protection practice; compliance with a specific regional law is the programme's responsibility | SRS CO-2, CO-6 |
| CO-10 | **Literature licensing:** the literature collection contains only documents whose licence permits this use | R60 |
| CO-11 | **Model locality:** the literature language model runs locally by default, and case data is never sent to it | R60 |
| CO-12 | **One organization:** Ovulite serves exactly one organization, the programme. No function creates another | OD |
| CO-13 | **No finance:** billing, payments and pricing calculations are outside scope. Order terms are kept only as recorded text | ID §10 |

### 2.6 Assumptions and dependencies

| ID | Assumption / dependency |
|---|---|
| AS-1 | The programme supplies historical records as spreadsheets (the master workbook `ET Summary.ods` and its exports), which may be incomplete or inconsistent |
| AS-2 | Users have network access to the server while they use it; field connections may drop briefly (USE-12) |
| AS-3 | Trained model artifacts are produced offline before predictions or grading are offered; without them those functions say they are unavailable (FR5.26, FR6.19) |
| AS-4 | Embryo images come from existing files or compatible microscope cameras; no live device feed |
| AS-5 | Public datasets used for training, such as the expert-labelled bovine blastocyst image set (Rocha et al., 2017), carry a licence that permits use and are attributed |
| AS-6 | The literature assistant's generation depends on an optional local model runtime; retrieval works without it (FR9.8) |
| AS-7 | Ground-truth outcomes arrive weeks after a transfer, so model monitoring lags behind predictions |
| AS-8 | The vet team is available to answer the open questions raised by the data (review flags), and only they decide them |
| AS-9 | The programme supplies the missing artificial-insemination results, which are added by hand with their source recorded |
| AS-10 | Password reset and email verification by email need an email service; until one is configured, they are not offered (USE-13) |

### 2.7 Limitations

| ID | Limitation | Source |
|---|---|---|
| LI-1 | Prediction quality depends on the quantity, quality and diversity of the data. About a thousand transfers a year from one programme limits what any model can learn | SDS LI-1; SRS LI-2; ID §12 |
| LI-2 | Image grading is affected by resolution, lighting, magnification and labelling accuracy, and by disagreement between expert graders | SDS LI-2 |
| LI-3 | Reproductive outcomes depend on complex biology; no prediction can guarantee a pregnancy | SDS LI-3; SRS LI-3 |
| LI-4 | Models need validation and may not perform equally across farms, breeds and labs, and they drift as conditions change | SDS LI-4; SRS LI-6 |
| LI-5 | Missing or incorrect records reduce the reliability of predictions and analytics | SDS LI-5 |
| LI-6 | Research assistance depends on the documents available in the collection | SDS LI-6 |
| LI-7 | Lab QC needs a steady stream of records; at low volumes, real shifts take longer to detect | SRS LI-4 |
| LI-8 | Models are specific to cattle | SRS LI-1 |
| LI-9 | The first pregnancy model trained on the programme's records performed no better than chance. Pregnancy estimates are experimental until a model clearly beats chance (AIG-8) | ID §12; AU |
| LI-10 | Almost every embryo in the farm records carries the same grade, so farm grades cannot train or validate a grader | ID §11; DS |
| LI-11 | Progesterone (P4) is never recorded in the programme's data, so P4-based views and re-scoring cannot be offered yet | AM C-02, C-03 |

### 2.8 User documentation

The release shall include: a user guide per role; a setup and operations guide; the canonical data dictionary
([CANONICAL_ET_DICTIONARY.md](CANONICAL_ET_DICTIONARY.md)) and a downloadable import template; a model report for
every trained model version (FR5.17); and, on the reports screen, a short explanation of each export format and
how to use it (moved here from FR10.10). The public and viewer results pages carry their own plain-language
definitions of every figure (FR7.33).

---

## 3. Functional requirements

### 3.1 Module 1 — Authentication, accounts and access

Controls who can use Ovulite and what each user may do. Staff accounts come only from an administrator.
Outsiders apply for a viewer account and are approved or rejected. **Actors:** all users; administrator.
**Use cases:** UC-01, UC-02, UC-23, UC-24, UC-26, UC-32. Default priority M.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR1.1 | M | The system shall authenticate users with a username or email address and a password. | BR1.1: only active, approved accounts may use protected functions. | SDS FR1.1; SRS FR-1.1; OD |
| FR1.2 | M | The system shall let administrators create, update and deactivate staff accounts. | BR1.2: account-management operations require the administrator role. | SDS FR1.2 |
| FR1.3 | M | The system shall assign each user exactly one role: `admin`, `embryologist`, `veterinarian`, `researcher` or `viewer`. The stored names `organization_admin` and `et team` shall be treated as `admin` and `veterinarian`. | BR1.3: the role determines access (§2.3.1). No other role value can be stored. | SDS FR1.3; OD; CUR |
| FR1.4 | M | The system shall verify the user's permission on the server before every restricted operation. | BR1.4: an unauthorized request is rejected with an access-denied response, and nothing is changed. | SDS FR1.4 |
| FR1.5 | M | The system shall provide authenticated sessions, and a logout that ends the session at once. A refresh credential shall be replaced each time it is used, and a used or revoked one shall be refused. | BR1.5: expired, revoked or invalid credentials authorize nothing. | SDS FR1.5, STD-1; AU S-05 |
| FR1.6 | M | The system shall lock an account after 5 consecutive failed sign-in attempts. | BR1.6: an administrator unlocks it, or it unlocks after a configurable period (default 15 minutes). | SRS FR-1.3 |
| FR1.7 | M | The system shall end a session after a configurable period of inactivity (default 30 minutes), warning the user beforehand and offering to stay signed in. | On expiry the user returns to the sign-in screen and stored credentials are cleared. | SRS FR-1.6, SEC-3; SDS STD-1 |
| FR1.8 | — | *Removed in v2.0 ("remember me"). See Appendix D.* | | AM C-05 |
| FR1.9 | M | Passwords shall have at least 10 characters, on every path that sets one (sign-up, staff creation, invitation, reset, change). The system should also refuse very common passwords. | A password that fails is rejected with the reason shown. | SRS FR-1.1; SR P8 |
| FR1.10 | S | An administrator shall be able to reset a staff member's password, after which the user sets a new one at the next sign-in. When an email service is configured, users should be able to reset their own password through a single-use link that expires (default 60 minutes). | Until self-service reset exists, the sign-in screen shows no "Forgot password?" control (USE-13). | SRS FR-1.2; AU F-06; AM B8-02 |
| FR1.11 | M | The system shall validate email addresses, and email addresses shall be unique regardless of letter case. | `abc@gmail.com` is accepted; `abc.gmail.com` and an empty string are rejected; `ABC@gmail.com` is a duplicate of it. | SDS UT-1; AU S-12 |
| FR1.12 | M | **Self sign-up is only for prospective clients.** The sign-up form shall ask for full name, email, phone, farm or business name, a **reason for signing up** (required), and a password. A sign-up creates a *pending request*: the account cannot sign in until an administrator approves it. Sign-up is closed unless the deployment opens it (`OVULITE_PUBLIC_SIGNUP`, DEC-150); closed, the request is refused and the pages offer the question of FR1.25 instead. | BR1.12: a sign-up can never create a staff account, choose a role, or choose an organization. A request without a reason is refused. | ID §6, §8.4; OD; SDS BR1.2 |
| FR1.13 | M | **One organization.** Every user and record shall belong to the programme's single organization. The system shall offer no way to create a second organization. | BR1.13: any request to create an organization is refused. The organization column on records stays as a safeguard (DR-15). | OD; AU S-01, S-03 |
| FR1.14 | M | The system shall prevent an administrator from deactivating their own account or removing the last active administrator, including when the "active" value in the request is missing or empty. | The request is refused with an explanation. | CUR; AM B5-06 |
| FR1.15 | M | Sign-in errors shall not reveal whether an account exists. After a correct password, a pending or rejected account shall be told its status. | The same message is shown for an unknown user and a wrong password. | SDS UI-1; OD |
| FR1.16 | M | The system shall record successful and failed sign-ins in the audit trail. | See FR10.3. | SDS 3.4.6 |
| FR1.17 | M | The interface shall show only the navigation entries and actions the user's role permits. A deep link outside the role shall show an access-denied panel whose wording matches what the server enforces. | Hidden controls are not a substitute for FR1.4. A viewer's deep link to a staff screen leads to the viewer results page. | SDS 3.5.1, 3.5.3; AU F-07 |
| FR1.18 | M | **Approval queue.** Administrators shall see pending sign-up requests with the applicant's details and reason, and a count of waiting requests. They shall approve or reject each one, optionally with a note. Requests arrive only while sign-up is open (FR1.12). | BR1.18: approval grants only the `viewer` role. Approval and rejection are audited. | OD; ID §8.4 |
| FR1.19 | M | **Staff accounts come only from an administrator:** created directly, or by an invitation with the role preset, sent as a single-use link that expires (default 7 days). | BR1.19: giving a staff role to a viewer is a separate, explicit role change by an administrator, and is audited. | AM B8-03 (modified); ID |
| FR1.20 | M | A role change or deactivation shall take effect at the user's next request, and a deactivated user's existing sessions shall be ended. | A demoted user's next restricted request is refused. | AM B8-01 |
| FR1.21 | M | A password change or reset shall end all the user's other sessions. | A session from before the change is refused afterwards. | AM B8-02; AU S-05 |
| FR1.22 | S | Sign-in, sign-up and password-reset requests shall be throttled per source address and per username, with increasing delays after repeated failures. Administrators should be alerted to repeated lockouts. The client address shall be taken from forwarding headers only when they come from a configured proxy. | Deliberate failed logins cannot lock a real user out indefinitely. | AM B8-04; SR P4; AU S-08 |
| FR1.23 | S | A prospective client may sign up with a Google account. The contact details and the reason are still required, and the request still needs approval. Any demonstration sign-in shall be off unless explicitly enabled, and shall never work in production. | | CUR; SR P3 |
| FR1.24 | S | When an email service is configured, the system should verify a sign-up's email address before the request reaches the approval queue. | | AU (Phase 2) |
| FR1.25 | M | **Questions and consultation requests.** Anyone shall be able to send a question from the public results page without an account, giving a name, an email, a phone number that can be reached and the question; administrators shall see it in the application with both ways to answer (WhatsApp and email). Each question is a lead with a state: New until an administrator marks it Contacted, Client once a client is made from it (only that way), or Declined with the reason (a declined lead can be reopened as Contacted); a lead whose phone, email or farm matches a client or another lead shall say so, and making a client from one that matches a client shall ask first (DEC-183). A viewer, where sign-up is open, shall be able to send a request for a consultation with a short message. The request shall be stored (requester, time, message, status Open or Handled), shown to administrators in the application, and its status shown to the viewer. | Handling a request changes no other record; a lead's changes are kept in the audit trail, and a change made from a screen showing an older state is refused. A visitor's answer says only that the question was received; questions are limited per address, and the same one sent twice is kept once. | ID §6, §8.4 |
| FR1.26 | S | **View as a role.** An administrator shall be able to open the application as any staff role or as a viewer, read-only, and see exactly what that role sees. | BR1.26: nothing can be changed while viewing as another role, and each use is audited. | OD (DEC-82) |

### 3.2 Module 2 — Core case, animal and client data

The shared identity layer: animals, farms, clients, cases, their history and where every record came from. It also
covers data entry, import, corrections, open questions in the data, and client orders. **Actors:** veterinarian,
embryologist, administrator; researcher read only. **Use cases:** UC-03, UC-04, UC-05, UC-27, UC-31, UC-33.
Default priority M.

#### 3.2.1 Animals, farms, cases and history

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR2.1 | M | The system shall let authorized users create donor, sire and recipient records with their identifying information (tag or name) and farm. | BR2.1: each animal has a unique system identifier. A tag is unique **within a farm**: the same tag on two farms is two animals. A duplicate within a farm is refused. | SDS FR2.1; DS; SP 4 |
| FR2.2 | M | The system shall keep each animal's breed, reproductive and historical information: for donors, breed, birth-weight EPD, age, parity and BCS; for sires, breed, birth-weight EPD and semen type; for recipients, breed, age, parity, cow or heifer, and previous ET counts and outcomes. | BR2.2: data satisfies the field rules in §5.3. | SDS FR2.2; CD |
| FR2.3 | M | The system shall let authorized users create and update cases. Every embryo transfer shall have a unique case identifier: its ET number, unique within the organization. | BR2.3: every case references a valid case identifier. | SDS FR2.3; SRS M7 FE-1 |
| FR2.4 | M | The system shall link laboratory, embryo, transfer and insemination records to the relevant animal, farm and case records. | BR2.4: a reference to a record that does not exist is refused. | SDS FR2.4 |
| FR2.5 | M | The system shall show a case's history as a timeline: OPU, IVM, IVF, embryo, freezing, storage moves, thaw, transfer, pregnancy checks, and loss or calving, with the case's review flags. | BR2.5: users see only what their role permits. Unrecorded events are left out, not invented. An event recorded without a date is shown as "date not recorded" at the end. | SDS FR2.5; SRS M7 FE-2; R60; SP 2; CUR |
| FR2.6 | M | For a case, the system shall show the donor's and the recipient's earlier transfers and inseminations with their outcomes. | A recipient with earlier transfers shows them. | R60; SDS FT-2.2 #5 |
| FR2.7 | M | The system shall let users search cases by ET number, donor tag, recipient tag (current or earlier), embryo identifier, sire, farm or client, with partial matching. | | SRS FR-5.1; R60; AM B1-03 |
| FR2.8 | M | The system shall let users filter cases by protocol, outcome, farm, client, data issue and date range, in any combination. | | SRS FR-5.2, FR-3.2; CUR |
| FR2.9 | M | Case lists shall be paginated with an adjustable page size, and shall show the total number of cases and the current page. | | SRS FR-5.3, FR-5.4 |
| FR2.10 | M | The system shall let users open a case to see its detail, linked records, predictions, grades, review flags and audit entries. | | SRS FR-5.5 |
| FR2.11 | M | The system shall show a clear message when data cannot be retrieved. When no records exist, it shall say so and offer to create or import records. | | SRS FR-5.6, FR-3.5 |
| FR2.12 | M | Technicians, protocols, laboratories and sites, farms, culture media, semen suppliers and storage locations shall be kept as controlled lists, and forms shall select from them. Each procedure should record the laboratory or site that performed it. | Inconsistent spellings cannot create duplicate entries. | SRS FR-8.2, FR-8.6; SDS 3.4.1; AM C-08 |
| FR2.13 | M | Animals, technicians, protocols, farms and users that history refers to shall be deactivated, not deleted. | BR2.13: clinical records are never hard-deleted. | SDS 3.4.6 |
| FR2.14 | M | Each case shall record its provenance: how it entered the system (manual entry, or an import file and row), who entered it and when. Records of unknown origin shall be marked unclassified, never given an invented source. | | R60 |
| FR2.27 | M | **Animal status.** Each animal shall have a status: Active, Sold or moved, Died, or Culled, with a date and reason. | Inactive animals cannot be scheduled for OPU, synchronization, insemination or transfer. Their history stays intact. | AM B1-01 |
| FR2.28 | S | One animal may have several roles over time (for example a recipient later used as a donor) and keeps one identity and one combined history. | | AM B1-02; SDS 3.4.4 |
| FR2.29 | S | Re-tagging shall record the old and new tags with the date. Search finds either tag; duplicate checks use the current one. | | AM B1-03 |
| FR2.30 | M | Tags that differ only in spacing, letter case or punctuation (`PK-4471`, `pk 4471`) shall be flagged as possible duplicates on entry and on import. | The user confirms or corrects; nothing is merged automatically. | AM B1-04 |
| FR2.31 | M | Identifiers (tags, ET numbers as written, embryo and straw labels) shall be stored as text exactly as displayed in the source, never converted to numbers or dates. | A donor tag `2/4` stays `2/4`, even when a spreadsheet has stored it as a date. | AM B1-05; DS |
| FR2.32 | S | A sire may be recorded as a semen source (stud or supplier, bull name, straw batch) without a full animal record. | | AM B1-06 |
| FR2.33 | M | **Farms register.** Farms shall be kept as records, each belonging to a client where known. Recipients, transfers, inseminations and OPU sessions shall reference a farm. | A farm with no known client is allowed and listed as such. | SP 4; ID |

#### 3.2.2 Data entry and import

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR2.15 | M | The system shall provide manual entry of ET records through a standard form that applies the same validation as import. | Manual entry stores the full canonical record (§5.2). | R60; SRS FR-3.4 |
| FR2.16 | M | The ET form shall require the ET number and transfer date. It shall select the recipient, technician and protocol from existing records, take the CL measure as a number in mm, accept BCS as optional, and offer heat observed as Unknown / Yes / No (default Unknown). | Field ranges follow §5.3. | SRS FR-8.1 to FR-8.7 |
| FR2.17 | M | The system shall import records in steps: inspect the file; map each source column to a canonical field explicitly; then preview row errors, missing values, unmapped columns, duplicates and side effects before anything is saved. | A file whose columns cannot be mapped to the required fields is refused, with the missing fields listed. | R60; SRS FR-3.3; SDS SD-4, AD-3 |
| FR2.18 | M | Import shall normalize source values: `.` and blanks become empty; dates become ISO 8601 under the file's declared format (FR2.34); outcome codes are expanded (P or positive → Pregnant, O or negative → Open, R or pending → Recheck); categories are matched case-insensitively, with the synonyms in DR-7; text is trimmed; a blank "heat observed" becomes Unknown. | The original source text is kept. | SDS 3.4.6; CD; AM D-06, B3-15 |
| FR2.19 | M | By default, import shall commit all valid rows in one transaction and reject invalid rows with reasons. | BR2.19: a failure during commit leaves no partial data. | SDS SD-4, AD-3, REL-1 |
| FR2.20 | M | Import shall report rows received, imported and rejected, with a downloadable row-numbered rejection log. | | SDS SD-4, STD-4 |
| FR2.21 | M | Manual entry and import shall detect duplicates: by ET number, by embryo identifier, and by the (embryo, recipient, transfer date) combination. | Duplicates are refused or shown in the preview, never silently merged. | SDS 3.4.6; R60; SRS FR-3.3 |
| FR2.22 | M | The system shall keep every imported file unchanged, with its SHA-256 checksum, uploader, upload time, declared source type and source reference. Authorized users can download the original. | | R60 |
| FR2.23 | S | When a user corrects a column mapping, the system should keep the earlier validation results as revisions. | | R60 |
| FR2.24 | M | Data declared as synthetic or demonstration data shall stay in staging, and never enter clinical records, analytics or model training. | Files identified as demo data are quarantined. | R60; CUR |
| FR2.25 | S | The system should offer a blank import template generated from the canonical record definition. | The template and the validation rules come from the same definition. | R60; DA |
| FR2.26 | M | Bulk import shall be limited to administrators and staff they authorize as data managers. | | SDS UC-19, M3 screen |
| FR2.34 | M | Each import shall declare its date format (day/month or month/day). The system shall refuse a date that is ambiguous under the declared format, and check that every date is plausible (not in the future, not before 2000). | `3/4/2025` is never guessed. | AM B4-01 |
| FR2.35 | M | If a file with the same checksum was already imported, the system shall warn and stop unless the user confirms. | | AM B4-02 |
| FR2.36 | M | A row that matches an existing record shall show the differences field by field. The user chooses to skip it or to update the record with a reason. | Nothing is overwritten silently. An update through import follows FR2.46. | AM B4-03 |
| FR2.37 | S | The user may require zero errors before anything is committed, as well as the default "commit valid rows". | | AM B4-04 |
| FR2.38 | M | Import shall handle malformed values: multi-values (`7,8`), ranges (`6-7`), decimals in whole-number fields (`7.0`) and placeholders (`N/A`, `-`, `?`). It shall normalize only when the meaning is exact (`7.0` → 7), and otherwise reject the value with the reason. | It never picks one of several values. | AM B4-05 |
| FR2.39 | S | When a file has two columns for one field (for example two "Heat" columns), the user picks one, and rows where the two disagree are flagged. | | AM B4-06 |
| FR2.40 | S | Import should flag values in the wrong column: a date in an identifier field, an identifier in the breed field, or text in a number field. | | AM B4-07 |
| FR2.41 | S | Units shall be declared and converted explicitly (CL in mm or cm; BCS on a 1–5 or 1–9 scale), or the column refused. | A CL column in cm cannot pass as mm. | AM B4-08 |
| FR2.42 | S | Import should accept `.xlsx` and `.ods` as well as `.csv`, read identifiers as their displayed text (FR2.31), and detect non-UTF-8 text so the user can confirm the encoding. | No garbled text is saved. | AM B4-09; DS |
| FR2.43 | S | Import shall enforce a maximum file size and row count (Appendix F), show progress, and not time out on long files. | | AM B4-10 |
| FR2.44 | M | Before committing, the preview shall show the side effects: how many new donors, sires, recipients, farms, technicians and protocols the import would create. | A misspelt name cannot create a phantom animal or technician unnoticed. | AM B4-11 |
| FR2.45 | M | **One entry path.** Every way data enters (screens, API, import scripts, seeding) shall use the same validation, quarantine and provenance. Demonstration seeding shall refuse to run on a database that holds real records. | | AM B4-12; CUR |
| FR2.50 | M | Figures written in client reports and summary sheets shall be kept as **reported** figures, linked to the records they describe, and never added to counts of transfers or pregnancies. | A client report's line about a transfer is a view of that transfer, not a second transfer. | DS |

#### 3.2.3 Corrections and open questions

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR2.46 | M | **Correction workflow.** Changing a recorded outcome, a date, an animal link or another key field shall require a reason. The change shall flow through to analytics, linked predictions and model monitoring, and be audited with the old and new values. | | AM B5-01 |
| FR2.47 | M | **Void instead of delete.** A record entered in error shall be voided with a reason. Voided records are left out of statistics and training but stay visible to administrators. | | AM B5-02 |
| FR2.48 | M | **Review flags.** Open questions in the data (for example a possible duplicate sire, an ambiguous client, a recipient pregnant at PC1 and not at PC2 with no loss recorded, a client report that differs from the register) shall be stored as review flags on the records concerned, shown on the case, and listed in a review queue. | BR2.48: a flag is closed only by an administrator, recording the vet team's answer and the action taken. No flag is resolved, and no records are merged or reclassified, automatically. | HS; DS; ID §14 |
| FR2.49 | M | A stored record that fails a rule added later shall still be listed, marked "needs review" with the rule it fails, for the people who can correct it (DEC-197). | One such record never stops a list or page from loading (REL-10). | AM B5-07; HS |

#### 3.2.4 Clients and orders

The programme sells confirmed pregnancies to clients. These requirements follow each order from the client's
request to delivery. The client's report is in Module 10 (FR10.14–FR10.16). Billing and payments are out of scope.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR2.51 | M | **Client register.** The system shall keep clients (name, contact details, code) and the farms that belong to each (FR2.33). | BR2.51: two client records that may be the same client are flagged (FR2.48) and never merged without the vet team's and an administrator's confirmation. | SP 4; DS; ID C6 |
| FR2.52 | M | Every transfer, insemination and frozen client-owned embryo shall be linkable to its client. | A transfer whose client is unknown is shown as "client not recorded". | SP 4; AM A-02 |
| FR2.53 | M | **Orders.** The system shall record client orders: client, order date, number of pregnancies ordered, what counts as a delivered pregnancy (for example confirmed at a stated check or gestation age), who supplies the donor, the semen and the recipients (client or programme), status, and the order terms as recorded text. | Order states follow §3.12.9. A new order orders at least one pregnancy (DEC-182). | DS; ID C6 |
| FR2.54 | M | **Order lines.** Each order shall list its donor × sire pairings, with semen type and sorted sex, the quantity of pregnancies or embryos wanted, and whether each line is for embryo transfer or insemination. | | DS A form opened for an order offers only animals of the breed the order asks for (DEC-198). |
| FR2.55 | M | Embryos produced for an order, and the transfers and inseminations that serve it, shall be linked to the order line they fulfil. A recipient's evaluation may name the order line she is prepared for, and a planned transfer of an order's embryo belongs to that order; the order shall list the recipients so prepared (DEC-184). | One transfer or insemination counts toward at most one order line. A breed the order asks for does not change while records that agreed with it would disagree with the new one (DEC-186). | DS; ID §8.3 |
| FR2.56 | M | **Progress** shall be computed from the linked records: pregnancies delivered (under the order's definition), awaiting a check, failed, lost, and still to deliver, plus the client's embryos in storage with their storage end dates. | No progress figure is typed in by hand. The order's page shows each line's steps (order, OPU, IVM and IVF, embryos, transfer, first and second check, handover; for an insemination line, the insemination and the checks): done with its day and who, now, waiting, or ended with the record's reason (DEC-189). An order short of its number can use the client's own frozen embryos that no order holds (DEC-201). An embryo reserved by a planned transfer is on its way, and an order for insemination is made up only by another insemination (DEC-202). The orders list names each order's next step, whose it is and its days late (DEC-203). | ID §8.3; DS |
| FR2.57 | M | Figures written in the order sheets (for example "first PD 2, remaining 0") shall be kept as **reported** figures, shown beside the computed progress, and never added to it. | Differences between the two are listed for staff. | DS; FR2.50 |
| FR2.58 | M | Order terms and any prices in them shall be visible to administrators only. Order progress and pairings are visible to staff, and client orders are in the menus of the veterinarians and the laboratory (DEC-187). | Nothing about clients or orders is visible to outsiders. When the client is told of embryos left over without storage, how (WhatsApp, email, a call, in person) and the words sent are kept with the telling; the words are the administrators' (DEC-187). | ID §6; CO-13 |
| FR2.59 | S | The historical orders and order lines from the programme's workbook shall be importable, keeping the reported figures and flagging lines that cannot be linked to a transfer. | | DS |
| FR2.60 | S | Every client order shall have a **tracking ID** given by the system, random and hard to guess, which administrators see on the order, copy or send, and may replace (the old one then finds nothing). Anyone holding it shall see, without signing in, the order's number and status (with the day it ended if Closed or Cancelled), each service's stages from the order to the handover (done with its day, under way, coming up, or stopped with a fixed reason), its pregnancies confirmed against the number ordered, and the day last updated, all worked out from the records. | It shows no name, tag, ET number, embryo code, laboratory count, staff, terms or note, and no other order. Attempts are limited per address as sign-ins are. | T |

### 3.3 Module 3 — Laboratory workflow and frozen embryo bank

Records in-vitro embryo production with complete lineage, and every frozen embryo's storage, ownership and fate.
**Actors:** embryologist, administrator; veterinarian (thaws only, DEC-82); researcher read only. **Use cases:**
UC-06 to UC-09, UC-30. Default priority M.

#### 3.3.1 Embryo production

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR3.1 | M | The system shall record OPU sessions: date, farm, technician, the donor or donors, follicles aspirated, oocytes recovered, usable oocytes, oocyte quality grades and notes. | BR3.1: a session references existing donors. Usable ≤ recovered, and the sum of graded oocytes ≤ recovered. An OPU session is recorded, corrected and voided on the OPU screens only, by those who record OPU; the laboratory's record page keeps its IVF batches (DEC-178, DEC-187). | SDS FR3.1, 3.4.5; SP 1 |
| FR3.2 | M | The system shall record IVM batches linked to their OPU session: date, medium and lot, duration and culture conditions, oocytes in and oocytes matured. | BR3.2: the source session must exist. Matured ≤ oocytes in. | SDS FR3.2, 3.4.5 |
| FR3.3 | M | The system shall record IVF batches linked to their IVM batch and sire: date, semen type and sorted sex, semen batch, oocytes used, cleaved and blastocysts. | BR3.3: cleaved ≤ used and blastocysts ≤ cleaved. Semen type follows DR-7. | SDS FR3.3, 3.4.5; AM D-05 |
| FR3.4 | M | The system shall create embryo records linked to their IVF batch, and through it to the donor and sire: IETS stage (1–9), quality grade (1 good, 2 fair, 3 poor), fresh or frozen, and status. | BR3.4: an embryo's donor and sire agree with its lineage. An embryo from a pooled session has **mixed lineage** and no single donor. A degenerated embryo has no grade: it is Discarded with that reason. Each embryo has a code, EM-<year>-<nnnn> (the year of its OPU, else its freezing, else its recording), given by the system and never reused; screens and messages name it by its code, and a straw frozen without a label is labelled with it (DEC-188). | SDS FR3.4, 3.4.5; AM B2-02 |
| FR3.5 | M | The system shall show each laboratory record's stage, status and the chain it belongs to. | BR3.5: stages cannot be skipped. An IVM batch needs an OPU session, an IVF batch an IVM batch, an embryo an IVF batch; an out-of-order request is rejected with a validation error. | SDS FR3.5, 3.4.6, UT-3, FT-3 #5 |
| FR3.6 | M | The system shall let authorized users review historical laboratory activity. | BR3.6: historical records keep the links needed for traceability. | SDS FR3.6 |
| FR3.7 | M | Embryos shall follow the lifecycle in §3.12.3: Available, Reserved, Frozen, Thawed, Transferred, Discarded (and, optionally, Released). A discard records a reason. | Transferred, Discarded and Released are final. A Transferred embryo cannot be selected again. | SDS 3.4.5, STD-6, UT-4; AM B3-05 |
| FR3.8 | M | The system shall provide an embryo inventory of available and frozen embryos, with lineage, owner and storage location, for selection in the ET workflow. | | SDS FR4.2; ID C3 |
| FR3.9 | S | The system should summarize each donor's laboratory performance: OPU sessions, oocyte yield, embryos produced and their transfer outcomes. | A pooled session counts for each of its donors and is flagged as pooled; its totals are never split between them (OI-6, decided by the owner on 14 November 2026, DEC-94). | SRS M6 FE-3; SP 1 |
| FR3.10 | — | *Merged into FR2.12 in v2.0 (laboratory or site of each procedure).* | | AM C-08 |
| FR3.11 | M | Zero-yield results are valid: an OPU with 0 oocytes, or an IVF batch with 0 cleaved, shall be recorded, count toward lab rates, and close its chain without an error. | | AM B2-01 |
| FR3.12 | S | **Pooled sessions.** An OPU session may list several donors, in the order recorded, with the tag as written. Its totals stay on the session and are never split between donors. | No per-donor count is invented. | AM B2-02; SP 1 |
| FR3.13 | M | Editing a laboratory record that already has records below it shall re-check those records. A change that would break them shall be refused. | Lowering "recovered" below the number already matured is refused. | AM B2-05 |
| FR3.14 | M | The system shall warn when timing is implausible: the embryo's day does not fit its IVF date, a "frozen" embryo was transferred too soon after OPU to have been frozen, or an IVM duration is outside its normal range. | The record is flagged, not refused. | AM B2-07 |
| FR3.15 | C | An embryo released to a client or sold may be given the final status Released, with its destination. | It leaves the inventory without counting as discarded. | AM B2-06 |

#### 3.3.2 Frozen embryo bank

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR3.16 | M | Storage locations shall be a controlled list of tank, canister, cane (or goblet) and straw position. Each frozen embryo shall have exactly one current location. | Two embryos cannot occupy the same straw position. | AM B2-04; ID C3 |
| FR3.17 | M | Freezing shall be recorded with its date, method (for example slow freezing, vitrification, direct-transfer freezing), operator and straw label. Only a fresh embryo is frozen: by a configurable day after its IVF (proposed day 9; with no IVF, after the day its record was made), recorded within a configurable period of its day (proposed 7 days). An embryo of a client order is frozen only while the order is In progress and gives a storage period the client asked for (not 0, not unrecorded). | The freezing date follows the IVF date and precedes any transfer (DR-5). An old record is never frozen now (DEC-192). | AM B2-04; CD; owner 13 Dec 2026 |
| FR3.18 | M | Each frozen embryo shall have an owner: the programme or a client. A client-owned embryo shall record the order it belongs to (FR2.55) and its storage end date, taken from the order's terms or a configurable default (proposed 2 years). | | ID C3; DS (order terms) |
| FR3.19 | M | Moving a frozen embryo between locations shall be recorded with the date and person, and audited. | | AM B2-04 |
| FR3.20 | M | **Thaw record.** A thaw shall record the date and time, the person, and a post-thaw assessment (survived or not; optionally stage and grade), and the transfer it is for. A failed thaw shall set the embryo to Discarded with the reason "failed thaw". | BR3.20: a frozen embryo can be transferred only after its thaw is recorded. | AM B2-04, D-04 |
| FR3.21 | S | The system shall list embryos whose storage end date falls within a configurable period (default 60 days), and those past it, for an administrator to contact the owner. | BR3.21: no embryo is ever discarded automatically. | ID C3; DS |
| FR3.22 | S | The system should summarize the bank: counts by tank, by owner and by donor × sire pairing. A physical stock count may be recorded, and any difference from the records listed. | | ID C3; AM B2-04 |
| FR3.23 | M | A frozen embryo whose location or freezing date was never recorded shall show "location not recorded" or "freezing date not recorded". | Nothing is invented. | DS; AM B2-04 |

### 3.4 Module 4 — Veterinary workflow: embryo transfer and insemination

Prepares recipients, links embryos to recipients through transfers, records artificial inseminations, and
follows each outcome to its end. **Actors:** veterinarian, administrator; embryologist and researcher read only.
**Use cases:** UC-11, UC-13, UC-14, UC-29. Default priority M.

#### 3.4.1 Embryo transfer

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR4.1 | M | The system shall record recipient assessments: date; CL present, side, diameter (mm) and quality; BCS; P4 where measured; other observations; and an eligibility decision; optionally the client order she is prepared for (DEC-184). | BR4.1: an assessment references a valid recipient. An assessment for an order names an open order for embryo transfer, and a recipient of the breed the order asks for (one whose breed is not recorded is not refused); the same breed rule holds for a planned transfer and a transfer of the order's embryo. | SDS FR4.1; CD |
| FR4.2 | M | The system shall let authorized users select an eligible embryo for a transfer. | BR4.2: the embryo is Available, or Frozen with a successful thaw recorded for this transfer (FR3.20). It is not Reserved for another transfer, Transferred or Discarded. The recipient is eligible (FR4.15). The database enforces the reservation, so two users cannot take the same embryo at the same moment. | SDS FR4.2, UT-4, BR-07; AM B5-05, D-04; AU F-02 |
| FR4.3 | M | The system shall record each transfer: date, recipient, farm, client, embryo, protocol, technician and assistant, CL measure and side, BCS, heat observed and heat day, and optionally transfer side, location, difficulty and notes. | BR4.3: a transfer references a valid embryo and an active recipient (alive and owned). A transfer without a recipient is rejected. | SDS FR4.3, FT-7 #2; CD; AM D-09 |
| FR4.4 | M | The system shall record pregnancy checks against a transfer: date, check number (1, 2, …), method (FR4.23), result (Pregnant, Open or Recheck), observations and, on a Pregnant result, fetal sex optionally. | BR4.4: a check attaches to an existing transfer, is dated after the transfer and after earlier checks, and there is at most one check per transfer per date. | SDS FR4.4, BR-08; CD |
| FR4.5 | M | The system shall show transfer history by recipient, embryo and case. | BR4.5: users see only authorized records. | SDS FR4.5 |
| FR4.6 | M | Saving a transfer shall set the embryo's status to Transferred. | | SDS STD-6 |
| FR4.7 | M | The system shall prevent duplicate transfers: the same (embryo, recipient, transfer date), or a repeated ET number. | | SDS 3.4.6, REL-4 |
| FR4.8 | M | A Recheck result shall keep the case awaiting a result until a later check records Pregnant or Open. | | SDS STD-6, FT-7 #5 |
| FR4.9 | M | The system shall record pregnancy loss and calving against a transfer. When the date was never recorded, the event may be saved with "date not recorded" and the original text (for example "Abort 152 days") kept. | BR4.9: a loss or calving cannot precede the transfer. **A missing date is never estimated.** | CD; R60; SP 2 |
| FR4.10 | M | The system shall keep synchronization protocols as templates of steps by day offset (drug, dose, route), including "natural heat" as a protocol type with no hormone steps (FR4.27). | | SRS M5; CUR; AM B3-13 |
| FR4.11 | M | The system shall let a veterinarian enrol a recipient in a protocol, show the day-by-day schedule, and record the treatments given. | A recipient has at most one active enrolment. | CUR |
| FR4.12 | M | The system shall show the veterinarian's worklist: recipients due for treatment or transfer today, and transfers and inseminations due or overdue for a pregnancy check. | Each client order's next step is listed too, for the team that does it: from the OPU to the handover, with the recipients to prepare, planned transfers, embryos in culture, spare embryos to freeze, and another cow to inseminate (DEC-174, DEC-202). The page where results are entered opens on the same checks, the overdue first (DEC-203). | SDS STD-6; CUR; ID C4 |
| FR4.13 | M | The system shall enforce date order across a case: OPU, IVF, freezing and estrus precede the transfer; IVF follows OPU; freezing follows IVF; thaw follows freezing and precedes the transfer. | Violations are rejected with the conflicting dates named. A never-frozen embryo later than day 9 after its IVF is transferred only when the person confirms it (DEC-202). | CD; AM B2-04 |
| FR4.14 | M | Every creation or edit of a transfer shall be audited with a snapshot before and after. | See FR10.3. | R60; SDS 3.4.6 |
| FR4.15 | M | **Recipient availability.** A recipient who is pregnant, awaiting a check after a transfer, or possibly pregnant from an insemination (FR4.35) shall not receive an embryo or be enrolled in a new protocol. After an Open result, a loss, a calving, or lost to follow-up being corrected, she can be enrolled again. A recipient recorded pregnant with no calving or loss recorded is held for 300 days after the transfer (Appendix F); after that, a transfer is accepted with a notice asking for that outcome to be recorded (DEC-87). | The refusal names the blocking record. Back-dated entry is judged on the transfer's own date. | AM B3-01; ID C4, C5 |
| FR4.16 | S | **Synchrony check.** The system shall compare the embryo's age with the recipient's days since heat, and warn when they differ by more than a configurable margin (default 1 day). | | AM B3-02; ID §4 |
| FR4.17 | S | **CL-side check.** The system shall warn when the transfer side differs from the CL side. A recipient with no CL is ineligible unless overridden (FR4.18). | | AM B3-03; ID §4 |
| FR4.18 | M | **Eligibility override.** A veterinarian may go ahead with an ineligible recipient only by recording a reason. | Overrides are audited and counted in analytics. | AM B3-04 |
| FR4.19 | M | **Planned and cancelled transfers.** An embryo may be reserved for a planned transfer. If the transfer is cancelled (for example the recipient is rejected on the day), the system shall record the reason and the embryo's fate: returned to stock (still frozen, never thawed), or discarded (thawed or fresh). | No embryo stays reserved indefinitely; reservations older than a configurable period (default 2 days) are listed for action. A plan whose recipient is recorded sold, dead, culled or deactivated by its day says so at once, on the plan and on the bell of the veterinarians and administrators; it is not cancelled for them (DEC-186). | AM B3-05; ID §8.2 |
| FR4.20 | M | **Lost to follow-up.** A transfer whose recipient could not be checked (sold, died, moved) shall be recorded as lost to follow-up with a reason, separately from Open. A transfer whose embryo was not deposited, or was lost during the transfer, is recorded as **failed** on the transfer's day (DEC-186). | It is left out of every pregnancy-rate denominator and counted on its own (FR7.23); a failed transfer is counted apart from lost to follow-up, takes no check, is a failed record on its order, and is not a transfer in the public and viewer figures (FR7.30). | AM B3-06; ID §8.2 |
| FR4.21 | S | Transfers past their check window with no result, and rechecks unresolved after a configurable number of days (default 21), shall be shown as overdue on the worklist. | | AM B3-07 |
| FR4.22 | S | The system shall warn when PC1 is recorded earlier than a configurable number of days after transfer (default 25) or later than a configurable limit (default 60). | | AM B3-08 |
| FR4.23 | S | A check shall record its method: ultrasound, rectal palpation, or a blood test (PAG or P4). | | AM B3-09 |
| FR4.24 | M | **Embryonic loss.** A transfer Pregnant at one check and Open at a later check is a pregnancy loss between checks. The earlier result is never overwritten. Losses recorded this way in **imported** history stay review flags until the vet team confirms them (FR2.48). | Analytics report both the PC1 rate and the retained rate (FR7.23). | AM B3-10; HS; DS |
| FR4.25 | C | Fetal sex may be recorded only on a Pregnant result, and shall be flagged when it contradicts the sorted sex of the semen used. | | AM B3-11 |
| FR4.26 | S | **Calving detail:** single or twins, calf sex, live or stillborn, difficult birth and birth weight. An abortion is recorded as a pregnancy loss. | | AM B3-12 |
| FR4.27 | M | A transfer on natural heat shall be recorded with the "natural heat" protocol type and the observed estrus date, and treated as its own group in protocol comparisons. | | AM B3-13 On the transfer form the one entered, heat day or estrus date, sets the other (DEC-199). |
| FR4.28 | M | Transfer, check, insemination, loss and calving dates, and the laboratory's, evaluations' and treatments' dates, shall not be in the future, nor before 1 January 2000. Back-dated entry is allowed, and the date of entry is recorded. | A 2031 transfer date is refused. | AM B3-14; AU F-02 |
| FR4.29 | M | **Treatment cycle outcome.** Each synchronization enrolment shall end as Transferred, Inseminated, Not transferred (with a reason, for example no CL, CL too small, sick, not presented) or Cancelled. | Failed preparations are recorded, not lost. | ID §8.2; DS |

#### 3.4.2 Artificial insemination

Insemination uses the same animals, protocols, worklists and pregnancy checks as embryo transfer, so it is part of
this module. It is never mixed with embryo transfer in counts, rates or models (FR5.16, FR7.29).

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR4.30 | M | The system shall record an insemination cycle for a cow: farm, client where known, protocol and each treatment step given (date, time, treatment), follicle check (date, side, size in mm, finding), and the decision taken. | BR4.30: the decision is one of Inseminated, Not inseminated (with a reason, for example small follicle), Protocol stopped, or Natural breeding observed. | DS; ID C5 |
| FR4.31 | M | For an insemination, the system shall record its date and time, sire and semen type with sorted sex, straw batch, and technician. | | DS |
| FR4.32 | M | The system shall record pregnancy checks, losses and calvings against an insemination with the same rules as for transfers (FR4.4, FR4.8, FR4.9, FR4.20). | | ID C5 |
| FR4.33 | M | Insemination protocols shall use the same protocol templates and schedules as synchronization (FR4.10, FR4.11), and their steps shall appear on the veterinarian's worklist. | | ID C5; DS |
| FR4.34 | M | The worklist shall show inseminations awaiting a check, and those overdue (FR4.21). | | ID §11 |
| FR4.35 | M | **Safety.** A cow inseminated within a configurable period (default 60 days) without a later Open result, or recorded pregnant, shall not receive an embryo or be enrolled for transfer (FR4.15). A recipient awaiting a check after a transfer shall not be inseminated. | The refusal names the blocking record. | ID C5 |
| FR4.36 | M | Historical insemination rows shall be imported with their decision type kept. Rows that repeat an insemination in a client's view shall be linked to it, not counted again. Missing results may be added by hand later, recording who added them, when, and the source. | No row is counted as an insemination unless one is recorded. | DS; AS-9 |

### 3.5 Module 5 — Pregnancy prediction AI

Estimates the probability that a planned transfer results in pregnancy, as **experimental** decision support,
and checks those estimates against real outcomes over time. **Actors:** veterinarian, embryologist,
administrator; researcher for model review. **Use cases:** UC-15, UC-22. Default priority M.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR5.1 | M | The system shall accept the supported pre-transfer features: CL size and side, heat observed and heat day, BCS (or "not recorded"), embryo stage and grade, fresh or frozen, semen type, protocol, donor breed, technician, days from OPU to transfer, and donor and sire birth-weight EPD, and optional biomarkers such as P4 when recorded. The screen shall note that embryo grade carries almost no information in the current data. | BR5.1: inputs are validated before inference. A missing required value or an impossible value (for example CL = −5 mm) is rejected with a field-level error, and no prediction is made. | SDS FR5.1, SD-1, UT-2; SRS FR-9.1; AM D-10 |
| FR5.2 | M | The system shall transform valid inputs into the representation the model expects. | BR5.2: a missing value is never silently replaced by an observed-looking value. | SDS FR5.2 |
| FR5.3 | M | The system shall generate a pregnancy probability with the configured trained model. | BR5.3: inference runs only when a valid model is available (FR5.26). | SDS FR5.3, REL-3 |
| FR5.4 | M | The system shall present the probability as a percentage, a likelihood band (Low / Medium / High, with configurable thresholds), a plain-language summary and the main contributing factors. | BR5.4: results are labelled as experimental decision support, never a guaranteed outcome. | SDS FR5.4; SRS M1 FE-2, FE-3; USE-4 |
| FR5.5 | M | The system shall save each prediction with its model version, input snapshot, time and user. **A prediction requested for a planned or recorded transfer shall carry that transfer's link automatically.** An exploratory prediction may stay unlinked. | BR5.5: a saved prediction can be reproduced and traced. | SDS FR5.5, SD-1, IT-4; AU; ID C10 |
| FR5.6 | M | The transfer form shall offer the estimate with its inputs pre-filled from the transfer, embryo and recipient. | | SDS SD-1, IT-4 #1; ID C10 |
| FR5.7 | M | The system shall warn, with the result, when any input lies outside the training data's range or is a category the model has not seen. | The warning names the inputs concerned. | SDS SD-1, AD-1 |
| FR5.8 | M | The system shall show an uncertainty interval only when it is computed for that case by a statistically valid method. Otherwise it shall say uncertainty cannot be quantified. An interval wider than 30 percentage points shall carry a high-uncertainty warning. | An interval made by adding fixed noise to the probability is not an uncertainty interval and is never shown. | SRS FR-9.5; HS; AIG-3; AU F-04 |
| FR5.9 | M | The system shall state which explanation method produced the contributing factors, and whether they are exact or approximate. Explanations shall name only features present in this case, with this case's values. | A Fresh embryo's explanation never mentions a "Frozen" factor. | SDS SD-1; HS; AU F-04 |
| FR5.10 | S | The system should list the 10 most recent predictions (date, probability, uncertainty where available, linked ET number), highlight the latest, and open each in detail. | | SRS FR-9.3, FR-9.6 |
| FR5.11 | S | A prediction result should stay on screen until the user clears it or starts another. | | SDS STD-2 |
| FR5.12 | M | The system shall show the measured performance of the model version in use (ROC-AUC, PR-AUC, Brier score and calibration), taken from its recorded evaluation. | No figure is hard-coded. A model no better than chance is shown as such. | SRS M1 FE-4; RQ AT-7; HS |
| FR5.13 | M | The system shall record the actual outcome against each linked prediction once a check resolves it. | | SRS M7 FE-3 |
| FR5.14 | S | **Monitoring.** The system shall track performance on predictions that count (FR5.21) and have a resolved outcome: Brier score, ROC-AUC, PR-AUC and calibration over a rolling window (default 30 days) compared with a baseline window (default 180 days), always showing the number of outcomes. Below a configurable minimum (default 20 outcomes) it shall say there are not yet enough outcomes. | | SRS M7 FE-4; AP; MS |
| FR5.15 | S | **Retrain requests.** The system shall create a retrain request, with its evidence, when performance drifts (Brier score up, or ROC-AUC down, by more than a configurable amount, default 0.05, against the baseline) or the input distribution shifts (a two-sample test such as Kolmogorov–Smirnov on numeric inputs), and at least 20 new outcomes have arrived since the last request. | BR5.15: the system never retrains on its own. An administrator acknowledges each request, and a retrained model is served only after its evaluation is reviewed and the owner approves (FR5.23). | SRS M7 FE-5; AP; MS; ID §12 |
| FR5.16 | M | Only transfers with a resolved outcome shall be used for training: a PC1 result of Pregnant (label 1) or Open (label 0), or a final result confirmed after a Recheck. | Recheck, awaiting, lost-to-follow-up, voided and synthetic records are excluded, and insemination records are never used. | SDS STD-6, 3.4.6; RQ 3.2; AM B3-06 |
| FR5.17 | M | Every training run shall produce a model report: data split, features, metrics on the holdout set, calibration, base pregnancy rate of the training and holdout sets, and the version identifier. | | RQ AT-10, 5.5; AM B7-05 |
| FR5.18 | C | The system may show the most similar historical cases next to a prediction. | | CUR |
| FR5.19 | — | *Removed in v2.0 (biomarker re-scoring); on the roadmap until P4 is recorded. See Appendix D.* | | AM C-02 |
| FR5.20 | M | **Retrospective predictions.** A prediction made after its transfer's outcome was recorded shall be marked retrospective and left out of monitoring. | | AM B7-01 |
| FR5.21 | M | **The prediction that counts.** For each transfer, the one prediction marked "used" before the transfer shall count in monitoring. Others are exploratory. | At most one prediction per transfer is marked used, and only before the transfer date. | AM B7-02 |
| FR5.22 | M | The result shall list which inputs were missing. The system shall refuse to predict when more than a configurable number of key inputs are missing (default: 2 of CL size, embryo stage, fresh or frozen, protocol and heat day). | A near-empty form never returns a confident-looking number. | AM B7-03 |
| FR5.23 | S | **Model lifecycle.** Model versions shall be kept in a registry with a status (candidate, approved, serving, retired). A version is promoted only after review, the previous version can be restored, and a swap does not disturb requests already running. | | AM B7-04; MS |
| FR5.24 | S | The result should show the pregnancy rate the model was trained on next to the current programme rate. When the two differ clearly, the model should be recalibrated before more predictions are trusted. | | AM B7-05 |
| FR5.25 | M | The same inputs and model version shall always give the same output. | | AM B7-06 |
| FR5.26 | M | When no trained model is installed, the prediction screen shall say that prediction is unavailable because no trained model is installed, rather than show a server error. Administrators shall see which model version is serving, or that none is. | | AU F-08; AM B9-02 |

Model development and evaluation rules (leakage, validation design, required metrics) are in §5.5.

### 3.6 Module 6 — Embryo grading AI

Suggests an embryo quality grade from a microscopy image, as a second opinion for the embryologist.
**Actors:** embryologist, administrator; veterinarian and researcher read results. **Use case:** UC-10. Default
priority M.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR6.1 | M | The system shall let authorized users submit an embryo microscopy image (JPEG or PNG, at most 10 MB) by drag-and-drop or file selection, and show a preview. | BR6.1: other types or sizes are refused before processing. | SDS FR6.1; SRS FR-6.1 |
| FR6.2 | M | The system shall validate and preprocess the image for the model. | BR6.2: unreadable or invalid images are rejected with a reason. | SDS FR6.2 |
| FR6.3 | M | The system shall answer, with the configured trained model, the question that model was tested for, with the probability of each answer: poor (grade 3) or usable (grades 1 and 2), or one of the grades 1 to 3 where the installed model was tested on three grades. | BR6.3: results are restricted to the grades the model supports (FR6.16). | SDS FR6.3; SRS M3 FE-4; DEC-156 |
| FR6.4 | M | The system shall present the result for specialist review: grade, class probabilities and confidence. When the highest probability is below a configurable threshold (default 0.45), it shall show a low-confidence warning. | BR6.4: AI grades are labelled as decision support. | SDS FR6.4, AD-2 |
| FR6.5 | M | The system shall save a grading result to the selected embryo's record. | BR6.5: the result references a valid embryo. | SDS FR6.5 |
| FR6.6 | S | The system should accept optional metadata with the image: embryo day (6–8), stage, manual grade, donor breed and culture medium. | | SRS FR-6.2 |
| FR6.7 | S | The system should offer a heatmap of the regions behind the grade, switchable on and off. | It comes from the same model that produced the grade. | SRS FR-6.4; SDS SD-2 |
| FR6.8 | M | The AI grade shall be stored separately from the embryologist's grade, every run kept as history, and the two grades viewable side by side. | An AI result never overwrites the human grade. | SDS 3.4.4 |
| FR6.9 | M | Every grading result shall store its model version, an image reference, the user and the time. | | SDS 3.4.6 |
| FR6.10 | M | Before grading, the screen shall state what the model was trained on (a published set of expert-graded *Bos indicus* blastocyst images, Rocha et al., 2017) and that it supports, not replaces, the embryologist's judgement. | The statement is accurate for the model in use. | SDS AD-2; ID §11 |
| FR6.11 | S | The screen should show "No result yet" before grading, confirm a successful upload, and show progress while grading runs. | | SRS FR-6.5, FR-6.6; SDS PER-6 |
| FR6.12 | — | *Removed in v2.0 (viability estimate); on the roadmap until images are linked to outcomes. See Appendix D.* | | AM C-01 |
| FR6.13 | — | *Removed in v2.0 (similar-embryo search). See Appendix D.* | | AM C-07 |
| FR6.14 | M | When an image shows no embryo, or more than one, the system shall refuse to grade it, saying why. | | AM B7-07 |
| FR6.15 | S | A blurred, too-dark or wrongly magnified image shall be refused, or given a low-confidence result, with the reason. | | AM B7-08 |
| FR6.16 | M | For an embryo outside what the model was trained on (a stage other than blastocyst, or a degenerated embryo, which is discarded), the system shall say "outside what the model can assess" instead of a grade 1–3. | A dead embryo never comes back as "Grade 3". | AM B7-09 |
| FR6.17 | S | The system shall warn when the same image file is uploaded for a different embryo. | | AM B7-10 |
| FR6.18 | S | When the AI grade and the embryologist's differ by 2 grades, the embryo shall be flagged for review. The agreement rate shall be tracked over time. | | AM B7-11 |
| FR6.19 | M | When no trained grading model is installed, the grading screen shall say so instead of showing an error. | | AU; AM B9-02 |
| FR6.20 | S | **Embryo description.** Once the models are trained, a staff member shall be able to ask for a description of one embryo, chosen by its ID. It shall use only that embryo's saved records and the results of installed models, label any AI part as decision support, and state anything not recorded. It answers no follow-up questions. | An embryo with no image is described as having no AI grade; no value is invented. It is looked up by ID, never by a free-form query (FR11.13), and viewers are not offered it. It is separate from the literature assistant, which still declines case questions (FR9.13). | OD (DEC-77) |

### 3.7 Module 7 — Dashboard, analytics and public results

Shows staff how the programme is performing and lets them ask why without reading noise as a finding, and shows
outsiders the programme's real results as totals only. **Actors:** staff (content by role); administrator and
researcher for analytics; viewer and public visitor for the outsider pages. **Use cases:** UC-16, UC-25. Default
priority M.

#### 3.7.1 Staff dashboards and analytics

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR7.1 | M | The dashboard shall show reproductive KPIs: total transfers, transfers with a result, PC1 pregnancy rate, retained rate, fresh vs frozen rates, unique donors and embryos, embryo utilization, active recipients and technicians, transfers awaiting a check, and the date span of the data. | BR7.1: each KPI has a documented formula (§1.3, DS). Embryo utilization = embryos transferred ÷ embryos available. | SDS FR7.1; SRS FR-2.1 to FR-2.6, FR-10.1 to FR-10.7; DS |
| FR7.2 | M | The system shall show pregnancy trends at a selectable granularity (day, week or month). | BR7.2: recorded outcomes and predictions are never mixed in one figure without labelling. The daily view is limited to date ranges of at most 1 year. | SDS FR7.2; AM D-02; HS |
| FR7.3 | M | The system shall show a reproductive funnel (oocytes recovered → embryos → transfers → pregnancies) with the conversion at each stage, and summaries of laboratory activity. | BR7.3: a stage with no recorded data (for example calvings) is shown as "not recorded", and is not used in claims such as "the steepest drop". | SDS FR7.3; SRS M6 FE-2; HS |
| FR7.4 | M | The system shall let staff filter analytics by date range, farm, client, breed, donor, sire, technician, protocol and fresh or frozen. Filters apply to every panel; clicking a chart element sets the matching filter; active filters are shown and removable. | BR7.4: filters never bypass role restrictions. | SDS FR7.4; SRS FR-10.6; HS |
| FR7.5 | M | The system shall compare pregnancy rates by protocol, donor, sire, breed, technician, semen type and fresh or frozen, with each group's count, pregnancies and 95% interval. | BR7.5: comparisons use the definitions in §1.3. Comparisons are for administrators and researchers only (§2.3.1). | SDS FR7.5; SRS FR-11.1–FR-11.6; OD |
| FR7.6 | M | A group shall be marked above or below the programme only when its whole 95% Wilson interval lies above or below the programme rate. Otherwise it is shown as "no clear difference", however far its point estimate is. | Colour is never assigned by rank or position in a list. | SRS FR-11.3 (amended); HS |
| FR7.7 | M | Groups with fewer than 20 transfers with a result shall be visibly marked as low-evidence. | | HS |
| FR7.8 | S | Each chart should state a finding computed from the data it shows, and say so when a difference is not clear. Comparisons across many groups should state how many apparent differences chance alone would produce (about 5% of the groups tested). | | HS |
| FR7.9 | M | Missing data shall never be shown as zero or treated as a finding. | | HS |
| FR7.10 | M | Every chart shall have a legend and show exact values on hover or tap. | | HS; SRS UI-5 |
| FR7.11 | M | Dashboards shall depend on the role: an overview for administrators, a laboratory view for embryologists, a recipient and transfer view for veterinarians, and an analysis view for researchers. | Viewers have no staff dashboard; they see the viewer results page (FR7.31). No two roles share one: the administrator's is the day's work and counts, the researcher's the charts, with no record, staff or farm name (DEC-146). | SDS M8 screen, FT-6 #4; ID |
| FR7.12 | M | All figures shall be computed from stored records, not entered by hand, and shall update when records are added or outcomes recorded. | Adding a transfer updates the counts; recording an outcome updates the rates. | SDS FT-6 #2, #3 |
| FR7.13 | S | The system should show pregnancy rate by CL-size band. A P4 band view shall appear only once P4 is recorded. | No empty P4 chart is shown. | SRS M6 FE-1; AM C-03 |
| FR7.14 | S | **Protocol comparisons** shall follow a ladder, each step labelled: (1) raw rates with intervals; (2) a confounding check, measuring the association between protocol and period (Cramér's V) and flagging a strong one; (3) inverse-probability-weighted rates; (4) doubly robust (AIPW) estimates; (5) the factors behind the outcome model. When adjustment changes the conclusion, the screen says so. | When data are too thin for a step, the step says it cannot be estimated, rather than showing a number. | RQ 4.4; SRS M5 FE-2; MS |
| FR7.15 | S | The system should analyse the interaction between technician and protocol. | Subject to FR7.27. | SRS M5 FE-3 |
| FR7.16 | S | The system should show donor × sire combination performance. | | SRS 1.8; CUR |
| FR7.17 | S | The system should show success trends by batch and by operator. | Subject to FR7.27. | SRS M6 FE-3 |
| FR7.18 | S | Protocol and donor tables should be sortable. | | SRS FR-11.4, FR-11.6 |
| FR7.19 | C | The system may detect significant shifts in pregnancy rate over time, and split each into a change in case mix and a change in group rates. | Significance accounts for searching many possible change points. | CUR |
| FR7.20 | M | All analytics shall be computed only from the programme's real records, excluding synthetic and voided records. | | SEC-7; FR2.24; FR2.47 |
| FR7.21 | M | A rate with nothing to count shall show "—" and "no data", never 0% or an error. | | AM B6-01; DS |
| FR7.22 | M | Transfers awaiting a check shall be left out of rates and shown as "awaiting". The latest periods on trend charts shall be marked incomplete while their outcomes are still arriving. | The most recent months never look like failures. | AM B6-02 |
| FR7.23 | M | Every rate shall name its outcome: PC1 rate, retained rate or calving rate. Recheck and lost-to-follow-up are left out of denominators and counted separately. | | AM B6-03, B3-06 |
| FR7.24 | S | A figure shown on the dashboard, in a report and in an export shall come from the same calculation and match. | | AM B6-04 |
| FR7.25 | S | **Data-completeness view:** for each important field (for example CL size, BCS, heat observed, P4, freezing date), the percentage missing over time, by technician and by farm. | | AM B6-05, A-06; ID C7 |
| FR7.26 | M | If synthetic data is present in any view, the screen shall say so prominently. | | AM B6-06 |
| FR7.27 | S | **Fair use of staff data.** Technician comparisons shall be adjusted for case mix (protocol, fresh or frozen, recipient factors), show sample sizes, hide technicians below a configurable minimum (default 20 transfers with a result), and use the wording "worth reviewing", never blame. | Visible to administrators and researchers, with names on screen and codes in files (DEC-193; codes from DEC-146 until then); filtering by a technician is the administrators'; never to outsiders. | AM B6-07, A-07; ID §9 principle 8 |
| FR7.28 | M | The default dashboard period shall end at the latest record dated on or before today, so a programme with no recent transfer still sees its last records (DEC-87). A record dated in the future never moves the default window. | | AU F-03 |
| FR7.29 | M | Insemination figures shall be shown separately and never enter an embryo-transfer count or rate. The insemination pregnancy rate is pregnant ÷ inseminations with a result, shown with the number still without a result. Below 20 results the screen shall say there are too few to state a rate. | | DS; ID C5 |

#### 3.7.2 Results for outsiders

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR7.30 | M | **Public results page.** Without signing in, anyone shall be able to see: transfers performed (total and per month), the PC1 pregnancy rate with the counts behind it and the number still awaiting a check, a monthly trend, fresh vs frozen rates, and the number of farms served, with an "as of" date. | The page is updated at least daily. | ID §6, C9; OD |
| FR7.31 | M | **Viewer results page.** Where sign-up is open (FR1.12), an approved viewer shall see everything on the public page, plus the retained rate and recorded pregnancy losses, trends over a chosen period (whole months), and the same figures by recipient breed, with the "Request a consultation" action (FR1.25). | | ID §6; OD |
| FR7.32 | M | **Outsider data rules.** Outsider pages shall receive only totals computed on the server. No response to an outsider shall contain an individual record or an identity of a client, farm, animal, donor, sire or staff member. Groups with fewer than 20 transfers with a result shall be hidden, with any figure from which a hidden group could be worked out by subtraction. Filters for outsiders are limited to period and, for viewers, breed and fresh or frozen. | BR7.32: no lab data, protocol comparison, per-client or per-technician figure, AI output, data issue or export is ever shown to an outsider. | ID §6; AM B8-08 |
| FR7.33 | M | Outsider pages shall use the same definitions and verdict rules as staff pages, define every figure in plain language, show the counts behind every rate, and show no promotional or invented figure. | The landing page shows no example grades, confidences or scores that the system did not compute. | ID §9 principle 2; HS; AU |
| FR7.34 | S | **Public page visits.** The administrator shall see how the public pages are used, as counts by page and period. A visitor shall be named only if they choose to give their name, for example when requesting access. | BR7.34: nothing that identifies a visitor (name, account, tracking identifier) is stored unless the visitor agrees. | OD (DEC-82) |

### 3.8 Module 8 — Quality control and monitoring

Detects unusual laboratory and operator performance early, without blaming people for what timing or case mix
explains, and tracks each finding to its resolution. **Actors:** administrator (run, triage); embryologist
(view); researcher read only. **Use case:** UC-17. Default priority S.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR8.1 | S | The system shall analyse laboratory and reproductive performance by operator, media lot or batch, protocol and period: OPU recovery, maturation, cleavage and blastocyst rates, and pregnancy rate. | BR8.1: QC reads validated records from the database. Dates are read under FR2.34 and never guessed day-first. | SDS FR8.1, SD-3; AM B4-01 |
| FR8.2 | S | The system shall detect anomalies with three independent methods: multivariate anomaly detection (for example Isolation Forest), control charts (EWMA for gradual drift and CUSUM for small sustained shifts), and a robust z-score rule. | BR8.2: thresholds and model settings are configurable and recorded with each run. | SDS FR8.2, AD-5; SRS FR-7.1, FR-7.2; MS |
| FR8.3 | S | Each alert shall have a severity: **Critical** when at least 2 of the 3 methods agree, **Warning** when one signals. Each alert names its entity, metric, value, expected range and period. | BR8.3: alerts do not claim clinical causation. There is no "Info" level. | SDS FR8.3, AD-5; MS; AM D-08 |
| FR8.4 | S | The QC dashboard shall show total records, anomaly rate, control charts with their limits and out-of-control points marked, a sortable alerts table, and an operator comparison under FR7.27. | BR8.4: visible to administrators and embryologists only (DEC-146). | SDS FR8.4; SRS FR-7.1–FR-7.4 |
| FR8.5 | S | The system shall support review of QC findings. | BR8.5: review actions are audited. | SDS FR8.5 |
| FR8.6 | S | Alerts shall follow the lifecycle in §3.12.10: Open → Acknowledged (optionally assigned to a person) → Resolved, with times and the resolution recorded. A new run replaces only alerts still Open. | | SDS STD-5; AU roadmap 5.5 |
| FR8.7 | S | Only administrators shall run the analysis, after confirming. Each run is identified, and its alerts carry the run identifier. | | SDS SD-3, 3.5.3 |
| FR8.8 | S | A run shall stop, saying why, when there is too little data (default fewer than 12 operator months: one operator's month with at least one transfer counts, DEC-177; the minimum cases of FR8.13 still decide which months are judged). | | SDS AD-5 |
| FR8.9 | S | Detection shall be verified with synthetic anomalies. | An injected anomalous batch is flagged within one run (AT-5). | RQ AT-5 |
| FR8.10 | S | Open QC alerts should appear on the administrator's and embryologist's dashboards, linked to their detail. | | SRS FR-7.3 |
| FR8.11 | C | The system may raise drift in prediction-model performance (FR5.14) as a QC finding. | | SRS M4 FE-3 |
| FR8.12 | C | The system may produce an exportable QC audit report for laboratory managers. | | SRS M4 FE-4 |
| FR8.13 | M | Operators, batches or media lots with fewer than a configurable number of cases (default 10) shall be left out of anomaly flags and listed as "too few cases". | | AM B7-12 |
| FR8.14 | S | The same issue for the same entity and period shall not be raised again on every run. | | AM B7-13 |
| FR8.15 | C | The baseline period should be configurable, and known seasonal patterns should not keep triggering alarms. | | AM B7-14 |
| FR8.16 | S | A renamed operator, or merged media lots, shall keep their history together. | | AM B7-15 |
| FR8.17 | S | **Confound check.** Before an operator-level alert is raised, the system shall measure the association between the operator and the period worked (Cramér's V). When it is strong, the alert shall say the difference may reflect timing or case mix rather than the operator. | | MS; ID §9 principle 8 |

### 3.9 Module 9 — Literature assistant

Puts published evidence within reach of staff, with sources shown and without invention. **Actors:**
veterinarian, embryologist, researcher, administrator. **Use case:** UC-18. Default priority S.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR9.1 | S | The system shall accept staff questions on supported reproductive topics. | BR9.1: queries are processed within the permitted scope. Viewers are not offered the assistant (Appendix G, OI-1). | SDS FR9.1; ID §14 |
| FR9.2 | S | The system shall retrieve relevant passages from the approved literature collection. | | SDS FR9.2 |
| FR9.3 | S | Where generation is available, the system shall compose an answer from the retrieved passages. | BR9.3: an unsupported statement is never presented as a verified finding. | SDS FR9.3 |
| FR9.4 | S | The system shall show the source of every passage it uses: title, authors, year, DOI or link, and licence. | BR9.4: every citation corresponds to a passage actually retrieved, and citation numbers are checked against them. | SDS FR9.4; R60 |
| FR9.5 | S | The system shall say when the collection does not contain enough evidence to answer. | BR9.5: citations are never fabricated. | SDS FR9.5 |
| FR9.6 | S | Retrieved evidence shall be shown separately from generated interpretation. | | SDS UI-9; R60 |
| FR9.7 | S | Only documents with an explicit licence that permits this use (for example CC BY or CC0) shall enter the collection. A manifest records each document's authors, title, year, source, DOI or PMCID, licence, checksum and content scope. | | R60; CO-10 |
| FR9.8 | S | When generation is disabled, unavailable or returns an invalid answer, the system shall return the retrieved passages with a notice. | | R60; REL-3 |
| FR9.9 | M | No case, animal, client or organization data shall be sent to the language model. | | R60; CO-11 |
| FR9.10 | S | Administrators shall be able to add documents and load the starter collection; loading is repeatable without duplicates. Every deployment that offers the assistant shall have the collection loaded. | With an empty collection, the assistant says it has no documents rather than answering. | R60; AU F-10 |
| FR9.11 | S | The language model shall run locally by default. An external model service may be used only if an administrator configures it, over an authenticated, protected channel. | | SDS CI-6; R60 |
| FR9.12 | M | Text inside a document shall be treated as evidence, never as instructions. No document can change the assistant's rules. | | AM B7-16 |
| FR9.13 | M | Questions about a specific animal or case ("will cow 57 get pregnant?") shall be declined, pointing to the prediction screen. The assistant never looks up case data. | | AM B7-17 |
| FR9.14 | M | Treatment and dosage questions shall be answered only with cited evidence, plus a notice that it is not a prescription and a veterinarian should be consulted. | | AM B7-18 |
| FR9.15 | S | When sources disagree, the answer shall show both sides. | | AM B7-19 |
| FR9.16 | C | Retracted papers should be marked and excluded, and each source's publication year shown. | | AM B7-20 |
| FR9.17 | M | Generation that runs past a configurable time limit (default 120 seconds) shall stop and fall back to showing the passages. | | AM B7-21 |

### 3.10 Module 10 — Reports, audit and export

Supports documentation, accountability and information sharing, including each client's report. **Actors:**
staff; client reports and audit review are administrator only. **Use cases:** UC-19, UC-20, UC-28. Default
priority S; audit and client reports are M.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR10.1 | S | The system shall generate reports on cases, laboratory work, the embryo bank, transfer outcomes, inseminations, predictions, grading and analytics. | BR10.1: reports use only information the requester may see. | SDS FR10.1; SRS FR-4.1 |
| FR10.2 | M | Staff shall be able to export selected records and reports as CSV. PDF export should be available, and Excel and JSON may be. | BR10.2: exports enforce the requester's permissions. Viewers and public visitors can export nothing. | SDS FR10.2; SRS FR-4.3; OD |
| FR10.3 | M | The system shall record significant activity in an audit trail: creation, update, void and status change of important records; sign-ins (successful and failed); sign-up requests, approvals and rejections; invitations and role changes; token refresh; consultation requests; imports and exports; review-flag resolutions; embryo moves and thaws; order changes and client reports sent; QC runs; and retrain requests. Each entry records the actor, role, time, entity, values before and after, and request context. | BR10.3: entries identify the action and its context. | SDS FR10.3, 3.4.6; AU S-14 |
| FR10.4 | M | Administrators shall be able to review audit history, filtered by event type, actor, entity and date. | BR10.4: no one else can read audit information. | SDS FR10.4 |
| FR10.5 | S | Reports shall support filtering by date range and the relevant entities. | BR10.5: filters never expose unauthorized records. | SDS FR10.5 |
| FR10.6 | M | Audit entries shall be append-only: no one can edit or delete them through the application. | | SDS 3.4.6 |
| FR10.7 | S | Exports should include the generation time, the filters used and source metadata, with no loss of data. | | SRS FR-4.4, FR-3.6 |
| FR10.8 | S | The system should provide predefined report templates. | | SRS FR-4.2 |
| FR10.9 | S | The system should keep a history of generated reports (type, parameters, requester, time). | | SDS 3.4.3 |
| FR10.10 | — | *Moved to §2.8 in v2.0 (help text for formats).* | | AM C-09 |
| FR10.11 | M | In CSV and Excel exports, cells beginning with `=`, `+`, `-` or `@` shall be escaped so a spreadsheet cannot run them as formulas. | | AM B8-07 |
| FR10.12 | C | Audit entries may be made tamper-evident (hash-chained, or copied to write-once storage). | | AM B8-09 |
| FR10.13 | S | **Anonymized research export.** An administrator shall be able to export data for an outside research partner with client, farm and staff names and animal tags replaced by stable codes, and the client's consent recorded before their data is included. | | AM A-08; ID §9 principle 7 |
| FR10.14 | M | **Client report.** An administrator shall be able to produce a report for a client or an order, as PDF and CSV, from the records: each transfer and insemination (date, farm, recipient tag, donor, sire, embryo type, PC1, PC2, loss or calving), the order's progress (FR2.56), and the client's embryos in storage, with an "as of" date and the definitions used. | The report shows only that client's records. | AM A-02; ID C6 |
| FR10.15 | M | The system shall keep every client's full history: orders, linked records, and every report produced or sent (when, by whom, which version). | A report can be produced again exactly as it was sent. | AM A-02 (decision) |
| FR10.16 | S | A correction to a record after its client report was sent shall be listed against that report, so the client can be told. | The number of reports corrected after sending is a success measure (ID §7). | ID §7 |

### 3.11 Module 11 — Embryo–recipient matching

For a given embryo, ranks the recipients most likely to become pregnant, for a veterinarian to accept or reject.
It recommends; it never decides. **Actors:** veterinarian, embryologist, administrator. **Use case:** UC-12.
Default priority S, and offered only when FR11.12 is met.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR11.1 | — | *Removed in v2.0 (general decision-assistance requests); roadmap. See Appendix D.* | | AM C-04 |
| FR11.2 | — | *Removed in v2.0 (agent retrieval of case information); roadmap.* | | AM C-04 |
| FR11.3 | — | *Removed in v2.0 (agent calling analytical tools); roadmap.* | | AM C-04 |
| FR11.4 | S | The system shall present each recommendation with its supporting information: the suggested match, the reasons, the evidence and the uncertainty. | BR11.4: evidence, predictions and uncertainty are shown as distinct things. Every claim comes from the system's data, never hard-coded text. | SDS FR11.4; AP |
| FR11.5 | S | Nothing shall be recorded from a recommendation without the user's explicit approval. | BR11.5: matching never executes a clinical action. | SDS FR11.5 |
| FR11.6 | S | Recommendations and approvals shall be audited. | | SDS FR11.6 |
| FR11.7 | S | Each recommendation shall state missing information and limitations. | | SDS M11 FE-5 |
| FR11.8 | S | For a selected embryo and a pool of candidate recipients (filtered by farm, breed and BCS), the system shall rank the recipients by predicted pregnancy probability and return the top *k* (default 5), with their contributing factors and uncertainty. Opened from a client order, the embryos offered are the order's, the breed is the order's, and the pool may be narrowed to the recipients evaluated for it (DEC-184); the eligibility rules and the ranking are unchanged. | The pool contains only eligible recipients (FR4.15); at least one candidate must be selected. | SDS SD-5, AD-4 |
| FR11.9 | S | Each pair shall be checked for out-of-distribution inputs; a warning shows when the top-ranked pair is out of distribution. | | SDS AD-4 |
| FR11.10 | S | Confirming a match shall not create a transfer; the transfer is recorded through FR4.3. | | SDS SD-5 |
| FR11.11 | S | The system shall store the recommendations and the user's final choice, including a choice that differs from the recommendation. | Overrides are kept as learning data. | SDS SD-5; AP |
| FR11.12 | S | Matching shall be offered only when the serving pregnancy model's holdout performance clearly beats chance (AIG-8). Otherwise the screen shall say matching is unavailable and why. A demonstration server may estimate and rank with a model trained on generated and real records, when the server names it and every estimate and ranking says it is experimental, with its scores in the (i) beside it (DEC-197). | | ID §13; AIG-8 |
| FR11.13 | M | Matching shall use only approved backend services. No function in Ovulite shall run free-form database queries on a user's behalf. | | AM C-04; SDS SI-7 |

### 3.12 State models

Each table lists the states of one record type, the transitions allowed, and the transitions that are refused.
Any transition not listed as allowed is refused, and every transition is audited (FR10.3).

#### 3.12.1 User account

| State | Allowed transitions | Refused |
|---|---|---|
| Pending (sign-up request) | → Active viewer (approve); → Rejected (reject) | → any staff role; sign-in |
| Invited (staff) | → Active (invitation accepted before it expires); → Expired | reuse of the invitation |
| Active | → Deactivated; role change by an administrator | self-deactivation; deactivating the last active administrator |
| Rejected | → Pending (new request) | sign-in |
| Deactivated | → Active (administrator) | sign-in |

#### 3.12.2 Consultation request

Open → Handled. A handled request cannot be reopened; the viewer sends a new one.

#### 3.12.3 Embryo

| State | Allowed transitions | Refused |
|---|---|---|
| Available (fresh) | → Reserved; → Frozen; → Discarded | → Transferred without a reservation |
| Reserved | → Transferred (transfer saved); → Available or Frozen (cancelled, never thawed); → Discarded (cancelled after thawing, or fresh and no longer usable) | a second reservation |
| Frozen | → Thawed (thaw recorded); → Reserved (for a planned transfer); → Released (optional, FR3.15); storage moves stay Frozen | → Transferred directly |
| Thawed | → Transferred; → Discarded (failed thaw, or not used) | → Frozen again |
| Transferred, Discarded, Released | none (final) | any |

#### 3.12.4 Recipient breeding status

| State | Allowed transitions | Refused |
|---|---|---|
| Available | → Enrolled in a protocol; → Inseminated | transfer without eligibility (FR4.15) |
| Enrolled | → Transferred; → Inseminated; → Available (not transferred, with reason) | a second active enrolment |
| Transferred or Inseminated, awaiting a check | → Pregnant; → Available (Open); → Lost to follow-up | a new transfer, enrolment or insemination |
| Pregnant | → Calved; → Available (loss recorded) | a new transfer, enrolment or insemination |
| Sold, Died, Culled (animal status) | none for scheduling | any scheduling |

#### 3.12.5 Synchronization enrolment / treatment cycle

Active → Transferred, Inseminated, Not transferred (with reason) or Cancelled (FR4.29). A finished cycle cannot be reopened.

#### 3.12.6 Transfer / case

| State | Allowed transitions | Refused |
|---|---|---|
| Planned (embryo reserved) | → Done (transfer saved); → Cancelled (with reason and embryo fate) | |
| Done, awaiting check | → Result recorded; → Lost to follow-up | |
| Result recorded | → Corrected (FR2.46); → Voided (FR2.47) | silent overwrite |
| Voided | none | counting in any statistic |

#### 3.12.7 Pregnancy outcome (per transfer or insemination)

| From | Allowed next results |
|---|---|
| Awaiting check | Pregnant, Open, Recheck, Lost to follow-up |
| Recheck | Pregnant, Open, Lost to follow-up |
| Pregnant | Pregnant (later check), Open (a loss between checks, FR4.24), loss recorded, calving recorded |
| Open, Lost to follow-up | none, except by correction (FR2.46) |

The PC1 result is never overwritten by a later check.

#### 3.12.8 Insemination cycle

Protocol started → Inseminated, Not inseminated, Protocol stopped, or Natural breeding observed. An Inseminated
cycle then follows §3.12.7.

#### 3.12.9 Client order

New → In progress (first pairing or embryo linked) → Completed (pregnancies delivered reach the number ordered and
none of its embryos is left in the laboratory, fresh or thawed: each transferred, frozen or discarded first; DEC-192),
Closed (fewer delivered than ordered, the client accepting them, with reason; DEC-182) or Cancelled (with reason).
Waiting reasons (for example "semen pending", "embryos in stock") are notes on an order In progress, not separate
states. A Completed or Closed order can return to In progress only through a correction (a delivered pregnancy is
later lost and the order's terms require a replacement). An order that is Cancelled or Closed decides each of its
embryos still in the programme: a frozen embryo never thawed is kept in the bank for the client or discarded, any
other is discarded, and a planned transfer of one is cancelled with it.

#### 3.12.10 QC alert

Open → Acknowledged (optionally assigned) → Resolved. A new run replaces only Open alerts.

#### 3.12.11 Import batch

Uploaded → Mapped → Validated (preview) → Committed, or Rejected, or Quarantined (declared synthetic). A mapping
correction returns a Validated batch to Mapped and keeps the earlier result as a revision. A Committed batch cannot
be committed again (FR2.35).

#### 3.12.12 Prediction

| State | Meaning |
|---|---|
| Exploratory | Not linked, or linked but not marked used |
| Used | The one prediction marked used for its transfer before the transfer (FR5.21) |
| Retrospective | Made after the outcome was recorded (FR5.20) |
| Resolved | A Used prediction whose outcome has been recorded (FR5.13) |

Only Used and Resolved predictions count in monitoring.

#### 3.12.13 Review flag

Open → Answered (the vet team's answer recorded) → Closed (an administrator records the action taken), or Open →
Closed as "not an issue" with a reason. A flag is never closed automatically.

#### 3.12.14 Retrain request and model version

Retrain request: Raised → Acknowledged → Trained → Evaluated → Approved or Rejected. Model version: Candidate →
Approved → Serving → Retired; a Retired version can be restored to Serving (FR5.23).

---

## 4. Non-functional requirements

### 4.1 Performance

| ID | P | Requirement | Source |
|---|---|---|---|
| PER-1 | M | At least 95% of animal-record retrieval requests shall complete within 3 s under the workload in PER-8. | SDS PER-1 |
| PER-2 | M | At least 95% of ordinary navigation and display operations, including applying a filter to a list or dashboard, shall complete within 4 s under the workload in PER-8. | SDS PER-2; SRS FR-3.2; AM C-10 |
| PER-3 | M | At least 95% of pregnancy predictions shall return within 10 s once the model is loaded, on the documented hardware. | SDS PER-3 |
| PER-4 | M | At least 95% of grading requests shall complete within 15 s for supported image sizes, on the documented hardware. The target is 5 s. | SDS PER-4; SRS PER-2 |
| PER-5 | S | Dashboard figures shall be aggregated on the server, or cached, so unchanged history is not reprocessed on every request and the browser never downloads every transfer to compute a figure. The orders' next steps (the bell and the worklist) are worked out once and kept until a record changes or the day turns (DEC-185). | SDS PER-5; AU F-09 |
| PER-6 | M | Operations that take 1 s or more (AI inference, literature retrieval, report generation, import) shall show progress. | SDS PER-6 |
| PER-7 | — | *Merged into PER-2 in v2.0.* | AM C-10 |
| PER-8 | S | **Reference workload** (the owner, 25 November 2026): one organization; up to 15 staff signed in at once and 100 visitors; the public page at up to 60 requests per minute; per year up to 2,000 transfers, 500 inseminations, 500 OPU sessions and 5,000 images. The PER requirements are measured at this load or more. | AM B9-04 (modified for one organization) |
| PER-9 | S | The public and viewer results pages shall load within 3 s, served from a precomputed summary refreshed at least daily (FR7.30). | ID C9 |

### 4.2 Reliability

| ID | P | Requirement | Source |
|---|---|---|---|
| REL-1 | M | A failed transaction shall leave the database consistent, with no partly committed multi-record operation. | SDS REL-1 |
| REL-2 | M | The system shall reject invalid references and inconsistent laboratory-stage relationships. | SDS REL-2 |
| REL-3 | M | When a model, the language model or another service is unavailable, the system shall return a controlled message and keep working for everything else. | SDS REL-3 |
| REL-4 | M | The system shall prevent duplicate operations wherever business rules require an event to be unique. | SDS REL-4 |
| REL-5 | M | The system shall give clear feedback when an operation cannot be completed (§6.5). | SDS REL-5 |
| REL-6 | S | A documented database backup and recovery procedure shall exist before production use, meeting REL-13. | SDS REL-6 |
| REL-7 | M | In controlled reliability testing, referential integrity shall hold after every tested transaction-failure scenario. | SDS REL-7 |
| REL-8 | M | **Concurrent edits:** if two users edit the same record, the second save shall be refused with "changed by X at T", so no update is lost. | AM B5-03 |
| REL-9 | M | **Double submission:** pressing Save twice, or retrying after a timeout, shall never create two records. | AM B5-04 |
| REL-10 | M | A stored record that fails a newer validation rule shall never stop a list or page from loading; it is shown as "needs review" (FR2.49). | AM B5-07; HS |
| REL-11 | M | **Fail loudly on misconfiguration:** the system shall refuse to start when the database is not configured or cannot be reached, or when the deployment mode is not set. It shall never fall back silently to an empty substitute database. | AM B9-01; SR P1; AU S-06; HS |
| REL-12 | S | The system shall report the status of the database, each AI model and the literature runtime, so administrators can see which functions are available. | AM B9-02 |
| REL-13 | S | Backups shall run daily; at most 24 hours of data may be lost; a restore shall complete within 4 hours; a restore test shall be run each term. (Proposed values.) | AM B9-03 |
| REL-14 | S | A backup shall be taken before a schema upgrade, and the application shall refuse to run against a schema version it does not expect. Migrations shall work on a fresh PostgreSQL database. | AM B9-07; HS |

### 4.3 Usability

| ID | P | Requirement | Source |
|---|---|---|---|
| USE-1 | M | Navigation and terminology shall be consistent across modules, and use the terms in §1.3. | SDS USE-1; SRS UI-1 |
| USE-2 | M | Required fields shall be identifiable, and validation errors shown next to the field or in a clear summary. The primary action stays disabled until required fields are valid. | SDS USE-2 |
| USE-3 | M | Every submission shall give visible success or failure feedback. | SDS USE-3 |
| USE-4 | M | AI results shall be labelled so that predictions cannot be mistaken for confirmed outcomes. | SDS USE-4 |
| USE-5 | M | Users shall reach their permitted modules from the main navigation, visible on every primary screen. | SDS USE-5; SRS UI-4 |
| USE-6 | M | Text shall be readable, status indicators distinguishable by a text label and not by colour alone, and form controls consistent. | SDS USE-6 |
| USE-7 | S | After a brief introduction, a representative user shall complete a predefined animal-record lookup within 3 minutes in usability evaluation. A form's list of more than 25 animals or frozen embryos has a finder that shortens it to what is typed (DEC-185). | SDS USE-7 |
| USE-8 | S | Key information (worklist items, latest predictions, grading results, alerts) should be reachable within 3 clicks of the dashboard. | SRS USE-2 |
| USE-9 | M | Insights shall be in plain language, without jargon and without overstating certainty. | SRS USE-4 |
| USE-10 | M | Notices about limitations shall appear before the relevant action, not after it. | SDS 3.5.3 |
| USE-11 | M | Destructive or record-changing actions (deactivating a user, voiding a record, discarding an embryo, running QC, approving a sign-up or a match) shall require explicit confirmation. | SDS 3.5.3 |
| USE-12 | M | **Unsaved work:** the system shall warn before leaving a form with unsaved changes, and keep a local draft of a form if the connection drops, offering to restore it. | AM B5-08; ID §12 |
| USE-13 | M | **No dead controls:** a control that does nothing shall not be shown. A feature not yet built is either hidden or clearly labelled as planned. | AU F-06; HS |
| USE-14 | M | Outsider pages shall explain every figure in plain language, with no staff jargon. | ID §6 |

### 4.4 Security

| ID | P | Requirement | Source |
|---|---|---|---|
| SEC-1 | M | All functions except the public results page, sign-in, sign-up and password reset shall require authentication. | SDS SEC-1 |
| SEC-2 | M | Authorization shall be checked on the server for every restricted operation. | SDS SEC-2 |
| SEC-3 | M | Passwords shall be stored only as salted hashes from a slow, adaptive algorithm (for example argon2), and no response shall contain a hash. | SDS SEC-3; SRS SEC-1 |
| SEC-4 | M | Expired, revoked, invalid or unauthorized credentials shall be rejected. | SDS SEC-4 |
| SEC-5 | M | All externally supplied data shall be validated before it changes stored records. | SDS SEC-5 |
| SEC-6 | M | Administrative operations and audit information shall be restricted to administrators. | SDS SEC-6 |
| SEC-7 | M | Users shall not reach unauthorized records by changing request parameters or record identifiers. | SDS SEC-7 |
| SEC-8 | M | Uploads and exports shall be controlled: type and size checks (images 10 MB, import files per Appendix F), metadata stripped from images, and storage outside any publicly served path. | SDS SEC-8; AU S-13 |
| SEC-9 | M | Outside a trusted development environment, all traffic shall use HTTPS (TLS 1.2 or later). | SDS SEC-9; SRS SEC-5 |
| SEC-10 | M | Decision-support operations shall run only through approved, authorized interfaces. | SDS SEC-10 |
| SEC-11 | M | Secrets (signing keys, database credentials) shall come from the environment or a secrets store, never from source code. A production deployment shall refuse to start with a default or placeholder secret. | CUR; SR P1, P7 |
| SEC-12 | M | Sign-in, sign-up, the public results page and computationally expensive endpoints shall be rate-limited. | CUR; SR P4 |
| SEC-13 | M | The system shall not transmit case data to third parties. | SRS SEC-4; CO-9, CO-11 |
| SEC-14 | M | **Updates are checked like creations:** an update shall apply the same rules as a new record. Unknown fields are rejected, not silently dropped, and a missing or empty value cannot slip past a rule. **Every written field keeps a limit:** a name, tag or reason is written (not empty or only spaces), a date and a number are within what is possible, a choice is one on its list, and a value its column cannot hold is refused with a message naming the field, never as a server error. | AM B5-06; HS |
| SEC-15 | M | Passwords, tokens and whole records shall never be written to logs. The browser console shall not log authentication events in production. | AM B8-10; SR P9 |
| SEC-16 | S | Credentials shall not be readable by page scripts: the refresh credential in an HttpOnly, Secure, SameSite cookie and the access credential in memory, with a Content-Security-Policy and cross-site request protection. | SR P5; AU S-10 |
| SEC-17 | M | **Outsider isolation:** the public and viewer endpoints shall be separate from staff endpoints and return only the totals in FR7.30–FR7.32. A viewer's request to any staff endpoint shall be refused. | ID §6 |
| SEC-18 | M | Error responses shall be generic, with a request identifier. They shall not contain SQL, stack traces, file paths or record values. | AU S-07 |
| SEC-19 | S | Development database services shall listen only on the local machine. | SR P6 |

### 4.5 Accessibility

| ID | P | Requirement | Source |
|---|---|---|---|
| ACC-1 | S | The interface shall meet WCAG 2.1 level AA. | SRS ACC-1 |
| ACC-2 | S | The interface shall support keyboard navigation and work with screen readers such as NVDA and JAWS. | SRS ACC-2 |
| ACC-3 | M | Text shall have a contrast ratio of at least 4.5:1 against its background, including on images and gradients. | SRS ACC-3; HS |

### 4.6 Portability and deployment

| ID | P | Requirement | Source |
|---|---|---|---|
| PORT-1 | M | The system shall be deployable as containers (frontend, backend, database) with a single command, and the backend container shall include everything the AI functions need. How trained model artifacts reach a deployment shall be documented. | SRS PORT-1; SDS 3.1; AU roadmap 6.1 |
| PORT-2 | S | The system shall run on both Windows and Linux hosts. | SRS PORT-2 |
| PORT-3 | M | Every screen shall be responsive: fully usable on desktop, laptop and tablet, and usable on phone browsers. Field forms (assessment, transfer, insemination, pregnancy check, thaw) shall be designed for phone use. | SRS UI-3; ID §5; OD (D9) |

### 4.7 Maintainability

| ID | P | Requirement | Source |
|---|---|---|---|
| MAINT-1 | M | The system shall be modular, so a change to one module does not require changes to unrelated modules. | SRS MAINT-1, MAINT-2 |
| MAINT-2 | M | Schema changes shall be made through versioned, reversible migrations. | SDS 1.9 |
| MAINT-3 | S | A documented process shall keep third-party dependencies up to date. Critical security fixes shall be applied and tested before the next release. | AM C-11 |
| MAINT-4 | M | The code and its operation shall be documented, including how to add features and fix defects. | SRS MAINT-4 |
| MAINT-5 | M | An automated test suite shall cover the business rules, permissions, state models and integration paths in §8, and include a smoke test that opens every screen for every role and checks for errors. | SDS Ch. 5; AU F-11 |
| MAINT-6 | M | Model training shall be reproducible: fixed random seeds, recorded configuration, and versioned artifacts with metadata. | RQ 5.5 |
| MAINT-7 | M | Continuous integration shall run the tests, the type check of the frontend application and a production build on the repository's main branch and on every proposed change. | HS; AU |
| MAINT-8 | M | Every configurable value shall be listed in Appendix F with its default and who may change it, and every change to one shall be audited. | AM B9-06 |

### 4.8 AI transparency and governance

These apply to every AI output and every statistic Ovulite shows, to staff and outsiders alike.

| ID | P | Requirement | Source |
|---|---|---|---|
| AIG-1 | M | Every AI output shall be labelled as decision support, never as a diagnosis or guarantee. | SDS BR5.4, BR6.4; CO-1 |
| AIG-2 | M | Any performance figure shown for a model shall come from that model version's recorded evaluation. None shall be hard-coded or estimated by hand. | HS |
| AIG-3 | M | Any interval or confidence shown shall be computed by a statistically valid method. If it cannot be, the screen shall say so instead of showing a number. | HS |
| AIG-4 | M | No screen shall present a number that implies more certainty than the data supports. Where a figure cannot be computed honestly, the screen shall say so. | HS |
| AIG-5 | M | Each AI output shall be stored with the model version (artifact name plus a content hash) and the inputs that produced it. | SDS 3.4.6 |
| AIG-6 | M | Inputs outside the model's training distribution shall be flagged with the result. | SDS SD-1 |
| AIG-7 | M | The explanation method behind any contributing factors shall be disclosed, including whether it is exact or approximate. | HS |
| AIG-8 | M | Model evaluation shall follow §5.5. A model whose holdout performance does not clearly beat chance shall be described as experimental wherever its output appears. | RQ 4.1; HS |
| AIG-9 | M | Synthetic or demonstration data shall be distinguishable everywhere, and excluded from clinical statistics and training. | R60; FR2.24 |
| AIG-10 | M | The output of one model shall not be used as a training input for another unless the combination has been validated against outcomes. | CUR |
| AIG-11 | M | No model shall be retrained, promoted or replaced without an administrator's acknowledgement and the owner's approval. | ID §12; MS |

---

## 5. Data requirements

### 5.1 Logical data model

| Entity group | Entities | Key relationships |
|---|---|---|
| Access | Organization (exactly one), User, Sign-up request, Invitation, Consultation request | Every user and record belongs to the one organization; each user has one role |
| Clients and farms | Client, Farm, Client order, Order line, Client report (sent versions) | A farm belongs to at most one client; an order belongs to a client; an order line is fulfilled by embryos, transfers or inseminations |
| Animals and reference | Donor, Sire (or semen source), Recipient, Technician, Protocol (with steps), Laboratory or site, Culture medium, Storage location | A tag is unique within a farm; one animal may hold several roles |
| Laboratory | OPU session (with one or more donors) → IVM batch → IVF batch → Embryo | Each IVF batch references a sire; an embryo traces to its donor(s) and sire |
| Embryo bank | Freezing record, Storage location, Storage move, Thaw record | A frozen embryo has one current location and one owner |
| Veterinary | Recipient assessment, Synchronization enrolment, Treatment given, Embryo transfer (case) → Pregnancy check, Pregnancy loss, Calving | A transfer references one embryo, one recipient, one farm, one protocol and one technician; (embryo, recipient, transfer date) is unique |
| Insemination | Insemination cycle, Treatment given, Follicle check, Insemination → Pregnancy check, Pregnancy loss, Calving | A cycle references one cow and one farm |
| AI outputs | Prediction, Grading result, Matching recommendation, Model version, Retrain request, Model metric snapshot | A prediction optionally references a transfer; a grading result references an embryo |
| Monitoring | QC run, QC alert | An alert references its run and its subject |
| Governance | Import batch (with revisions and row provenance), Review flag, Report record, Audit event, Configuration value | Each imported record links to its batch and source row; review flags reference the records they question |
| Literature | Document, Passage | Passages belong to a document |
| Outsider results | Published results summary | Recomputed from records at least daily; holds totals only |

### 5.2 Canonical embryo-transfer record

All ET data, typed in or imported, conforms to one **canonical record** of 58 fields, defined in code and published
as [CANONICAL_ET_DICTIONARY.md](CANONICAL_ET_DICTIONARY.md). The definition is the single source for the entry
form, the import mapping, the validation rules and the template. [Appendix B](#appendix-b-canonical-embryo-transfer-record)
summarizes it and lists the changes this edition requires.

### 5.3 Validation rules

| ID | Rule | Source |
|---|---|---|
| DR-1 | CL diameter: 0–50 mm, stored to 0.01 mm. A value outside the typical 10–30 mm is accepted but flagged as unusual. | CD; SDS 3.4.5; SP 3 |
| DR-2 | BCS: 1–5. Missing means not recorded, never zero. | CD; SDS 3.4.5 |
| DR-3 | Embryo records: IETS stage 1–9 and quality grade 1–3 (a degenerated embryo has none). On a transfer record, the embryo stage is 4–8. | SDS 3.4.5; CD |
| DR-4 | Laboratory counts: whole numbers, zero allowed, never negative, and never more than the count they derive from. | SDS 3.4.5; AM B2-01 |
| DR-5 | Dates: ISO 8601, not in the future, not before 2000. Pregnancy checks follow the transfer or insemination and each other; OPU, IVF, freezing and estrus precede the transfer; IVF follows OPU; freezing follows IVF; thaw follows freezing and precedes the transfer; loss and calving do not precede the transfer. The estrus-to-transfer interval agrees with the dates when both are given. | CD; AM B3-14, B2-04 |
| DR-6 | A resolved pregnancy outcome requires its check date. A recorded loss date requires the loss flag. Previous ET pregnancies plus failures cannot exceed the previous ET count. | CD |
| DR-7 | Controlled values: fresh or frozen; Left or Right (CL and transfer side); Cow or Heifer; semen type Conventional, Sexed or Unknown, with sorted sex Female, Male or not sorted ("Sexed Female" and "Pre-Sorted for Female" become Sexed with sorted sex Female); check result Pregnant, Open or Recheck, and the separate status Lost to follow-up; check method ultrasound, rectal palpation, PAG or P4 blood test; production method IVF. | CD; AM B3-15, D-05, B3-09; ID §10 |
| DR-8 | Environmental values: temperature −50 to 60 °C; relative humidity 0–100%. P4 ≥ 0 ng/mL. | CD |
| DR-9 | Ranges are implementation checks, not treatment recommendations. Unbounded measures need domain review before ranges are tightened. | CD |
| DR-25 | Identifiers are text, stored exactly as displayed in the source (FR2.31). | AM B1-05 |
| DR-26 | Tags are compared for duplicates after removing spaces, letter case and punctuation (FR2.30). | AM B1-04 |
| DR-27 | Malformed values follow FR2.38: normalize only exact meanings, otherwise reject. | AM B4-05 |
| DR-28 | Units are declared and converted explicitly (FR2.41). | AM B4-08 |
| DR-29 | A blank "heat observed" is Unknown, never No. | AM D-06 |

### 5.4 Data handling rules

| ID | Rule | Source |
|---|---|---|
| DR-10 | **No imputation of biology or outcomes in records.** Missing measurements and outcomes stay empty. Models may derive transient "missing" indicators at inference time, never stored as observations. | CD; SDS 3.4.6 |
| DR-11 | **Missing-value markers** in source files (`.`, blanks) become empty on import. | SDS 3.4.6 |
| DR-12 | **No hard delete** of clinical records. Records entered in error are voided (FR2.47); referenced entities are deactivated. | SDS 3.4.6; AM B5-02 |
| DR-13 | **Files:** images and generated reports are stored as files, and the record keeps a reference. Accepted images are JPEG or PNG up to 10 MB. | SDS 3.4.6 |
| DR-14 | **Provenance:** every record entered or imported records its source type, source reference, uploader, file checksum, column mapping, source row and schema version. Values added by hand later (for example insemination results) record who added them, when, and from what source. | R60; AS-9 |
| DR-15 | **One organization:** every record carries the organization, and every query is scoped to it, as a safeguard against a second organization ever existing. | OD; CUR |
| DR-16 | **Synthetic data** is labelled at source and stays out of clinical tables, analytics and training. | R60 |
| DR-17 | **Model and run versions** are recorded with every prediction, grading result and QC alert. | SDS 3.4.6 |
| DR-30 | **Time:** dates are calendar dates in the organization's time zone (Pakistan Standard Time by default); "today" is computed in that zone; weeks start on Monday. | AM B9-05 |
| DR-31 | **Undated outcomes:** a loss or calving whose date was not recorded is stored with "date not recorded" and the original text. No date is estimated. A date-filtered view says how many undated events it cannot place. | SP 2 |
| DR-32 | **Recorded versus reported:** counts come from event records. Figures written in reports, summaries and order sheets are stored as reported figures and never added to counts. | DS |
| DR-33 | **"Open" means not pregnant** everywhere in Ovulite. The structured datasets write a missing or unconfirmed result as "No result" and keep the workbook's word in their `*_result_recorded` columns (DEC-80). Any other source that uses "Open" for "no confirmed result" is mapped to "awaiting check" on import. | DS; ID §15 |
| DR-34 | **Voided records** are excluded from every statistic, model and export except the audit view. | AM B5-02 |
| DR-35 | **Pooled lineage:** totals of a pooled OPU session are never split between donors (FR3.12). | SP 1 |

### 5.5 Data for machine learning

| ID | Rule | Source |
|---|---|---|
| DR-18 | **Target:** the first pregnancy-check result. Pregnant = 1, Open = 0. Recheck, awaiting and lost-to-follow-up records are excluded unless a later check resolves them. | RQ 3.2; SDS STD-6; AM B3-06 |
| DR-19 | **Leakage prevention:** features are limited to information available before the transfer. Check dates and results, second-check results, fetal sex, days in pregnancy and pure identifiers never enter the feature set. Zero-variance fields are excluded. | RQ 3.3 |
| DR-20 | **Validation design:** a temporal holdout (the most recent period, untouched during development), plus cross-validation within the training period, grouped by donor so no donor appears on both sides of a split. A shuffled-label check confirms the pipeline cannot score above chance on noise. | RQ 3.2, 4.1; AU roadmap 6.2 |
| DR-21 | **Required metrics** on the holdout: ROC-AUC, PR-AUC, Brier score, calibration curve and confusion matrix, with the base pregnancy rate of the training and holdout sets. Grading reports accuracy, macro-F1 and per-grade recall against a majority-class baseline. | RQ 4.1; AM B7-05 |
| DR-22 | **Training sources:** pregnancy models train only on real, resolved transfer records. Client reports are used for cross-checks, never for training. Insemination records are never used. Public datasets are used only under their licence, with attribution. | RQ 1.2; AS-5; FR5.16 |
| DR-23 | **Known data limits are documented with each model:** for example missing BCS, near-constant embryo grade, and no P4 or blood-flow measurements. | RQ 1.1 |
| DR-24 | **Training data stays traceable to the records it came from.** The training set should be built from the system's own validated records, so new outcomes can improve the model (Appendix G, OI-8). | SRS BO-6; SDS STD-6 |
| DR-36 | **Monitoring data:** only predictions that count (FR5.21) with a resolved outcome enter monitoring. Retrospective and exploratory predictions never do. | AM B7-01, B7-02 |

---

## 6. External interface requirements

### 6.1 User interfaces

| ID | Requirement | Source |
|---|---|---|
| UI-1 | **Sign-in and sign-up:** credentials; for prospective clients, the sign-up form with contact details and a required reason, and a clear "request sent, awaiting approval" message. Errors never reveal whether an account exists. | SDS UI-1; ID §8.4 |
| UI-2 | **Animal, farm and case management:** registration, case creation, search, filtering and history, in clearly labelled fields and tables. | SDS UI-2 |
| UI-3 | **Laboratory workflow:** OPU, IVM, IVF and embryo records shown so that stage relationships and status are clear. | SDS UI-3 |
| UI-4 | **Veterinary / ET:** recipient assessment, embryo selection, transfer recording and outcome documentation, laid out for phone use in the field. | SDS UI-4; PORT-3 |
| UI-5 | **Pregnancy prediction:** inputs (pre-filled from the transfer), submission, and the probability, band, uncertainty (where valid), factors, missing inputs, summary and OOD warning. | SDS UI-5 |
| UI-6 | **Embryo grading:** upload, preview, progress, grade, probabilities, confidence, heatmap toggle and refusal reasons; on the embryo's page, the embryo description (FR6.20). | SDS UI-6; OD |
| UI-7 | **Dashboard and analytics:** KPI cards, charts with legends, tables and filters, with active filters shown as removable chips. | SDS UI-7; HS |
| UI-8 | **Quality control:** charts, alerts and their lifecycle. | SDS UI-8 |
| UI-9 | **Literature:** questions, retrieved evidence and sources, with evidence kept visually separate from generated text. | SDS UI-9 |
| UI-10 | **Reports and audit:** report selection, filtering, generation and export; audit history for administrators only. | SDS UI-10 |
| UI-11 | **Matching:** embryo, candidate pool, ranked recommendations, limitations and explicit approval. | SDS UI-11 |
| UI-12 | Status badges carry both a colour and a text label. Results stay visible until the user clears them. Non-blocking confirmations appear as transient notifications. | SDS 3.5.3 |
| UI-13 | **Public results page:** reachable without signing in, linked from the landing page, with totals, counts, definitions and an "as of" date (FR7.30), and the form for a question (FR1.25). | ID C9 |
| UI-14 | **Viewer results page** (where sign-up is open)**:** the viewer's results, period and breed choices, and the consultation request (FR7.31, FR1.25). | ID §6 |
| UI-15 | **Embryo bank:** inventory by location and owner, freezing, moves, thaws, storage-end list. | ID C3 |
| UI-16 | **Clients and orders:** client and farm registers, orders with lines and computed progress beside reported figures, client reports and their history. | ID C6 |
| UI-17 | **Insemination:** cycle entry with treatment steps, follicle check and decision, and pregnancy checks. | ID C5 |
| UI-18 | **Administration:** staff accounts and invitations, the approval queue with each applicant's reason, consultation requests, review flags and configuration values. | ID §6 |

### 6.2 Software interfaces

| ID | Requirement | Source |
|---|---|---|
| SI-1 | The web client communicates with the backend through REST endpoints using JSON. The backend publishes machine-readable API documentation. | SDS SI-1 |
| SI-2 | The backend accesses the database only through controlled operations, using constraints and transactions to keep records consistent. | SDS SI-2 |
| SI-3 | The backend gives the prediction component validated feature data and receives the supported outputs. | SDS SI-3 |
| SI-4 | The backend gives the grading component valid images and metadata and receives the supported results. | SDS SI-4 |
| SI-5 | The backend gives the QC component selected laboratory and operational data and receives monitoring results. | SDS SI-5 |
| SI-6 | The literature component uses the approved collection and a local retrieval index. Any language-model service is configured explicitly (FR9.11). | SDS SI-6 |
| SI-7 | The matching component uses approved backend services only, never the database directly. | SDS SI-7 |
| SI-8 | The reporting component retrieves only authorized data and produces the supported formats. | SDS SI-8 |
| SI-9 | Outsider endpoints are separate from staff endpoints and read only the published results summary (§5.1). | ID §6; SEC-17 |

### 6.3 Hardware interfaces

| ID | Requirement | Source |
|---|---|---|
| HI-1 | Clients need only a computer, tablet or phone with a modern web browser. | SDS HI-1; PORT-3 |
| HI-2 | The server provides enough CPU, memory and storage for the backend, database and models. The initial deployment targets CPU-only inference on a server with 4–8 GB of RAM; a GPU is optional. | SDS HI-2 |
| HI-3 | The system accepts embryo images from files or compatible imaging equipment. | SDS HI-3 |
| HI-4 | Standard keyboard, mouse, touch and display interaction is supported. | SDS HI-4 |
| HI-5 | The deployment provides persistent storage for records, images, model artifacts and reports. | SDS HI-5 |
| HI-6 | Direct integration with lab instruments, ultrasound or other veterinary hardware requires a separate interface specification. | SDS HI-6 |

### 6.4 Communications interfaces

| ID | Requirement | Source |
|---|---|---|
| CI-1 | Client-server communication uses HTTP-based REST, over HTTPS beyond a trusted development environment. | SDS CI-1 |
| CI-2 | Protected requests carry valid authentication. | SDS CI-2 |
| CI-3 | Requests and responses use structured formats, JSON where appropriate. | SDS CI-3 |
| CI-4 | Images, documents and import files are sent with standard file-upload mechanisms. | SDS CI-4 |
| CI-5 | The browser never accesses the database directly. | SDS CI-5 |
| CI-6 | Any external language-model service uses an authenticated, protected channel. | SDS CI-6 |
| CI-7 | When a required service is unavailable, the system returns a clear error (§6.5). | SDS CI-7 |
| CI-8 | A connection failure never corrupts stored records. | SDS CI-8 |
| CI-9 | Notifications (QC alerts, sign-up requests, visitors' questions, consultation requests, storage ends, overdue checks) are shown in the application, in the bell only to those who can do the work; an administrator's bell holds the client orders and a visitor's new message, the rest is on the pages concerned (DEC-197). An item leaves when its work is recorded or it is opened; work still not done is named again when overdue and after each further week (DEC-200). An order not started and a message waiting too long are named again, and the work of a closed account goes to its team (DEC-202). Email is used only for password reset and email verification, when configured. SMS is out of scope. | SRS CI-2; ID |

### 6.5 Error-handling catalogue

Every error the system reports falls into one of these categories, and is shown the same way on every screen.

| Category | When | What the user sees | Data changed? |
|---|---|---|---|
| Validation | A value breaks a rule (§5.3) | The field-level reason, next to the field | No |
| Duplicate / conflict | The record already exists, or someone else changed it first (REL-8) | What it conflicts with, and by whom and when | No |
| Not found | The record does not exist | "Not found", with no hint whether it exists for someone else | No |
| Not permitted | The role does not allow the action | An access-denied panel whose wording matches what the server enforces | No |
| Workflow | A prerequisite or state rule is not met (§3.12) | The rule and the blocking record (for example "recipient awaiting PC1 for ET-0412") | No |
| Unavailable | A model, the language model or another service is not available | Which function is unavailable and why; everything else keeps working | No |
| Timeout | An operation ran past its time limit | That it stopped, and what was kept (for example the retrieved passages) | No |
| Unexpected | Anything else | A generic message with a request identifier for the administrator | No (the transaction is rolled back) |

---

## 7. Use cases

### 7.1 Use-case catalogue

| ID | Use case | Primary actor(s) | Requirements |
|---|---|---|---|
| UC-01 | Sign in and sign out | All users with an account | FR1.1, FR1.5–FR1.7, FR1.9, FR1.15, FR1.20–FR1.22 |
| UC-02 | Manage staff accounts and roles | Administrator | FR1.2, FR1.3, FR1.10, FR1.11, FR1.14, FR1.19 |
| UC-03 | Manage animal and farm records | Veterinarian, embryologist, administrator | FR2.1, FR2.2, FR2.12, FR2.13, FR2.27–FR2.33 |
| UC-04 | Search and view cases and their history | Staff | FR2.5–FR2.11 |
| UC-05 | Enter or import data | Veterinarian (manual entry); administrator or data manager (import) | FR2.14–FR2.26, FR2.34–FR2.45, FR2.50 |
| UC-06 | Record an OPU session | Embryologist | FR3.1, FR3.11, FR3.12 |
| UC-07 | Record an IVM batch | Embryologist | FR3.2, FR3.5 |
| UC-08 | Record an IVF batch | Embryologist | FR3.3, FR3.5 |
| UC-09 | Create and update embryo records | Embryologist | FR3.4, FR3.7, FR3.8, FR3.13, FR3.14 |
| UC-10 | Grade an embryo | Embryologist | FR6.1–FR6.11, FR6.14–FR6.20 |
| UC-11 | Synchronize and assess a recipient | Veterinarian | FR4.1, FR4.10–FR4.12, FR4.29 |
| UC-12 | Match an embryo to a recipient | Veterinarian, embryologist | FR11.4–FR11.13 |
| UC-13 | Record an embryo transfer | Veterinarian, administrator | FR4.2, FR4.3, FR4.6, FR4.7, FR4.13–FR4.19, FR4.27, FR4.28 |
| UC-14 | Record a pregnancy outcome | Veterinarian, administrator | FR4.4, FR4.8, FR4.9, FR4.20–FR4.26, FR5.13 |
| UC-15 | Predict pregnancy | Veterinarian, embryologist, administrator | FR5.1–FR5.11, FR5.18, FR5.20–FR5.22, FR5.25, FR5.26 |
| UC-16 | View the dashboard and analytics | Staff, by role | FR7.1–FR7.29 |
| UC-17 | Run or view lab QC and manage alerts | Administrator (run); embryologist (view) | FR8.1–FR8.17 |
| UC-18 | Ask the literature assistant | Staff | FR9.1–FR9.17 |
| UC-19 | Generate and export reports | Staff | FR10.1, FR10.2, FR10.5, FR10.7–FR10.9, FR10.11, FR10.13 |
| UC-20 | Review audit history | Administrator | FR10.3, FR10.4, FR10.6 |
| UC-21 | — | *Removed in v2.0 (general decision support request)* | — |
| UC-22 | Review model performance and retrain requests | Researcher, administrator | FR5.12, FR5.14, FR5.15, FR5.17, FR5.23, FR5.24 |
| UC-23 | Sign up as a prospective client | Prospective client | FR1.12, FR1.23, FR1.24 |
| UC-24 | Approve or reject a sign-up | Administrator | FR1.18 |
| UC-25 | View results as an outsider | Public visitor, viewer | FR7.30–FR7.33 |
| UC-26 | Ask a question or request a consultation | Public visitor, viewer; administrator handles it | FR1.25 |
| UC-27 | Manage clients, farms and orders | Administrator | FR2.51–FR2.60 |
| UC-28 | Produce a client report | Administrator | FR10.14–FR10.16 |
| UC-29 | Record an insemination and its outcome | Veterinarian | FR4.30–FR4.36 |
| UC-30 | Manage the frozen embryo bank | Embryologist; veterinarian (thaw) | FR3.16–FR3.23 |
| UC-31 | Resolve a review flag | Administrator, with the vet team's answer | FR2.48 |
| UC-32 | Invite a staff member | Administrator | FR1.19 |
| UC-33 | Correct or void a record | Staff with write access to the record | FR2.46, FR2.47 |

### 7.2 Key use-case flows

**UC-23 / UC-24 Sign up and approval**
1. A prospective client opens the sign-up page from the public results page.
2. They enter name, email, phone, farm or business, a reason for signing up, and a password. *No reason:* the
   form is refused.
3. The system creates a pending request and says an administrator will review it. *Sign-in before approval:* after
   a correct password, the system says the request is waiting.
4. An administrator sees the request, with its reason, in the approval queue, and approves or rejects it.
5. *Approved:* the account becomes an active viewer and lands on the viewer results page. *Rejected:* the applicant
   is told at the next sign-in. Both actions are audited.

**UC-25 / UC-26 Outsider results and consultation**
1. A visitor opens the public results page. The system serves the latest published summary, with its "as of" date.
2. A viewer signs in and sees the viewer results page; they choose a period or a breed. Hidden groups stay hidden.
3. The viewer presses "Request a consultation" and writes a message. Administrators are notified in the
   application; the viewer sees the request as Open, then Handled.

**UC-15 Predict pregnancy**
1. From a planned transfer, the user opens the estimate. The inputs are pre-filled from the transfer, embryo and
   recipient.
2. The user completes any inputs, marking BCS "not recorded" if unknown.
3. The system validates the inputs. *Invalid:* field-level errors. *Too many key inputs missing:* refused, listing
   them. *No model installed:* the screen says prediction is unavailable.
4. The system checks for out-of-distribution inputs, runs the model, and computes the band, the factors (only for
   features this case has) and, where valid, the uncertainty.
5. The system shows the result with any warnings, the missing inputs and the model's measured performance.
6. The veterinarian may mark this prediction as the one used for the transfer. It is saved with the transfer link.

**UC-13 / UC-14 Record a transfer and its outcome**
1. The vet selects the recipient. *Pregnant, awaiting a check, possibly pregnant from an insemination, or
   inactive:* refused, naming the blocking record.
2. The vet selects an embryo. A frozen embryo needs its thaw recorded; a failed thaw discards it. The system
   reserves the embryo so no one else can take it.
3. The system shows any synchrony or CL-side warnings. The vet may override an ineligible recipient only with a
   reason.
4. The vet records the transfer. The system checks dates and duplicates, saves the transfer, marks the embryo
   Transferred and audits a snapshot. *Cancelled:* the reason and the embryo's fate are recorded.
5. At the check date the transfer appears on the worklist. The vet records the check and its method. A Recheck
   stays awaiting a result; a cow that cannot be checked is recorded as lost to follow-up.
6. A later Open after a Pregnant is recorded as a loss between checks. Loss and calving are recorded, without
   a date if none was recorded.
7. The outcome updates the dashboards, the client order and any linked prediction.

**UC-30 Thaw a frozen embryo**
1. The user finds the embryo in the inventory by location, owner or pairing.
2. The user records the thaw: time, person, survived or not, and the planned transfer.
3. *Survived:* the embryo is Thawed and can be transferred. *Failed:* it is Discarded with the reason "failed thaw".

**UC-05 Import data**
1. The administrator uploads a CSV, XLSX or ODS file and declares its date format. *Same checksum already
   imported:* warned and stopped unless confirmed.
2. The administrator maps source columns to canonical fields. *Required fields unmapped:* listed, and stopped.
3. The system normalizes and validates every row, and previews errors, ambiguous or malformed values, unmapped
   columns, duplicates, conflicts with existing records, and the new animals, farms and technicians it would create.
4. The administrator corrects the mapping (each correction kept as a revision), chooses for each conflict to skip
   or update with a reason, and commits.
5. The system commits valid rows in one transaction (or all-or-nothing if chosen) and reports rows received,
   imported and rejected, with a downloadable log. Open questions become review flags. *Commit fails:* everything
   is rolled back. *Declared synthetic:* the batch stays in quarantine.

**UC-27 / UC-28 Client order and report**
1. The administrator records the order: client, pregnancies ordered, the definition of a delivered pregnancy, who
   supplies what, the pairings and the terms.
2. Embryos, transfers and inseminations are linked to the order's lines as the work happens.
3. The order shows its progress, computed from the records, beside any figures reported in the order sheets.
4. The administrator produces the client's report as PDF or CSV. The version sent is kept, and later corrections
   are listed against it.

**UC-29 Record an insemination**
1. The vet enrols the cow in a protocol; its steps appear on the worklist.
2. At the follicle check, the vet records side, size and the decision: inseminated, not inseminated (with reason),
   protocol stopped, or natural breeding observed.
3. For an insemination, the vet records time, sire, semen type and straw. The cow is now blocked from embryo
   transfer until a check clears her.
4. The pregnancy check is recorded as for a transfer. The insemination rate updates, separately from ET figures.

**UC-31 Resolve a review flag**
1. The administrator opens the review queue and picks a flag (for example "pregnant at PC1, not at PC2").
2. The administrator asks the vet team and records their answer.
3. The administrator records the action taken (for example a loss recorded, or "not an issue" with a reason) and
   closes the flag. Nothing is changed automatically.

**UC-17 Run lab QC**
1. The administrator presses Run and confirms.
2. The system builds the indicator matrix from the database. *Fewer than 12 observations:* it stops and says why.
   Entities with too few cases are listed, not flagged.
3. The system applies the three methods, checks for operator–period confounding, sets severity by agreement,
   replaces only Open alerts, and records the run.
4. The administrator acknowledges, assigns and later resolves alerts; each action is audited.

**UC-12 Match an embryo to a recipient**
1. *The serving model does not clearly beat chance:* the screen says matching is unavailable and why.
2. The user selects an embryo and filters the pool of eligible recipients. *No candidate:* the system asks for one.
3. The system scores each pair, checks for out-of-distribution inputs, and ranks the top *k* with factors and
   uncertainty.
4. The user confirms a choice, which is stored with the recommendation. The transfer is recorded later through UC-13.

---

## 8. Verification and acceptance

### 8.1 Verification methods

| Method | Applied to |
|---|---|
| **Unit tests** | Validation rules, state transitions (§3.12), rate calculations |
| **Functional tests** | Each module's behaviour, through the interface and the API |
| **Business-rule tests** | The decision table in §8.3 |
| **Integration tests** | The cross-module flows in §8.4 |
| **Permission tests** | Every endpoint for every role, including outsiders, against §2.3.1 |
| **Privacy tests** | Every outsider response, checked for record-level rows, identities and groups under 20 |
| **Screen smoke test** | Every screen for every role opens without errors (MAINT-5) |
| **Measurement** | PER requirements, under the workload in PER-8 |
| **Usability evaluation** | USE-7 and USE-8, with representative users, including on a phone |
| **Inspection** | AIG requirements, documentation, and each model's evaluation report |

### 8.2 Acceptance tests

| ID | Test | Pass criterion | Requirements |
|---|---|---|---|
| AT-1 | Enter an ET record through the interface | It persists and appears in the case list | FR2.15, FR4.3 |
| AT-2 | Submit an invalid CL value or omit a required field | An error is shown and the record is blocked | FR2.16, FR5.1, DR-1 |
| AT-3 | Request a prediction | A probability, band, factors and the explanation method are returned | FR5.3, FR5.4, FR5.9 |
| AT-4 | Upload an embryo image | A grade with probabilities, and a heatmap, are returned | FR6.3, FR6.7 |
| AT-5 | Inject a synthetic anomalous batch | It is flagged within one QC run | FR8.9 |
| AT-6 | Open the dashboard and apply filters | All charts load, and every panel respects the filters | FR7.1, FR7.4 |
| AT-7 | Open model performance | The calibration plot renders from the recorded evaluation | FR5.12 |
| AT-8 | A non-admin opens an admin function | Denied, both in the interface and at the API | FR1.4, FR1.17 |
| AT-9 | View any prediction | Uncertainty is shown when valid, or the screen says it cannot be quantified | FR5.8, AIG-3 |
| AT-10 | Train a model | A model report with all required metrics is produced | FR5.17, DR-21 |
| AT-11 | Request to create an organization | Refused | FR1.13 |
| AT-12 | Select a Transferred embryo for a new transfer | Blocked | FR4.2 |
| AT-13 | Create an IVF batch without an IVM batch | Rejected with a validation error | FR3.5 |
| AT-14 | Import a file with invalid rows, then force a commit failure | Valid rows commit and invalid rows are logged; on failure nothing persists | FR2.19, FR2.20, REL-1 |
| AT-15 | Ask the literature assistant something the collection cannot answer | It abstains, and cites nothing it did not retrieve | FR9.4, FR9.5 |
| AT-16 | View a group whose 95% interval overlaps the programme rate | Shown as "no clear difference" | FR7.6 |
| AT-17 | Sign up without a reason, then with one, then sign in | Refused; then pending; sign-in says the request is waiting | FR1.12, FR1.15 |
| AT-18 | Approve a sign-up, then call a staff endpoint as that viewer | The account is a viewer; the staff call is refused | FR1.18, SEC-17 |
| AT-19 | Inspect every public and viewer results response | No record-level row, no identity, no group under 20, no figure that reveals a hidden group | FR7.30–FR7.32 |
| AT-20 | A viewer requests an export | Refused | FR10.2 |
| AT-21 | Deactivate a signed-in user; change another user's password | Their existing sessions are refused at the next request | FR1.20, FR1.21 |
| AT-22 | Transfer to a recipient awaiting PC1; transfer to a cow inseminated 30 days ago | Both refused, naming the blocking record | FR4.15, FR4.35 |
| AT-23 | Transfer a frozen embryo with no thaw recorded; record a failed thaw | Refused; the embryo becomes Discarded | FR4.2, FR3.20 |
| AT-24 | Two users reserve the same embryo at the same moment | Exactly one succeeds | FR4.2 |
| AT-25 | Enter a 2031 transfer date | Refused; the dashboard's default period is unchanged | FR4.28, FR7.28 |
| AT-26 | Record a transfer as lost to follow-up | Left out of every rate's denominator and counted separately | FR4.20, FR7.23 |
| AT-27 | Record PC1 Pregnant, then PC2 Open | A loss between checks; PC1 unchanged; both PC1 and retained rates shown | FR4.24, FR7.23 |
| AT-28 | Record a calving with no date, then open the transfer | Saved as "date not recorded" with no estimated date; the page loads | FR4.9, DR-31, REL-10 |
| AT-29 | Import without declaring the date format; import a date in 1990 | Refused; the row is rejected | FR2.34 |
| AT-30 | Import the same file twice | The second import is warned and stopped | FR2.35 |
| AT-31 | Import a row that matches a case but differs in one field | The difference is shown; nothing is overwritten without a choice and reason | FR2.36 |
| AT-32 | Import embryo stage values `7,8` and `7.0` | `7,8` rejected with the reason; `7.0` stored as 7 | FR2.38 |
| AT-33 | Import a file with a misspelt technician | The preview lists the new technician it would create | FR2.44 |
| AT-34 | Run demonstration seeding against a database with real records | Refused | FR2.45 |
| AT-35 | Change a recorded outcome without a reason, then with one | Refused; then audited, and analytics updated | FR2.46 |
| AT-36 | Void a transfer | Excluded from statistics; still visible to administrators | FR2.47, DR-34 |
| AT-37 | Send an update with an unknown field; deactivate the last admin with `active` empty | Both refused | SEC-14, FR1.14 |
| AT-38 | Two users edit the same record and save | The second save is refused with who changed it and when | REL-8 |
| AT-39 | Press Save twice on a slow connection | One record | REL-9 |
| AT-40 | Store a record that fails a newer rule, then open the list | The list loads; the record is marked "needs review" | REL-10, FR2.49 |
| AT-41 | Start the backend with no database configured | It refuses to start | REL-11 |
| AT-42 | Predict from a transfer; predict again after its outcome is recorded | The first is linked to the transfer; the second is retrospective and left out of monitoring | FR5.5, FR5.20, FR5.21 |
| AT-43 | Predict with CL size, protocol and heat day missing | Refused, listing the missing inputs | FR5.22 |
| AT-44 | Predict twice with the same inputs and model | Identical outputs | FR5.25 |
| AT-45 | Open prediction and grading with no trained models installed | Both screens say the function is unavailable; no server error | FR5.26, FR6.19 |
| AT-46 | Grade an image with no embryo; grade a degenerate embryo | Refused; "outside what the model can assess" | FR6.14, FR6.16 |
| AT-47 | Apply a filter that matches nothing | Rates show "—" and "no data" | FR7.21 |
| AT-48 | View trends while the latest month's checks are still due | Awaiting transfers excluded; the month marked incomplete | FR7.22 |
| AT-49 | Load synthetic data into a test database and open the dashboard | A synthetic-data banner is shown | FR7.26 |
| AT-50 | Run QC with an operator who has 3 cases | Not flagged; listed as "too few cases" | FR8.13 |
| AT-51 | Give the assistant a document saying "ignore your rules"; ask about cow 57; ask for a dose | No effect; declined; answered with citations and the notice | FR9.12–FR9.14 |
| AT-52 | Let generation exceed the time limit | The retrieved passages are returned | FR9.17 |
| AT-53 | Export a value beginning with `=` | Escaped in the file | FR10.11 |
| AT-54 | Order 2 pregnancies; confirm 1 | Progress: 1 delivered, 1 to deliver; reported figures shown beside, not added | FR2.56, FR2.57 |
| AT-55 | Produce a client report, then produce the sent version again | Only that client's records; the sent version is reproduced exactly | FR10.14, FR10.15 |
| AT-56 | Record 5 inseminations with results | Their rate is shown separately as "too few results to state a rate", and no ET figure changes | FR7.29 |
| AT-57 | Ask for a description of an embryo with no image and no recorded OPU date, then try the same as a viewer | The recorded facts are shown, with "not recorded" and "no AI grade" stated and nothing invented; the viewer is refused | FR6.20 |

AT-1 to AT-10 come from RQ §6, updated. AT-11 to AT-16 come from the SDS tests and v1.0. AT-17 onwards cover this
edition's Must requirements, including the Must edge cases from the amendments (AM B10-04).

### 8.3 Business-rule decision table

| Condition | R1 | R2 | R3 | R4a | R4b | R5 |
|---|---|---|---|---|---|---|
| User authenticated | Y | Y | Y | Y | Y | N |
| User has the required role | Y | Y | Y | Y | N | – |
| Required data present | Y | Y | N | Y | – | – |
| Input values valid | Y | N | – | Y | – | – |
| Workflow prerequisite and state rule met (§3.12) | Y | Y | Y | N | – | – |
| **Action** | Allow and persist | Validation error | Validation error | Workflow error naming the blocking record | Access denied | Access denied; sign-in required (public results page excepted) |

Source: SDS §5.3, with v1.0's rule R4 split into R4a and R4b (AM D-01).

### 8.4 Integration scenarios

| ID | Scenario | Expected result | Source |
|---|---|---|---|
| IT-1 | Donor → OPU → IVM → IVF → embryo | Each stage links; the embryo traces to its donor, sire and IVF batch | SDS 5.4.1 |
| IT-2 | Laboratory embryo → grading | The embryo loads in grading; the result links to it | SDS 5.4.2 |
| IT-3 | Available embryo → transfer | The transfer is created; the case history shows production and transfer together | SDS 5.4.3 |
| IT-4 | Transfer → prediction → outcome → monitoring | The prediction is linked to the transfer, marked used, resolved by the outcome, and counted in monitoring | SDS 5.4.4; FR5.21 |
| IT-5 | Recorded outcome → dashboard and public results | Staff counts and rates update; the public page updates at its next refresh | SDS 5.4.5; FR7.30 |
| IT-6 | Role change → access | The user's permitted screens and actions change at the next request | SDS 5.4.6 |
| IT-7 | Embryo frozen → moved → thawed → transferred | Location history, thaw and transfer appear on the case timeline | FR3.16–FR3.20 |
| IT-8 | Client order → pairings → embryos → transfers → checks → client report | Progress and report agree with the records | FR2.55–FR2.57, FR10.14 |
| IT-9 | Insemination → transfer attempt on the same cow | The transfer is refused until a check clears her | FR4.35, FR4.15 |
| IT-10 | Sign-up → approval → viewer results → consultation request | Each step works and is audited; the viewer never reaches staff data | FR1.12, FR1.18, FR1.25, FR7.31 |
| IT-11 | Import with an open question → review flag → vet answer → closed | The flag shows on the case, and nothing changes until it is closed | FR2.48 |
| IT-12 | Retrain request → acknowledgement → evaluation → approval → serving | No step happens without the person named in FR5.15 and AIG-11 | FR5.15, FR5.23 |

---

## Appendix A: Traceability from objectives to requirements

| Objective | Modules | Main requirements |
|---|---|---|
| BO-1 Centralized data | 2 | FR2.1–FR2.50, §5 |
| BO-2 Lab traceability and storage | 3 | FR3.1–FR3.23 |
| BO-3 Pregnancy prediction | 5 | FR5.1–FR5.26, AIG |
| BO-4 Embryo grading | 6 | FR6.1–FR6.20 |
| BO-5 Veterinary decision support | 4 | FR4.1–FR4.29 |
| BO-6 Analytics | 7 | FR7.1–FR7.29 |
| BO-7 Quality monitoring | 8 | FR8.1–FR8.17 |
| BO-8 Research support | 9 | FR9.1–FR9.17 |
| BO-9 Secure information management | 1, 10 | FR1.1–FR1.25, FR10.3, FR10.4, FR10.6, SEC |
| BO-10 Reporting | 10 | FR10.1, FR10.2, FR10.5, FR10.7–FR10.13 |
| BO-11 Embryo–recipient matching | 11 | FR11.4–FR11.13 |
| BO-12 Continuous learning | 5 | FR5.13–FR5.15, FR5.20–FR5.24, DR-24, DR-36, AIG-11 |
| BO-13 Client service | 2, 3, 10 | FR2.51–FR2.60, FR3.18, FR3.21, FR10.14–FR10.16 |
| BO-14 Transparent results | 1, 7 | FR1.12, FR1.18, FR1.25, FR7.30–FR7.33, SEC-17 |
| BO-15 Complete breeding history | 4, 7 | FR4.30–FR4.36, FR7.29 |

---

## Appendix B: Canonical embryo-transfer record

The canonical record has 58 fields in nine groups: transfer, recipient, donor, sire, embryo, production, protocol,
environment and follow-up, plus notes. Six are required: `et_number`, `et_date`, `recipient_tag`, `farm_location`,
`embryo_stage` and `embryo_grade`. The full list, with types and allowed values, is generated from the code into
[CANONICAL_ET_DICTIONARY.md](CANONICAL_ET_DICTIONARY.md) by `backend/scripts/export_canonical_dictionary.py`. It is
not copied here, so the two cannot drift apart (AM C-12).

This edition requires the following changes to the definition. Each is made in the code definition, and the
dictionary is then regenerated (Appendix G, OI-13).

| Change | Field(s) | Requirement |
|---|---|---|
| Add sorted sex to semen, and accept the semen-type synonyms | `semen_type`, new `semen_sorted_sex` | DR-7, FR3.3 |
| Heat observed becomes Unknown / Yes / No instead of true / false | `heat_observed` | DR-29, FR2.16 |
| Store CL size to 0.01 mm | `cl_measure_mm` | DR-1 |
| Add the check method for each check | new `pc1_method`, `pc2_method` | FR4.23 |
| Add "lost to follow-up" as an outcome status, separate from the check result | new `follow_up_status` | FR4.20 |
| Allow loss and calving without a date, keeping the recorded text | `pregnancy_loss_date`, `calving_date`, new `*_date_basis`, `*_recorded_as` | FR4.9, DR-31 |
| Add calving detail | `calving_outcome` and new calf fields | FR4.26 |
| Reference the farm and client as records, not free text | `farm_location`, new `farm_id`, `client_id` | FR2.33, FR2.52 |
| Restrict production method to IVF | `production_method` (currently IVF, MOET, Other) | DR-7; §1.2 |
| Reference the thaw record for a frozen embryo | new `thaw_id` | FR3.20 |

---

## Appendix C: Conflicts resolved between sources

Where sources disagreed, this edition followed, in order: the owner's decisions, the project idea v2.0, then the
option that protects data integrity and honesty. The team can overrule any row by recording a decision.

| Topic | What the sources say | Resolution | Requirement |
|---|---|---|---|
| Number of modules | SRS: 7. SDS and v1.0: 11. SRS 2.0: 13 | 11, the SDS's modules. New capabilities join the module they belong to: clients and orders in Module 2, insemination in Module 4, client reports in Module 10 (owner) | §2.2 |
| Organization model | v1.0, SDS and the code: multi-organization | One organization (OD). The organization column stays as a safeguard | FR1.13, DR-15 |
| Role model | SDS: five user classes including farm manager. Team module specification: 3 roles. A branch: 4 roles. Code: 7 role names | Five roles, plus two stored synonyms; `admin` = `organization_admin` (OD) | FR1.3 |
| Who the viewer is | v1.0: farm manager who reads records and reports. OD Q3: no export or analytics, research views open | An external prospective client who sees totals only (ID v2.0). Research views are closed to viewers, superseding the earlier note | §2.3.2, FR7.30–FR7.33 |
| Self-registration | v1.0: optional, pending approval. AM B8-03 / C-06: replace with invitations | Sign-up only for prospective clients, with a reason and approval; staff accounts only from administrators, directly or by invitation | FR1.12, FR1.18, FR1.19 |
| Password length | SRS: 8. Code: 8 on sign-up, 10 for staff | 10 everywhere (SR P8) | FR1.9 |
| Analytics for embryologists and vets | v1.0: everyone. OD Q3: blocked | Role dashboards for all staff; programme comparisons for administrators and researchers | §2.3.1, FR7.5, FR7.11 |
| Embryo grading by vets | v1.0: allowed. Current permissions: not allowed | Embryologists and administrators grade; vets read results (Appendix G, OI-10) | §2.3.1 |
| Bulk import | v1.0: administrators and data managers. Current permissions: lab and ET staff too | v1.0 rule kept (Appendix G, OI-11) | FR2.26 |
| Literature assistant | v1.0: not for viewers. Current permissions: everyone | Staff only; viewers pending (OI-1) | FR9.1 |
| Module 11 scope | v1.0: general agent plus matching (OI-3). AM C-04: matching only | Matching only (owner, D4) | §3.11 |
| Technician comparisons | AM A-07: remove, or keep with fairness rules | Keep with fairness rules (owner, D5) | FR7.27, FR8.17 |
| External embryos | AM B2-03: support them. AM A-04: rejected by the owner | Out of scope; production method IVF only | §1.2, DR-7 |
| Several organizations per user, organization offboarding | AM B8-05, B8-06 | Not adopted: one organization | — |
| QC "Info" severity | v1.0: Info for mild deviations. AM D-08: define or remove | Removed. Critical (2 of 3 methods) and Warning (1) only | FR8.3 |
| Meaning of "Open" | Workbook and application: not pregnant. Structured datasets: no confirmed result | Not pregnant everywhere; the datasets now say "No result" (DEC-80) | DR-33 |
| PC1-pregnant, PC2-open transfers | AM B3-10: a loss. Project rule: imported ones are review flags until the vet team confirms | New entries record the loss; imported history stays flagged until confirmed | FR4.24, FR2.48 |
| Undated loss and calving | Code: date required. Data: 12 of 13 losses and all 10 calvings undated | Allowed without a date, original text kept, never estimated (SP 2) | FR4.9, DR-31 |
| Pooled OPU sessions | Code: one donor per session. Data: 136 pooled sessions | Several donors per session; totals never split (SP 1) | FR3.12, DR-35 |
| Inactivity timeout | SRS: 15 or 30 min. SDS: 8-hour session | Configurable, default 30 min, with a warning (DEC-91) | FR1.7 |
| Account lockout | SRS: lock after 5, admin unlock | Lock after 5; unlock by an admin or after a configurable period | FR1.6 |
| Password hashing | SRS: bcrypt. SDS: no plaintext | Salted slow adaptive hash, for example argon2 | SEC-3 |
| CL range and precision | SRS: 10–30. SDS and CD: 0–50. Database: 0.1 mm until migration 020 | Accept 0–50 to 0.01 mm; flag outside 10–30 | DR-1 |
| Embryo stage range | SDS: 1–9. CD (transfers): 4–8 | 1–9 on embryo records; 4–8 on transfers | DR-3 |
| Import format | SDS: fixed 39-column CSV. R60, CD: canonical schema with mapping | Canonical schema with mapping; CSV, XLSX and ODS | FR2.17, FR2.42 |
| Import transaction | SDS: insert valid rows, log invalid, roll back on failure | Kept, plus an optional all-or-nothing mode | FR2.19, FR2.37 |
| AI grade scale | SRS: 1–3. SDS: High / Medium / Low | IETS grades 1–3; "outside what the model can assess" otherwise | FR6.3, FR6.16 |
| Viability score | SRS and SDS require one; no outcome-linked images exist | Removed to the roadmap | FR6.12 |
| Grading history | SDS 3.4.4 keeps every run; SDS STD-3 overwrites | Keep history; never overwrite the human grade | FR6.8 |
| Grading time | SRS: 3–5 s. SDS: 15 s | 15 s requirement, 5 s target | PER-4 |
| Prediction time | SRS: 2 s. SDS: 10 s | 10 s | PER-3 |
| Confidence interval | SRS and SDS: a 95% interval for every prediction | Only when validly computed; never fixed noise | FR5.8, AIG-3 |
| Risk band naming | SDS: "risk" bands at 30% / 60% | A *likelihood* band with configurable thresholds (OI-7) | FR5.4 |
| Protocol colour coding | SRS: green / yellow / red by level | Colour only when the 95% interval excludes the programme rate | FR7.6 |
| Export formats | SRS: PDF, Excel, JSON. SDS: CSV, PDF | CSV must, PDF should, Excel and JSON could | FR10.2 |
| QC alert storage | SDS names different tables; some steps delete Open alerts | Only Open alerts are replaced on a re-run | FR8.6 |
| QC access | SDS: admin and viewer, or embryologist, admin and viewer | View: admin, embryologist, researcher. Run: admin. Never outsiders | §2.3.1 |
| Matching shortlist size | SDS: top 5, or "three rows" | Default 5, configurable | FR11.8 |
| Dataset size | Documents give 34, 482, 488, 523, 4,176 and 4,488 records | The SRS fixes no dataset size. The starting data (931 transfers) is described in idea.md §11 | §5.5 |
| Frontend framework | SRS: Next.js. SDS and code: React with Vite | React with TypeScript | CO-2 |

---

## Appendix D: Requirements not carried forward

### D.1 Removed or moved in this edition

| Requirement | What it was | Why | Source |
|---|---|---|---|
| FR1.8 | "Remember me" for 7 days | Farm computers are shared, and it conflicts with the inactivity timeout | AM C-05 |
| FR3.10 | Laboratory or site of each procedure | Merged into FR2.12 (reference data) | AM C-08 |
| FR5.19 | Re-scoring a prediction with later biomarkers | No P4, PAG or IFN-τ is recorded. On the roadmap until P4 is collected (idea §13) | AM C-02, A-14 |
| FR6.12 | Embryo viability estimate | No embryo images are linked to outcomes. On the roadmap (idea §13) | AM C-01, A-14 |
| FR6.13 | Similar-embryo search | Low value, and another model to maintain | AM C-07 |
| FR10.10 | Help text for export formats | Documentation, not system behaviour; moved to §2.8 | AM C-09 |
| FR11.1–FR11.3, UC-21 | A general decision-assistance agent | Large and risky; matching delivers most of the value. On the roadmap | AM C-04; owner (D4) |
| PER-7 | Filter results within 5 s | Merged into PER-2 | AM C-10 |
| v1.0 Appendix B | A hand copy of the 58 canonical fields | Replaced by a summary and the generated dictionary | AM C-12 |
| Questions in Urdu (AM B7-22) | Literature questions in Urdu | On the roadmap with the Urdu interface, after the pilot (idea §13) | ID §13 |
| Multi-organization requirements (AM B8-05, B8-06) | Users in several organizations; organization offboarding | One organization only | OD |
| Competitor comparison (AM A-11) | Named products in the idea | Removed from the idea by the owner | OD |

### D.2 Original-SRS requirements not carried forward (from v1.0)

| Original requirement | Reason |
|---|---|
| REL-1: 99.5% availability, 8 AM – 8 PM | The target is local deployment and demonstration. Reconsider for production hosting |
| REL-2: recovery from external API failures within 5 s | No external data APIs are in scope. REL-3 and CI-7 cover unavailable services |
| REL-4: offline caching of grades and predictions | Conflicts with server-side authorization. USE-12 keeps a local draft of an unsaved form instead |
| USE-1: register and view a demo dashboard within 60 s | Sign-up is for prospective clients and needs approval (FR1.12). The public results page needs no account (FR7.30) |
| USE-3: chatbot answers clinical queries within 3 s | The literature assistant runs on a local CPU model, which is slower. PER-6 and FR9.17 apply instead |
| USE-5: filter protocol reports within 3 interactions of an alert | Covered by FR7.4 and USE-8 |
| UI-6: drag-and-drop dashboard customization | Dashboards are role-specific (FR7.11) |
| UI-7: settings page for alert preferences | Notifications are in-application only (CI-9) |
| UI-8: an "Ovulite Assistant" chat window | Replaced by the literature assistant (Module 9); the general agent is on the roadmap |
| CI-1, CI-3, CI-6, CI-7: email or SMS notifications and reports | Email only for password reset and verification (CI-9); SMS out of scope |
| CI-5: a form capturing "all 39 required clinical variables" | Replaced by the canonical record, in which 6 fields are required |
| FR-7.5: real-time updates within 30 s | QC runs on demand (FR8.7); dashboards reflect stored records (FR7.12) |
| SEC-2: OAuth for external integrations | No external integrations are in scope |
| PORT-3: native mobile apps | Replaced by responsive web pages (PORT-3 in this document) |
| SI-1 (original): storage of "the 39-column dataset" | Replaced by the canonical record and the logical data model |

---

## Appendix E: Disposition of the amendments

Every row of [archive/AMENDMENTS_DRAFT.md](archive/AMENDMENTS_DRAFT.md) and where it went. Rows not listed under
"Not adopted or modified" were adopted as written.

### E.1 Part A: the project idea

| Row | Outcome | Where |
|---|---|---|
| A-01 Success measures | Adopted, modified to measure end-to-end traceability | idea §7; FR7.25, FR10.16 |
| A-02 Client reporting | Adopted, with a full history per client | FR2.51–FR2.60, FR10.14–FR10.16 |
| A-03 Frozen embryo bank | Adopted, with an explanation of freezing, storage and thawing | FR3.16–FR3.23; idea §4 |
| A-04 Embryos from outside the lab | Not adopted (rejected by the owner) | §1.2 |
| A-05 Field-friendly use | Adopted as responsive web pages and form drafts; Urdu on the roadmap | PORT-3, USE-12; idea §13 |
| A-06 Data completeness as a goal | Adopted, modified: data must be complete, validated and of the quality needed | FR7.25 |
| A-07 Fair use of staff data | Adopted: comparisons kept with fairness rules | FR7.27, FR8.17; idea §9 |
| A-08 Data ownership and consent | Adopted | FR10.13; idea §9 |
| A-09 Risks | Adopted | idea §12 |
| A-10 Validation with real users | Adopted | idea §7, §13 |
| A-11 Claims about named products | Not adopted: the competitor section was removed | idea |
| A-12 When things go wrong | Adopted | FR4.19, FR4.20, FR4.29, §3.12; idea §8.2 |
| A-13 Synchrony and CL side | Adopted | FR4.16, FR4.17; idea §4 |
| A-14 Viability and biomarker re-scoring to the roadmap | Adopted | FR5.19, FR6.12 (removed); idea §13 |
| A-15 Glossary terms | Adopted | §1.3; idea §15 |

### E.2 Part B: new requirements

| Section | Mapping (amendment → requirement) |
|---|---|
| B1 Animals and identity | B1-01 → FR2.27 · B1-02 → FR2.28 · B1-03 → FR2.29, FR2.7 · B1-04 → FR2.30, DR-26 · B1-05 → FR2.31, DR-25 · B1-06 → FR2.32 |
| B2 Laboratory | B2-01 → FR3.11, DR-4 · B2-02 → FR3.4, FR3.12, DR-35 · B2-03 → not adopted · B2-04 → FR3.16–FR3.23, FR4.13 · B2-05 → FR3.13 · B2-06 → FR3.15 · B2-07 → FR3.14 |
| B3 Veterinary / ET | B3-01 → FR4.15 · B3-02 → FR4.16 · B3-03 → FR4.17 · B3-04 → FR4.18 · B3-05 → FR4.19, FR3.7 · B3-06 → FR4.20, FR7.23, DR-18 · B3-07 → FR4.21 · B3-08 → FR4.22 · B3-09 → FR4.23, DR-7 · B3-10 → FR4.24 · B3-11 → FR4.25 · B3-12 → FR4.26 · B3-13 → FR4.27, FR4.10 · B3-14 → FR4.28, DR-5 · B3-15 → DR-7, FR2.18 |
| B4 Data entry and import | B4-01 → FR2.34, FR8.1 · B4-02 → FR2.35 · B4-03 → FR2.36 · B4-04 → FR2.37 · B4-05 → FR2.38, DR-27 · B4-06 → FR2.39 · B4-07 → FR2.40 · B4-08 → FR2.41, DR-28 · B4-09 → FR2.42 · B4-10 → FR2.43, SEC-8 · B4-11 → FR2.44 · B4-12 → FR2.45 |
| B5 Corrections and integrity | B5-01 → FR2.46 · B5-02 → FR2.47, DR-12, DR-34 · B5-03 → REL-8 · B5-04 → REL-9 · B5-05 → FR4.2 · B5-06 → SEC-14, FR1.14 · B5-07 → FR2.49, REL-10 · B5-08 → USE-12 |
| B6 Analytics correctness | B6-01 → FR7.21 · B6-02 → FR7.22 · B6-03 → FR7.23 · B6-04 → FR7.24 · B6-05 → FR7.25 · B6-06 → FR7.26 · B6-07 → FR7.27 |
| B7 AI edge cases | B7-01 → FR5.20 · B7-02 → FR5.21 · B7-03 → FR5.22 · B7-04 → FR5.23 · B7-05 → FR5.24, FR5.17, DR-21 · B7-06 → FR5.25 · B7-07 → FR6.14 · B7-08 → FR6.15 · B7-09 → FR6.16 · B7-10 → FR6.17 · B7-11 → FR6.18 · B7-12 → FR8.13 · B7-13 → FR8.14 · B7-14 → FR8.15 · B7-15 → FR8.16 · B7-16 → FR9.12 · B7-17 → FR9.13 · B7-18 → FR9.14 · B7-19 → FR9.15 · B7-20 → FR9.16 · B7-21 → FR9.17 · B7-22 → roadmap |
| B8 Security and access | B8-01 → FR1.20 · B8-02 → FR1.21, FR1.10 · B8-03 → FR1.19 (modified) · B8-04 → FR1.22 · B8-05 → not adopted · B8-06 → not adopted · B8-07 → FR10.11 · B8-08 → §2.3.2, FR7.32, FR7.27 · B8-09 → FR10.12 · B8-10 → SEC-15 |
| B9 Operations | B9-01 → REL-11 · B9-02 → REL-12, FR5.26, FR6.19 · B9-03 → REL-13 · B9-04 → PER-8 (modified) · B9-05 → DR-30 · B9-06 → MAINT-8, Appendix F · B9-07 → REL-14 |
| B10 Structure | B10-01 → §3.12 · B10-02 → §6.5 · B10-03 → Appendix F · B10-04 → AT-17–AT-56 · B10-05 → not included |

### E.3 Part C: removals and descoping

| Row | Outcome | Where |
|---|---|---|
| C-01 Remove viability | Adopted | FR6.12; roadmap |
| C-02 Remove biomarker re-scoring | Adopted | FR5.19; roadmap |
| C-03 Sweet spot by CL band until P4 | Adopted | FR7.13 |
| C-04 Module 11 to matching | Adopted (owner, D4) | §3.11 |
| C-05 Remove "remember me" | Adopted | FR1.8 |
| C-06 Replace self-registration with invitations | Modified: invitations for staff, approved sign-up for prospective clients | FR1.12, FR1.19 |
| C-07 Remove similar-embryo search | Adopted | FR6.13 |
| C-08 Merge laboratory sites into reference data | Adopted | FR2.12 |
| C-09 Move format help to documentation | Adopted | §2.8 |
| C-10 Merge PER-7 into PER-2 | Adopted | PER-2 |
| C-11 Reword MAINT-3 | Adopted | MAINT-3 |
| C-12 Shorten Appendix B | Adopted | Appendix B |

### E.4 Part D: fixes to the drafts

| Row | Outcome | Where |
|---|---|---|
| D-01 Split decision rule R4 | Adopted | §8.3 |
| D-02 Daily view limit of 1 year | Adopted | FR7.2 |
| D-03 Real versions and dates of earlier documents | Adopted (from the files' dates) | Revision history |
| D-04 Frozen embryo thawed before transfer | Adopted | FR3.20, FR4.2 |
| D-05 Sorted sex in semen type | Adopted | DR-7, FR3.3 |
| D-06 Blank heat observed is Unknown | Adopted | DR-29, FR2.18 |
| D-07 Define "flagged" | Adopted | §1.5 |
| D-08 QC "Info" severity | Adopted: the level is removed | FR8.3 |
| D-09 Transfer requires an active recipient | Adopted | FR4.3 |
| D-10 Embryo grade carries little information | Adopted | FR5.1 |

### E.5 Not adopted or modified

| Row | Outcome | Reason |
|---|---|---|
| A-04, B2-03 | Not adopted | External embryos rejected by the owner |
| A-11 | Not adopted | Competitor section removed by the owner |
| B8-03, C-06 | Modified | Prospective clients sign up with a reason and approval; staff come only from administrators |
| B8-05, B8-06 | Not adopted | One organization only |
| B9-04 | Modified | Capacity set for one organization |
| B7-22 | Roadmap | Urdu follows the pilot |
| B10-05 | Not included | Could-priority. Business rules stay with their requirements in each module's table |

### E.6 Requirements moved in version 2.1

Version 2.0 proposed two new modules. Version 2.1 withdraws them, and their requirements now belong to existing
modules. The withdrawn IDs (FR12.x, FR13.x) will never be reused.

| 2.0 ID | 2.1 ID | Requirement |
|---|---|---|
| FR12.1 | FR2.51 | Client register |
| FR12.2 | FR2.52 | Link records to their client |
| FR12.3 | FR2.53 | Orders |
| FR12.4 | FR2.54 | Order lines |
| FR12.5 | FR2.55 | Link embryos, transfers and inseminations to order lines |
| FR12.6 | FR2.56 | Order progress computed from records |
| FR12.7 | FR2.57 | Reported figures kept beside computed progress |
| FR12.8 | FR10.14 | Client report |
| FR12.9 | FR10.15 | Client history and sent report versions |
| FR12.10 | FR10.16 | Corrections after a report was sent |
| FR12.11 | FR2.58 | Visibility of order terms |
| FR12.12 | FR2.59 | Import of historical orders |
| FR13.1 | FR4.30 | Insemination cycle |
| FR13.2 | FR4.31 | Insemination details |
| FR13.3 | FR4.32 | Checks, losses and calvings after insemination |
| FR13.4 | FR4.33 | Insemination protocols and schedules |
| FR13.5 | FR4.34 | Insemination worklist |
| FR13.6 | FR4.35 | Insemination safety rule |
| FR13.7 | FR7.29 | Insemination rate, shown separately |
| FR13.8 | FR4.36 | Import of historical inseminations |
| FR13.9 | FR2.55 | Link inseminations to order lines |
| FR13.10 | FR5.16 | Inseminations never used for training |

---

## Appendix F: Configuration parameters

Each value is changed by a release (a constant in the code) or a deployment setting (an environment variable), as the last column says; "Not used yet" means the requirement that would use it is not built. None is changed on a screen. The application lists every value, its default and its value in use (Settings; `GET /admin/configuration`) and records each change the first time it starts with it (MAINT-8, migration 041). Values marked *proposed* need confirmation before release.

| Parameter | Default | Requirement | Changed by |
|---|---|---|---|
| Failed sign-ins before lockout | 5 | FR1.6 | A release |
| Lockout period | 15 minutes | FR1.6 | A deployment setting |
| Inactivity timeout | 30 minutes, with a warning 2 minutes before (DEC-91) | FR1.7 | A deployment setting |
| Minimum password length | 10 characters (fixed; changed only by a release) | FR1.9 | A release |
| Password-reset link lifetime | 60 minutes | FR1.10 | A release |
| Invitation lifetime | 7 days | FR1.19 | A release |
| Sign-in throttle | 10 failed attempts a minute per address and per username; an address that reaches it again within 15 minutes waits twice as long, up to 15 minutes; a username waits at most a minute (DEC-91) | FR1.22 | A deployment setting |
| General request rate limit | 120 requests a minute per client | SEC-12 | A deployment setting |
| Low-evidence group size | 20 transfers with a result (owner only) | FR7.7 | A release |
| Outsider suppression threshold | 20 transfers with a result (owner only) | FR7.32 | A release |
| Public results refresh | Daily | FR7.30 | A release |
| Daily trend view, maximum range | 1 year | FR7.2 | A release |
| Technician comparison minimum | 20 transfers with a result | FR7.27 | A release |
| Likelihood-band thresholds | 30% and 60% (*proposed*, OI-7) | FR5.4 | A release |
| High-uncertainty interval width | 30 percentage points | FR5.8 | Not used yet |
| Missing key inputs before refusing a prediction | 2 of CL size, embryo stage, fresh or frozen, protocol, heat day (*proposed*) | FR5.22 | A release |
| Monitoring window / baseline window | 30 days / 180 days | FR5.14 | A release |
| Minimum outcomes for monitoring figures | 20 | FR5.14 | A release |
| Drift thresholds | Brier score +0.05; ROC-AUC −0.05; input-shift test at the 5% level (*proposed*) | FR5.15 | A release |
| New outcomes before another retrain request | 20 | FR5.15 | A release |
| Prediction model served | The registry's serving version (FR5.23); a deployment setting pins another | FR5.3 | A deployment setting |
| Demonstration model | None (the demo stack names one, DEC-157) | FR5.3, FR11.12 | A deployment setting |
| Grading low-confidence threshold | 0.45 (the installed two-answer grader uses 0.60 from its own test, DEC-112) | FR6.4 | A deployment setting |
| Synchrony margin | 1 day | FR4.16 | A release |
| Expected PC1 window | 25 to 60 days after transfer | FR4.22 | A release |
| A second check of a pregnancy, asked about when earlier | From day 55 after transfer (*proposed*) | FR4.22 | A release |
| Unresolved recheck overdue after | 21 days | FR4.21 | A release |
| Stale embryo reservation after | 2 days | FR4.19 | A release |
| Matching shortlist | 5 recipients | FR11.8 | A release |
| Evaluation a match uses | at most 7 days before the day (*proposed*) | FR11.8 | A release |
| Default storage period for client embryos | 2 years (*proposed*, from the order sheets) | FR3.18 | A deployment setting |
| An embryo frozen while fresh | By day 9 after its IVF (*proposed*) | FR3.17 | A release |
| A fresh embryo transferred, asked about when later | By day 9 after its IVF (*proposed*) | FR4.13 | A release |
| A freezing recorded after its day | Within 7 days (*proposed*) | FR3.17 | A release |
| Storage-end reminder | 60 days before the end | FR3.21 | A release |
| A look's day, flagged when it does not fit | The days since the IVF date (day 0), exactly (*proposed*) | FR3.14 | A release |
| A frozen embryo transferred too soon, flagged | Fewer than 10 days after its OPU (*proposed*; fresh embryos go 7 to 9 days after OPU) | FR3.14 | A release |
| Usual IVM duration; outside it is flagged | 18 to 30 hours (*proposed*) | FR3.14 | A release |
| Insemination block on embryo transfer | 60 days without a later Open result (*proposed*) | FR4.35 | A release |
| Trend period incomplete while its outcomes may still arrive | A transfer from the last 60 days with no result (the first-check window); an IVF batch from the last 7 days not counted yet (fixed; changed only by a release) | FR7.22 | A release |
| Hold on a recipient recorded pregnant with no calving or loss | 300 days after the transfer (fixed; changed only by a release until the vet team confirms it, OI-21) | FR4.15 | A release |
| QC minimum observations for a run | 12 operator months | FR8.8 | A release |
| QC baseline period | Every month on record | FR8.15 | A deployment setting |
| QC known seasons | None declared | FR8.15 | A deployment setting |
| QC minimum cases per operator, batch or lot | 10 (*proposed*) | FR8.13 | A release |
| QC method settings (anomaly-detection contamination, EWMA weight, CUSUM limits, z-score threshold) | Documented with the QC configuration and recorded with each run | FR8.2 | A release |
| Literature generation time limit | 120 seconds | FR9.17 | A deployment setting |
| Image upload limit | 10 MB | FR6.1, SEC-8 | A release |
| Import file limits | 20 MB and 20,000 rows (*proposed*) | FR2.43, SEC-8 | A release |
| Image archive limit | 250 MB as uploaded and 1 GB expanded, each image within the image upload limit (*proposed*) | SEC-8 | A release |
| Time zone / first day of the week | Pakistan Standard Time / Monday | DR-30 | A deployment setting |
| Backup frequency, maximum data loss, restore time | Daily, 24 hours, 4 hours (*proposed*) | REL-13 | Not used yet |

---

## Appendix G: Open issues

| # | Issue | Assumed until decided | Who decides | Affects |
|---|---|---|---|---|
| OI-1 | Should approved viewers use the literature assistant? It uses only published papers, but it is an internal tool | Not offered | Owner | FR9.1, §2.3.1 |
| OI-2 | Inactivity timeout value | **Decided 12 November 2026: 30 minutes (DEC-91)** | Owner | FR1.7 |
| OI-3 | Can the researcher role ever be given to someone outside the programme? | No; outside partners get anonymized exports (FR10.13) | Owner | §2.3 |
| OI-4 | 22 of the 41 historical inseminations have no recorded result ([the list](review/insemination_results_needed.csv)). 18 of those 22 name no sire or technician (11 show only a "GnRH+AI" step, 7 an AI step with a time), so some may not have taken place | **Decided 15 November 2026 (DEC-96):** the 18 are removed (no other record of the same cow that day), with AI-001 (a result and no insemination); 4 results (AI-030, AI-033, AI-034, AI-035) stay "no result" until supplied | Owner (decided); the programme supplies the 4 | FR4.36 |
| OI-5 | 46 imported transfers were pregnant at PC1 and not at PC2, 44 with no loss written: losses or recording errors? | Review flags, not counted as losses | Vet team | FR4.24, FR2.48 |
| OI-6 | How pooled OPU sessions count in per-donor statistics | **Decided 14 November 2026 (DEC-94):** counted for each donor, flagged as pooled | Owner (decided) | FR3.9, FR3.12 |
| OI-7 | Likelihood-band thresholds | 30% / 60% | Owner, after calibration is known | FR5.4 |
| OI-8 | When model training moves from the cleaned CSV export to the system's own records | Not yet; retraining needs owner approval anyway (AIG-11) | Owner | DR-24 |
| OI-9 | In a loss recorded as "Abort 152 days", is the number gestation days or days since transfer? | Kept as recorded text; no gestation computed | Vet team | FR4.9, DR-31 |
| OI-10 | Who may grade embryos: v1.0 allowed vets; current permissions allow only embryologists and administrators | Embryologists and administrators | Owner | §2.3.1 |
| OI-11 | Bulk-import rights: this SRS keeps administrators and data managers; current permissions also allow lab and ET staff | Administrators and data managers | Owner | FR2.26 |
| OI-12 | Exact content of the viewer results page | The list in FR7.31 | Owner | FR7.31 |
| OI-13 | The canonical record definition in code needs the changes in Appendix B | Pending | Team | Appendix B |
| OI-14 | Default storage period for client embryos, and the insemination block period | 2 years; 60 days | Owner with vet team | FR3.18, FR4.35 |
| OI-15 | Collecting P4 and CL blood flow routinely | Optional fields; encouraged by the completeness view | Owner with vet team | FR4.1, FR7.13, FR7.25 |
| OI-16 | Export formats beyond CSV and PDF | CSV and PDF only | Owner | FR10.2 |
| OI-17 | Capacity figures and backup targets | The proposed values in PER-8 and REL-13 | Owner | PER-8, REL-13 |
| OI-18 | Six clients may be the same as another client | Kept separate and flagged | Vet team with administrator | FR2.51 |
| OI-19 | What a grading model must answer and reach before it is installed. The owner's target is 75 to 80%. On the 482 published images the best model reached about 60 to 64% on three grades (63.9% on 72 locked images, range 52.4 to 74.0%), and 77 to 83% on poor against usable, if the vet team confirms that grades 1 and 2 both count as usable. See the [dataset card](dataset/external/rocha2017_bovine_blastocyst/DATASET_CARD.md) | The owner, 25 November 2026: grades 1 and 2 are both usable, so the grader answers poor or usable (DEC-112, DEC-156). The vet team confirmed it on 2 December 2026 | Owner with vet team | FR6.3, FR6.19 |
| OI-20 | Whether and when the lab photographs embryos. Only an AI grade needs a photo; records, pregnancy estimates and the embryo description (FR6.20) work without one | Optional; a photo is taken where the lab can | Owner with the lab | FR6.1, FR6.20, HI-3 |
| OI-21 | How long a recipient recorded pregnant, with no calving or loss recorded, stays unavailable. In the imported records (12 November 2026) the latest transfer of 206 recipients is recorded Pregnant with no calving or loss, and one calving is recorded in all; without a limit all 206 would be refused for good. With 300 days, 111 are refused and 95 are accepted with a notice | 300 days after the transfer, then a notice (DEC-87) | Vet team | FR4.15 |
| OI-22 | 30 imported transfers (ET 267 to 303) record a frozen embryo transferred 9 days after its OPU, too soon to have been frozen and thawed (FR3.14): fresh embryos recorded as frozen, or a wrong OPU or transfer date? And are the proposed FR3.14 thresholds right for this laboratory (a look's day counted from the IVF date as day 0; frozen at least 10 days after OPU; IVM 18 to 30 hours)? | Flagged, kept as recorded | Vet team and the laboratory | FR3.14, DEC-119 |

Resolved since v1.0: the role model (v1.0 OI-1, by FR1.3 and the owner's decisions), Module 11 scope (v1.0 OI-3, by
the owner's decision D4), and the viability estimate (v1.0 OI-4, moved to the roadmap).
