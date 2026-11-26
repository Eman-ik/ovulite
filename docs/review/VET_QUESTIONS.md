# Questions for the vet team

Prepared 5 November 2026 from the programme's master workbook. **308 questions** on records, and 6 general ones.

These are places where the records disagree or cannot be read with confidence. Software cannot settle them, and nothing has been changed:
both recordings are kept, and no record has been merged or reclassified. Until a question is answered, the figures keep the value as recorded.

**How to answer.** Open [vet_questions.csv](vet_questions.csv) in a spreadsheet. It has one row per question. Fill in the last three columns:
`answer`, `answered_by` and `answer_date`. If you are not sure, say so: "cannot tell" is a useful answer.

## Pregnancy results

| Topic | Questions | Who can answer | What we ask | Example |
|---|---:|---|---|---|
| Pregnant at the first check, not pregnant at the second | 46 | Vet team | Was this a pregnancy loss or a recording error? If a loss, give the date if known. | ET-0081: Pregnant at PC1, not pregnant at PC2: a loss between checks, not recorded as an abortion |
| A client's report differs from the transfer register | 47 | Vet team | Which is right, the client's report or the register? | RPT-PALARI-001 / ET-0182: Palari Cattle confirmed IVF pregnancy report: Report records an abortion; register does not. The register value is imported. |
| A client's report line matches no transfer | 2 | Vet team | Which transfer does this line belong to, if any? | RPT-WALEED-006: Waleed ET summary: ET 2025-05-01, recipient 15 matches no transfer. |

## Inseminations

| Topic | Questions | Who can answer | What we ask | Example |
|---|---:|---|---|---|
| An insemination with no sire, technician or result written | 18 | Vet team | Was this cow inseminated? If yes: who did it, with which sire, and what was the result? | AI-021, cow FQF2: 2026-03-18: An AI step with a time; no technician or sire. No result. |
| A result written, but no insemination | 1 | Vet team | Was this cow inseminated? If yes, on what date and with which sire? | AI-001, cow 51: Result written: Non Pregnant. No insemination written. |

## Values recorded twice

| Topic | Questions | Who can answer | What we ask | Example |
|---|---:|---|---|---|
| A value recorded differently in two places | 79 | Vet team | Which recording is right? | REC-DZF-113: Recipient breed recorded differently: {'Local crossbred': 2, 'Crossbred': 1} (Most frequent kept). |
| Two lab sheets give different counts for one session | 57 | Lab | Which sheet is right? | MATRIX 2026-04-16 19106+21429: Lab sheets disagree on lab_session_number: Sheet34: 187 / Sheet34: 188 (Value from the first sheet kept). |

## Names and links

| Topic | Questions | Who can answer | What we ask | Example |
|---|---:|---|---|---|
| Two sire names that may be one bull | 18 | Vet team | Are these the same bull? | SIR-062-LOTTO: '062 Lotto' may be the same bull as SIR-062-M-LOTTO. Not merged. |
| A client name that may be another client | 6 | Vet team with the administrator | Is this the same client as the other name, or a different one? | CL-AHMAD: 'Ahmad (as recorded)': May be Ahmed Masood; not merged because the name alone does not show it. Not merged. |
| A donor code that pairs with more than one lab tag | 2 | Lab | Which lab tag belongs to this donor? | DON-G2HF2: Donor code does not pair one-to-one with a lab tag: 833+6460 / G2HF12; G2HF2 (Left unresolved). |
| A treatment cycle marked transferred, with no matching transfer or with two | 32 | Vet team | Which transfer does this cycle belong to, or was no transfer done? | CYC-0160: No matching transfer: no transfer with this ET date and recipient |

## General questions

| Topic | What we ask |
|---|---|
| Pooled egg collections | When several donors share one collection session, how should it count in each donor's statistics? Until answered, these sessions are left out of per-donor yields and shown separately. |
| "Abort 152 days" | In a loss written this way, is the number days of gestation or days since the transfer? It is kept as written. |
| Periods | How long should a client's embryos be stored by default (proposed: 2 years), and how long is the insemination block period (proposed: 60 days)? |
| P4 and CL blood flow | Should these be collected routinely? They are optional fields today, and rarely filled in. |
| Embryo grades | Do grades 1 and 2 both count as usable? This decides what an embryo-grading model could be asked to answer. (The owner's answer, 25 November 2026: yes. Yours stands over it: [DATA_TO_RECORD.md](DATA_TO_RECORD.md).) |
| Recipients pregnant with no recorded outcome | A recipient recorded Pregnant is held from a new transfer or protocol for 300 days after her transfer, unless a calving or loss is recorded; after that the system accepts her with a reminder to record the outcome (owner's decision DEC-87, 12 November 2026; SRS OI-21). Is 300 days right for this programme? |
