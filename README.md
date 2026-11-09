# Ovulite

**A web platform for running a cattle IVF and embryo-transfer programme:** the laboratory, the transfers, the pregnancy
results, the clients, and honest decision support.

Ovulite follows each embryo from the egg collection, through the laboratory and the transfer, to the pregnancy result,
so the programme can see what works and what does not. Every rate it shows comes with the counts behind it and its
uncertainty, and its AI tools say plainly what they cannot do.

> **Status (9 November 2026).** In development. The foundations are cleaned up and documented (PLAN Phase 0). Several
> requirements are not built yet, including the rules that keep outsiders away from staff data; see
> [docs/STATUS.md](docs/STATUS.md). The pregnancy model performs at chance and no grading model is installed.

## Who it is for

| Role | Their work in Ovulite |
|---|---|
| Administrator | Runs the programme: accounts, approvals, imports, clients and orders, data questions, audit |
| Embryologist | The lab: OPU, maturation, fertilization, culture, freezing, embryo grading, pregnancy estimates |
| Veterinarian | The field: synchronization, transfers, pregnancy checks, insemination, transfer reports |
| Researcher | Results, comparisons and data quality, read-only |
| Viewer | An approved prospective client: a few honest totals |
| Public | The landing page and public results |

## Built with

React 19, TypeScript, Vite and Tailwind (frontend) · FastAPI, SQLAlchemy 2.0 and Alembic (backend) · PostgreSQL ·
scikit-learn, XGBoost and PyTorch (machine learning) · Docker Compose and Caddy (deployment).

## Start here

| To | Read |
|---|---|
| Run it on your computer | [docs/RUNNING.md](docs/RUNNING.md) |
| Understand what it is and why | [docs/idea.md](docs/idea.md) |
| See what it must do | [docs/SRS.md](docs/SRS.md) |
| See how it is built | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| See what is built so far | [docs/STATUS.md](docs/STATUS.md) |
| See what comes next | [docs/PLAN.md](docs/PLAN.md) |
| Every document | [docs/README.md](docs/README.md) |
| Contribute | [CONTRIBUTING.md](CONTRIBUTING.md) |

## Repository layout

| Folder | Holds |
|---|---|
| `backend/` | The FastAPI application, migrations, scripts and tests |
| `frontend/` | The React application and the screen walkthrough |
| `ml/` | Pregnancy model, embryo grading, lab quality control, analytics |
| `OVULITE_DATASETS/` | Structured datasets built from the programme's workbook, with their checks |
| `docs/` | Every project document |
| `deploy/` | The Caddy configuration for HTTPS |

## Data

This repository holds the programme's own records. They belong to the programme (DEC-16) and are not to be shared
outside it. See [docs/DATA_PROTECTION.md](docs/DATA_PROTECTION.md).

## Team

Eman Malik and Inshal Zafar, BS Data Science, COMSATS University Islamabad. Supervisor: Dr. Nusrat Shaheen.

## Licence

None yet. The team decides one.
