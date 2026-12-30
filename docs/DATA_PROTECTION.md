# Ovulite: data protection

| | |
|---|---|
| **Status** | Current. What personal and business data Ovulite holds, where it lives, who may see it, and what is still unprotected. |
| **Version** | 1.34, 31 December 2026 (`demo_data/` brought up to 28 December, DEC-207). 1.33, 20 December 2026 (`demo_data/` brought up to date, DEC-196). 1.32, 20 December 2026 (backups as they stand). 1.31, 20 December 2026 (`complete_dataset/`, DEC-194). 1.30, 19 December 2026 (the repository is public, by the team's choice; the researcher sees names on screen, files keep codes: DEC-193). 1.29, 1 December 2026 |
| **Based on** | The table definitions in `backend/app/models/`, the datasets in `OVULITE_DATASETS/`, and the owner's decisions DEC-01, DEC-16, DEC-21 and DEC-82. No particular law is cited; the owner confirms which rules apply to the programme. |
| **Changes** | Follow [Changing the documentation](README.md#changing-the-documentation). |

## 1. The rules

| Rule | Decision |
|---|---|
| The programme owns its data | DEC-16 |
| Client data is used for research only with the client's consent; anything shared outside is anonymized | DEC-16, FR10.13 |
| Outsiders (viewers and the public) see totals computed on the server, never a record, a name or a lab figure | DEC-21, FR7.32 |
| A public visitor is named only if they agree to be | DEC-82, FR7.34 |
| One organization; its data never mixes with another's | DEC-01 |

## 2. What is held

| Data | Where | Personal? |
|---|---|---|
| Staff accounts: username, full name, email, role, last sign-in, password hash (argon2) | `users` | Yes |
| Sign-up requests from prospective clients: name, email, phone, farm or business, the reason as written, and the administrator's note on approving or refusing it | `users` (pending until approved; phone, business and reason since migration 030) and `organization_memberships` (the note, who decided and when, migration 045), read by administrators | Yes |
| Consultation requests: who asked, when, the message, Open or Handled | `consultation_requests` (migration 030): the viewer reads their own, administrators all | Yes |
| Visitors' questions from the public page: name, email, phone number, the question, when, Open or Handled and by whom (DEC-150) | `public_inquiries` (migration 055): administrators only; the page says what it is kept for. **Answer on WhatsApp** opens WhatsApp with the number; Ovulite sends nothing itself | Yes; no retention period is set |
| Emailed links: a password reset or a sign-up's confirmation: the account, when, until when, used or not; never the link, only its SHA-256 (DEC-153) | `account_links` (migration 057). Only where an email service is configured: the person's address and the link then pass through that service | Yes |
| Matching recommendations: the embryo, the recipients ranked and why, who asked, what was chosen and the reason (DEC-152) | `match_recommendations` (migration 056): administrators, embryologists and veterinarians | The staff member's name; no client's |
| A client's research consent: given or not, its date, a note, who recorded it (Phase 7d, FR10.13) | `clients.research_consent*` (migration 051); the research export holds only consenting clients' transfers, identifiers replaced by HMAC codes | No (a business's decision); the export it allows is anonymised |
| Audit trail: who did what, their role, **IP address and browser**, request id | `audit_events` | Yes |
| Laboratory and farm sites: address, **contact name, phone and email** | `laboratories` | Yes |
| Technician names | `technicians` | Yes |
| Clients: 35 names, 20 orders, 189 client-report lines | The 35 names in the database (`clients`, since migration 023, with room for a contact name, phone and email that only administrators read); the 20 orders and their lines too (`client_orders`, since migration 025; their terms, with any prices, are for administrators only, FR2.58: since 17 November `/orders` blanks them in every answer to anyone else, and viewers reach no order); client-report lines in `OVULITE_DATASETS/` and the workbook. Since 17 November an administrator can produce a client report (PDF or CSV) holding that client's records only, with cow tags and farm names; it leaves the system as a file. Since 20 November every report produced is also kept in the database (`client_reports`, migration 040: the file itself, who produced it, when, and to whom it was sent), readable by administrators only (FR10.15) | Business-confidential, and names people |
| Animal, lab, transfer and pregnancy records; the frozen embryo bank (places, owners, moves, thaws; migration 029) | The database, the datasets, the workbook | Business-confidential |
| Corrections: a corrected field's old and new value, the reason as written, who and when | `record_corrections` (migration 027), read only by those who may read the record | Business-confidential; a reason may name people |
| Earlier tags: an animal's tag before it changed, when, and who changed it | `previous_tags` (migration 045), read through the case search by those who read cases | Business-confidential; names staff |
| Reported figures: what client reports and summary sheets wrote (recipient tags, results, the client) | `reported_figures` (migration 046), read by the staff who read transfers | Business-confidential |
| Free-text notes on a transfer, an embryo's origin and an insemination's calving (migration 047) | `et_transfers.notes`, `embryos.origin_note`, `insemination_calvings.notes`, read by the staff who read those records | Business-confidential; free text, so it could name a person: no form asks for one |
| The audit trail's values: each changed field's value before and after (Phase 4f, FR10.3); never a password, token or hash, long values cut at 200 characters | `audit_events.detail`, read by administrators only (`/audit/events`) | The records' own classification: what a record holds, its trail shows of a change |
| The audit trail's hash chain: each entry's hash and the one before it (Phase 7d, FR10.12) | `audit_events.chain_seq`, `prev_hash`, `entry_hash`, set by the database; checked from the audit page | No: hashes of the entries |
| Visits to the public pages (Phase 7e, FR7.34) | `public_page_visits`: a day, a page and a count; no name, address, browser, cookie or identifier | No |
| Quality-control runs (Phase 7f): who ran, when, the settings and every alert raised, which names operators; why two technician records are the same person | `qc_runs.alerts`, `technicians.same_person_reason` (migration 053); alerts about a person are read by administrators and researchers only (FR7.27) | Business-confidential; names staff |
| The model registry and retrain requests (Phase 7g): who reviewed, approved or served a version and why; who acknowledged a request | `model_versions`, `retrain_requests` (migration 054), read by administrators and researchers | Business-confidential; names staff |
| What was entered with a graded image (day, stage, grade, donor breed, medium) and how it measured (Phase 7g) | `embryo_ai_assessments.image_metadata`, `image_quality` | Business-confidential |
| QC alerts acted on: who acknowledged, assigned and resolved each, when, and the note and resolution as written; who marked an estimate as the one that counts | `anomalies` and `predictions` (migration 031), read by those who read QC and predictions | Business-confidential; names staff |
| Review flags: the import's questions (some name clients), the vet team's answers as written, who answered and closed each and why | `review_flags` (migration 032), read by veterinarians and administrators | Business-confidential; names staff |
| Lost to follow-up: when a recipient could not be checked, why (sold, died, moved, other) and a note | `et_transfers` (migration 033) | Business-confidential |
| The vet team's questions, which name clients and disputes | `docs/review/` | Business-confidential |
| A write's key and the answer it got, which can hold anything the answer held (a client's contact details, for an administrator) | `submission_keys` (migration 044), each user's own, deleted after a day | As the answer it holds |
| Embryo images: every graded or uploaded image, re-encoded without its metadata (Phase 2 step 28), and who graded it and when | `uploads/embryo_images/` (`OVULITE_UPLOADS_DIR`), `embryo_images` and `embryo_ai_assessments` | No; the grading record names staff |
| A public human blastocyst set used for research (Kromp et al. 2023, 20 November): 2,344 images and, for 754 transfers, the patient's age, AMH, endometrial thickness and the outcome, anonymised by its publishers | `docs/dataset/external/kromp2023_human_blastocyst/data/`, ignored by git, **deleted from this laptop on 1 December 2026** (owner); what was computed from it stays in the evaluation's `features/` (also ignored); never in the database or the application | Health data of unnamed patients (CC BY 4.0) |
| Sign-in | The access token in the page's memory; the refresh token in an HttpOnly cookie (PLAN 2.5) | Yes, while signed in |
| Drafts of forms not yet saved (SRS USE-12, 20 November): what was typed, such as an ET number, a check's result, a cow's tag, a client's order | The browser's local storage on the computer used, per person and per form, at most 7 days; removed when the form is saved or the person signs out (an idle sign-out keeps them for the same person); none for sign-in, sign-up or password forms | Business-confidential; may name clients |

No phone number or email was found in the client data of the workbook or the datasets (checked 5 November 2026).

## 3. Who may see what

The server enforces the access matrix in [SRS.md](SRS.md) §2.3.1; the screens follow it ([FRONTEND_SPEC.md](FRONTEND_SPEC.md)).

| Role | Personal and business data |
|---|---|
| Administrator | All of it, including the audit trail |
| Embryologist, veterinarian | The records their work needs; not accounts, audit or client terms |
| Researcher | No record (DEC-146): totals and comparisons, with the names of technicians, farms, donors, sires and clients on screen since DEC-193 (a technician under 20 results is not named), and files with codes; filtering by a person stays the administrators'. Data for an outside partner leaves only as the administrator's anonymised research export (FR10.13) |
| Viewer, public | Totals only: `/public/results` and `/viewer/results` (17 November), computed on the server; a group under 20 checked transfers hidden, with the group that would reveal it (FR7.32) |

## 4. Where the data lives

| Place | What | Protection |
|---|---|---|
| `.devdb/` on the development computer | The development database and its passwords | Ignored by git; listens on 127.0.0.1 only |
| The git repository | The workbook, the datasets, the vet questions, the audit documents | The shared repository on GitHub is **public**, by the team's choice: private from 10 November 2026, public again since 3 December 2026 (GitHub's API), and to stay public for the project's showing (19 December). Anything on it may be copied. Since 3 December it also holds `sample_csv/` and `demo_data/` (emails and phones placeholders, DEC-163, DEC-166), and since 20 December `complete_dataset/` (no email or phone, no name that was not there already, DEC-194) and the newer copy in `demo_data/` (emails and phones placeholders; clients and accounts that were on no file there before have neutral names, DEC-196; brought up to 28 December the same way, DEC-207); nothing else with people's names is pushed |
| `backups/demo/` on this laptop | Full dumps of the demo database (`scripts/demo.ps1 backup`, 19 November): accounts, clients, every record | Ignored by git; on this laptop only |
| A deployment | Database and uploaded images | None yet. The demo and the production overlay back up daily, on the same machine ([DEPLOYMENT.md](DEPLOYMENT.md) §5) |

## 5. What is not protected yet

| Gap | Fix | PLAN |
|---|---|---|
| Backups stay on the machine they are made on | Copy them to another machine each day | [DEPLOYMENT.md](DEPLOYMENT.md) §4 |
| No retention period for accounts, audit rows, client records or visitors' questions | The owner decides one | — |

## 6. If data leaks

1. Stop the leak: make the repository private, revoke the exposed account or rotate `SECRET_KEY`.
2. Find what left, from the audit trail and the git history.
3. Tell the programme's owner the same day, and the affected clients if their records were exposed.
4. Record what happened and what changed in [DECISIONS.md](DECISIONS.md).
