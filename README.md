# Ovulite

**One connected record for a cattle IVF and embryo-transfer programme: from the client's first message, through the
laboratory and the transfer, to a confirmed pregnancy.**

Ovulite is a web platform for running a cattle IVF and embryo-transfer programme. Until now, the programme's history
lived in a 38-sheet workbook and in client reports typed up by hand. The workbook held 931 embryo transfers on 11 farms
for 35 clients, from May 2025 to May 2026. Of the 919 with a recorded first check, 263 (28.6%) were pregnant.

Ovulite replaces the workbook and the hand-typed reports with one record. It follows each embryo from the donor's egg
collection to the pregnancy checks:

1. the laboratory (maturation, fertilization, culture)
2. the frozen embryo bank
3. the transfer into a recipient cow
4. the pregnancy checks

From that record, each team gets its daily work and each client order shows its progress. Ovulite's AI tools support
the decision and say how far they can be trusted. A veterinarian or an embryologist always makes the decision.

> **Status, 20 December 2026.** Release 0.11.0.
> - All **11 modules** and all **279 functional requirements** of the [SRS](docs/SRS.md) are built. What is left is checks
>   with people (a usability test, a screen reader): [STATUS](docs/STATUS.md) lists each requirement.
> - Database migrations up to 072.
> - The latest automated checks all pass: the backend suite and the live API checks, 312 of 312 browser journeys
>   through every screen as every role, and 0 accessibility violations on 61 screens.

---

## The problem it solves

| Before | With Ovulite |
|---|---|
| A 38-sheet workbook. The same animal is written differently on different sheets. | One record per animal, embryo, transfer and order. Animals are linked by tag and farm. Every change is kept with who made it, when and why. |
| Nobody can see at once what is due today: which checks, which thaws, which orders are waiting. | Each team has its own worklist and notifications: lab, field and office. |
| Client reports are typed by hand. | Reports are built from the same records and kept as sent. Clients follow their order online with a tracking ID. |
| Success rates are quoted without their sample size. | Every rate comes with its counts and its uncertainty. A difference is called real only when the numbers support it. |

## Who uses it

| Role | Their work in Ovulite |
|---|---|
| **Administrator** | Runs the programme: accounts and approvals, leads and clients, orders from start to handover, imports, audit. Can view the app as any role. |
| **Embryologist** | The laboratory: maturation, fertilization, embryos, freezing and the embryo bank, embryo grading, lab quality control. |
| **Veterinarian** | The field: egg collection (OPU), synchronization, recipient evaluation, embryo–recipient matching, transfers, pregnancy checks, insemination. No lab work. |
| **Researcher** | Analyses, comparisons and the literature assistant. Reads totals, never individual records. Names are shown on screen; downloaded files carry codes. |
| **Visitor** | No account needed. The landing page, the programme's results, a message to the team, and tracking an order with its tracking ID. |

## How an order flows through the system

```mermaid
flowchart LR
  V[Visitor's message] --> L[Lead]
  L -->|Make client| C[Client]
  C --> O[Order CO-2026-nn]
  O --> OPU[Egg collection<br/>OPU]
  OPU --> LAB[Maturation and<br/>fertilization]
  LAB --> E[Embryos<br/>EM-2026-nnnn]
  E -->|freeze| B[Embryo bank]
  E --> M[Matching with an<br/>evaluated recipient]
  B --> M
  M --> T[Transfer]
  T --> P1[First check]
  P1 --> P2[Second check:<br/>confirmed]
  P2 --> H[Handover and<br/>client report]
  O -.tracking ID.-> TR[Client tracks the<br/>order online]
```

At each step the system works out what is due next and whose job it is. The step then appears on that team's
worklist and notification bell. Nothing is assumed: a blank result shows as "No result yet", never as "not pregnant".

The system also covers what happens when an order does not go to plan:

- If an order falls short, the client is offered frozen embryos or another collection.
- Embryos left over when the client keeps none in storage are discarded, with a reason recorded.
- When an order is cancelled or closed, every embryo of that order is accounted for.

## AI that says what it cannot do

| Tool | What it does | How far to trust it |
|---|---|---|
| **Pregnancy estimate** | Estimates a transfer's chance of pregnancy from the cow, the embryo and the protocol. | The demonstration's model: AUC 0.64 cross-validated on all 2,346 records it was trained on; 0.56 on the programme's own, and 0.52 on their latest months, close to a coin toss (0.50). The model trained on the programme's records alone scores 0.49 ([evaluations](docs/models/)). Every estimate says how far to trust it, and Matching ranks recipients only with a model the system accepts. |
| **Embryo grader** | Reads an embryo image and answers *poor* or *usable*. It never gives a grade. | 61 of 72 held-out images right, 84.7% (95% range 74.7 to 91.2%). Answering "usable" every time would score 59.7%. Every answer is kept with the image, the model version and the user. |
| **Lab quality control** | Watches the laboratory's monthly figures per operator and per medium. | Three detection methods. An alert is Critical only when two of them agree. Nothing runs on fewer than 12 operator-months. A person's month is "worth reviewing", never "worse". |
| **Literature assistant** | Answers questions from 60 research papers, using a language model that runs on the laptop. | Every claim must be backed by the passages it cites. Questions about a specific case are declined. |

## Built with

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, Recharts |
| Backend | FastAPI, SQLAlchemy 2.0, Alembic (72 migrations), PyJWT |
| Database | PostgreSQL 17, with an audit trail whose hash chain is kept by a database trigger |
| Machine learning | scikit-learn, XGBoost, scikit-image, PyTorch; Ollama for the literature model |
| Deployment | Docker Compose, Caddy (HTTPS); runs fully offline on one laptop |
| Checks | pytest (unit, regression and live API), headless-browser journeys, accessibility and contrast checks, TypeScript, ESLint and flake8, GitHub Actions |

How it fits together: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Engineering choices worth a look

- **Nothing is deleted.**
  - Clinical records are voided with a reason.
  - A key field changes only through a correction, which keeps the old and new value.
  - Each save carries the record's version, so two people cannot overwrite each other.
- **Every role is checked on the server.** A test lists every API operation with the roles allowed to use it. A new
  endpoint fails that test until someone decides who may call it.
- **Saved once, not twice.** Every write carries an idempotency key, so a double click saves once.
- **Honest numbers.** Rates leave out cases still awaiting a result. Groups under 20 results are flagged. Colour marks
  a group only when its whole 95% interval sits above or below the programme's rate.
- **No dead buttons.** Automated checks fail on any button that does nothing, any required field without a mark, and
  any screen that writes but shows no error.

## Run it

You need Python 3.11 or later, Node.js 22 or later and PostgreSQL 17. The step-by-step guide is
[docs/RUNNING.md](docs/RUNNING.md).

```bash
# Backend (DATABASE_URL and ENVIRONMENT are required; it refuses to start without them)
cd backend
python -m venv venv && venv/Scripts/pip install -r requirements.txt -r ../ml/requirements.txt
export ENVIRONMENT=development DATABASE_URL=postgresql://user:password@127.0.0.1:5432/ovulite
venv/Scripts/python -m alembic upgrade head
venv/Scripts/python -m uvicorn app.main:app --port 8000

# Frontend
cd frontend && npm install && npm run dev      # http://localhost:5174
```

A database built from scratch holds only the first administrator, so every screen starts empty.
[demo_data/README.md](demo_data/README.md) loads the demonstration's records and models into a development copy. The
same records are on screen in the demo, up to 20 December 2026; in this copy every password is `ovulite2026`.

The demo runs entirely in Docker. The guide is [docs/RUNNING.md §6](docs/RUNNING.md#6-docker-alternative) and the
command is `scripts\demo.ps1`. The walk-through for presenting it is [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

## Documents

| To | Read |
|---|---|
| Understand the idea and why it matters | [docs/idea.md](docs/idea.md) |
| See every requirement | [docs/SRS.md](docs/SRS.md) |
| See what is built, requirement by requirement | [docs/STATUS.md](docs/STATUS.md) |
| See why things are the way they are | [docs/DECISIONS.md](docs/DECISIONS.md) |
| Check a feature by hand | [docs/CHECKING.md](docs/CHECKING.md) |
| Find your way around the folders | [docs/FOLDER_GUIDE.md](docs/FOLDER_GUIDE.md) |
| Change the code | [CONTRIBUTING.md](CONTRIBUTING.md), [docs/DEVELOPING.md](docs/DEVELOPING.md) |
| Every document | [docs/README.md](docs/README.md) |

## Repository layout

| Folder | Holds |
|---|---|
| `backend/` | The FastAPI application, migrations, scripts and tests |
| `frontend/` | The React application and its browser checks (`e2e/`) |
| `ml/` | The pregnancy model, the embryo grader, lab quality control and analytics |
| `OVULITE_DATASETS/` | The programme's records, structured from its workbook, with their import checks |
| `complete_dataset/` | Every record as 25 CSV files: 2,515 transfers and everything joined to them |
| `sample_csv/`, `demo_data/` | The demonstration's records as CSV files, and a ready database with its models (emails and phones are placeholders) |
| `docs/` | Every project document |
| `deploy/`, `scripts/` | HTTPS configuration and the demo, QA and maintenance scripts |

## Data

[complete_dataset/](complete_dataset/README.md) holds every record as CSV files. 44.8% of its transfers were pregnant at
the first check (1,049 of 2,344 with a result), and 87.0% of those checked again were still pregnant at the second.
2,515 transfers: 931 from the programme's workbook, 1,584 generated to test the system at scale.

The programme's records belong to the programme (DEC-16). See
[docs/DATA_PROTECTION.md](docs/DATA_PROTECTION.md) for what is kept and who sees it. Please ask the team before using
the records for anything outside this project.

## Team

**Eman Malik** and **Inshal Zafar**, BS Data Science, COMSATS University Islamabad. Supervisor: **Dr. Nusrat Shaheen**.

## Licence

None yet: the team will choose one.
