# Ovulite: the project idea

| | |
|---|---|
| **Status** | Current. This is the single source of truth for what Ovulite is, why it exists and who it is for. |
| **Version** | 2.7, 20 December 2026 (matching, order tracking and learning from outcomes are built). 2.6, 25 November 2026 |
| **Replaces** | The earlier idea draft (22 October 2026), and the idea sections of the original SRS and of the 60% report. The old documents are in [archive/](archive/). |
| **Detail** | What the system must do, requirement by requirement, is in [SRS.md](SRS.md). |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation): a change is made in every document it affects, at the same time, and logged there. |

> **In one paragraph.** Ovulite is a web platform for running a cattle IVF and embryo-transfer programme. Today
> the programme's history lives in a 38-sheet workbook and in client reports typed up by hand: 931 embryo
> transfers on 11 farms for 35 clients between May 2025 and May 2026, of which 28.6% were pregnant at the first
> check. Ovulite replaces this with one connected record that follows each embryo from the donor's egg
> collection, through the lab and the frozen embryo bank, into a recipient cow, and on to the pregnancy checks
> and calving. On that record the lab and field teams get their daily worklists, clients get order progress and
> reports built from the same data, and staff get performance figures that call a difference real only when the
> numbers support it. Ovulite also offers AI assistance (a pregnancy-likelihood estimate, embryo-grading support,
> lab-quality warnings and a literature assistant that cites its sources), and each tool states how far it can
> be trusted. People outside the programme can see the programme's real results without seeing any private
> record. Ovulite supports veterinarians and embryologists. It never decides for them.

---

## Contents

1. [At a glance](#1-at-a-glance)
2. [The problem](#2-the-problem)
3. [Why it matters for us](#3-why-it-matters-for-us)
4. [Background: how cattle IVF, embryo transfer and insemination work](#4-background-how-cattle-ivf-embryo-transfer-and-insemination-work)
5. [The idea](#5-the-idea)
6. [Who it is for](#6-who-it-is-for)
7. [Goals, and how we will know they are met](#7-goals-and-how-we-will-know-they-are-met)
8. [Journeys](#8-journeys)
9. [Principles](#9-principles)
10. [Scope](#10-scope)
11. [The data we start from](#11-the-data-we-start-from)
12. [Challenges and risks](#12-challenges-and-risks)
13. [Where the idea is heading](#13-where-the-idea-is-heading)
14. [Open questions](#14-open-questions)
15. [Glossary](#15-glossary)
16. [Related documents](#16-related-documents)

---

## 1. At a glance

| | |
|---|---|
| **Name** | Ovulite |
| **Full title** | Ovulite: AI-Driven Embryo Success Prediction and Reproductive Intelligence System for Cattle |
| **Domain** | Cattle (bovine) in-vitro fertilization (IVF), embryo transfer (ET) and artificial insemination |
| **What it is** | A secure, responsive web platform for record keeping, workflow, client reporting, analytics and AI-assisted decision support |
| **Built from** | The real records of a working IVF/ET programme in Pakistan |
| **Used by** | Embryologists, veterinarians and ET staff, administrators and researchers inside the programme; prospective clients outside it |
| **Organization model** | One organization: the programme itself. Farms and clients are records inside it. |
| **Context** | Final-year project, BS Data Science (2023–2027), COMSATS University Islamabad |
| **Team** | Eman Malik (CIIT/SP23-BDS-012), Inshal Zafar (CIIT/SP23-BDS-021) |
| **Supervisor** | Dr. Nusrat Shaheen |

---

## 2. The problem

An IVF and embryo-transfer programme runs a long chain of steps:
1. select donor cows and collect their eggs;
2. mature and fertilize the eggs in a lab, and grow embryos;
3. freeze some embryos and store them;
4. prepare recipient cows with hormone schedules;
5. transfer the embryos;
6. check for pregnancy weeks later;
7. report results to the clients who ordered them.

Lab embryologists, field veterinarians, ET technicians and the office each handle different steps. In our
programme, seven things go wrong.

| # | Problem | What it looks like in our own records |
|---|---|---|
| P1 | **Records are scattered and inconsistent.** | Lab sheets, transfer sheets, order sheets and client reports are kept separately. 86 donor tags were stored as dates by the spreadsheet. Recipient tags 4, 8 and 13 each belong to two different cows on two farms. A pregnancy cannot reliably be traced back to the egg collection it came from. |
| P2 | **Outcomes are lost after the first check.** | 46 transfers were pregnant at the first check and not at the second, and for 44 of them no loss is written anywhere. 12 of the 13 recorded pregnancy losses and all 10 recorded calvings have no date. |
| P3 | **Judgement is subjective.** | Embryos are graded by eye, and almost every embryo in the farm records carries the same grade. Whether a recipient is ready rests on one person's reading of an ultrasound. |
| P4 | **Performance is not monitored.** | When a culture-medium batch goes bad or a technician's results slip, it is noticed late, if at all. |
| P5 | **Choices are not evidence-based.** | Which hormone protocol works, and which donor and sire pairs produce pregnancies, are answered from memory. The published research is not at hand. |
| P6 | **Client work is manual.** | 20 client orders for 350 pregnancies are tracked in separate sheets. 9 client pregnancy reports (189 lines) were assembled by hand, and some disagree with the transfer register. |
| P7 | **The data cannot yet support learning.** | Progesterone (P4) is never recorded, and body condition and CL measurements are often missing. The first pregnancy model trained on these records performed no better than chance. |

Every failed transfer wastes an embryo, a recipient's cycle, hormones, vet time and some of the client's trust.
The programme loses money and cannot see why.

---

## 3. Why it matters for us

- **Failure is the usual outcome.** At the first pregnancy check, 656 of the 919 transfers with a result (71%)
  were not pregnant. That is normal for the technique, but it means small, real improvements in recipient
  selection, embryo handling or protocol choice are worth finding. Telling them apart from noise needs
  connected, honest records.
- **The work has outgrown spreadsheets.** In just over a year the programme recorded 931 transfers, 1,351
  recipient treatment cycles, 163 lab sessions, 57 insemination records and 20 client orders. Keeping these
  consistent by hand is no longer possible.
- **The programme sells pregnancies to clients.** An order is for a number of confirmed pregnancies, often
  with leftover embryos stored for the client for up to two years. The client's question is "how far along is
  my order?", and today it is answered by hand.
- **Prospective clients judge us on results.** A farm deciding whether to work with the programme should be
  able to see its real performance, honestly stated, without seeing anyone else's private records.
- **Local practice is not served by existing tools.** Cattle IVF and embryo transfer are growing in Pakistan.
  The tools that exist are built mainly for herd management, not for embryo-level IVF/ET work as local
  programmes run it.
- **Clean records come first.** No analysis or AI can be trusted until the records are linked and checked.
  Building that record is part of this project, not a step before it.

---

## 4. Background: how cattle IVF, embryo transfer and insemination work

```
 DONOR COW (genetically valuable)                         RECIPIENT COW (surrogate mother)
 ──────────────────────────────                          ────────────────────────────────
 1. Egg collection (OPU): eggs (oocytes) are              A. Synchronization: a hormone schedule
    drawn from the donor's ovaries                           lines her cycle up with the embryo's age
          │                                                           │
 2. Maturation (IVM): eggs mature in the lab              B. Check-up on the day: the vet scans her
          │                                                  ovary for a corpus luteum (CL), notes its
 3. Fertilization (IVF) with a SIRE's semen                  side and size, and judges her condition
          │                                                           │
 4. Culture: the embryo grows for about 7 days                        │
    and is staged and graded                                          │
          │                                                           │
 5. Transferred fresh ─────────────────────────────────► C. EMBRYO TRANSFER into the uterine horn
    or frozen and stored in the embryo bank,                   on the same side as the CL
    then thawed on the day ────────────────────────────►            │
                                                     D. First pregnancy check (PC1), about a month later:
                                                        Pregnant / Open (not pregnant) / Recheck
                                                                    │
                                                     E. Second check (PC2), then pregnancy loss or calving
```

**Synchrony and the CL side.** An embryo can only survive in a uterus at the matching stage of the cycle. A
day-7 embryo needs a recipient about seven days after heat, give or take about a day. Synchronization
protocols are hormone schedules (GnRH, prostaglandin, progesterone devices such as a CIDR) that bring the
recipient to that point on a planned date. On the day, the vet looks for a corpus luteum (CL), the structure
on the ovary left after ovulation. A CL of good size shows the recipient is ready. The embryo is placed in the
uterine horn on the same side as the CL.

**Fresh and frozen embryos.** An embryo is transferred fresh on the day it is ready, or frozen for later. A
frozen embryo is kept in a labelled straw, held on a cane inside a canister, in a liquid-nitrogen tank at about
−196 °C. Before transfer the straw is thawed and the embryo is placed in the recipient in the same way as a
fresh one. Embryos left over from a client's order can stay in storage for the client for a limited time.

**Artificial insemination, for comparison.** Insemination places a chosen bull's semen directly in a cow's
uterus at the right point in her cycle. The cow carries a calf from her own egg. No lab is needed, and the
same kinds of hormone schedule are used. It is the everyday way cattle are bred, and it is cheaper.
Embryo transfer is the premium service: it multiplies the calves of an elite donor by using other cows as
carriers. The programme offers both. In this project "AI" means artificial intelligence, so insemination is
always written out in full.

The programme cares about three questions:

- **Before a transfer:** given this embryo and this recipient, today, how likely is a pregnancy?
- **After the results:** why did our pregnancy rate change, and what should we do differently?
- **For each client:** how far along is the order, and what happened to every embryo and recipient in it?

---

## 5. The idea

Ovulite turns the scattered, subjective chain into **one connected, traceable, data-driven system**. It is
both a **system of record** and a **decision-support tool**, and it is honest about how far each of its numbers
can be trusted.

### What Ovulite offers

**Core** means needed for Ovulite to do its job. **Experimental** means offered with its limits stated, until the
data supports more. **Later** means in scope, but after the core.

| # | Capability | What it means | Stage |
|---|---|---|---|
| C1 | **One connected case record** | Donors, sires, recipients, egg collections, lab batches, embryos, transfers, inseminations, pregnancy checks, losses and calvings are each stored once and linked. Anyone with permission can follow a pregnancy back to its embryo, lab batch and egg collection. | Core |
| C2 | **Laboratory workflow** | Egg collection, maturation, fertilization, culture, staging, grading and freezing are recorded step by step, with the number of eggs or embryos at each step. | Core |
| C3 | **Frozen embryo bank** | Where each frozen embryo is stored (tank, canister, cane, straw), who owns it, when it was frozen and thawed, and when its storage period ends. | Core |
| C4 | **Field workflow with safety checks** | Synchronization schedules, recipient assessment, transfers, pregnancy checks, losses and calvings, driven by worklists of what is due. Ovulite refuses impossible records: an embryo transferred twice, a transfer dated in the future, or an embryo given to a recipient who is pregnant or awaiting a check. | Core |
| C5 | **Insemination records** | Each insemination and its pregnancy check, in the cow's history. A cow that may be pregnant from an insemination cannot receive an embryo. Insemination has its own pregnancy rate, never mixed with the ET rate. | Core |
| C6 | **Clients, orders and client reports** | Each client's orders (pregnancies ordered, donor and sire pairings, who supplies what), progress computed from the records, and the client's pregnancy report produced from the same data. No billing or payments. | Core |
| C7 | **Data intake and quality** | Typed-in records and imported spreadsheets go through the same checks. Every record keeps its source. Open questions in the data are flagged for the vet team to resolve, and a completeness view shows which important measurements are missing and how often. | Core |
| C8 | **Analytics for staff** | Pregnancy rates, trends, a funnel from egg to pregnancy, and comparisons by protocol, donor, sire, breed, farm and technician. A difference is marked real only when its 95% interval supports it. | Core |
| C9 | **Public results and prospective clients** | A public page shows the programme's real results as totals. A prospective client sends a message that the office turns into a client and an order, and a client follows their order with a tracking ID (DEC-171, DEC-191). No account is needed. | Core |
| C10 | **Pregnancy-likelihood estimate** | An estimate for a planned transfer, requested from the transfer itself so it can later be compared with the outcome. Shown with its limits. | Experimental |
| C11 | **Embryo-grading assistance** | A suggested grade from a microscope image, as a second opinion for the embryologist. It says when an image is outside what it can assess. After the models are trained, staff can also ask for a description of one embryo, written only from its saved records and model results. | Experimental |
| C12 | **Lab quality warnings** | Early warnings when a lab measure or an operator's results drift from normal, with each alert acknowledged and resolved by a person. | Core |
| C13 | **Literature assistant** | Questions answered from a collection of openly licensed papers on cattle reproduction. Answers cite the passages they rely on, or say plainly that the papers don't answer the question. | Core |
| C14 | **Accountability and security** | Every change records who made it and when. People see only what their role allows. Outsiders never see private records. | Core |
| C15 | **Embryo–recipient matching** | For a given embryo, a ranked list of suitable recipients with the reasons, for the vet to accept or reject. It ranks only with a model that does better than chance; without one it lists the recipients and their records (DEC-152). | Experimental |

Every screen works in a browser on a desktop, tablet or phone.

### What sets it apart

- **Embryo-level, end to end.** Lab work, storage, transfers, outcomes and client orders live in one traceable record.
- **AI tied to real cases.** Estimates and grades are stored with the case, so they can be checked against what happened.
- **Honest by design.** Every statistic and AI output shows its limits. Nothing is shown as more certain than the data allows.
- **Built for local practice.** It starts from the records, orders and workflows of a Pakistani IVF/ET programme.

---

## 6. Who it is for

### Inside the programme

| User | Role in the system | What they do in Ovulite | What they cannot do |
|---|---|---|---|
| **Embryologist / lab team** | `embryologist` | Record each lab step, keep the embryo inventory and the frozen bank, get a second opinion on grades, watch lab quality, ask for a pregnancy estimate when choosing between freezing and transferring, choose the culture media. **The central role**: the embryologist knows the animals, the embryos and the IVF work (DEC-82) | Record transfers or pregnancy results; see programme analytics; manage users |
| **Veterinarian / ET team** (including ET technicians) | `veterinarian` | Run synchronization schedules, assess recipients, record transfers and inseminations, record pregnancy checks, losses and calvings, see the pregnancy estimate for a transfer, and every transfer report | Record or see lab work (OPU, culture, freezing, grading): it belongs to the lab (DEC-82); see programme analytics; manage users |
| **Administrator** | `admin` | Everything staff can do, plus users and approvals, imports, client orders and reports, resolving data issues with the vet team, and the audit trail. Can open the application as any role to see what that role sees, and sees public-page visits as counts, with a visitor's name only if they agree (DEC-82) | — |
| **Researcher / analyst** (internal staff only) | `researcher` | Study results (protocols, donors and sires, outcome factors, what changed), check how well the AI performs, use the literature assistant, export data for analysis | Create or change any record; run a prediction; manage users; read the audit trail |

The system stores two names for the administrator role, `admin` and `organization_admin`. They mean the same thing.

### Outside the programme

| User | How they get in | What they see |
|---|---|---|
| **Public visitor** | No account | A public results page: transfers performed, the pregnancy rate at the first check with the counts behind it, a monthly trend, fresh vs frozen embryos, and the number of farms served. A form takes their question, with name, email and number; an administrator answers by WhatsApp or email (DEC-150). A client types their tracking ID and sees their order's stages and counts (DEC-191) |
| **Prospective client (viewer)**, where sign-up is open (closed since 25 November, DEC-150) | Signs up with name, email, phone, farm or business, and a reason for signing up. An administrator approves or rejects the request. | Everything on the public page, plus the rate at the second check and recorded pregnancy losses, trends over a chosen period, and the same figures by recipient breed. A "Request a consultation" button notifies an administrator. |

A viewer is external, so Ovulite does not trust them with the programme's data. They see a small set of
outcome figures, all totals, and **never**:

- any individual record: animal tags, transfers, inseminations, case histories;
- lab data of any kind: egg collections, lab batches, embryo production, the embryo bank, quality control;
- client names, orders, prices or any figure for one client;
- donor and sire identities or pairings;
- staff names or per-technician figures;
- protocol comparisons, AI tools, data issues, the audit trail, or exports.

Any group with fewer than 20 transfers with a result is hidden from outsiders, so no client can be identified
from a small group.

### People who rely on Ovulite without using it

| Who | What they need |
|---|---|
| **Client farms** | Accurate order progress and pregnancy reports for their animals |
| **The programme's owner and management** | A true picture of results, workload and open issues |
| **The vet team, as domain authority** | Answers the questions the data raises, such as a possible duplicate sire or a pregnancy lost between checks |
| **Supervisor and examiners** | Evidence that the system works and that its AI is evaluated honestly |
| **Research partners** | Anonymized data only, shared with the programme's consent |

---

## 7. Goals, and how we will know they are met

### Goals

| # | Goal |
|---|---|
| 1 | Keep all reproductive records (animals, lab work, embryos, transfers, inseminations and outcomes) in one place, with consistent identifiers |
| 2 | Make every embryo traceable from egg collection to the recipient's final outcome |
| 3 | Know where every frozen embryo is, who owns it and what happened to it |
| 4 | Support the field work: synchronization, recipient assessment, transfer and pregnancy follow-up |
| 5 | Track client orders and produce client reports from the records |
| 6 | Give clear analytics on lab efficiency, transfer outcomes and reproductive performance, without overstating differences |
| 7 | Estimate pregnancy likelihood before a transfer, as experimental decision support |
| 8 | Assist embryo grading from microscope images |
| 9 | Detect unusual lab or operator performance early |
| 10 | Put published evidence within reach of the people making decisions |
| 11 | Show outsiders the programme's real results without exposing private data |
| 12 | Protect the data with roles, approval of outside accounts and a full audit trail |
| 13 | Rank recipients for a given embryo, with the vet deciding |

### How we will know

No measure here promises a higher pregnancy rate. Each baseline comes from the imported records, and each
target is set with the vet team.

| Measure | What is counted |
|---|---|
| **End-to-end traceability** | Share of transfers whose embryo links to an egg collection and lab batch, whose recipient has a first-check result, and which have a final outcome (second check, loss, calving or lost to follow-up) |
| **Completeness** | Share of transfers with CL size, body condition, heat observation and P4 recorded |
| **Data quality** | Import errors, duplicates, open data questions, and the time taken to resolve one |
| **Timeliness** | Share of pregnancy checks recorded within a set number of days of falling due |
| **Client reporting** | Time to produce a client report, and corrections needed after it is sent |
| **AI honesty** | Share of predictions linked to a transfer with a known outcome, and how well calibrated they are on those |
| **Adoption** | Feedback from the programme's staff in a pilot, before wider use |

---

## 8. Journeys

### 8.1 One case, from donor to outcome

1. A **donor cow** has eggs collected. The lab records how many eggs were recovered and their quality.
2. The eggs are **matured and fertilized** with a chosen **sire's** semen. The lab records each batch and how
   many eggs progress at each step.
3. The **embryos** are staged and graded. The embryologist can ask Ovulite for a second opinion on the grade
   from a microscope image. Each embryo is kept for a fresh transfer or frozen into the embryo bank.
4. Meanwhile a **recipient cow** follows a synchronization schedule, and Ovulite lists each step when it falls due.
5. On the day, the vet assesses the recipient: CL side and size, body condition, heat.
6. The vet picks an available embryo. A frozen embryo is thawed first, and the thaw is recorded. From the
   transfer, the vet can ask how likely a pregnancy is. The vet records the **transfer**, and the embryo is now
   marked as used.
7. About a month later the vet records the **first pregnancy check**. A Recheck stays open until a later check
   settles it.
8. A **second check**, and later a **loss** or **calving**, close the case.
9. The outcome flows into the **dashboards, the client's order and report**, and the evaluation of the AI.
10. At any time, anyone with permission can open the case and see its **whole history**, including who changed
    what and when.

### 8.2 When things go wrong

Failed journeys are recorded too, because they are some of the most useful data the programme has.

| Situation | What Ovulite records |
|---|---|
| The recipient is not ready on the day (no CL, wrong cycle day) | No transfer, and the reason. The recipient can be scheduled again. |
| A transfer is cancelled | The reason. The embryo goes back to stock or is recorded as discarded. |
| The recipient is sold, dies or cannot be checked | "Lost to follow-up". This is not "Open", and it is left out of the pregnancy rate. |
| A Recheck never settles | It stays open and is listed for follow-up. |
| Pregnant at the first check, not at the second | Flagged as a possible loss between checks, until the vet team confirms what happened |
| Abortion or stillbirth | A dated loss or calving record |
| Someone tries to transfer an embryo that was already used | Refused |

### 8.3 A client order

1. A client orders a number of confirmed pregnancies and agrees who supplies the donor, the semen and the recipients.
2. The order's donor and sire pairings guide the lab's work.
3. Embryos produced for the order are transferred or frozen. Frozen ones are stored for the client.
4. Each transfer's pregnancy checks count toward the order.
5. At any time Ovulite shows the order's progress: pregnancies confirmed, pending and still to deliver, and
   embryos in storage with their storage end dates.
6. The client's report is produced from the same records.

### 8.4 A prospective client

1. A farm manager finds Ovulite and opens the **public results page**.
2. They **ask a question** there, with their name, email and number; an administrator answers by WhatsApp or email
   (DEC-150). The steps below apply only where sign-up is opened: to see more, they **sign up** and say why.
3. An administrator reads the reason and **approves or rejects** the request.
4. Once approved, the **viewer** sees the extra results described in section 6, and nothing private.
5. If they want to work with the programme, they **request a consultation**, and an administrator follows up.

---

## 9. Principles

1. **Support, don't replace, professionals.** Ovulite informs veterinarians and embryologists, and they make
   the decisions. It never takes a clinical action on its own.
2. **Never overstate certainty.** If a number cannot be computed honestly, Ovulite says so instead of showing
   it. A small difference between groups is shown as "no clear difference", not as a finding. This applies
   equally to what outsiders see.
3. **Trace everything.** Every record shows where it came from, and every change shows who made it.
4. **Never invent data.** A missing measurement or outcome stays missing. It is not guessed, and it is not
   shown as zero. A blank field means unknown, not no.
5. **Protect the data.** Staff see what their role allows. Outsiders see totals only, never a private record.
   Case data is never sent to the literature assistant's language model.
6. **Use only sources that may be used.** The research collection holds only openly licensed papers, and every
   answer shows its sources.
7. **The programme owns its data.** A client's data is used for research only with that client's consent, and
   anything shared outside the programme is anonymized.
8. **Use staff performance data fairly.** Comparisons between technicians exist to improve the process. They are
   adjusted for case mix, shown only to administrators and researchers, worded as "worth reviewing", never as
   blame, and never shown outside the programme.

---

## 10. Scope

| In scope | Out of scope |
|---|---|
| Records and workflow from egg collection to pregnancy outcome and calving | Replacing veterinary judgement or making treatment decisions |
| The frozen embryo bank | Connecting to lab equipment, ultrasound machines or sensors |
| Insemination records and their pregnancy checks | Genomics and genetic evaluation |
| Clients, client orders and client reports | Billing, payments and finance |
| Import of historical records, with checks, source tracking and review of open questions | General herd management, milk yield and feedlot operations |
| Dashboards, analytics and research comparisons for staff | Species other than cattle |
| A public results page, visitors' messages and order tracking without an account | Embryos from outside the programme's own lab (purchased, imported or flushed): one can be recorded and transferred, but that laboratory's work is not followed (DEC-132) |
| Experimental AI: pregnancy likelihood, embryo grading, lab-quality warnings | More than one organization |
| A literature assistant over openly licensed papers | A native mobile app (the web pages are responsive instead) |
| Roles, approval of outside accounts and a full audit trail | A general-purpose AI agent |
| Reports and data export for staff | |
| Embryo–recipient matching with recommendations | |

---

## 11. The data we start from

The programme's master workbook (`dataset/ET Summary.ods`, 38 sheets) has been structured into
[OVULITE_DATASETS](../OVULITE_DATASETS/README.md) and imported into the development database. These are its
contents as of 22 May 2026, the last transfer date in the workbook.

| Records | Count | Note |
|---|---|---|
| Embryo transfers | 931 | 1 May 2025 to 22 May 2026 |
| First-check result | 919 transfers | 263 pregnant (28.6%) |
| Farms / clients | 11 / 35 | |
| Recipients / donors / sires | 629 / 385 / 43 | |
| Recipient treatment cycles | 1,351 | Up to four treatment steps each |
| Lab sessions (egg collection and IVF) | 163 | From four lab sheets |
| Client orders | 20 | 350 pregnancies ordered, 379 donor and sire pairing lines |
| Client pregnancy reports | 9 | 189 lines, linked to the transfer register |
| Insemination records | 57 | 41 inseminations, 19 with a recorded result; the missing results are being added by hand |
| Pregnancy losses / calvings | 13 / 10 | 12 losses and all 10 calvings undated |
| Transfers with open data questions | 136 | Imported as review flags, not resolved |

For embryo grading, the farm records cannot teach a model, because nearly every embryo carries the same grade.
Ovulite instead uses a published set of 482 expert-graded bovine blastocyst images (Rocha et al., 2017,
*Scientific Data*, released into the public domain). They are *Bos indicus* embryos from another study, while most of
the programme's donors are Holstein Friesian, so a model's results on them may not carry over. Tested on 5 November
2026, the best model matched the experts' majority grade on about 60 to 64% of images, and told poor from usable on 77
to 83%. The target of 75 to 80% on three grades is not met, and no model is installed yet.

---

## 12. Challenges and risks

| Challenge or risk | How the idea handles it |
|---|---|
| **Small data.** About a thousand transfers a year is enough to keep good records and see large effects, but not to train an accurate predictor. The first model performed no better than chance. | Pregnancy estimates are labelled experimental and always shown with their limits. A model is retrained only with the owner's approval. |
| **Missing measurements.** P4, CL blood flow and body condition are rarely recorded. | The completeness view shows the gaps, so the programme can start collecting them. |
| **Grading labels.** Farm grades carry almost no information, and experts disagree on grades. | Grading learns from an expert-labelled public set, and says when an image is outside what it can assess. |
| **Over-trust in AI.** | Every AI output states its limits, and no invented confidence intervals. The professional decides. |
| **Wrong data entry.** | Safety checks refuse impossible records, dates are bounded, and doubtful records are flagged for review. |
| **Patchy internet on farms.** | Responsive pages that work on a phone. A form does not lose its contents if the connection drops. |
| **Outsiders seeing private data.** | Outsiders get totals only, with small groups hidden, and every outside account is approved by an administrator. |
| **Misuse of staff performance data.** | Principle 8. |
| **Biology is variable.** | No tool can guarantee a pregnancy. Estimates are for weighing options, not promises. |

---

## 13. Where the idea is heading

| Direction | When it becomes possible |
|---|---|
| **Embryo–recipient matching** with recommendations and their reasons | Built (DEC-152). Its ranking helps once a model does better than chance on the programme's own records |
| **Learning from outcomes:** compare every estimate with what happened, track the AI's performance over time, retrain when evidence builds up | Built (DEC-145); it fills as estimates are requested from transfers |
| **Revising estimates as results arrive**, for example when a P4 value is recorded | Once P4 is collected |
| **Embryo viability scoring** from images | Once embryo images are linked to pregnancy outcomes |
| **A client portal**, where a current client sees their own animals and orders | After client orders and reports are in place |
| **A pilot** with the programme's staff, measuring the signs in section 7 | Once the core workflows are complete |
| **An Urdu interface** for field staff | After the pilot |
| **Deeper lab monitoring:** recovery, maturation and embryo yield per batch, medium and operator | As lab records fill in |
| **Richer data** from research partners who can share anonymized records | When a partnership is agreed |

---

## 14. Open questions

The full list of questions waiting for a decision is in [DECISIONS.md §9](DECISIONS.md#9-waiting-for-a-decision).

| Question | Assumed until decided | Who decides |
|---|---|---|
| Should approved viewers be able to use the literature assistant? It uses only published papers, but it is an internal tool. | Not offered | Owner |
| Can the researcher role ever be given to someone outside the programme? | No. Outside partners receive anonymized exports prepared by an administrator. | Owner |
| The 22 inseminations without a recorded result | Results to be supplied by the programme and added by hand | Programme |
| The 46 transfers pregnant at the first check and not at the second: losses, or recording errors? | Flagged, not counted as losses | Vet team |

---

## 15. Glossary

| Term | Meaning |
|---|---|
| **IVF** | In-vitro fertilization: eggs fertilized with semen in the lab |
| **ET** | Embryo transfer: placing an embryo into a recipient cow |
| **OPU** | Ovum pick-up: collecting eggs from a donor cow's ovaries |
| **Oocyte** | An egg cell |
| **IVM** | In-vitro maturation of eggs before fertilization |
| **Blastocyst** | An embryo at about day 7, ready to transfer or freeze |
| **Embryo stage / grade** | Standard IETS codes for an embryo's development and quality. Grade 1 is best. |
| **Donor** | A genetically valuable cow that supplies the eggs |
| **Sire** | The bull whose semen is used |
| **Sexed semen** | Semen sorted so that most calves are of one sex, usually female |
| **Recipient** | The cow that carries the embryo |
| **Fresh / frozen** | An embryo transferred straight from culture, or frozen and thawed later |
| **Straw, cane, canister, tank** | How a frozen embryo is stored: in a straw, on a cane, in a canister, in a liquid-nitrogen tank |
| **Thaw** | Warming a frozen embryo before transfer |
| **Synchronization protocol** | A hormone schedule that brings a recipient to the right point of her cycle on a planned date |
| **Synchrony** | How closely the recipient's cycle day matches the embryo's age |
| **Heat** | The time a cow is ready to breed, around ovulation |
| **CL (corpus luteum)** | A structure on the ovary left after ovulation. Its presence and size show readiness. |
| **CL side (ipsilateral)** | The embryo goes in the uterine horn on the same side as the CL |
| **P4** | Progesterone, a hormone measured in the blood |
| **BCS** | Body condition score: how well-conditioned a cow is, usually on a 1–5 scale |
| **Artificial insemination (insemination)** | Placing a bull's semen directly in a cow's uterus. Written out in full, because "AI" means artificial intelligence in this project. |
| **PC1 / PC2** | The first pregnancy check (about a month after transfer) and the second, later check |
| **Pregnant / Open / Recheck** | Pregnancy-check results: pregnant, not pregnant, or inconclusive. Recheck is not a result. |
| **Awaiting check** | A transfer whose pregnancy check is not yet due or not yet recorded. It is not a failure. |
| **Lost to follow-up** | A recipient who could not be checked (sold, died, moved). Not "Open". |
| **Pregnancy loss** | A pregnancy confirmed at one check and lost later: embryonic loss, abortion or stillbirth |
| **Pregnancy rate** | Pregnant ÷ transfers with a result (Pregnant or Open), under the stated filters |
| **Client** | A customer who orders pregnancies from the programme |
| **Client order** | A client's order for a number of confirmed pregnancies, with its donor and sire pairings and terms |
| **Review flag** | An open question in the imported data, kept for the vet team to resolve instead of being guessed |
| **Organization** | The programme itself. Ovulite has exactly one. A farm or a client is not an organization. |
| **Farm** | Where a recipient lives and the transfer happens |
| **Viewer** | An approved prospective client outside the programme. Sees totals only. |
| **Researcher** | Internal staff who study results and evaluate the AI. Cannot change records. |

Everywhere in Ovulite, including the workbook and the application, **Open** means not pregnant. The structured
datasets in `OVULITE_DATASETS/` write it as **Not Pregnant** in their status columns and write a missing result as
**No result**; they keep the workbook's own word in their `*_result_recorded` columns.

---

## 16. Related documents

| Document | What it covers |
|---|---|
| [README.md](README.md) | Index of all project documentation, and which document is authoritative for what |
| [SRS.md](SRS.md) | The software requirements: what the system must do, and how each requirement is verified |
| [DECISIONS.md](DECISIONS.md) | Every decision behind this document: what was decided, when, by whom, and where it is written |
| [STATUS.md](STATUS.md) | What is built so far, requirement by requirement |
| [PLAN.md](PLAN.md) | The order in which Ovulite is cleaned up, repaired and completed |
| [CANONICAL_ET_DICTIONARY.md](CANONICAL_ET_DICTIONARY.md) | The standard record format for embryo-transfer data, generated from the code |
| [OVULITE_DATASETS](../OVULITE_DATASETS/README.md) | The structured datasets built from the programme's workbook |
| [research/](research/) | Background reading. Not evidence about Ovulite's own performance. |
| [archive/](archive/) | Superseded documents, kept for reference. Nothing there overrides this document. |
