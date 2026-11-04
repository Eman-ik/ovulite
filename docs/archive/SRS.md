# Ovulite — Software Requirements Specification

| | |
|---|---|
| **Product** | Ovulite: AI-Driven Embryo Success Prediction and Reproductive Intelligence System for Cattle |
| **Document** | Software Requirements Specification (SRS), consolidated edition |
| **Version** | 1.0, draft for team review |
| **Date** | 2026-10-22 |
| **Project team** | Eman Malik (CIIT/SP23-BDS-012), Inshal Zafar (CIIT/SP23-BDS-021) |
| **Supervisor** | Dr. Nusrat Shaheen, COMSATS University Islamabad |
| **Programme** | BS Data Science (2023–2027) |

### Revision history

| Version | Date | Change |
|---|---|---|
| 0.x | 2026 | Original SRS (seven modules, mockup-derived requirements) |
| 0.y | 2026 | Requirements chapter of the SDS / 60% Implementation report (eleven modules) |
| 1.0 | 2026-10-22 | This consolidated SRS: merges both, adds the data, intake, literature and AI-governance requirements from the supporting documents, and resolves the conflicts between them ([Appendix C](#appendix-c-conflicts-resolved-between-sources)) |

---

## Contents

1. [Introduction](#1-introduction)
2. [Overall description](#2-overall-description)
3. [Functional requirements](#3-functional-requirements)
4. [Non-functional requirements](#4-non-functional-requirements)
5. [Data requirements](#5-data-requirements)
6. [External interface requirements](#6-external-interface-requirements)
7. [Use cases](#7-use-cases)
8. [Verification and acceptance](#8-verification-and-acceptance)
- [Appendix A: Traceability from objectives to requirements](#appendix-a-traceability-from-objectives-to-requirements)
- [Appendix B: Canonical embryo-transfer record](#appendix-b-canonical-embryo-transfer-record)
- [Appendix C: Conflicts resolved between sources](#appendix-c-conflicts-resolved-between-sources)
- [Appendix D: Original-SRS requirements not carried forward](#appendix-d-original-srs-requirements-not-carried-forward)
- [Appendix E: Open issues](#appendix-e-open-issues)

---

## 1. Introduction

### 1.1 Purpose

This document specifies the software requirements for Ovulite: what the system must do, the qualities it
must have, the data it must handle, and how each requirement will be verified. It is the single
requirements baseline for the project. It replaces the requirement sections of the original SRS and of
the SDS (the 60% Implementation report), which disagreed in places.

It is written for the project team, the supervisor and examiners, and anyone who builds or tests the
system. It states requirements, not implementation status. For the background and motivation see
[idea.md](idea.md). For the current state of the code see [MODULE_STATUS.md](../MODULE_STATUS.md).

### 1.2 Product scope

Ovulite is a web-based, multi-user, multi-organization platform for bovine in-vitro fertilization (IVF)
and embryo-transfer (ET) programmes. It:

- keeps one connected, traceable record of every case, from oocyte pick-up (OPU) through in-vitro
  maturation (IVM), IVF, embryo culture, transfer and pregnancy outcome;
- supports the laboratory and veterinary workflows that produce those records;
- validates and imports historical records, keeping the source of every record;
- provides dashboards and research analytics that report only what the data supports;
- provides AI decision support for pregnancy likelihood, embryo grading and lab quality monitoring;
- answers research questions from a collection of openly licensed papers, with citations;
- secures all data with authentication, role-based access, organization isolation and an audit trail;
- in later releases, coordinates these capabilities through an assistant that recommends, such as an
  embryo-recipient match, and leaves the decision to a professional.

Ovulite does not perform or control physical procedures, connect to lab or ultrasound equipment, do
genomics, or manage general herd, milk, feedlot or financial operations. It is designed for cattle only.

#### Business objectives

| ID | Objective |
|---|---|
| BO-1 | Centralized reproductive data management with consistent identifiers and relationships |
| BO-2 | Laboratory workflow traceability across OPU, IVM, IVF and embryo development |
| BO-3 | AI-assisted estimation of pregnancy-success probability |
| BO-4 | AI-assisted embryo grading from microscopy images |
| BO-5 | Veterinary decision support: recipient evaluation, embryo selection, transfer documentation, outcome tracking |
| BO-6 | Reproductive performance analytics |
| BO-7 | Quality monitoring that detects unusual laboratory performance |
| BO-8 | Research-supported decision-making through access to relevant literature |
| BO-9 | Secure information management: authentication, roles, audit, controlled access |
| BO-10 | Reporting and documentation, including exportable reports |
| BO-11 | Advanced assistance that coordinates information, analytics and recommendations under professional oversight |
| BO-12 | A continuous learning loop: compare AI outputs with recorded outcomes and retrain when evidence supports it |

BO-1 to BO-11 come from the SDS. BO-12 comes from the original SRS (BO-6 there) and is kept because the
SDS covers it only in its outcome-tracking requirements.

### 1.3 Definitions and abbreviations

| Term | Meaning |
|---|---|
| AI grade | An embryo grade suggested by the grading model, stored separately from the embryologist's grade |
| BCS | Body condition score, 1–5 |
| Blastocyst | An embryo at about day 7–8, the stage at which embryos are usually transferred or frozen |
| Case | One embryo-transfer record and everything linked to it (embryo lineage, assessments, checks, predictions) |
| CI | Confidence interval |
| CL | Corpus luteum: ovarian structure whose presence, side and diameter (mm) indicate recipient readiness |
| CSV | Comma-separated values file |
| CUSUM / EWMA | Statistical control-chart methods for detecting sustained shifts and gradual drift |
| Donor / Sire / Recipient | The cow supplying oocytes / the bull supplying semen / the cow carrying the embryo |
| ET | Embryo transfer |
| Fresh / Frozen | Embryo transferred directly from culture, or cryopreserved and thawed |
| Grad-CAM | A heatmap showing which image regions influenced an image model's output |
| IETS | International Embryo Technology Society; defines embryo stage codes (1–9) and grade codes (1–4) |
| IVF / IVM | In-vitro fertilization / in-vitro maturation |
| JWT | JSON Web Token, used to authenticate API requests |
| LLM | Large language model |
| OOD | Out of distribution: an input outside the range or categories the model was trained on |
| OPU | Ovum pick-up: collection of oocytes from a donor's ovaries |
| Open | Pregnancy-check result meaning "not pregnant" |
| Organization | A tenant (farm, laboratory or programme) that owns its own records |
| P4 | Progesterone (ng/mL) |
| PC1 / PC2 | First / second pregnancy check after transfer |
| Programme rate | Pregnant ÷ transfers with a recorded outcome, under the current filters |
| RAG | Retrieval-augmented generation: answering from retrieved documents, with citations |
| RBAC | Role-based access control |
| Recheck | Inconclusive pregnancy-check result that requires a later check |
| SHAP | SHapley Additive exPlanations, a feature-attribution method |
| Synchronization protocol | Hormone schedule (e.g. CIDR, GnRH, PGF2α) that aligns a recipient's cycle with the embryo's age |
| Wilson interval | A confidence interval for a proportion that behaves well at small counts |

### 1.4 References and source key

Each requirement names its source with one of these codes:

| Code | Source |
|---|---|
| **SRS** | *Ovulite SRS Document* (original SRS, seven modules, mockups M1–M11), `docs/Ovulite SRS Document.pdf` |
| **SDS** | *Ovulite 60% Implementation* (eleven modules; Chapter 2 requirements, Chapter 3 design, Chapter 5 tests), `docs/Ovulite 60% Implementation.pdf` |
| **RQ** | `REQUIREMENTS.md`: data audit, leakage-safe split plan, model requirements, acceptance tests AT-1 to AT-10 |
| **CD** | `docs/CANONICAL_ET_DICTIONARY.md`: the canonical embryo-transfer record |
| **R60** | `docs/RELEASE_60_IMPLEMENTATION.md`: intake governance, traceability and literature requirements |
| **DA** | `docs/DATA_ACQUISITION_60.md`: data acquisition and the prospective collection package |
| **AP** | *Ovulite AI Platform — Modules 2–5: Architecture & Implementation Plan* (risk, biomarkers, decision support) |
| **HS** | Project rules recorded in `CLAUDE.md` (the "house style" on certainty, and the dashboard statistics rules) |
| **CUR** | Behaviour of the current system that the documents do not describe. Included so the specification covers the product as built; the team should confirm these |

A source like "SDS FR4.2" means requirement FR4.2 in that document. "SDS 3.4.6" means section 3.4.6.

### 1.5 Conventions

- **Shall** marks a mandatory requirement, **should** a recommended one, and **may** an optional one.
- **IDs.** Functional requirements keep the SDS numbering (FR*m.n*, business rule BR*m.n*, where *m* is
  the module number) so the SDS tests still trace. Requirements added in this edition continue each
  module's numbering. Non-functional requirements keep the SDS category IDs (REL, USE, PER, SEC) and add
  ACC, PORT, MAINT and AIG. Data requirements are DR-*n*.
- **Priority** (column P): **M** = Must, required for the core release; **S** = Should, required for the
  complete product; **C** = Could, desirable or future. Default priorities follow the SDS release plan:
  Modules 1–7 formed the 60% scope and default to M, Modules 8–10 default to S, and Module 11 (whose
  matching workflow the SDS defers to a future iteration) defaults to C. Rows that differ from their
  module's default are marked explicitly.
- **Business rule / acceptance** gives the rule the requirement enforces, or the condition a test checks.

---

## 2. Overall description

### 2.1 Product perspective

Ovulite is a new, self-contained web application. It replaces spreadsheets and paper reports as the
programme's system of record. It does not depend on other farm systems.

```
                      ┌──────────────────────────────────────────────┐
  Veterinarian ──────►│                                              │◄────── Embryologist
  (assessments,       │                                              │       (lab records,
   transfers, checks) │                   OVULITE                    │        embryo images)
                      │                                              │
  Farm manager ──────►│  records · workflow · analytics · AI support │◄────── Researcher
  (dashboards,        │  literature · reports · audit                │       (analysis,
   reports)           │                                              │        literature)
                      │                                              │
  Administrator ─────►│                                              │
  (users, imports,    └───────┬───────────────────────┬──────────────┘
   QC, audit)                 │                       │
                              ▼                       ▼
              Historical spreadsheets / CSV    Local language model (optional)
              (one-way import)                 literature answers only; never receives case data
```

### 2.2 Product functions

| # | Module | Summary | Default P |
|---|---|---|---|
| 1 | Authentication, User Management & RBAC | Sign-in, sessions, accounts, roles, organizations, permission checks | M |
| 2 | Core Case & Animal Data Management | Donor, sire and recipient records, cases, history, provenance, data entry and import | M |
| 3 | Laboratory Workflow | OPU → IVM → IVF → embryo, with count checks, stage order and lineage | M |
| 4 | Veterinary / ET Workflow | Synchronization, recipient assessment, embryo selection, transfers, pregnancy checks, calving | M |
| 5 | Pregnancy Prediction AI | Probability estimate with honest uncertainty, explanations, outcome tracking, model monitoring | M |
| 6 | Embryo Grading AI | Image-based grade suggestion for specialist review, kept alongside the human grade | M |
| 7 | Dashboard & Analytics | KPIs, funnel, trends, statistically careful comparisons, research analytics | M |
| 8 | Quality Control / Monitoring | Anomaly detection and control charts on lab performance, with an alert lifecycle | S |
| 9 | Research / Literature / RAG | Cited answers from an openly licensed literature collection, with abstention | S |
| 10 | Reports, Audit & Export | Reports, exports, and an append-only audit trail | S (audit M) |
| 11 | Autonomous Agent / Advanced Decision Support | Embryo-recipient matching and coordinated recommendations under human approval | C |

### 2.3 User classes and characteristics

| User class | Responsibilities | Technical expertise |
|---|---|---|
| **Veterinarian / ET specialist** | Prepares and evaluates recipients, performs transfers, records pregnancy outcomes, requests predictions | Domain expert; moderate computer use |
| **Embryologist / laboratory technician** | Records OPU, IVM, IVF and embryo work, grades embryos, watches lab quality | Domain expert; moderate computer use |
| **Farm manager / viewer** | Reviews performance, case summaries and reports; changes no clinical records | Low to moderate |
| **Researcher / authorized analyst** | Analyses outcomes, protocols, donors and models; uses the literature assistant | High analytical skill |
| **System administrator** | Manages users, roles, reference data, imports, QC runs and audit review | High |

In a multi-organization deployment, administrative rights apply only within the administrator's
organization unless the deployment designates a platform administrator.

#### 2.3.1 Access matrix

● = full access · ○ = read only · — = no access. The server enforces this matrix (FR1.4); the user
interface mirrors it (FR1.17).

| Capability | Admin | Vet / ET | Embryologist | Farm manager / viewer | Researcher |
|---|---|---|---|---|---|
| Manage users, roles and organization settings | ● | — | — | — | — |
| Animal and case records | ● | ● | ● | ○ | ○ |
| Manual ET data entry | ● | ● | — | — | — |
| Bulk import of historical data | ●¹ | — | — | — | — |
| Laboratory workflow (OPU → embryo) | ● | ○ | ● | — | — |
| Veterinary / ET workflow | ● | ● | — | — | — |
| Run a pregnancy prediction | ● | ● | ● | — | — |
| Record an actual outcome against a prediction | ● | ● | — | — | — |
| Model performance and monitoring | ● | — | — | — | ● |
| Embryo grading | ● | ● | ● | — | — |
| Dashboard and analytics (content depends on role) | ● | ● | ● | ● | ● |
| Research analytics (comparisons, attribution) | ● | — | — | — | ● |
| View lab QC | ● | — | ● | ○ | — |
| Run QC, acknowledge or resolve alerts | ● | — | — | — | — |
| Literature assistant | ● | ● | ● | — | ● |
| Manage the literature collection | ● | — | — | — | — |
| Reports and export | ● | ● | ● | ● | ● |
| Audit history | ● | — | — | — | — |
| Advanced decision support and matching | ● | ● | ● | — | — |

¹ Or a user the administrator authorizes as a data manager (SDS UC-19).

### 2.4 Operating environment

- **Client:** a current desktop or laptop web browser (Chrome, Edge, Firefox or Safari). The layout also
  works on tablets and phone browsers (PORT-3).
- **Server:** Windows or Linux, running the application, a PostgreSQL 15+ database and the AI components.
  AI inference runs on CPU; a GPU is optional.
- **Optional:** a locally hosted language-model runtime for the literature assistant.
- **Network:** a local network for development and demonstration. Any deployment beyond a trusted network
  uses encrypted transport (SEC-9).

### 2.5 Design and implementation constraints

| ID | Constraint | Source |
|---|---|---|
| CO-1 | **Clinical supervision:** AI predictions, grades and recommendations are reviewed by qualified veterinary or laboratory professionals before they are acted on | SDS CO-1 |
| CO-2 | **Technology:** React with TypeScript (frontend); Python 3.11+ with FastAPI (backend); PostgreSQL 15+ (database); Python-native ML libraries, so the models and explanation tools integrate with the backend | SDS 1.9; SRS CO-4 |
| CO-3 | **Deployment:** the system is deliverable as containers (Docker Compose) so its Python AI dependencies are reproducible across environments | SRS CO-1; SDS 3.1 |
| CO-4 | **Security:** records are protected by RBAC and organization isolation | SDS CO-5; SRS CO-2 |
| CO-5 | **Integration boundaries:** direct integration with lab instruments, ultrasound devices or third-party livestock systems is outside the initial scope and needs its own interface specification | SDS CO-4, HI-6 |
| CO-6 | **Automation boundaries:** automated decision-support functions act only within authorized limits and never execute critical clinical actions on their own | SDS CO-6 |
| CO-7 | **Computational resources:** training and image inference may need substantial CPU time; the system must remain usable on documented modest hardware | SDS CO-2 |
| CO-8 | **Project resources:** time, data, hardware and access to veterinary expertise limit implementation, testing and real-world validation | SDS CO-7 |
| CO-9 | **Data privacy:** the system follows general data-protection practice; compliance with a specific regional law is the deploying organization's responsibility | SRS CO-2, CO-6 |
| CO-10 | **Literature licensing:** the literature collection contains only documents whose licence permits this use | R60 |
| CO-11 | **Model locality:** the literature language model runs locally by default, and case data is never sent to it | R60 |

### 2.6 Assumptions and dependencies

| ID | Assumption / dependency |
|---|---|
| AS-1 | Programmes can supply historical records as spreadsheets or CSV files, which may be incomplete or inconsistent |
| AS-2 | Users have reliable network access to the server while they use it |
| AS-3 | Trained model artifacts are produced offline before predictions or grading are offered; without them those functions report that they are unavailable (BR5.3) |
| AS-4 | Embryo images come from existing files or compatible microscope cameras; no live device feed |
| AS-5 | Public datasets used for training, such as an expert-labelled embryo image set, carry a licence that permits use and are attributed |
| AS-6 | The literature assistant's generation depends on an optional local model runtime; retrieval works without it (FR9.8) |
| AS-7 | Ground-truth outcomes arrive weeks after a transfer, so model monitoring lags behind predictions |

### 2.7 Limitations

| ID | Limitation | Source |
|---|---|---|
| LI-1 | Prediction quality and generalizability depend on the quantity, quality and diversity of available data. Small, single-programme datasets limit what any model can learn | SDS LI-1; SRS LI-2 |
| LI-2 | Image grading is affected by resolution, lighting, magnification and labelling accuracy, and by disagreement between expert graders | SDS LI-2 |
| LI-3 | Reproductive outcomes depend on complex biology; no prediction can guarantee a pregnancy | SDS LI-3; SRS LI-3 |
| LI-4 | Models need validation and may not perform equally across farms, breeds and labs, and they drift as conditions change | SDS LI-4; SRS LI-6 |
| LI-5 | Missing or incorrect records reduce the reliability of predictions and analytics | SDS LI-5 |
| LI-6 | Research assistance depends on the documents available in the collection | SDS LI-6 |
| LI-7 | Lab QC needs a steady stream of records; at low volumes, real shifts take longer to detect | SRS LI-4 |
| LI-8 | Models are specific to cattle | SRS LI-1 |

### 2.8 User documentation

The release shall include: a user guide per role; a setup and operations guide; the canonical data
dictionary ([Appendix B](#appendix-b-canonical-embryo-transfer-record)) and a downloadable import
template; and a model report for every trained model version (FR5.17).

---

## 3. Functional requirements

### 3.1 Module 1 — Authentication, User Management & RBAC

Controls who can use Ovulite and what each user may do. **Actors:** all users; administrator. **Use cases:**
UC-01, UC-02.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR1.1 | M | The system shall authenticate registered users with a username (or email) and password. | BR1.1: only active, authorized accounts may access protected functions. | SDS FR1.1; SRS FR-1.1 |
| FR1.2 | M | The system shall let administrators create, update and deactivate user accounts. | BR1.2: account-management operations require administrative authorization. | SDS FR1.2 |
| FR1.3 | M | The system shall assign each user one defined role. | BR1.3: the role determines access to protected operations (§2.3.1). | SDS FR1.3 |
| FR1.4 | M | The system shall verify the user's permission on the server before every restricted operation. | BR1.4: unauthorized requests are rejected with an access-denied response, and nothing is changed. | SDS FR1.4 |
| FR1.5 | M | The system shall provide authenticated sessions and a logout that invalidates the session's credentials immediately. | BR1.5: expired, revoked or invalid credentials do not authorize any request. | SDS FR1.5, STD-1 |
| FR1.6 | M | The system shall lock an account after 5 consecutive failed sign-in attempts. | BR1.6: a locked account is unlocked by an administrator, or automatically after a configurable period (default 15 minutes). | SRS FR-1.3; CUR |
| FR1.7 | M | The system shall end a session after a configurable period of inactivity (default 30 minutes). It shall warn the user before the session expires and offer to stay signed in. | On expiry, the user is returned to the sign-in screen and the stored credentials are cleared. | SRS FR-1.6, SEC-3; SDS STD-1 |
| FR1.8 | S | The system should offer a "remember me" option that keeps a user signed in for a configurable maximum period (default 7 days). | The persistent session can still be revoked by logout or deactivation. | SRS FR-1.4 |
| FR1.9 | M | The system shall enforce a password policy: at least 8 characters. It should also require a mix of character types. | Passwords that fail the policy are rejected with the reason shown. | SRS FR-1.1 |
| FR1.10 | S | The system should let an administrator reset a user's password. The user then sets a new password at the next sign-in. A self-service email reset may be offered. | Only registered users can be reset. | SRS FR-1.2; CUR |
| FR1.11 | M | The system shall validate the format of email addresses on account creation and update. | `abc@gmail.com` is accepted; `abc.gmail.com` and an empty string are rejected. | SDS UT-1 |
| FR1.12 | M | If self-registration is offered, it shall create an inactive account with the lowest-privilege role, which an administrator must approve. A registrant shall never be able to choose their own role. | BR1.12: no unauthenticated request can create or elevate a privileged account. | SDS M1 screen, BR1.2; SRS USE-1 |
| FR1.13 | M | Every user and every record shall belong to an organization. Users shall see and change only their own organization's data. | BR1.13: a request for another organization's record is denied, even when its identifier is valid. | SDS FT-2.2 #7, SEC-7; CUR |
| FR1.14 | S | The system should prevent an administrator from deactivating their own account or removing the last active administrator. | The request is refused with an explanation. | CUR |
| FR1.15 | M | Authentication errors shall not reveal whether a username or account exists. | The same message is shown for an unknown user and a wrong password. | SDS UI-1 |
| FR1.16 | M | The system shall record successful and failed sign-ins in the audit trail. | See FR10.3. | SDS 3.4.6 |
| FR1.17 | M | The interface shall show only the navigation entries and actions the user's role permits. A deep link to a screen outside the role shall redirect to the dashboard. | Hidden controls are not a substitute for FR1.4: the server still rejects the request. | SDS 3.5.1, 3.5.3 |

### 3.2 Module 2 — Core Case & Animal Data Management

The shared identity layer: animals, cases, their history and where every record came from. It also
covers data entry and import. **Actors:** veterinarian, embryologist, administrator; viewer and researcher
read only. **Use cases:** UC-03, UC-04, UC-05.

#### 3.2.1 Animals, cases and history

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR2.1 | M | The system shall let authorized users create donor, sire and recipient records with their identifying information (tag or name). | BR2.1: each animal has a unique system identifier, and a tag or name is unique within an organization; a duplicate is refused. | SDS FR2.1, FT-2.2 #1, #6 |
| FR2.2 | M | The system shall maintain each animal's breed, reproductive and historical information: for donors, breed, birth-weight EPD, age, parity and BCS; for sires, breed, birth-weight EPD and semen type; for recipients, breed, age, parity, cow or heifer, and previous ET counts and outcomes. | BR2.2: submitted data satisfies the field rules in §5.3. | SDS FR2.2; CD |
| FR2.3 | M | The system shall let authorized users create and update reproductive cases. Every embryo transfer shall have a unique case identifier (its ET number, unique within the organization). | BR2.3: every case references a valid case identifier. | SDS FR2.3; SRS M7 FE-1 |
| FR2.4 | M | The system shall link laboratory, embryo and ET records to the relevant animal and case records. | BR2.4: references to records that don't exist, or that belong to another organization, are rejected. | SDS FR2.4 |
| FR2.5 | M | The system shall show the reproductive history of a selected case as a chronological timeline: OPU, IVM, IVF, embryo, freezing, transfer, pregnancy checks, and loss or calving. | BR2.5: users see only what their role permits. Events that weren't recorded are omitted, not invented. | SDS FR2.5, FT-2.2 #4; SRS M7 FE-2; R60 |
| FR2.6 | M | For a selected case, the system shall show the donor's and the recipient's earlier transfers with their outcomes. | A recipient with earlier transfers shows them (SDS FT-2.2 #5). | R60; SDS FT-2.2 #5 |
| FR2.7 | M | The system shall let users search cases by ET number, donor tag, recipient tag, embryo identifier or sire, with partial matching. | — | SRS FR-5.1; R60 |
| FR2.8 | M | The system shall let users filter cases by protocol, outcome and date range, in any combination. | — | SRS FR-5.2, FR-3.2 |
| FR2.9 | M | Case lists shall be paginated with an adjustable page size, and shall show the total number of cases and the current page. | — | SRS FR-5.3, FR-5.4 |
| FR2.10 | M | The system shall let users open an individual case to see its detail, linked records, predictions, grades and audit entries. | — | SRS FR-5.5 |
| FR2.11 | M | The system shall show a clear message when data cannot be retrieved. When no records exist, it shall say "No transfer records found" and offer to create or import records. | — | SRS FR-5.6, FR-3.5 |
| FR2.12 | M | Technicians, protocols, laboratories and other reference data shall be maintained as controlled lists, and forms shall select from them. | Inconsistent spellings cannot create duplicate entries. | SRS FR-8.2, FR-8.6; SDS 3.4.1 |
| FR2.13 | M | Animals, technicians, protocols and users that are referenced by history shall be deactivated, not deleted. | BR2.13: clinical records are never hard-deleted. | SDS 3.4.6 |
| FR2.14 | M | Each case shall record its provenance: how it entered the system (manual entry, or an import file and row), who entered it and when. Records of unknown origin shall be marked unclassified, never given an invented source. | — | R60 |

#### 3.2.2 Data entry and import

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR2.15 | M | The system shall provide manual entry of ET records through a standard form that applies the same validation as import. | Manual entry stores the full canonical record (Appendix B). | R60; SRS FR-3.4 |
| FR2.16 | M | The ET form shall require the ET number and transfer date. It shall select the recipient, technician and protocol from existing records, take the CL measure as a number in mm, accept BCS as optional, and offer heat observed as Unknown / Yes / No (default Unknown). | Field ranges follow §5.3. | SRS FR-8.1 to FR-8.7 |
| FR2.17 | M | The system shall import ET records from CSV in steps: inspect the file (UTF-8, header row); map each source column to a canonical field explicitly; then preview row errors, missing values, unmapped columns and duplicates before anything is saved. | A file whose columns can't be mapped to the required fields is refused, with the list of missing fields. | R60; SRS FR-3.3; SDS SD-4, AD-3 |
| FR2.18 | M | Import shall normalize source values: `.` and blanks become empty, dates become ISO 8601, outcome codes are expanded (P or positive → Pregnant, O or negative → Open, R or pending → Recheck), categories are matched case-insensitively, and text is trimmed. | The original source text is kept. | SDS 3.4.6; CD |
| FR2.19 | M | Import shall commit all valid rows in a single transaction and reject invalid rows with reasons. | BR2.19: a failure during commit leaves no partial data. | SDS SD-4, AD-3, REL-1 |
| FR2.20 | M | Import shall produce a report of rows received, imported and rejected, with a row-numbered rejection log the user can download. | — | SDS SD-4, STD-4 |
| FR2.21 | M | Manual entry and import shall detect duplicates within the organization: by ET number, by external embryo identifier, and by the (embryo, recipient, transfer date) combination. | Duplicates are refused, or shown in the preview, never silently merged. | SDS 3.4.6; R60; SRS FR-3.3 |
| FR2.22 | M | The system shall keep every imported file unchanged, with its SHA-256 checksum, uploader, upload time, declared source type and source reference. Authorized users shall be able to download the original file. | — | R60 |
| FR2.23 | S | When a user corrects a column mapping, the system should keep the earlier validation results as revisions. | — | R60 |
| FR2.24 | M | Data declared as synthetic or demonstration data shall stay in staging. It shall never enter clinical records, analytics or model training. | Files identified as demo data are quarantined. | R60; CUR |
| FR2.25 | S | The system should offer a blank import template generated from the canonical record definition. | The template and the validation rules come from the same definition. | R60; DA |
| FR2.26 | M | Bulk import shall be limited to administrators and users they authorize as data managers. | — | SDS UC-19, M3 screen |

### 3.3 Module 3 — Laboratory Workflow (OPU → IVM → IVF → Embryo)

Records in-vitro embryo production with complete lineage. **Actors:** embryologist, administrator;
veterinarian read only. **Use cases:** UC-06 to UC-09.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR3.1 | M | The system shall record OPU sessions for a donor: date, technician, follicles aspirated, oocytes recovered, usable oocytes, oocyte quality grades and notes. | BR3.1: an OPU session references an existing donor. Usable oocytes ≤ recovered, and the sum of graded oocytes ≤ recovered. | SDS FR3.1, 3.4.5 |
| FR3.2 | M | The system shall record IVM batches linked to their OPU session: date, medium and lot, duration and culture conditions, oocytes in and oocytes matured. | BR3.2: the source OPU session must exist. Matured ≤ oocytes in. | SDS FR3.2, 3.4.5 |
| FR3.3 | M | The system shall record IVF batches linked to their IVM batch and sire: date, semen type and batch, oocytes used, cleaved or fertilized, and blastocysts. | BR3.3: fertilized ≤ used and blastocysts ≤ cleaved. Semen type is Conventional, Sexed or Unknown. | SDS FR3.3, 3.4.5 |
| FR3.4 | M | The system shall create embryo records linked to their IVF batch, and through it to the donor and sire: IETS stage (1–9), IETS grade (1–4), fresh or frozen, freezing date and cane or straw identifier, and status. | BR3.4: an embryo's donor and sire agree with its laboratory lineage. | SDS FR3.4, 3.4.5 |
| FR3.5 | M | The system shall show each laboratory record's stage and status, and the chain it belongs to. | BR3.5: stages cannot be skipped. An IVM batch needs an OPU session, an IVF batch needs an IVM batch, and an embryo needs an IVF batch; an out-of-order request is rejected with a validation error. | SDS FR3.5, 3.4.6, UT-3, FT-3 #5 |
| FR3.6 | M | The system shall let authorized users review historical laboratory activity. | BR3.6: historical records keep the links needed for traceability. | SDS FR3.6 |
| FR3.7 | M | Embryos shall follow a status lifecycle: **Available** (transferable), **Frozen**, **Transferred** and **Discarded**. A discard shall record a reason. | Transferred and Discarded are terminal. A Transferred embryo can't be selected again (UT-4). | SDS 3.4.5, STD-6, UT-4; CUR |
| FR3.8 | S | The system should provide an embryo inventory of available and frozen embryos, with lineage, for selection in the ET workflow. | — | SDS FR4.2; CUR |
| FR3.9 | S | The system should summarize each donor's laboratory performance: OPU sessions, oocyte yield, embryos produced and the outcomes of their transfers. | — | SRS M6 FE-3; CUR |
| FR3.10 | C | The system may record which laboratory or site performed each procedure. | — | CUR |

### 3.4 Module 4 — Veterinary / ET Workflow

Prepares recipients, links embryos to recipients through transfers, and follows the outcome.
**Actors:** veterinarian, administrator. **Use cases:** UC-11, UC-13, UC-14.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR4.1 | M | The system shall record recipient assessments: date; CL present, side, diameter (mm) and quality; BCS; P4 where measured; other observations; and an eligibility decision. | BR4.1: an assessment references a valid recipient. | SDS FR4.1; CD; CUR |
| FR4.2 | M | The system shall let authorized users select an eligible embryo for a transfer. | BR4.2: eligibility is checked before the transfer is confirmed. The embryo must be Available or Frozen, must not be Discarded or Transferred, and must not be on another active transfer. | SDS FR4.2, UT-4, FT-7 #3, BR-07 |
| FR4.3 | M | The system shall record each transfer: date, recipient, embryo, protocol, technician and assistant, CL measure and side, BCS, heat observed and heat day, and optionally the transfer side, location and difficulty, and notes. | BR4.3: a transfer references a valid embryo and recipient. A transfer without a recipient is rejected. | SDS FR4.3, FT-7 #2; CD |
| FR4.4 | M | The system shall record pregnancy checks against a transfer: date, check number (1, 2, …), outcome (Pregnant, Open or Recheck), observations and, optionally, fetal sex. | BR4.4: a check attaches to an existing transfer. Its date falls after the transfer and after earlier checks, and there is at most one check per transfer per date. | SDS FR4.4, BR-08; CD |
| FR4.5 | M | The system shall provide embryo-transfer history by recipient, embryo and case. | BR4.5: users access only authorized records. | SDS FR4.5 |
| FR4.6 | M | Saving a transfer shall set the embryo's status to Transferred. | — | SDS STD-6 |
| FR4.7 | M | The system shall prevent duplicate transfers: the same (embryo, recipient, transfer date), or a repeated ET number within the organization. | — | SDS 3.4.6, REL-4 |
| FR4.8 | M | A Recheck outcome shall keep the case pending until a later check records Pregnant or Open. | — | SDS STD-6, FT-7 #5 |
| FR4.9 | S | The system should record pregnancy loss (with date) and calving (date and outcome) against a transfer. | Loss or calving cannot precede the transfer. | CD; R60 |
| FR4.10 | S | The system should maintain synchronization protocols as templates of steps by day offset (drug, dose, route). | — | SRS M5; CUR |
| FR4.11 | S | The system should let a veterinarian enrol a recipient in a protocol, show the resulting day-by-day schedule, and record the treatments given. | A recipient has at most one active enrolment. | CUR |
| FR4.12 | S | The system should show the veterinarian's worklist: recipients due for treatment, transfer or a pregnancy check. | — | SDS STD-6; CUR |
| FR4.13 | M | The system shall enforce date order across a case: OPU, IVF, freezing and estrus precede the transfer; IVF follows OPU; and freezing follows IVF. | Violations are rejected with the conflicting dates named. | CD |
| FR4.14 | M | Every creation or edit of a transfer shall be audited with a snapshot of the record before and after the change. | See FR10.3. | R60; SDS 3.4.6 |

### 3.5 Module 5 — Pregnancy Prediction AI

Estimates the probability that a planned transfer results in pregnancy, as decision support, and checks
those estimates against real outcomes over time. **Actors:** veterinarian, embryologist, administrator;
researcher for model review. **Use cases:** UC-15, UC-22.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR5.1 | M | The system shall accept the supported pre-transfer features: CL size and side, heat observed and heat day, BCS (or "not recorded"), embryo stage and grade, fresh or frozen, semen type, protocol, donor breed, technician, days from OPU to transfer, and donor and sire birth-weight EPD. It shall also accept optional biomarkers such as P4 when recorded. | BR5.1: inputs are validated before inference. A missing required value or an impossible value (for example CL = −5 mm) is rejected with a field-level error, and no prediction is made. | SDS FR5.1, SD-1, UT-2, FT-4; SRS FR-9.1, FR-9.4 |
| FR5.2 | M | The system shall transform valid inputs into the representation the model expects. | BR5.2: unsupported values are handled by the model's documented input rules. A missing value is never silently replaced by an observed-looking value. | SDS FR5.2 |
| FR5.3 | M | The system shall generate a pregnancy probability with the configured trained model. | BR5.3: inference runs only when a valid model is available. Otherwise the system says that prediction is unavailable. | SDS FR5.3, REL-3 |
| FR5.4 | M | The system shall present the probability as a percentage, a likelihood band (Low / Medium / High, with configurable thresholds), a plain-language summary and the main contributing factors. | BR5.4: results are labelled as decision support and never presented as a guaranteed outcome. | SDS FR5.4; SRS M1 FE-2, FE-3; USE-4 |
| FR5.5 | M | The system shall save each prediction with its model version, input snapshot, time and user. It shall be possible to link the prediction to a transfer when it is made or later; an exploratory prediction may stay unlinked. | BR5.5: a saved prediction keeps enough information to reproduce and trace it. | SDS FR5.5, SD-1, IT-4 #2 |
| FR5.6 | S | The system should pre-fill the inputs from an existing transfer, embryo or recipient. | — | SDS SD-1, IT-4 #1 |
| FR5.7 | M | The system shall warn, with the result, when any input lies outside the training data's range or is a category the model has not seen. | The warning names the inputs concerned. | SDS SD-1, AD-1 |
| FR5.8 | M | The system shall show an uncertainty interval only when it is computed for that case by a statistically valid method. Otherwise it shall say that uncertainty can't be quantified. An interval wider than 30 percentage points shall carry a high-uncertainty warning. | A fixed-width band, or one not derived from the data, is not an uncertainty interval. | SRS FR-9.5; SDS SD-1; HS; AIG-3 |
| FR5.9 | M | The system shall state which explanation method produced the contributing factors, and whether they are exact or approximate. | — | SDS SD-1; HS; CUR |
| FR5.10 | S | The system should list the 10 most recent predictions (date, probability, uncertainty where available), highlight the latest, and open each in detail. | — | SRS FR-9.3, FR-9.6 |
| FR5.11 | S | A prediction result should stay on screen until the user clears it or starts another. | The screen never navigates away from a result on its own. | SDS STD-2 |
| FR5.12 | M | The system shall show the measured performance of the model version in use (ROC-AUC, PR-AUC, Brier score and calibration), taken from its recorded evaluation. | No performance figure is hard-coded. A model that performs no better than chance is shown as such. | SRS M1 FE-4; RQ AT-7; HS |
| FR5.13 | M | The system shall record the actual outcome against each linked prediction once a pregnancy check resolves it. | — | SRS M7 FE-3 |
| FR5.14 | S | The system should track prediction performance over time on predictions whose outcomes are known. | — | SRS M7 FE-4; AP |
| FR5.15 | S | The system should record when enough new outcome data has accumulated, or performance has drifted, to justify retraining. A retrained model shall be served only after its evaluation has been reviewed and approved. | — | SRS M7 FE-5; AP |
| FR5.16 | M | Only transfers with a resolved outcome shall be used for training: a PC1 result of Pregnant (label 1) or Open (label 0), or a final result confirmed after a Recheck. Recheck, missing and synthetic records are excluded. | — | SDS STD-6, 3.4.6; RQ 3.2 |
| FR5.17 | M | Every training run shall produce a model report: data split, features, metrics on the holdout set, calibration, and the version identifier. | — | RQ AT-10, 5.5 |
| FR5.18 | C | The system may show the most similar historical cases next to a prediction. | — | CUR |
| FR5.19 | C | The system may re-score a prediction when later biomarker results (for example P4, PAG or IFN-τ) are recorded, keeping both the original and the updated estimate. | A strong contradiction between the two is flagged for clinical review. | AP Module 4 |

Model development and evaluation rules (leakage, validation design and required metrics) are in §5.5.

### 3.6 Module 6 — Embryo Grading AI

Suggests an embryo quality grade from a microscopy image, for the embryologist to review. **Actors:**
embryologist, veterinarian, administrator. **Use case:** UC-10.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR6.1 | M | The system shall let authorized users submit an embryo microscopy image (JPEG or PNG, at most 10 MB) by drag-and-drop or file selection, and shall show a preview. | BR6.1: files of other types or sizes are refused before processing. | SDS FR6.1; SRS FR-6.1 |
| FR6.2 | M | The system shall validate and preprocess the image for the model. | BR6.2: unreadable or invalid images are rejected with a reason. | SDS FR6.2 |
| FR6.3 | M | The system shall produce a grade with the configured trained model, on the IETS scale 1 (excellent/good), 2 (fair) or 3 (poor), with the probability of each grade. | BR6.3: results are restricted to the grades the model supports. | SDS FR6.3; SRS M3 FE-4; BO-4 |
| FR6.4 | M | The system shall present the result for specialist review: grade, class probabilities and confidence. When the highest probability is below 0.45, it shall show a low-confidence warning. | BR6.4: AI grades are labelled as decision support. | SDS FR6.4, AD-2 |
| FR6.5 | M | The system shall save a grading result to the selected embryo's record. | BR6.5: the result references a valid embryo. | SDS FR6.5 |
| FR6.6 | S | The system should accept optional metadata with the image: embryo day (6–8), stage, manual grade, donor breed and culture medium. | — | SRS FR-6.2, M3 FE-1, FE-3 |
| FR6.7 | S | The system should offer a visual explanation (heatmap) that the user can switch on and off. | The heatmap comes from the same model that produced the displayed grade. | SRS FR-6.4, M3 FE-5; SDS SD-2 |
| FR6.8 | M | The AI grade shall be stored separately from the embryologist's grade, and every grading run shall be kept as history. The two grades shall be viewable side by side. | An AI result never overwrites the human grade. | SDS 3.4.4 |
| FR6.9 | M | Every grading result shall store its model version, an image reference, the user and the time. | — | SDS 3.4.6 |
| FR6.10 | M | Before grading, the screen shall state what data the model was trained on and that it supports, not replaces, the embryologist's judgement. | The statement is accurate for the model in use. | SDS AD-2, 3.5.3 |
| FR6.11 | S | The screen should show "No result yet" before grading, confirm a successful upload, and show progress while grading runs. | — | SRS FR-6.5, FR-6.6; SDS PER-6 |
| FR6.12 | C | The system may provide a viability estimate, but only from a model validated against recorded transfer outcomes. Until one exists, it shall show that no viability estimate is available. | — | SRS FR-6.3; SDS 3.4.5; HS |
| FR6.13 | C | The system may retrieve visually similar graded embryos for comparison. | — | CUR |

### 3.7 Module 7 — Dashboard & Analytics

Shows how the programme is performing, and lets researchers ask why, without reading noise as a
finding. **Actors:** all authenticated users (content by role); researcher and administrator for research
analytics. **Use case:** UC-16.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR7.1 | M | The dashboard shall show reproductive KPIs: total transfers, transfers with an outcome, pregnancy rate, fresh vs frozen pregnancy rates, unique donors and embryos, embryo utilization, active recipients and technicians, and the date span of the data. | BR7.1: each KPI has a documented formula. Pregnancy rate = pregnant ÷ transfers with a recorded outcome; embryo utilization = embryos transferred ÷ embryos available. | SDS FR7.1; SRS FR-2.1 to FR-2.6, FR-10.1 to FR-10.7 |
| FR7.2 | M | The system shall show pregnancy trends over time at a selectable granularity (day, week or month). | BR7.2: recorded outcomes and predictions are never mixed in one figure without labelling. A very fine granularity over a very long range may be refused. | SDS FR7.2; CUR |
| FR7.3 | M | The system shall show a reproductive funnel (oocytes recovered → embryos → transfers → pregnancies) with the conversion at each stage, and summaries of laboratory activity. | BR7.3: summaries are computed from valid records. | SDS FR7.3; SRS M6 FE-2, FR-10.5 |
| FR7.4 | M | The system shall let users filter analytics by date range, farm, breed, donor, sire, technician, protocol and fresh or frozen. The filters shall apply to every panel; clicking a chart element shall set the matching filter; and the active filters shall be shown and removable. | BR7.4: filters never bypass role or organization restrictions. | SDS FR7.4; SRS FR-10.6; HS |
| FR7.5 | M | The system shall compare pregnancy rates by protocol, donor, sire, breed, technician, semen type and fresh or frozen, showing each group's count, pregnancies and 95% interval. | BR7.5: comparisons use consistent metric definitions. | SDS FR7.5; SRS FR-11.1, FR-11.2, FR-11.5, FR-11.6, M5 FE-1, FE-2 |
| FR7.6 | M | A group shall be marked above or below the programme only when its entire 95% interval lies above or below the programme rate. Otherwise it shall be shown as "no clear difference", however far its point estimate is. | Colour is never assigned by rank or by position in a list. | SRS FR-11.3 (amended); HS |
| FR7.7 | M | Groups with fewer than 20 transfers with an outcome shall be visibly marked as low-evidence. | — | HS |
| FR7.8 | S | Each chart should state a finding computed from the data it shows, and should say so when a difference is not clear. Comparisons across many groups should state how many apparent differences chance alone would produce. | — | HS |
| FR7.9 | M | Missing data shall never be shown as zero or treated as a finding (for example, calvings that were never recorded). | — | HS |
| FR7.10 | M | Every chart shall have a legend and show exact values on hover. | — | HS; SRS UI-5 |
| FR7.11 | M | Dashboard content shall depend on the role: an overview for administrators, a laboratory view for embryologists, a recipient and transfer view for veterinarians, and a summary for viewers. | Each role sees only permitted information and actions (FT-6 #4). | SDS M8 screen, FT-6 #4 |
| FR7.12 | M | All dashboard figures shall be computed from stored records, not entered by hand, and shall update when records are added or outcomes recorded. | Adding an ET record updates the counts; recording an outcome updates the rates. | SDS BR test, FT-6 #2, #3 |
| FR7.13 | S | The system should show a "sweet-spot" view of pregnancy rate by CL-size band, and by P4 band where P4 is recorded. | — | SRS M6 FE-1; SDS M8 screen |
| FR7.14 | S | Protocol comparisons should adjust for confounding: stratify by period, or use multivariable or propensity-based adjustment, alongside the raw rates. | The adjusted and raw results are labelled distinctly. | RQ 4.4; SRS M5 FE-2; CUR |
| FR7.15 | S | The system should analyse the interaction between technician and protocol. | — | SRS M5 FE-3 |
| FR7.16 | S | The system should show donor × sire combination performance. | — | SRS 1.8; CUR |
| FR7.17 | S | The system should show success trends by batch and by operator. | — | SRS M6 FE-3 |
| FR7.18 | S | Protocol and donor detail tables should be sortable. | — | SRS FR-11.4, FR-11.6 |
| FR7.19 | C | The system may detect significant shifts in pregnancy rate over time, and split each shift into a change in case mix and a change in group rates. | Significance accounts for having searched many possible change points. | CUR |
| FR7.20 | M | All analytics shall be computed only from the user's organization's records, excluding synthetic data. | — | SEC-7; FR2.24 |

### 3.8 Module 8 — Quality Control / Monitoring

Detects unusual laboratory and operator performance early, and tracks each finding to its resolution.
**Actors:** administrator (run, triage); embryologist and farm manager (view). **Use case:** UC-17.
Default priority S.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR8.1 | S | The system shall analyse laboratory and reproductive performance indicators by operator, media lot or batch, protocol and period: OPU recovery, maturation, cleavage and blastocyst rates, and pregnancy rate. | BR8.1: QC uses validated records from the database, scoped to the organization. | SDS FR8.1, SD-3; SRS M4 FE-1 |
| FR8.2 | S | The system shall flag observations that meet configured anomaly criteria, using multivariate anomaly detection together with EWMA and CUSUM control charts. | BR8.2: thresholds and model settings are defined, configurable and recorded with each run. | SDS FR8.2, AD-5; SRS FR-7.1, FR-7.2 |
| FR8.3 | S | The system shall raise alerts for detected concerns, each with a severity: Critical when two or more methods agree, Warning when one method signals, Info for mild deviations. Each alert names its entity, metric, value, expected range and period. | BR8.3: alerts do not claim clinical causation. | SDS FR8.3, AD-5 |
| FR8.4 | S | The QC dashboard shall show total records, anomaly rate, control charts with their limits and out-of-control points marked, a sortable alerts table, and a technician comparison. | BR8.4: monitoring information is available only to authorized users. | SDS FR8.4; SRS FR-7.1 to FR-7.4, FR-7.7 |
| FR8.5 | S | The system shall support review of QC findings. | BR8.5: review actions are recorded in the audit trail. | SDS FR8.5 |
| FR8.6 | S | Alerts shall follow a lifecycle: **Open** → **Acknowledged** → **Resolved** (with the resolution time recorded). A new run replaces only alerts that are still Open; Acknowledged and Resolved alerts are kept. | — | SDS STD-5 |
| FR8.7 | S | Only administrators shall run the QC analysis, after confirming the action. Each run shall be identified, and its alerts shall carry the run identifier. | — | SDS SD-3, 3.5.3 |
| FR8.8 | S | A run shall stop, saying why, when there is too little data (by default, fewer than 12 technician-period observations). | — | SDS AD-5 |
| FR8.9 | S | Detection shall be verified with synthetic anomalies. | Acceptance: an injected anomalous batch is flagged within one run (AT-5). | RQ AT-5 |
| FR8.10 | S | Open QC alerts should appear on the main dashboard, with a link through to their detail. | — | SRS FR-7.3, CI-2 |
| FR8.11 | C | The system may flag drift in prediction-model performance as a QC finding (see FR5.14). | — | SRS M4 FE-3 |
| FR8.12 | C | The system may produce an exportable QC audit report for laboratory managers. | — | SRS M4 FE-4 |

### 3.9 Module 9 — Research / Literature / RAG

Puts published evidence within reach, with sources shown and without invention. **Actors:**
veterinarian, embryologist, researcher, administrator. **Use case:** UC-18. Default priority S.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR9.1 | S | The system shall accept authorized users' questions on supported reproductive topics. | BR9.1: queries are processed within the permitted scope. | SDS FR9.1 |
| FR9.2 | S | The system shall retrieve relevant passages from the organization's approved literature collection. | BR9.2: retrieval respects document access and organization scope. | SDS FR9.2 |
| FR9.3 | S | Where generation is available, the system shall compose an answer from the retrieved passages. | BR9.3: an unsupported statement is never presented as a verified research finding. | SDS FR9.3 |
| FR9.4 | S | The system shall show the source of every passage it uses: title, authors, year, DOI or link, and licence. | BR9.4: every citation corresponds to a passage that was actually retrieved, and citation numbers are checked against them. | SDS FR9.4; R60 |
| FR9.5 | S | The system shall say when the collection doesn't contain enough evidence to answer. | BR9.5: citations are never fabricated. | SDS FR9.5 |
| FR9.6 | S | Retrieved evidence shall be shown separately from generated interpretation, so the user can inspect every cited passage. | — | SDS UI-9, 3.5.3; R60 |
| FR9.7 | S | Only documents with an explicit licence that permits this use (for example CC BY or CC0) shall enter the collection. A manifest shall record each document's authors, title, year, source, DOI or PMCID, licence, checksum and content scope. | — | R60; CO-10 |
| FR9.8 | S | When generation is disabled, unavailable or returns an invalid answer, the system shall return the retrieved passages with a notice. | — | R60; REL-3 |
| FR9.9 | M | No case, animal or organization data shall be sent to the language model. | — | R60; CO-11 |
| FR9.10 | S | Administrators shall be able to add documents and load a starter collection. Loading shall be repeatable without creating duplicates. | — | R60; SDS D12 |
| FR9.11 | S | The language model shall run locally by default. An external model service may be used only if an administrator configures it, over an authenticated, protected channel. | — | SDS CI-6; R60 |

### 3.10 Module 10 — Reports, Audit & Export

Supports documentation, accountability and information sharing. **Actors:** all except where noted;
audit review is administrator only. **Use cases:** UC-19, UC-20. Default priority S; audit is M.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR10.1 | S | The system shall generate reports on cases, laboratory work, transfer outcomes, predictions, grading and analytics. | BR10.1: reports use only information the requester is authorized to see. | SDS FR10.1; SRS FR-4.1 |
| FR10.2 | M | The system shall export selected records and reports as CSV. It should also export PDF, and may export Excel and JSON. | BR10.2: exports enforce the requester's permissions and organization scope. | SDS FR10.2; SRS FR-4.3, FR-3.6 |
| FR10.3 | M | The system shall record significant activity in an audit trail: creation, update, deletion and status change of important records, sign-ins (successful and failed), imports, exports, QC runs and agent-assisted operations. Each entry records the actor, role, time, entity, the values before and after, request context, and whether the action was performed by a user or by the agent. | BR10.3: entries identify the action and its available context. | SDS FR10.3, 3.4.6 |
| FR10.4 | M | Administrators shall be able to review audit history, filtered by event type, actor, entity and date. | BR10.4: unauthorized users cannot access audit information. | SDS FR10.4 |
| FR10.5 | S | Reports shall support filtering by date range and the relevant entities. | BR10.5: filters never expose unauthorized records. | SDS FR10.5 |
| FR10.6 | M | Audit entries shall be append-only: no one can edit or delete them through the application. | — | SDS 3.4.6 |
| FR10.7 | S | Exports should include the generation time, the filters used and source metadata, with no loss of data. | — | SRS FR-4.4, FR-3.6 |
| FR10.8 | S | The system should provide predefined report templates. | — | SRS FR-4.2 |
| FR10.9 | S | The system should keep a history of generated reports (type, parameters, requester, time). | — | SDS 3.4.3 |
| FR10.10 | C | The reports screen may explain each format and how to use it. | — | SRS FR-4.5 |

### 3.11 Module 11 — Autonomous Agent / Advanced Decision Support

Coordinates Ovulite's tools to recommend, never to decide. **Actors:** veterinarian, embryologist,
administrator. **Use cases:** UC-12, UC-21. Default priority C.

| ID | P | Requirement | Business rule / acceptance | Source |
|---|---|---|---|---|
| FR11.1 | C | The system shall accept authorized requests for reproductive decision assistance. | BR11.1: requests stay within the user's permitted scope. | SDS FR11.1 |
| FR11.2 | C | The system shall retrieve relevant case and analytical information through authorized services. | BR11.2: the agent never bypasses backend access controls and has no unrestricted database access; it can't run arbitrary queries. | SDS FR11.2, SI-7 |
| FR11.3 | C | The system shall call the available analytical functions (prediction, grading, research, analytics) when a request needs them. | BR11.3: only approved tools and operations can run. | SDS FR11.3, SEC-10 |
| FR11.4 | C | The system shall present recommendations with their supporting information: a suggested action, the reasons, the evidence and the uncertainty. | BR11.4: evidence, predictions and uncertainty are shown as distinct things. Every claim is sourced from the system's data or the literature collection, never hard-coded. | SDS FR11.4; AP Module 5 |
| FR11.5 | C | The system shall require explicit approval before any restricted or record-changing action. | BR11.5: the agent never executes an irreversible clinical decision on its own. | SDS FR11.5 |
| FR11.6 | C | The system shall record significant agent-assisted operations in the audit trail. | BR11.6: entries are marked as agent-assisted (FR10.3). | SDS FR11.6 |
| FR11.7 | C | The system shall state missing information and limitations with every recommendation. | — | SDS M11 FE-5 |
| FR11.8 | C | **Matching:** for a selected embryo and a pool of candidate recipients (filtered by farm, breed, availability and BCS), the system shall rank the recipients by predicted pregnancy probability and return the top *k* (default 5), with their contributing factors and uncertainty. | At least one candidate must be selected. | SDS SD-5, AD-4 |
| FR11.9 | C | Each match pair shall be checked for out-of-distribution inputs. When the top-ranked pair is out of distribution, the system shall show a warning. | — | SDS AD-4 |
| FR11.10 | C | Confirming a match shall not create a transfer by itself; the transfer is still recorded through FR4.3. | — | SDS SD-5 |
| FR11.11 | C | The system shall store the recommendations and the user's final choice, including any choice that differs from the recommendation. | Overrides are kept as learning data. | SDS SD-5; AP |

---

## 4. Non-functional requirements

### 4.1 Performance

| ID | P | Requirement | Source |
|---|---|---|---|
| PER-1 | M | At least 95% of animal-record retrieval requests shall complete within 3 s under the defined local-network test workload. | SDS PER-1 |
| PER-2 | M | At least 95% of ordinary authenticated navigation and display operations shall complete within 4 s under the defined test workload. | SDS PER-2 |
| PER-3 | M | At least 95% of pregnancy predictions shall return within 10 s once the model is loaded, on the documented hardware. | SDS PER-3 |
| PER-4 | M | At least 95% of embryo grading requests shall complete within 15 s for supported image sizes, on the documented hardware. The target is 5 s. | SDS PER-4; SRS PER-2 |
| PER-5 | S | Dashboard requests shall aggregate efficiently, or cache, so unchanged history isn't reprocessed on every request. | SDS PER-5 |
| PER-6 | M | Operations that take 1 s or more (AI inference, research retrieval, report generation) shall show progress feedback. | SDS PER-6, 3.5.3 |
| PER-7 | S | Applying a filter to a list or dashboard should show updated results within 5 s. | SRS FR-3.2 |

### 4.2 Reliability

| ID | P | Requirement | Source |
|---|---|---|---|
| REL-1 | M | A failed transaction shall leave the database consistent, with no partly committed multi-record operation. | SDS REL-1 |
| REL-2 | M | The system shall reject invalid references and inconsistent laboratory-stage relationships. | SDS REL-2 |
| REL-3 | M | When a required model or inference service is unavailable, the system shall return a controlled error and keep working for everything else. | SDS REL-3 |
| REL-4 | M | The system shall prevent duplicate operations wherever business rules require an event to be unique. | SDS REL-4 |
| REL-5 | M | The system shall give clear feedback when an operation can't be completed. | SDS REL-5 |
| REL-6 | S | A documented database backup and recovery procedure shall exist before production use. | SDS REL-6 |
| REL-7 | M | In controlled reliability testing, referential integrity shall hold after every tested transaction-failure scenario. | SDS REL-7 |

### 4.3 Usability

| ID | P | Requirement | Source |
|---|---|---|---|
| USE-1 | M | Navigation and terminology shall be consistent across modules. | SDS USE-1; SRS UI-1 |
| USE-2 | M | Required fields shall be identifiable, and validation errors shall appear next to the field or in a clear summary. The primary action stays disabled until required fields are valid. | SDS USE-2, 3.5.3 |
| USE-3 | M | Every submission shall give visible success or failure feedback. | SDS USE-3 |
| USE-4 | M | AI results shall be labelled so that predictions can't be mistaken for confirmed clinical outcomes. | SDS USE-4 |
| USE-5 | M | Users shall reach their permitted primary modules from the main navigation, which stays visible on every primary screen. | SDS USE-5; SRS UI-4 |
| USE-6 | M | Text shall be readable, status indicators distinguishable (by text label, not colour alone), and form controls consistent. | SDS USE-6, 3.5.3 |
| USE-7 | S | After a brief introduction, a representative user shall complete a predefined animal-record lookup within 3 minutes in usability evaluation. | SDS USE-7 |
| USE-8 | S | Key insights (latest predictions, grading results, alerts) should be reachable within 3 clicks of the dashboard. | SRS USE-2 |
| USE-9 | M | Insights shall be phrased in plain language, without technical jargon and without overstating certainty. | SRS USE-4 |
| USE-10 | M | Notices about limitations shall appear before the relevant action, not after it. | SDS 3.5.3 |
| USE-11 | M | Destructive or record-changing actions (deactivating a user, discarding an unsaved result, running QC, approving an agent action) shall require explicit confirmation. | SDS 3.5.3 |

### 4.4 Security

| ID | P | Requirement | Source |
|---|---|---|---|
| SEC-1 | M | Protected clinical, laboratory and administrative functions shall require authentication. | SDS SEC-1 |
| SEC-2 | M | Authorization shall be checked on the server for every restricted operation. | SDS SEC-2 |
| SEC-3 | M | Passwords shall never be stored or sent as plaintext. They shall be stored only as salted hashes from a slow, adaptive algorithm (for example argon2 or bcrypt), and no API shall return the hash. | SDS SEC-3, 3.4.6; SRS SEC-1 |
| SEC-4 | M | Expired, revoked, invalid or unauthorized credentials shall be rejected. | SDS SEC-4 |
| SEC-5 | M | All externally supplied data shall be validated before it changes stored records. | SDS SEC-5 |
| SEC-6 | M | Administrative operations and audit information shall be restricted according to the defined permissions. | SDS SEC-6 |
| SEC-7 | M | Users shall not be able to reach unauthorized records, including other organizations' records, by changing request parameters or record identifiers. | SDS SEC-7 |
| SEC-8 | M | Uploaded images and documents, and exported files, shall be controlled: type and size checks, metadata stripped from images, and storage outside any publicly served path. | SDS SEC-8; CUR |
| SEC-9 | M | Outside a trusted development environment, all client-server traffic shall use HTTPS (TLS 1.2 or later). | SDS SEC-9; SRS SEC-5 |
| SEC-10 | M | Decision-support operations shall run only through approved, authorized interfaces. | SDS SEC-10 |
| SEC-11 | M | Secrets (signing keys, database credentials) shall come from the environment or a secrets store, never from source code. A production deployment shall refuse to start with a default or placeholder secret. | CUR |
| SEC-12 | S | Sign-in and computationally expensive endpoints should be rate-limited, in addition to the account lockout in FR1.6. | CUR |
| SEC-13 | M | The deploying organization shall be able to meet its applicable data-protection obligations. The system shall not transmit case data to third parties. | SRS SEC-4; CO-9, CO-11 |

### 4.5 Accessibility

| ID | P | Requirement | Source |
|---|---|---|---|
| ACC-1 | S | The interface shall meet WCAG 2.1 level AA. | SRS ACC-1 |
| ACC-2 | S | The interface shall support keyboard navigation and work with screen readers such as NVDA and JAWS. | SRS ACC-2 |
| ACC-3 | M | Text shall have a contrast ratio of at least 4.5:1 against its background, including on images and gradients. | SRS ACC-3; HS |

### 4.6 Portability and deployment

| ID | P | Requirement | Source |
|---|---|---|---|
| PORT-1 | M | The system shall be deployable as containers (frontend, backend, database) with a single command, and the backend container shall include everything the AI functions need. | SRS PORT-1; SDS 3.1 |
| PORT-2 | S | The system shall run on both Windows and Linux hosts. | SRS PORT-2 |
| PORT-3 | S | The interface shall stay fully usable on desktop, laptop and tablet screens, and usable on phone browsers. | SRS UI-3, PORT-3 |

### 4.7 Maintainability

| ID | P | Requirement | Source |
|---|---|---|---|
| MAINT-1 | M | The system shall be modular, so a change to one module (for example embryo grading) doesn't require changes to unrelated modules. | SRS MAINT-1, MAINT-2 |
| MAINT-2 | M | Database schema changes shall be made through versioned, reversible migrations. | SDS 1.9 |
| MAINT-3 | S | Critical security updates to third-party components should be applied and tested within 48 hours of release. | SRS MAINT-3 |
| MAINT-4 | M | The code and its operation shall be documented, including how to add features and fix defects. | SRS MAINT-4 |
| MAINT-5 | M | An automated test suite shall cover the business rules, permissions and integration paths in §8. | SDS Ch. 5 |
| MAINT-6 | M | Model training shall be reproducible: fixed random seeds, recorded configuration, and versioned artifacts with metadata. | RQ 5.5 |

### 4.8 AI transparency and governance

These requirements apply to every AI output and every statistic Ovulite shows.

| ID | P | Requirement | Source |
|---|---|---|---|
| AIG-1 | M | Every AI output shall be labelled as decision support and shall not be presented as a diagnosis or guarantee. | SDS BR5.4, BR6.4; CO-1 |
| AIG-2 | M | Any performance figure shown for a model (accuracy, ROC-AUC, calibration and so on) shall come from that model version's recorded evaluation. None shall be hard-coded or estimated by hand. | HS |
| AIG-3 | M | Any interval or confidence shown shall be computed by a statistically valid method. If it can't be, the screen shall say so instead of showing a number. | HS |
| AIG-4 | M | No screen shall present a number that implies more certainty than the data supports. Where a figure can't be computed honestly, the screen shall say that it can't. | HS |
| AIG-5 | M | Each AI output shall be stored with the model version (artifact name plus a content hash) and the inputs that produced it. | SDS 3.4.6 |
| AIG-6 | M | Inputs outside the model's training distribution shall be flagged with the result. | SDS SD-1 |
| AIG-7 | M | The explanation method behind any contributing factors shall be disclosed, including whether it is exact or approximate. | HS; CUR |
| AIG-8 | M | Model evaluation shall follow §5.5. A model whose holdout performance does not clearly beat chance shall be described as experimental wherever its output appears. | RQ 4.1; HS |
| AIG-9 | M | Synthetic or demonstration data shall be distinguishable everywhere, and excluded from clinical statistics and model training. | R60; FR2.24 |
| AIG-10 | M | The output of one model shall not be used as a training input for another unless the combination has itself been validated against outcomes. | CUR |

---

## 5. Data requirements

### 5.1 Logical data model

| Entity group | Entities | Key relationships |
|---|---|---|
| Access | Organization, User, Role, Membership | Every user and record belongs to one organization; each user has one role |
| Animals and reference | Donor, Sire, Recipient, Technician, Protocol (with steps), Laboratory or site | Tags and names are unique within an organization |
| Laboratory | OPU session → IVM batch → IVF batch → Embryo | One-to-many at each step; each IVF batch references a sire, and each embryo therefore has a full lineage |
| Veterinary | Recipient assessment, Synchronization enrolment, Embryo transfer (case) → Pregnancy check, Pregnancy loss, Calving | A transfer references one embryo, one recipient, one protocol and one technician; (embryo, recipient, transfer date) is unique |
| AI outputs | Prediction, Grading result, Matching recommendation | A prediction optionally references a transfer; a grading result references an embryo; a recommendation references an embryo and a recipient |
| Monitoring | QC run, QC alert | An alert references its run, and its subject by type and identifier |
| Governance | Import batch (with revisions and row provenance), Report record, Audit event | Each imported case links to its batch and source row; audit events reference the actor and the affected record |
| Literature | Document, Passage | Passages belong to a document; documents belong to an organization's collection |

### 5.2 Canonical embryo-transfer record

All ET data, whether typed in or imported, conforms to one **canonical record** of 58 fields, listed in
[Appendix B](#appendix-b-canonical-embryo-transfer-record). The record definition is the single source
for the entry form, the import mapping, the validation rules and the downloadable template.

### 5.3 Validation rules

| ID | Rule | Source |
|---|---|---|
| DR-1 | CL diameter: 0–50 mm. A value outside the typical 10–30 mm shall be accepted but flagged as unusual. | CD; SDS 3.4.5; SRS FR-8.3 |
| DR-2 | BCS: 1–5. Missing means not recorded, never zero. | CD; SDS 3.4.5 |
| DR-3 | Embryo records: IETS stage 1–9 and grade 1–4. On a transfer record, the embryo stage shall be 4–8 (transferable stages). | SDS 3.4.5; CD |
| DR-4 | Laboratory counts: non-negative, and never more than the count they derive from (usable ≤ recovered; matured ≤ in; fertilized ≤ used; blastocysts ≤ cleaved). | SDS 3.4.5, 3.4.6 |
| DR-5 | Dates: ISO 8601. Pregnancy checks follow the transfer and each other; OPU, IVF, freezing and estrus precede the transfer; IVF follows OPU; freezing follows IVF; loss and calving don't precede the transfer. The estrus-to-transfer interval agrees with the dates when both are given. | CD |
| DR-6 | A resolved pregnancy outcome requires its check date. A recorded pregnancy-loss date requires the loss flag. Previous ET pregnancies plus failures can't exceed the previous ET count. | CD |
| DR-7 | Controlled values: fresh or frozen; Left or Right (CL and transfer side); Cow or Heifer; semen type Conventional, Sexed or Unknown; outcome Pregnant, Open or Recheck; production method IVF, MOET or Other. | CD |
| DR-8 | Environmental values: temperature −50 to 60 °C; relative humidity 0–100%. P4 ≥ 0 ng/mL. | CD |
| DR-9 | Ranges are implementation checks, not treatment recommendations. Unbounded measures need local domain review before ranges are tightened. | CD |

### 5.4 Data handling rules

| ID | Rule | Source |
|---|---|---|
| DR-10 | **No imputation of biology or outcomes in records.** Missing measurements and outcomes stay empty. Models may derive transient "missing" indicators at inference time, but these are never stored as observations. | CD; SDS 3.4.6 |
| DR-11 | **Missing-value markers** in source files (`.`, blanks) become empty on import. | SDS 3.4.6 |
| DR-12 | **No hard delete** of clinical records. Referenced entities are deactivated; foreign keys restrict deletion. | SDS 3.4.6 |
| DR-13 | **Files:** images and generated reports are stored as files, and the record keeps a reference to each. Accepted images are JPEG or PNG up to 10 MB. | SDS 3.4.6 |
| DR-14 | **Provenance:** every case records its source type, source reference, uploader, file checksum, column mapping, source row and schema version. | R60 |
| DR-15 | **Tenancy:** every record carries its organization, and every query is scoped to it, including queries that join several tables. | SDS SEC-7; CUR |
| DR-16 | **Synthetic data** is labelled at source and stays out of clinical tables, analytics and training (FR2.24, AIG-9). | R60 |
| DR-17 | **Model and run versions** are recorded with every prediction, grading result and QC alert (AIG-5, FR8.7). | SDS 3.4.6 |

### 5.5 Data for machine learning

| ID | Rule | Source |
|---|---|---|
| DR-18 | **Target:** the first pregnancy-check result. Pregnant = 1, Open = 0. Recheck and missing outcomes are excluded unless a later check resolves them (FR5.16). | RQ 3.2; SDS 3.4.6, STD-6 |
| DR-19 | **Leakage prevention:** features are limited to information available before the transfer. Pregnancy-check dates and results, second-check results, fetal sex, days in pregnancy, and pure identifiers (sequential ET number) never enter the feature set. Zero-variance fields are excluded. | RQ 3.3 |
| DR-20 | **Validation design:** a temporal holdout (the most recent period, untouched during development), plus cross-validation within the training period, grouped by donor so no donor appears on both sides of a split. | RQ 3.2, 4.1 |
| DR-21 | **Required metrics,** reported on the holdout: ROC-AUC, PR-AUC, Brier score, calibration curve and confusion matrix. Grading reports accuracy, macro-F1 and per-grade recall, compared with a majority-class baseline. | RQ 4.1; CUR |
| DR-22 | **Training sources:** pregnancy models train only on real, resolved transfer records. Client pregnancy reports that list only confirmed pregnancies are used for identity cross-checks, never for training. Public datasets are used only under their licence and with attribution. | RQ 1.2; AS-5 |
| DR-23 | **Known data limits are documented with each model:** for example missing BCS, near-constant embryo grade in farm records, and the absence of P4 and blood-flow measurements. | RQ 1.1 |
| DR-24 | **Training data stays traceable to the records it came from.** The training set should be built from the system's own validated records, so new outcomes can improve the model. | SRS BO-6; SDS STD-6 |

---

## 6. External interface requirements

### 6.1 User interfaces

| ID | Requirement | Source |
|---|---|---|
| UI-1 | **Sign-in:** controls to enter credentials. Errors are communicated without exposing account information. | SDS UI-1 |
| UI-2 | **Animal and case management:** registration, case creation, search, filtering and history review, in clearly labelled fields and tables. | SDS UI-2 |
| UI-3 | **Laboratory workflow:** OPU, IVM, IVF and embryo records shown so that stage relationships and current status are clear. | SDS UI-3 |
| UI-4 | **Veterinary / ET:** recipient assessment, embryo selection, transfer recording and outcome documentation. | SDS UI-4 |
| UI-5 | **Pregnancy prediction:** entry of the supported characteristics, submission, and review of the probability, band, uncertainty (where valid), factors, plain-language summary and OOD warning. | SDS UI-5, M6 screen |
| UI-6 | **Embryo grading:** image upload, preview, processing feedback, grade, probabilities, confidence and heatmap toggle. | SDS UI-6, M7 screen |
| UI-7 | **Dashboard and analytics:** KPI cards, charts, tables and filters for reproductive and laboratory performance. | SDS UI-7 |
| UI-8 | **Quality control:** monitoring results, trends and alerts requiring professional review. | SDS UI-8 |
| UI-9 | **Research and literature:** questions, retrieved evidence and source references, with evidence kept visually separate from generated text. | SDS UI-9 |
| UI-10 | **Reports and audit:** report selection, filtering, generation and export; audit history for administrators only. | SDS UI-10 |
| UI-11 | **Advanced decision support:** context, evidence, recommendations, limitations, and explicit approval controls. | SDS UI-11 |
| UI-12 | Status badges carry both a colour and a text label. Results stay visible until the user clears them. Non-blocking confirmations appear as transient notifications. | SDS 3.5.3 |

### 6.2 Software interfaces

| ID | Requirement | Source |
|---|---|---|
| SI-1 | The web client communicates with the backend through defined REST endpoints using structured data (JSON). The backend publishes machine-readable API documentation. | SDS SI-1, 3.1.1 |
| SI-2 | The backend accesses the relational database only through controlled operations, using constraints and transactions to keep records consistent. | SDS SI-2 |
| SI-3 | The backend gives the prediction component validated feature data, and receives the supported prediction outputs. | SDS SI-3 |
| SI-4 | The backend gives the grading component valid images and metadata, and receives the supported assessment results. | SDS SI-4 |
| SI-5 | The backend gives the QC component selected laboratory and operational data, and receives monitoring results and anomalies. | SDS SI-5 |
| SI-6 | The research component uses the approved document collection and a local retrieval index. Any language-model service is configured explicitly (FR9.11). | SDS SI-6 |
| SI-7 | The decision-support component interacts with approved backend services only, never with the database or system directly. | SDS SI-7 |
| SI-8 | The reporting component retrieves only authorized data and produces the supported export formats. | SDS SI-8 |

### 6.3 Hardware interfaces

| ID | Requirement | Source |
|---|---|---|
| HI-1 | Clients need only a computer or tablet with a modern web browser. | SDS HI-1 |
| HI-2 | The server provides enough CPU, memory and storage for the backend, database and models. The initial deployment targets CPU-only inference on a server with 4–8 GB of RAM; a GPU is optional. | SDS HI-2; SRS HW-1, HW-2 |
| HI-3 | The system accepts embryo images from existing files or compatible imaging equipment. | SDS HI-3 |
| HI-4 | Standard keyboard, mouse and display interaction is supported. | SDS HI-4 |
| HI-5 | The deployment provides persistent storage for records, images, model artifacts and reports. | SDS HI-5 |
| HI-6 | Direct integration with lab instruments, ultrasound or other veterinary hardware requires a separate interface specification. | SDS HI-6 |

### 6.4 Communications interfaces

| ID | Requirement | Source |
|---|---|---|
| CI-1 | Client-server communication uses HTTP-based REST, over HTTPS beyond a trusted development environment. | SDS CI-1; SRS CI-4 |
| CI-2 | Protected requests carry valid authentication (a bearer token). | SDS CI-2 |
| CI-3 | Requests and responses use structured formats, JSON where appropriate. | SDS CI-3 |
| CI-4 | Images and documents are sent with standard file-upload mechanisms. | SDS CI-4 |
| CI-5 | The browser never accesses the database directly. | SDS CI-5 |
| CI-6 | Any external research or language-model service uses an authenticated, protected channel. | SDS CI-6 |
| CI-7 | When a required service is unavailable, the system returns a clear error. | SDS CI-7 |
| CI-8 | A connection failure never corrupts stored records. | SDS CI-8 |
| CI-9 | QC alerts are shown as in-application notifications (FR8.10). Email and SMS notifications are out of scope for this baseline (Appendix D). | SRS CI-2 |

---

## 7. Use cases

### 7.1 Use-case catalogue

| ID | Use case | Primary actor(s) | Requirements |
|---|---|---|---|
| UC-01 | Sign in and sign out | All users | FR1.1, FR1.5–FR1.9, FR1.15 |
| UC-02 | Manage users and roles | Administrator | FR1.2, FR1.3, FR1.10–FR1.14 |
| UC-03 | Manage donor, sire and recipient records | Veterinarian, embryologist, administrator | FR2.1, FR2.2, FR2.12, FR2.13 |
| UC-04 | Search and view cases and their history | All, by role | FR2.5–FR2.11 |
| UC-05 | Enter or import ET data | Veterinarian (manual); administrator or data manager (import) | FR2.14–FR2.26 |
| UC-06 | Record an OPU session | Embryologist | FR3.1 |
| UC-07 | Record an IVM batch | Embryologist | FR3.2, FR3.5 |
| UC-08 | Record an IVF batch | Embryologist | FR3.3, FR3.5 |
| UC-09 | Create and update embryo records | Embryologist | FR3.4, FR3.7, FR3.8 |
| UC-10 | Grade an embryo | Embryologist, veterinarian | FR6.1–FR6.13 |
| UC-11 | Synchronize and assess a recipient | Veterinarian | FR4.1, FR4.10–FR4.12 |
| UC-12 | Match an embryo to a recipient | Veterinarian, embryologist | FR11.8–FR11.11 |
| UC-13 | Record an embryo transfer | Veterinarian, administrator | FR4.2, FR4.3, FR4.6, FR4.7, FR4.13, FR4.14 |
| UC-14 | Record a pregnancy outcome | Veterinarian, administrator | FR4.4, FR4.8, FR4.9, FR5.13 |
| UC-15 | Predict pregnancy | Veterinarian, embryologist, administrator | FR5.1–FR5.11, FR5.18 |
| UC-16 | View the dashboard and analytics | All, by role | FR7.1–FR7.20 |
| UC-17 | Run or view lab QC and manage alerts | Administrator (run); embryologist, farm manager (view) | FR8.1–FR8.12 |
| UC-18 | Search the scientific literature | Veterinarian, embryologist, researcher, administrator | FR9.1–FR9.11 |
| UC-19 | Generate and export reports | All except where restricted | FR10.1, FR10.2, FR10.5, FR10.7–FR10.10 |
| UC-20 | Review audit history | Administrator | FR10.3, FR10.4, FR10.6 |
| UC-21 | Request advanced decision support | Veterinarian, embryologist | FR11.1–FR11.7 |
| UC-22 | Review model performance | Researcher, administrator | FR5.12, FR5.14, FR5.15, FR5.17 |

### 7.2 Key use-case flows

**UC-15 Predict pregnancy**
1. The user opens Prediction. The protocol, breed and technician lists load from the organization's
   reference data.
2. The user enters the features, or pre-fills them from a transfer, marking BCS "not recorded" if it is
   unknown.
3. The system validates the inputs. *Invalid:* it shows field-level errors and stays on the form.
4. The system checks for out-of-distribution inputs, runs the model, and computes the band, the factors
   and (where valid) the uncertainty. *No model:* it reports that prediction is unavailable.
5. The system shows the result, with any OOD warning and the model's measured performance.
6. The user saves the prediction, optionally linking it to a transfer, or discards it. The result stays
   on screen until the user acts.

**UC-10 Grade an embryo**
1. The user opens Grading and sees the statement of what the model was trained on and its role.
2. The user drops or selects an image. *Wrong type or size:* the system shows an inline error.
3. The user optionally adds metadata and starts grading. The system shows progress.
4. The system returns the grade, probabilities and confidence, adding a low-confidence warning below 0.45,
   and an optional heatmap.
5. The user saves the result to the embryo. It is stored next to the human grade, never over it.

**UC-05 Import ET data**
1. The administrator uploads a CSV file. The system checks the encoding and reads the header.
2. The administrator maps the source columns to canonical fields. *Required fields unmapped:* the system
   lists them and stops.
3. The system normalizes and validates every row, and shows a preview of errors, missing values,
   unmapped columns and duplicates.
4. The administrator corrects the mapping (each correction is kept as a revision) or commits.
5. The system commits all valid rows in one transaction and reports rows received, imported and rejected,
   with a downloadable rejection log. *Commit fails:* everything is rolled back. *Declared synthetic:* the
   batch stays staged.

**UC-13 / UC-14 Record a transfer and its outcome**
1. The vet selects the recipient and an embryo. The system checks the embryo is eligible; a used or
   discarded embryo is refused.
2. The vet records the transfer details. The system checks the dates and duplicates, saves the transfer,
   marks the embryo Transferred and audits a snapshot.
3. At the check date the transfer appears on the vet's worklist. The vet records the check. A Recheck
   keeps the case pending until a later check is entered.
4. The outcome updates the dashboards and attaches to any linked prediction.

**UC-17 Run lab QC**
1. The administrator presses Run and confirms.
2. The system builds the organization's indicator matrix from the database. *Fewer than 12 observations:*
   it stops and says why.
3. The system applies anomaly detection and the control charts, classifies severity, replaces only the
   alerts that are still Open, and records the run.
4. The dashboard refreshes. The administrator acknowledges and later resolves alerts; each action is
   audited.

**UC-12 Match an embryo to a recipient**
1. The user selects an embryo and filters the recipient pool. *No candidate selected:* the system asks for
   at least one.
2. The system scores each embryo-recipient pair, checks each for OOD inputs, and ranks the top *k*
   (default 5), with their factors and uncertainty.
3. The user reviews the ranking, with a warning if the top pair is OOD, and confirms a choice. The choice
   and the recommendation are stored. The transfer itself is recorded later through UC-13.

---

## 8. Verification and acceptance

### 8.1 Verification methods

| Method | Applied to |
|---|---|
| **Unit tests** | Validation functions and rules (email, required fields, ranges, stage order, embryo eligibility) |
| **Functional tests** | Each module's user-facing behaviour, through the interface and the API |
| **Business-rule tests** | The decision table in §8.3 |
| **Integration tests** | The cross-module flows in §8.4 |
| **Measurement** | PER requirements, under a documented workload and documented hardware |
| **Usability evaluation** | USE-7 and USE-8, with representative users |
| **Inspection** | AIG requirements, documentation, and the evaluation report of each model |

### 8.2 Acceptance tests

| ID | Test | Pass criterion | Requirements |
|---|---|---|---|
| AT-1 | Enter an ET record through the interface | The record persists and appears in the case list | FR2.15, FR4.3 |
| AT-2 | Submit an invalid CL value or omit a required field | An error is shown and the record is blocked | FR2.16, FR5.1, DR-1 |
| AT-3 | Request a prediction | A probability, band, factors and the explanation method are returned | FR5.3, FR5.4, FR5.9 |
| AT-4 | Upload an embryo image | A grade with probabilities, and a heatmap, are returned | FR6.3, FR6.7 |
| AT-5 | Inject a synthetic anomalous batch | It is flagged within one QC run | FR8.9 |
| AT-6 | Open the dashboard and apply filters | All charts load, and every panel respects the filters | FR7.1, FR7.4 |
| AT-7 | Open model performance | The calibration plot renders from the recorded evaluation | FR5.12 |
| AT-8 | A non-admin opens an admin function | Access is denied, both in the interface and at the API | FR1.4, FR1.17 |
| AT-9 | View any prediction | Uncertainty is shown when valid, or the screen says it can't be quantified | FR5.8, AIG-3 |
| AT-10 | Train a model | A model report with all required metrics is produced | FR5.17, DR-21 |
| AT-11 | Request another organization's record by its identifier | Access is denied | FR1.13, SEC-7 |
| AT-12 | Select an already Transferred embryo for a new transfer | The transfer is blocked | FR4.2 |
| AT-13 | Create an IVF batch without an IVM batch | The request is rejected with a validation error | FR3.5 |
| AT-14 | Import a file with invalid rows, then force a commit failure | Valid rows commit and invalid rows are logged; on failure nothing persists | FR2.19, FR2.20, REL-1 |
| AT-15 | Ask the literature assistant a question the collection can't answer | It abstains, and cites nothing it didn't retrieve | FR9.4, FR9.5 |
| AT-16 | View a group whose 95% interval overlaps the programme rate | It is shown as "no clear difference" | FR7.6 |

AT-1 to AT-10 come from RQ §6, updated to this specification. AT-11 to AT-16 come from the SDS
functional and business-rule tests (§5.2, §5.3) and from this edition's added requirements.

### 8.3 Business-rule decision table

| Condition | R1 | R2 | R3 | R4 | R5 |
|---|---|---|---|---|---|
| User authenticated | Y | Y | Y | Y | N |
| User has the required role | Y | Y | Y | Y / N | – |
| Required data present | Y | Y | N | Y | – |
| Input values valid | Y | N | – | Y | – |
| Workflow prerequisite exists | Y | Y | Y | N / Y | – |
| **Action** | Allow and persist | Validation error | Validation error | Validation error (no prerequisite) or access denied (no role) | Access denied, redirect to sign-in |

Source: SDS §5.3, corrected so that every column is consistent.

### 8.4 Integration scenarios

| ID | Scenario | Expected result | Source |
|---|---|---|---|
| IT-1 | Donor → OPU → IVM → IVF → embryo | Each stage links correctly; the embryo traces to its donor, sire and IVF batch | SDS 5.4.1 |
| IT-2 | Laboratory embryo → grading | The embryo loads in grading, and the result links to the same embryo | SDS 5.4.2 |
| IT-3 | Available embryo → transfer | The transfer is created; the case history shows embryo production and the transfer together | SDS 5.4.3 |
| IT-4 | Transfer → prediction | The case's features are available, and the prediction is associated with the case | SDS 5.4.4 |
| IT-5 | Recorded outcome → dashboard | Counts and rates update | SDS 5.4.5 |
| IT-6 | Role change → access | The user's permitted screens and actions change immediately | SDS 5.4.6 |

---

## Appendix A: Traceability from objectives to requirements

| Objective | Modules | Main requirements |
|---|---|---|
| BO-1 Centralized data | 2 | FR2.1–FR2.26, §5 |
| BO-2 Lab traceability | 3 | FR3.1–FR3.10 |
| BO-3 Pregnancy prediction | 5 | FR5.1–FR5.12, FR5.16–FR5.19, AIG |
| BO-4 Embryo grading | 6 | FR6.1–FR6.13 |
| BO-5 Veterinary decision support | 4, 11 | FR4.1–FR4.14, FR11.8–FR11.11 |
| BO-6 Analytics | 7 | FR7.1–FR7.20 |
| BO-7 Quality monitoring | 8 | FR8.1–FR8.12 |
| BO-8 Research support | 9 | FR9.1–FR9.11 |
| BO-9 Secure information management | 1, 10 | FR1.1–FR1.17, FR10.3, FR10.4, FR10.6, SEC |
| BO-10 Reporting | 10 | FR10.1, FR10.2, FR10.5, FR10.7–FR10.10 |
| BO-11 Advanced assistance | 11 | FR11.1–FR11.7 |
| BO-12 Continuous learning | 5 | FR5.13–FR5.15, DR-24 |

---

## Appendix B: Canonical embryo-transfer record

Generated from the canonical record definition; see [CANONICAL_ET_DICTIONARY.md](CANONICAL_ET_DICTIONARY.md).
**Req** = required.

| Group | Field | Req | Type / unit | Allowed values |
|---|---|---|---|---|
| Transfer | et_number | Yes | integer | > 0, unique in organization |
| Transfer | et_date | Yes | date | ISO 8601 |
| Recipient | recipient_tag | Yes | text | 1–50 chars |
| Transfer | farm_location | Yes | text | 1–200 chars |
| Donor | donor_tag | | text | ≤ 50 |
| Sire | sire_name | | text | ≤ 100 |
| Embryo | embryo_stage | Yes | integer | 4–8 |
| Embryo | embryo_grade | Yes | integer | 1–4 |
| Embryo | fresh_or_frozen | | text | Fresh, Frozen |
| Recipient | bc_score | | number (1–5 scale) | 1–5 |
| Recipient | cl_measure_mm | | number, mm | 0–50 |
| Recipient | cl_side | | text | Left, Right |
| Follow-up | pc1_date | | date | after et_date |
| Follow-up | pc1_result | | text | Pregnant, Open, Recheck |
| Recipient | recipient_breed | | text | ≤ 100 |
| Recipient | recipient_age_years | | number, years | ≥ 0 |
| Recipient | recipient_parity | | integer | ≥ 0 |
| Recipient | cow_or_heifer | | text | Cow, Heifer |
| Recipient | previous_et_count | | integer | ≥ 0 |
| Recipient | previous_et_pregnancies | | integer | ≥ 0 |
| Recipient | previous_et_failures | | integer | ≥ 0; pregnancies + failures ≤ count |
| Recipient | prior_pregnancy_loss | | boolean | |
| Donor | donor_breed | | text | ≤ 100 |
| Donor | donor_age_years | | number, years | ≥ 0 |
| Donor | donor_parity | | integer | ≥ 0 |
| Donor | donor_bcs | | number (1–5 scale) | 1–5 |
| Sire | sire_breed | | text | ≤ 100 |
| Sire | semen_type | | text | Conventional, Sexed, Unknown |
| Sire | semen_batch | | text | ≤ 100 |
| Embryo | embryo_identifier | | text | ≤ 100, unique in organization |
| Embryo | embryo_day | | integer, days | ≥ 1 |
| Production | production_method | | text | IVF, MOET, Other |
| Production | cryopreservation_method | | text | ≤ 100 |
| Production | freezing_date | | date | after ivf_date, before et_date |
| Production | opu_date | | date | before et_date |
| Production | ivf_date | | date | after opu_date, before et_date |
| Production | culture_media | | text | ≤ 100 |
| Protocol | protocol_name | | text | ≤ 100 |
| Protocol | technician_name | | text | ≤ 100 |
| Recipient | p4_ng_ml | | number, ng/mL | ≥ 0 |
| Recipient | cl_quality | | text | ≤ 100 |
| Protocol | estrus_date | | date | before et_date |
| Protocol | estrus_type | | text | ≤ 100 |
| Protocol | days_estrus_to_et | | number, days | ≥ 0; agrees with dates |
| Protocol | heat_observed | | boolean | |
| Transfer | transfer_side | | text | Left, Right |
| Transfer | transfer_location | | text | ≤ 100 |
| Transfer | transfer_difficulty | | text | ≤ 100 |
| Environment | season | | text | ≤ 50 |
| Environment | ambient_temperature_c | | number, °C | −50 to 60 |
| Environment | relative_humidity_pct | | number, % | 0–100 |
| Follow-up | pc2_date | | date | after pc1_date |
| Follow-up | pc2_result | | text | Pregnant, Open, Recheck |
| Follow-up | pregnancy_loss | | boolean | |
| Follow-up | pregnancy_loss_date | | date | requires pregnancy_loss; after et_date |
| Follow-up | calving_date | | date | after et_date |
| Follow-up | calving_outcome | | text | ≤ 100 |
| Notes | notes | | text | ≤ 5000 |

---

## Appendix C: Conflicts resolved between sources

Where sources disagreed, this edition took the newer SDS by default. Where the SDS was silent or
inconsistent with itself, it took the option that protects data integrity and honesty, or that matches
the agreed product. The team can overrule any row.

| Topic | What the sources say | Resolution | Requirement |
|---|---|---|---|
| Number of modules | SRS: 7. SDS: 11. | SDS's 11 modules; the SRS content is mapped into them | §2.2 |
| Inactivity timeout | SRS FR-1.6: 15 min. SRS SEC-3: 30 min. SDS P1: 8-hour session. SDS STD-1: warn 15 min before expiry | Configurable, default 30 min, with a warning and a "stay signed in" option | FR1.7 |
| Account lockout | SRS: lock after 5 failures, admin unlock. Current system: temporary lock | Lock after 5; unlock by an admin or after a configurable period (default 15 min) | FR1.6 |
| Self-registration | SDS M1: no sign-up link. SRS USE-1: register and view a demo in 60 s. Current system: open sign-up | Optional; creates an inactive, lowest-privilege account pending admin approval | FR1.12 |
| Password hashing | SRS SEC-1: bcrypt. SDS SEC-3: no plaintext | Salted slow adaptive hash (argon2 or bcrypt) | SEC-3 |
| CL range | SRS FR-8.3: 10–30 mm. SDS and CD: 0–50. SDS SD-1 OOD band: 10–40 | Accept 0–50; flag values outside 10–30 as unusual; OOD uses the training range | DR-1, FR5.7 |
| Embryo stage range | SDS: 1–9. CD (transfers): 4–8 | 1–9 on embryo records; 4–8 on transfer records | DR-3 |
| Import format | SDS SD-4, AD-3, SRS CO-5: fixed 39-column CSV. R60, CD: 58-field canonical schema with explicit mapping | Canonical schema with mapping; a 39-column file is mapped onto it | FR2.17 |
| Import transaction | SDS: insert valid rows, log invalid ones, roll back on failure | Kept exactly so | FR2.19 |
| AI grade scale | SRS BO-2, M3: grades 1, 2, 3. SDS data dictionary: High / Medium / Low | IETS grades 1–3, matching the expert labels | FR6.3 |
| Viability score | SRS FR-6.3 and SDS require one; there is no outcome-validated viability label | Only from a model validated against transfer outcomes; otherwise state it isn't available | FR6.12 |
| Grading history | SDS 3.4.4 keeps every run. SDS STD-3 overwrites the embryo's AI grade | Keep history; never overwrite the human grade | FR6.8 |
| Grading disclaimer | SDS AD-2: "grades derived from pregnancy outcomes" | The disclaimer must accurately describe the training labels | FR6.10 |
| Grading time | SRS PER-2: 3–5 s. SRS FR-6.x: 5 s. SDS PER-4: 15 s (95th percentile) | 15 s requirement, 5 s target | PER-4 |
| Prediction time | SRS PER-3: 2 s. SDS PER-3: 10 s. SDS STD-2: target 5 s | SDS PER-3 | PER-3 |
| Confidence interval | SRS FR-9.5 and SDS require a 95% interval for every prediction | Only when validly computed for the case; otherwise state it can't be quantified | FR5.8, AIG-3 |
| Risk band naming | SDS: Low under 30%, Medium 30–60%, High 60% or more, called "risk" | Called a *likelihood* band with configurable thresholds, so "High" can't be misread as high risk | FR5.4 |
| Protocol colour coding | SRS FR-11.3: green / yellow / red by performance level | Colour only when the 95% interval excludes the programme rate | FR7.6 |
| Export formats | SRS FR-4.3: PDF, Excel, JSON. SDS M11: CSV, PDF | CSV must, PDF should, Excel and JSON could | FR10.2 |
| QC alert storage | SDS SD-3 and AD-5 name different tables, and some steps delete Open alerts | Only Open alerts are replaced on a re-run; Acknowledged and Resolved are kept | FR8.6 |
| QC access | SDS UC-15: admin and viewer. SDS M9 screen: embryologist, admin, viewer | Viewing: admin, embryologist, farm manager; running: admin only | §2.3.1, FR8.7 |
| Report access for embryologists | SDS M11 screen omits embryologists | Included, because FR10.1 covers laboratory reports | §2.3.1 |
| Matching shortlist size | SDS AD-4: top_k default 5. SDS 3.4.4: "normally three ranked rows" | Default 5, configurable | FR11.8 |
| Data model shape | SDS: an `animals` table extended by donor, sire and recipient, plus a `roles` table | Logical entities only (§5.1); physical design is left to the SDS | §5.1 |
| Dataset sizes | Documents state 34, 488, 523, 4,176 and 4,488 records for the same programme | The SRS does not fix a dataset size. Training rules (§5.5) apply to whatever real data is available | §5.5 |
| Frontend framework | SRS: Next.js. SDS and the current system: React with Vite | React with TypeScript | CO-2 |

---

## Appendix D: Original-SRS requirements not carried forward

These appear in the original SRS but not in the SDS. They are left out of this baseline for the reasons
given, and can be reinstated by a change request.

| Original requirement | Reason |
|---|---|
| REL-1: 99.5% availability, 8 AM – 8 PM | The current target is local deployment and demonstration. Reconsider for production hosting |
| REL-2: recovery from external API failures within 5 s | No external data APIs are in scope. REL-3 and CI-7 cover unavailable services |
| REL-4: offline caching of grades and predictions | Not in the SDS. Conflicts with the server-side authorization model |
| USE-1: register and view a demo dashboard within 60 s | Self-registration is restricted (FR1.12) |
| USE-3: chatbot answers clinical queries within 3 s | The literature assistant runs on a local CPU model, which takes far longer. PER-6 requires progress feedback instead |
| USE-5: filter protocol reports within 3 interactions of an alert | Covered in general by FR7.4 and USE-8 |
| UI-6: drag-and-drop dashboard customization | Not in the SDS; dashboards are role-specific (FR7.11) |
| UI-7: settings page for alert preferences | Notification channels other than in-app are out of scope |
| UI-8: an "Ovulite Assistant" chat window with step-by-step guidance | Replaced by the literature assistant (Module 9) and the decision-support agent (Module 11) |
| CI-1, CI-3, CI-6, CI-7: email or SMS notifications and reports | Not in the SDS; requires messaging infrastructure. Candidate for a later release |
| CI-5: a form capturing "all 39 required clinical variables" | Replaced by the canonical record, in which 6 fields are required (Appendix B) |
| FR-7.5: real-time updates within 30 s | QC is run on demand (FR8.7); the dashboard reflects stored records (FR7.12) |
| SEC-2: OAuth for external integrations | No external integrations are in scope |
| PORT-3: native mobile apps | Replaced by a responsive web interface (PORT-3 in this document) |
| SI-1 (original): storage of "the 39-column dataset" | Replaced by the canonical record and the logical data model |

---

## Appendix E: Open issues

| # | Issue | Options | Affects |
|---|---|---|---|
| OI-1 | **Role model.** The SDS defines five user classes, including farm manager / viewer. A branch in progress consolidates to four roles (admin, embryologist, veterinarian, researcher) | Keep five classes; or merge viewer into researcher | §2.3, FR1.3 |
| OI-2 | **Session timeout value** (FR1.7) | 15 min, 30 min or 8 h, as in the sources | FR1.7 |
| OI-3 | **Module 11 scope** for the final release | Minimal matching with approval; or full agent; or future work | FR11.x |
| OI-4 | **Viability estimate** (FR6.12) needs outcome-linked embryo images, which the programme doesn't collect yet | Start collecting them; or drop the requirement | FR6.12 |
| OI-5 | **Biomarker collection.** P4 and CL blood flow are named in the original objectives but rarely recorded | Add them to the standard recipient assessment; or keep them optional | FR4.1, FR5.1, FR7.13 |
| OI-6 | **Export formats** beyond CSV and PDF | Confirm whether Excel or JSON are needed | FR10.2 |
| OI-7 | **Likelihood-band thresholds** (FR5.4) | The SDS's 30% / 60%, or thresholds derived from the model's calibration | FR5.4 |
| OI-8 | **Training from the database** (DR-24) instead of a cleaned file | Decide when the system's own records become the training source | DR-24, FR5.15 |
