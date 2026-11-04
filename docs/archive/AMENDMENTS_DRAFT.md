# Ovulite — Recommended amendments to the idea and the SRS (draft for decision)

| | |
|---|---|
| **Applies to** | [idea.md](idea.md) and [SRS.md](SRS.md) v1.0 |
| **Date** | 2026-10-22 |
| **Status** | Draft. Nothing in idea.md or SRS.md has been changed yet |

**How to review.** Write **Accept**, **Reject** or **Modify: …** in the *Decision* column. Accepted rows
will then be written into the two documents. Rows marked **Modify** will be written with your change.
Once that's done, this file can be deleted.

**Key.**
- **P** is the suggested priority, with the SRS meanings: M = Must, S = Should, C = Could.
- **Goes into** names the place in idea.md or the SRS where the change would land.
- The *Why* column starts with the evidence where there is some:
  - **Data:** seen in your real ET records (`ET Summary - ET Data.csv`, 482 transfers)
  - **Code:** seen in the current system
  - **Domain:** standard bovine ET practice
  - **Docs:** an inconsistency in the documents

---

## Contents

- [Summary and the 15 to decide first](#summary-and-the-15-to-decide-first)
- [Part A: The project idea](#part-a-the-project-idea)
- [Part B: New requirements and edge-case handling](#part-b-new-requirements-and-edge-case-handling)
  - [B1 Animals and identity](#b1-animals-and-identity) · [B2 Laboratory](#b2-laboratory-workflow) ·
    [B3 Veterinary / ET](#b3-veterinary--et-workflow) · [B4 Data entry and import](#b4-data-entry-and-import) ·
    [B5 Corrections and concurrency](#b5-corrections-concurrency-and-integrity) ·
    [B6 Analytics](#b6-analytics-correctness) · [B7 AI](#b7-ai-edge-cases) ·
    [B8 Security](#b8-security-and-access) · [B9 Operations](#b9-operations-and-configuration) ·
    [B10 SRS structure](#b10-structure-of-the-srs)
- [Part C: Recommended removals and descoping](#part-c-recommended-removals-and-descoping)
- [Part D: Fixes to the current drafts](#part-d-fixes-to-the-current-drafts)

---

## Summary and the 15 to decide first

| Part | What it covers | Rows |
|---|---|---|
| A | Polishing the project idea | 15 |
| B | New requirements, mostly edge cases the SRS doesn't handle yet | 99 |
| C | Things to remove, merge or move to the roadmap | 12 |
| D | Small fixes and inconsistencies in the current drafts | 10 |

These matter most, because each one prevents wrong data or wrong conclusions:

| # | Row | In one line |
|---|---|---|
| 1 | [B4-01](#b4-data-entry-and-import) | Never guess ambiguous dates. Today, QC misreads 432 of your 482 real transfer dates |
| 2 | [B4-12](#b4-data-entry-and-import) | Every loader, including scripts, goes through the same validation. A script loaded 1,200 demo rows into the clinical records |
| 3 | [B6-02](#b6-analytics-correctness) | Transfers still awaiting a pregnancy check must not count as failures, or the latest months always look wrong |
| 4 | [B3-06](#b3-veterinary--et-workflow) | "Never checked" (sold, died, lost) is not "Open". Separate outcome, outside the rate |
| 5 | [B3-01](#b3-veterinary--et-workflow) | A recipient who is pregnant, or awaiting a check, can't receive another embryo. 93 of your recipients were used more than once |
| 6 | [B10-01](#b10-structure-of-the-srs) | Add state models with allowed and forbidden transitions. Most edge cases are illegal transitions |
| 7 | [B5-06](#b5-corrections-concurrency-and-integrity) | Updates follow the same rules as creation. Today some updates are silently dropped, and a null value skips the last-admin guard |
| 8 | [B7-01](#b7-ai-edge-cases) | Predictions made after the outcome was known must not count when judging the model |
| 9 | [B2-03](#b2-laboratory-workflow) | Embryos from outside the lab (purchased, flushed) need a home, without inventing a lab history for them |
| 10 | [B5-03](#b5-corrections-concurrency-and-integrity) | Two people editing the same record must not overwrite each other |
| 11 | [B5-01](#b5-corrections-concurrency-and-integrity) | Corrections need a reason, and must flow through to analytics and model monitoring |
| 12 | [B7-09](#b7-ai-edge-cases) | The grader must say "outside what I can assess" rather than force a grade 1–3 |
| 13 | [B9-01](#b9-operations-and-configuration) | Refuse to start without a database. Today the app silently opens an empty one |
| 14 | [A-02](#part-a-the-project-idea) | Client reporting. The programme runs ET for client farms, and today it builds their reports by hand |
| 15 | [C-04](#part-c-recommended-removals-and-descoping) | Descope Module 11 to matching plus recommendations; the general-purpose agent goes to the roadmap |

---

## Part A: The project idea

Changes to [idea.md](idea.md).

| ID | Recommendation | Why | Goes into | P | Decision |
|---|---|---|---|---|---|
| A-01 | **Add "How we'll know it works."** Measurable success signs: share of cases traceable from OPU to outcome; completeness of key fields (CL, BCS, P4); time to record a transfer; import error and duplicate rates; share of predictions with a recorded outcome; pilot users' satisfaction. Promise no pregnancy-rate improvement. | The idea has goals but no way to tell whether they were met. Examiners usually ask. | New section after §4 | M | **Modify:** measure end-to-end traceability, so every embryo is followed through to the transfer into the recipient and the pregnancy result |
| A-02 | **Add client reporting.** The programme performs ET for client farms. Ovulite should produce each client's pregnancy report from the records, replacing hand-made sheets. | **Data:** `Customer ID` holds DZF, Model Cattle and Maidan Cattle, and `CLIENT` holds Dawood. Four hand-made client pregnancy reports exist in `docs/dataset/`. | §4 capabilities, §5 users | S | **Accept**, and keep a full history for every client |
| A-03 | **Add a frozen embryo bank:** an inventory of frozen embryos with physical location (tank, canister, cane, straw), thaw records and stock counts. | **Data:** 125 of 482 transfers used frozen embryos, and 80 of those have no freezing date. The bank isn't tracked today. | §4 capabilities | S | **Accept**, and also explain that these embryos are frozen and how freezing, storage and thawing work |
| A-04 | **Cover embryos from outside the lab:** purchased or imported frozen embryos, and in-vivo (MOET / flush) embryos that have no IVF history. | The idea assumes every embryo comes from in-house IVF. The record format already allows MOET. | §3 background, §4 | M | **Reject:** external embryos are not part of the current work |
| A-05 | **Add field-friendly use:** works on a phone browser, doesn't lose a half-filled form when the signal drops, and allows quick entry at the chute side. An Urdu interface goes on the roadmap. | Vets work on farms with patchy internet. Field staff may prefer Urdu. | §8 principles, §11 roadmap | S | **Pending:** Ovulite is a website, not a phone app (see reply) |
| A-06 | **Make data completeness a goal:** show which important measurements are missing and how often, so the programme starts collecting P4, BCS and CL quality. | §10 names missing data as a challenge but offers nothing to fix it. | §4 capabilities, §10 | S | **Modify:** data must be complete, validated, and of the quality the project needs |
| A-07 | **Add the principle "fair use of staff performance data":** technician comparisons are for improving the process, adjusted for case mix, visible only to managers, and worded as "worth reviewing", never as blame. | **Data:** one technician did 407 of 482 transfers and another did 1. Raw comparisons would mislead, and could harm people. | §8 principles | M | **Pending:** remove technician comparison, or keep it with fairness rules? |
| A-08 | **Add the principle "data ownership and consent":** the programme owns its data; client farms' data is used for research only with consent; anything shared with research partners is anonymized. | DATA_ACQUISITION plans collaborations, but nothing states who owns the data. | §8 principles | S | **Accept** |
| A-09 | **Add a "Risks and how the idea handles them" table:** small data, over-trust in AI, wrong data entry, low adoption, data breach, staff misuse of performance data. | Shows the idea has been stress-tested. Each risk points to a principle or a capability. | New section after §10 | S | **Pending:** reframe as "safeguards against human error"? |
| A-10 | **Add validation with real users:** pilot with the partner programme, measure the A-01 signs, and collect feedback before a wider rollout. | The idea has no step that checks it with its users. | §11 roadmap | S | **Accept:** test with real users |
| A-11 | **Soften the claims about named products in §7.** Describe categories of tools rather than asserting what each named product lacks, or mark it "based on public information reviewed in 2026". | **Docs:** the SDS already rewrote these as "reference points", noting EmbryoPlus is "not a verified equivalent software platform". Unverified claims about competitors are a credibility risk in an examined report. | §7 | M | **Pending:** meaning of "completed claims" to confirm |
| A-12 | **Add "when things go wrong" to the case journey:** recipient not ready on the day, transfer cancelled, animal sold before the check, a recheck that never resolves. | Shows the idea copes with real life, not only the happy path. | §6 | S | **Accept:** failed journeys are shown too, because they are valuable data |
| A-13 | **Explain synchrony and CL side in the background:** the embryo's age must match the recipient's cycle day, and the embryo goes on the side of the CL. | These are the domain reasons behind checks B3-02 and B3-03. | §3 background | S | **Accept:** very important |
| A-14 | **Move viability scoring and biomarker re-scoring to the roadmap,** each naming the data it needs: outcome-linked embryo images, and recorded P4 / PAG values. | Pairs with C-01 and C-02. Keeps the idea honest about what today's data allows. | §11 roadmap | S | **Pending:** explained in reply |
| A-15 | **Add glossary terms:** MOET (in-vivo) embryo, synchrony, ipsilateral, embryonic loss, lost to follow-up, sexed semen, straw / cane / tank. | These terms are needed once A-03, A-04 and B3 are added. | §12 glossary | C | **Pending:** explained in reply |

---

## Part B: New requirements and edge-case handling

Additions to [SRS.md](SRS.md). Each row would become one or more numbered requirements, following the
module's existing numbering.

### B1 Animals and identity

| ID | Recommendation | Why (edge case handled) | Goes into | P | Decision |
|---|---|---|---|---|---|
| B1-01 | **Animal status:** Active, Sold / moved, Died or Culled, each with a date and reason. Inactive animals can't be scheduled for OPU, synchronization or transfer, and their history stays intact. | A recipient dies or is sold before her pregnancy check. Without a status, the case looks like a forgotten check. | Module 2 | M | |
| B1-02 | **One animal, several roles:** a former recipient later used as a donor keeps one identity and one combined history. | **Docs:** the SDS mentions this (3.4.4), but the SRS doesn't. Without it, the same cow becomes two animals. | Module 2 | S | |
| B1-03 | **Tag-change history:** re-tagging records the old and new tags, search finds either, and the duplicate check uses the current tag. | Ear tags get lost and replaced. Without history, the old records detach from the animal. | Module 2 | S | |
| B1-04 | **Near-duplicate warning:** tags that differ only in spacing, case or punctuation (`PK-4471`, `pk 4471`) are flagged on entry and on import. | Typos quietly create a second animal. | Module 2, §5.3 | M | |
| B1-05 | **Identifiers are text:** tags and IDs are never converted to numbers or dates. | **Data:** donor IDs such as `2/4`, `18/2` and `612+2/4` look like dates to spreadsheets and parsers. | §5.3 data rules | M | |
| B1-06 | **Sires from outside the organization:** a sire is usually semen bought from a stud. Record the stud or source and the straw batch, without requiring a full animal record. | Today a sire needs an animal record the programme doesn't own. | Module 2 | S | |

### B2 Laboratory workflow

| ID | Recommendation | Why (edge case handled) | Goes into | P | Decision |
|---|---|---|---|---|---|
| B2-01 | **Zero-yield results are valid:** an OPU with 0 oocytes, or an IVF batch with 0 cleaved, is recorded, counts toward lab rates, and closes the chain without an error. | Failures are exactly what QC must see. A form that refuses 0 hides them. | Module 3 | M | |
| B2-02 | **Split and pooled batches:** one OPU session can feed several batches. A batch that combines oocytes from more than one donor records every donor, and its embryos are marked "mixed lineage", never assigned a single donor. | **Data:** donor codes like `612+2/4` suggest combined sources. Assigning one donor would corrupt donor statistics. | Module 3, §5.1 | S | |
| B2-03 | **External and in-vivo embryos:** purchased, imported or flushed (MOET) embryos record their origin, supplier, and donor and sire where known, with no invented lab history. The stage-order rule (BR3.5) applies only to in-house IVF. | Without this, users either can't record these embryos, or fake an OPU → IVF chain. | Module 3 | M | |
| B2-04 | **Frozen storage and thawing:** record tank, canister, cane or goblet, and straw; thaw date and post-thaw survival; discard after a failed thaw. A frozen embryo must be thawed, with the thaw recorded, at transfer. | **Data:** 80 frozen transfers have no freezing date. A frozen embryo can't be found, or proven, without its location and thaw record. | Module 3, FR4.2 | S | |
| B2-05 | **Editing a parent after children exist:** changing a count on an OPU, IVM or IVF record re-checks the records below it. A change that would break them (for example, recovered set below the number already matured) is refused. | Today the count checks run only when a record is created. | Module 3 | M | |
| B2-06 | **Embryos sold or exported:** a terminal status with the destination recorded. | An embryo leaves the programme and must disappear from inventory without being counted as discarded. | Module 3, FR3.7 | C | |
| B2-07 | **Timing plausibility checks:** warn when the embryo's day doesn't fit its IVF date (fresh embryos are normally transferred on day 7–8), when a "frozen" embryo was transferred too soon after OPU to have been frozen, or when IVM duration is outside its normal range. | **Data:** 30 transfers marked frozen happened 9 days or fewer after OPU. These are probably entry errors. | Module 3, §5.3 | M | |

### B3 Veterinary / ET workflow

| ID | Recommendation | Why (edge case handled) | Goes into | P | Decision |
|---|---|---|---|---|---|
| B3-01 | **Recipient availability:** a recipient with a pending check or a positive pregnancy can't receive another embryo. After an Open result or a loss she can be re-synchronized. | **Data:** 93 recipients received more than one transfer, up to 3 each. Nothing stops a pregnant cow being transferred again. | Module 4 | M | |
| B3-02 | **Synchrony check:** compare the embryo's age with the recipient's days since heat, and warn when they differ by more than 1 day. | **Domain:** asynchrony is a known cause of failure. **Data:** heat day is recorded (mostly day 7). | Module 4 | S | |
| B3-03 | **CL-side check:** warn when the transfer side differs from the CL side. A recipient with no CL is ineligible unless the vet overrides it (B3-04). | **Domain:** the embryo goes into the horn on the same side as the CL. | Module 4 | S | |
| B3-04 | **Eligibility override:** a vet can go ahead with an ineligible recipient only by recording a reason. Overrides are counted in analytics. | Real practice includes judgement calls. Without an override path, users enter false assessments. | Module 4 | M | |
| B3-05 | **Planned and cancelled transfers:** an embryo can be assigned to a recipient and the transfer later cancelled (for example, the recipient is rejected on the day). The system then records the embryo's fate: returned to the tank (frozen, never thawed), or discarded (thawed or fresh). | Otherwise embryos get stuck as "assigned" forever, or vanish from inventory. | Module 4, Module 3 status | M | |
| B3-06 | **"Not checked" outcome:** Unknown (sold, died or never checked) is a separate outcome from Open. It is left out of the pregnancy-rate denominator and counted on its own. | Recording these as Open under-states the pregnancy rate and corrupts training data. | Module 4, §5.5 | M | |
| B3-07 | **Overdue checks:** transfers past their check window with no result, and rechecks still unresolved after a set number of days, show as overdue on the vet's worklist. | Without it, a missed check silently becomes missing data. | Module 4 | S | |
| B3-08 | **Check timing window:** warn if PC1 is earlier than about 25 days after transfer (too early for a reliable scan) or later than a set limit. | **Data:** PC1 currently happens 28–34 days after transfer, so the window protects that practice. | Module 4 | S | |
| B3-09 | **Check method:** record whether the check used ultrasound, rectal palpation or a blood test (PAG or P4). | Methods differ in accuracy and timing, and analytics should be able to tell them apart. | Module 4 | S | |
| B3-10 | **Embryonic loss:** PC1 Pregnant followed by a later Open is a pregnancy loss, with its date. Analytics report both the PC1 rate and the retained (final) rate. | Without it, a loss either overwrites the PC1 result or goes unrecorded. | Module 4, Module 7 | M | |
| B3-11 | **Fetal sex only on a pregnant result,** and flag it when it contradicts the sex of sorted semen. | Prevents impossible combinations. | Module 4, §5.3 | C | |
| B3-12 | **Calving detail:** single or twins, calf sex, live or stillborn, difficult birth, birth weight; abortion. | Twins and stillbirths are real outcomes. Today calving is one free-text outcome. | Module 4 | S | |
| B3-13 | **Natural-heat transfers:** "natural heat" (no hormone protocol) is a supported protocol type, recorded with the observed estrus date. | **Data:** 16 transfers used natural heat. Treated as an ordinary protocol, it distorts protocol comparisons. | Module 4 | M | |
| B3-14 | **Future-date guard:** transfer, check and calving dates can't be in the future. Back-dated entries are allowed, and the date of entry is recorded. | Typos in the year are common, and late entry is normal. | §5.3 data rules | M | |
| B3-15 | **Semen-type synonyms:** "Sexed Female" and "Pre-Sorted for Female" become Sexed, with sorted sex = Female. | **Data:** these are the values in your records, and the SRS's allowed list (Conventional, Sexed, Unknown) rejects them. | §5.3, Appendix B | M | |

### B4 Data entry and import

| ID | Recommendation | Why (edge case handled) | Goes into | P | Decision |
|---|---|---|---|---|---|
| B4-01 | **Declared date format, and no guessing:** each file declares its date format (day/month or month/day). The system refuses to guess when a date such as `3/4/2025` is ambiguous, and checks that every date falls in a plausible range. | **Code:** QC parses dates day-first, which misreads 432 of your 482 real transfer dates (310 become blank and 122 have day and month swapped). | Module 2 import, §5.4 | M | |
| B4-02 | **Re-import detection:** if a file with the same checksum was already imported, warn and stop unless the user confirms. | Importing the same file twice is the most common bulk-data mistake. | Module 2 import | M | |
| B4-03 | **Conflicts with existing records:** a row that matches an existing case shows the field-by-field differences. The user chooses to skip it, or to update with a reason. Nothing is overwritten silently. | Today duplicates are only rejected. Correcting data through import is impossible, or unsafe. | Module 2 import | M | |
| B4-04 | **"All or nothing" option:** the user can require zero errors before anything is committed, as well as the default "commit valid rows". | Some imports must be complete or not at all, for example a whole season's results. | Module 2 import | S | |
| B4-05 | **Malformed values:** multi-values (`7,8`), ranges (`6-7`), decimals in whole-number fields (`7.0`) and placeholders (`N/A`, `-`, `?`). Normalize only when the meaning is exact (`7.0` → 7); otherwise reject with the reason. Never pick one of several values. | **Data:** embryo stage is stored as `7.0`. The demo file has `7,8`. | Module 2 import, §5.4 | M | |
| B4-06 | **Duplicate source columns:** when a file has two columns for one field (Heat / Heat.1, DIP / DIP.1, Recipient ID twice), the user picks one, and rows where the two disagree are flagged. | **Data:** your ET file has exactly these duplicated columns. | Module 2 import | S | |
| B4-07 | **Values in the wrong column:** flag a date in an ID field, an ID in the breed field, or text in a number field. | **Docs:** the data audit found donor IDs typed into the breed column, and dates used as donor IDs. | Module 2 import | S | |
| B4-08 | **Units:** declare and convert units explicitly (CL in mm or cm; BCS on a 1–5 or 1–9 scale), or reject the column. | A file in cm would pass the 0–50 range check and be silently wrong by a factor of 10. | Module 2 import, §5.3 | S | |
| B4-09 | **Encoding and spreadsheet formats:** detect non-UTF-8 files (typical of Excel exports) and let the user confirm the encoding, so no garbled text is saved. Accept .xlsx and .ods as well as .csv. | **Data:** the source workbook is `ET Summary.ods`, and every CSV in `docs/dataset/` was exported from it. | Module 2 import | S | |
| B4-10 | **Limits and progress:** a maximum file size and row count; progress is shown, and long imports don't time out. | Large historical files would otherwise fail halfway with no feedback. | Module 2 import, §4.1 | S | |
| B4-11 | **Preview the side effects:** before committing, show "this import will create N new donors, M new recipients, K new technicians". | A misspelt name quietly creates a phantom animal or technician. | Module 2 import | M | |
| B4-12 | **One entry path:** every way data enters (screens, API, scripts, seeding) uses the same validation, quarantine and provenance. | **Code:** `load_all_data.py` bypasses intake and wrote the 1,200-row demo file into the clinical records. | Module 2, §5.4 | M | |

### B5 Corrections, concurrency and integrity

| ID | Recommendation | Why (edge case handled) | Goes into | P | Decision |
|---|---|---|---|---|---|
| B5-01 | **Correction workflow:** changing a recorded outcome or another key field needs a reason. The change flows through to analytics, linked predictions and model monitoring, and is audited. | An outcome entered by mistake currently leaves stale figures everywhere it was used. | Module 2, Module 10 | M | |
| B5-02 | **Void instead of delete:** records entered in error are voided with a reason. They are left out of statistics but stay visible to administrators. | Deletion loses history. Leaving the record active keeps a known error in the data. | Module 2, §5.4 | M | |
| B5-03 | **Concurrent-edit protection:** if two users edit the same record, the second save is refused with "changed by X at T", so no update is lost. | Lab and vet staff often update the same case on the same day. | §4.2 reliability | M | |
| B5-04 | **Double-submit protection:** pressing Save twice, or retrying after a timeout, never creates two records. | Slow farm connections lead to repeated clicks. | §4.2 reliability | M | |
| B5-05 | **Atomic embryo reservation:** two vets can't assign the same embryo at the same moment. The database enforces it, not only the screen. | The eligibility check (FR4.2) alone has a race condition. | Module 4 | M | |
| B5-06 | **Updates checked like creations:** an update uses the same rules as a new record. Unknown fields are rejected, not dropped, and a null or empty value can't slip past a rule. | **Code:** some update forms silently drop fields (the API returns success and saves nothing). The last-admin guard checks only for `false`, so `active: null` skips it. | §4.4 security, Module 1 | M | |
| B5-07 | **Reads tolerate old data:** a stored record that fails a newer rule is still listed, marked "needs review". It never breaks the list. | **Code:** one bad row in the transfers list made the whole list fail to load. | §4.2 reliability | M | |
| B5-08 | **Unsaved-form protection:** warn before leaving a form with unsaved changes, and keep a local draft if the connection drops. This is not offline syncing. | Field data is lost when the signal drops mid-form. A lighter fix than the offline mode that was dropped. | §4.3 usability | S | |

### B6 Analytics correctness

| ID | Recommendation | Why (edge case handled) | Goes into | P | Decision |
|---|---|---|---|---|---|
| B6-01 | **Empty denominators:** a rate with nothing to count shows "—" and "no data", never 0% or an error. | A filter that matches nothing currently risks showing 0%, which reads as a finding. | Module 7 | M | |
| B6-02 | **Pending outcomes and incomplete periods:** transfers still awaiting a check are left out of rates and shown as "pending". The latest periods on trend charts are marked incomplete. | Otherwise the most recent months always look wrong, because their outcomes aren't in yet. | Module 7 | M | |
| B6-03 | **Name the outcome behind every rate:** PC1 pregnancy rate, retained (final) rate or calving rate. Recheck and Unknown are left out of denominators and counted separately. | Different screens could otherwise compute "pregnancy rate" differently. | Module 7, §1.3 | M | |
| B6-04 | **One calculation, everywhere:** a figure shown on the dashboard, in a report and in an export comes from the same calculation and matches. | Mismatched numbers destroy trust quickly. | Module 7, Module 10 | S | |
| B6-05 | **Data-completeness report:** for each important field, the percentage missing over time, by technician and by site. | Drives collection of the missing measurements (A-06). **Code:** an API for this exists, but its panel was removed. | Module 7 | S | |
| B6-06 | **Demo-data banner:** if any synthetic data is present in a view, the screen says so prominently. | Demo rows are mixed into today's dashboard figures (see B4-12). | Module 7, AIG-9 | M | |
| B6-07 | **Case mix in technician comparisons:** rates adjusted for protocol, fresh or frozen, and recipient factors, shown with sample size and a minimum number of cases before a technician appears at all. | **Data:** one technician has 1 transfer and another has 407. Raw rates mislead, and are unfair (A-07). | Module 7, Module 8 | S | |

### B7 AI edge cases

| ID | Recommendation | Why (edge case handled) | Goes into | P | Decision |
|---|---|---|---|---|---|
| | ***Pregnancy prediction*** | | | | |
| B7-01 | **Retrospective predictions:** a prediction made after the transfer's outcome was recorded is marked retrospective and excluded from model monitoring. | Otherwise monitoring scores the model on cases whose answer was already known. | Module 5 | M | |
| B7-02 | **The prediction that counts:** only the one prediction marked "used" before the transfer counts in monitoring. Others are exploratory. | Several predictions per transfer would otherwise be double-counted. | Module 5 | M | |
| B7-03 | **Missing-input disclosure:** list which inputs were missing, and refuse to predict when more than a set number of key inputs are missing. | Today a near-empty form still returns a confident-looking number. | Module 5 | M | |
| B7-04 | **Model lifecycle:** a registry of versions. A new version is promoted only after review, and the previous one can be restored. A model swap doesn't affect requests already running. | Retraining can produce a worse model. Without rollback it would replace the good one. | Module 5, §4.8 | S | |
| B7-05 | **Base-rate shift:** show the training pregnancy rate next to predictions, and recalibrate when the current rate differs significantly. | **Code:** in the latest training run, the training period had a 21% pregnancy rate and the holdout 44%. Probabilities from the old base rate are biased. | Module 5 | S | |
| B7-06 | **Reproducibility:** the same inputs and model version always give the same output. | Needed so a saved prediction can be audited later. | Module 5, AIG | M | |
| | ***Embryo grading*** | | | | |
| B7-07 | **No embryo, or several, in the image:** refuse with a clear message rather than grading. | **Code:** the feature extractor already detects "blastocyst not found". The requirement makes sure users see it. | Module 6 | M | |
| B7-08 | **Image-quality check:** blurred, too dark or wrong magnification leads to a refusal, or a low-confidence result, with the reason given. | Bad images produce confident nonsense otherwise. | Module 6 | S | |
| B7-09 | **Embryos the model can't assess:** the model knows blastocysts graded 1–3. For stages outside its training, or degenerate (grade 4) embryos, it says "outside what the model can assess" instead of forcing a 1–3 grade. | A dead embryo must never come back as "Grade 3, fair-ish". | Module 6 | M | |
| B7-10 | **Duplicate image:** warn when the same image file is uploaded for a different embryo. | Catches copy-paste mistakes that would link one image to two embryos. | Module 6 | S | |
| B7-11 | **AI-human disagreement:** when the AI grade and the embryologist's differ by 2 grades, flag the case for review. Track the agreement rate over time. | This is how the grader is monitored in practice. | Module 6 | S | |
| | ***Lab QC*** | | | | |
| B7-12 | **Minimum cases per technician or batch:** entities with fewer than a set number of cases are left out of anomaly flags and listed as "too few cases". | **Data:** technician case counts range from 1 to 407. Tiny samples raise false alarms. | Module 8 | M | |
| B7-13 | **Alert de-duplication:** the same issue for the same entity and period isn't raised again on every run. | Prevents alert fatigue. | Module 8 | S | |
| B7-14 | **Baseline and seasonality:** the baseline period is configurable, and known seasonal patterns don't keep triggering alarms. | Seasonal pregnancy-rate swings are normal in cattle. | Module 8 | C | |
| B7-15 | **Renamed or merged entities:** a renamed technician, or merged media lots, keep their history together. | Otherwise one person becomes two half-histories, each too small to judge. | Module 8, Module 2 | S | |
| | ***Literature assistant*** | | | | |
| B7-16 | **Prompt-injection protection:** text inside a document is treated as evidence, never as instructions. No document can change the assistant's rules. | A paper's text could otherwise steer the model. | Module 9, §4.4 | M | |
| B7-17 | **Questions about a specific animal or case** ("will cow 57 get pregnant?"): decline, and point to the prediction screen. Never look up case data. | Keeps FR9.9's privacy promise when users ask naturally. | Module 9 | M | |
| B7-18 | **Treatment and dosage questions:** answer only with cited evidence, plus a "not a prescription, consult a veterinarian" notice. | Protects against the assistant being read as clinical advice. | Module 9 | M | |
| B7-19 | **Conflicting evidence:** when sources disagree, show both sides. | One-sided answers from mixed evidence mislead. | Module 9 | S | |
| B7-20 | **Retracted and dated papers:** mark retracted papers and exclude them; show each source's publication year. | Keeps the collection trustworthy as it grows. | Module 9 | C | |
| B7-21 | **Timeouts:** generation that runs past a time limit falls back to showing the passages. | **Docs:** answers on the CPU model took from 49 seconds to about 4 minutes. | Module 9, §4.1 | M | |
| B7-22 | **Questions in Urdu.** | Matches the field-friendly principle (A-05). | Module 9 | C | |

### B8 Security and access

| ID | Recommendation | Why (edge case handled) | Goes into | P | Decision |
|---|---|---|---|---|---|
| B8-01 | **Role changes and deactivation take effect at once:** existing sessions are revoked, or re-checked on the next request. | Otherwise a demoted or deactivated user keeps their old rights until the session expires. | Module 1 | M | |
| B8-02 | **Password change ends other sessions.** Reset links work once and expire. | A stolen session survives a password change otherwise. | Module 1 | M | |
| B8-03 | **Invitations instead of self-registration:** an administrator invites a person by link or email with the role preset, and the link expires. This replaces FR1.12 (see C-06). | **Code:** an `organization_invitations` table already exists. Removes the sign-up privilege risk entirely. | Module 1 | M | |
| B8-04 | **Lockout abuse:** throttle by source address, and alert administrators about repeated lockouts. | Without it, an attacker can lock real users out by failing logins on purpose (a side effect of FR1.6). | Module 1, §4.4 | S | |
| B8-05 | **Users in several organizations** switch between them explicitly. One organization is active at a time, and data is never mixed. | Consultant vets work for more than one programme. | Module 1 | S | |
| B8-06 | **Organization offboarding:** export all of an organization's data, then remove it on request, with the action audited. | A programme that leaves needs its data back. | Module 1, Module 10 | S | |
| B8-07 | **Safe exports:** cells beginning with `=`, `+`, `-` or `@` are escaped in CSV and Excel exports. | Otherwise a spreadsheet can run them as formulas (CSV injection). | Module 10, §4.4 | M | |
| B8-08 | **Staff and client data:** technician names and client names are personal or commercial data. Viewers see client-anonymized summaries, and staff performance is restricted (A-07). | Exports and dashboards can expose clients to each other. | §2.3.1, §4.4 | S | |
| B8-09 | **Tamper-evident audit:** chain audit entries with hashes, or copy them to write-once storage. | Append-only in the application doesn't stop someone with database access. | Module 10 | C | |
| B8-10 | **No secrets or full records in logs:** passwords, tokens and whole records are never written to logs. | Logs are often less protected than the database. | §4.4 | M | |

### B9 Operations and configuration

| ID | Recommendation | Why (edge case handled) | Goes into | P | Decision |
|---|---|---|---|---|---|
| B9-01 | **Fail loudly on misconfiguration:** if the database isn't configured or can't be reached, the system refuses to start. It never silently uses an empty substitute. | **Code:** an unset database setting makes the backend open an empty local SQLite file, and the app starts looking empty. | §4.2 reliability | M | |
| B9-02 | **Health and readiness:** report the status of the database, the models and the literature runtime. Administrators can see which AI functions are available right now. | Users today learn a model is missing only from an error. | §4.2, §6.2 | S | |
| B9-03 | **Backup targets:** daily backups, at most 24 hours of data lost (RPO), restore within 4 hours (RTO), and a restore test each term. The numbers are proposals. | REL-6 asks for a backup procedure but sets no targets. | §4.2 reliability | S | |
| B9-04 | **Capacity assumptions:** for example, up to 20 organizations, 50 concurrent users, and 10,000 transfers and 20,000 images per organization per year. The PER requirements are measured at this load. The numbers are proposals. | The PER requirements say "defined workload" but never define it. | §4.1 performance | S | |
| B9-05 | **Time handling:** dates are calendar dates in the organization's local time (PKT by default), "today" is computed in that time zone, and weeks start on Monday. | Prevents off-by-one-day errors around midnight, and inconsistent weekly charts. | §5.4 | S | |
| B9-06 | **Configuration catalogue:** every configurable value (timeouts, thresholds, minimum sample sizes, bands) is listed with its default, who may change it, and an audit record of every change. | The SRS now has many "configurable, default X" values, with no rule for who sets them. | New appendix | M | |
| B9-07 | **Migration safety:** take a backup before a schema upgrade, and refuse to run against a schema version the application doesn't expect. | **Code:** on a fresh database, migrations stop at 002 because the version column is too short. | §4.7 maintainability | S | |

### B10 Structure of the SRS

| ID | Recommendation | Why | Goes into | P | Decision |
|---|---|---|---|---|---|
| B10-01 | **Add a "State models" section:** allowed and forbidden transitions for Embryo, Recipient, Transfer / case, Pregnancy outcome, QC alert, Import batch, User account and Prediction. | Most of the edge cases above are illegal transitions. One table per entity makes them testable, and stops contradictions. | New §3.12 | M | |
| B10-02 | **Add an error-handling catalogue:** standard categories (validation, duplicate / conflict, not found, not permitted, service unavailable, timeout), what the user sees, and whether any data changed. | Errors are specified piecemeal today, so screens will handle them inconsistently. | New §6.5 | M | |
| B10-03 | **Add a configuration-parameters appendix** (the B9-06 list). | One place to look up every default. | New appendix | S | |
| B10-04 | **Add edge-case acceptance tests:** one test for each accepted Must-priority edge case. | Keeps §8 in step with the new requirements. | §8.2 | M | |
| B10-05 | **Add a business-rules index:** every BR in one list, for testers. | Rules are currently spread across 11 tables. | New appendix | C | |

---

## Part C: Recommended removals and descoping

Things that add work or risk without moving the project forward now.

| ID | Recommendation | Why | Goes into | Decision |
|---|---|---|---|---|
| C-01 | **Remove FR6.12 (viability estimate)** from the SRS, and keep it in the idea's roadmap. | No outcome-linked embryo images exist, so the requirement can't be met or tested. | Module 6; idea §11 | |
| C-02 | **Remove FR5.19 (biomarker re-scoring)**, and keep it in the roadmap. | No P4, PAG or IFN-τ values are recorded. | Module 5; idea §11 | |
| C-03 | **Limit FR7.13 (sweet-spot view) to CL bands** until P4 is collected. | **Data:** there is no P4 in the records, so a P4 chart would always be empty. | Module 7 | |
| C-04 | **Descope Module 11** to embryo-recipient matching plus recommendations (FR11.4–FR11.11). Move the general-purpose agent (FR11.1–FR11.3) to the roadmap. Also note that the current prototype's raw-SQL runner and hardcoded "insights" are not part of the product. | A free-form agent is a large, risky build for a final-year project, and matching delivers most of the value. **Code:** the prototype contradicts BR11.2 and BR9.5. | Module 11; idea §11 | |
| C-05 | **Remove FR1.8 ("remember me").** | Farm computers are often shared, and a 7-day login conflicts with the inactivity timeout (FR1.7). | Module 1 | |
| C-06 | **Replace FR1.12 (self-registration)** with invitations (B8-03). | Simpler and safer, and the code already has invitations. | Module 1 | |
| C-07 | **Remove FR6.13 (similar-embryo search).** | Low value, and another model to train and maintain. | Module 6 | |
| C-08 | **Merge FR3.10 (laboratory sites)** into FR2.12 (reference data). | It is reference data, not a separate feature. | Modules 2, 3 | |
| C-09 | **Move FR10.10 (help text for formats)** into §2.8, user documentation. | It's documentation, not system behaviour. | Module 10, §2.8 | |
| C-10 | **Merge PER-7 into PER-2.** | Both say "filtered results within a few seconds". | §4.1 | |
| C-11 | **Reword MAINT-3 (patch within 48 hours)** to "a documented dependency-update process; critical security fixes are applied before the next release". | 48 hours isn't realistic for a student team, and so wouldn't be met. | §4.7 | |
| C-12 | **Shorten Appendix B** to a summary plus a link to CANONICAL_ET_DICTIONARY.md, or mark it "generated, do not edit". | Two hand-maintained copies of 58 fields will drift apart. | Appendix B | |

---

## Part D: Fixes to the current drafts

| ID | Fix | Why | Goes into | Decision |
|---|---|---|---|---|
| D-01 | Split decision-table rule R4 into **R4a** (no workflow prerequisite) and **R4b** (no permission). | The current "Y / N" column describes two different cases at once. | SRS §8.3 | |
| D-02 | Make FR7.2 precise: "the daily view is limited to date ranges of at most 1 year". | "May be refused" isn't testable. The rule matches the current system. | SRS FR7.2 | |
| D-03 | Fill in the real versions and dates of the original SRS and the SDS in the revision history. | "0.x, 2026" isn't useful to a reader. | SRS front matter | |
| D-04 | Say in FR4.2 that a frozen embryo must be thawed, with the thaw recorded, before transfer. | "Available or Frozen" could be read as transferring a frozen embryo directly. | SRS FR4.2 | |
| D-05 | Add sorted sex (female / male) to semen type in DR-7 and Appendix B. | Needed for B3-15 and B3-11. | SRS DR-7, App. B | |
| D-06 | State that a blank "heat observed" imports as **Unknown**, never **No**. | **Data:** this column holds only "Yes" or blank (433 blanks). Reading blank as No would invent 433 observations. | SRS FR2.16, FR2.18 | |
| D-07 | Define what "flagged" means once: a warning shown on entry, the record saved with a flag, and the flag listed in the data-completeness report. | DR-1, B2-07 and others use "flag" without a definition. | SRS §1.5 | |
| D-08 | Define the "Info" QC severity with a threshold, or remove the level. | "Mild deviation" isn't testable. | SRS FR8.3 | |
| D-09 | State that a transfer requires an active recipient (alive and owned). | Implied, but not stated. Ties to B1-01. | SRS FR4.3 | |
| D-10 | State that FR5.1's embryo-grade input carries almost no information in the current data. | Users would otherwise expect grade to matter. Already noted in DR-23, but not where the input is defined. | SRS FR5.1 | |
